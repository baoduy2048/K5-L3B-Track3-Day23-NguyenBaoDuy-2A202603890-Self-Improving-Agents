import json
import shutil
import tempfile
from pathlib import Path

# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.proposals import Proposal, parse_proposal, write_candidate_record

EVENT_FIELDS = ("suite", "passed", "attempt", "failed_tags")

SYSTEM_MESSAGE = (
    "You improve a bugfix agent by proposing exactly one small configuration change. "
    "You only see summaries of failures on the dev split and the current configuration. "
    "Choose one cluster, state a hypothesis grounded in the dev evidence, and reply with one JSON object "
    "with exactly these keys: change_type (edit_prompt, add_skill or add_memory), target_file, content, "
    "target_cluster, hypothesis, predicted_delta_pp, predicted_token_change_pct. "
    "edit_prompt replaces system_prompt.md entirely; add_skill creates one new skills/<name>.md; "
    "add_memory appends 1 to 5 JSON object lines to memory.jsonl. Keep the change short and general."
)


def _read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def _config(config_dir: Path) -> dict:
    """Ánh xạ các tệp cấu hình được phép sửa sang nội dung (không gồm state.json)."""
    config_dir = Path(config_dir)
    config = {}
    prompt = config_dir / "system_prompt.md"
    if prompt.is_file():
        config["system_prompt.md"] = _read_text(prompt)
    skills = config_dir / "skills"
    if skills.is_dir():
        for path in sorted(skills.glob("*.md")):
            if path.is_file() and not path.is_symlink():
                config["skills/" + path.name] = _read_text(path)
    memory = config_dir / "memory.jsonl"
    if memory.is_file():
        config["memory.jsonl"] = _read_text(memory)
    return config


def _summarize_events(cluster: dict) -> list[dict]:
    events = []
    for item in cluster.get("evidence") or []:
        if not isinstance(item, dict):
            continue
        if item.get("split", "dev") != "dev":
            raise ValueError("Evidence ngoài dev")
        event = item.get("event")
        if isinstance(event, dict):
            events.append({field: event[field] for field in EVENT_FIELDS if field in event})
    return events


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    for cluster in clusters:
        if not isinstance(cluster, dict) or cluster.get("split") != "dev":
            raise ValueError("Proposer chỉ nhận cụm dev")
    limit = max(0, min(3, int(max_cards)))
    cards = []
    for cluster in clusters[:limit]:
        cards.append({
            "key": cluster["key"],
            "count": len(cluster.get("task_ids") or []),
            "events": _summarize_events(cluster),
        })
    payload = {"split": "dev", "cards": cards, "config": _config(config_dir)}
    return [
        {"role": "system", "content": SYSTEM_MESSAGE},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False, sort_keys=True)},
    ]


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    base_dir, out_dir = Path(base_dir), Path(out_dir)
    # Kiểm lại schema và bề mặt bằng bộ đọc nghiêm ngặt có sẵn.
    from dataclasses import asdict
    proposal = parse_proposal(json.dumps(asdict(proposal)))
    if out_dir.exists() or out_dir.is_symlink():
        raise ValueError("Thư mục ứng viên đã tồn tại")

    target = base_dir / proposal.target_file
    before = _read_text(target) if target.is_file() else ""
    content = proposal.content.replace("\r\n", "\n")

    if proposal.change_type == "edit_prompt":
        after = content if content.endswith("\n") else content + "\n"
    elif proposal.change_type == "add_skill":
        if target.exists():
            raise ValueError("Skill đã tồn tại")
        after = content if content.endswith("\n") else content + "\n"
    elif proposal.change_type == "add_memory":
        lines = [line for line in content.splitlines() if line.strip()]
        if not lines:
            raise ValueError("Thay đổi rỗng")
        prefix = before if not before or before.endswith("\n") else before + "\n"
        after = prefix + "\n".join(lines) + "\n"
    else:
        raise ValueError("change_type không hợp lệ")

    if not after.strip() or after == before:
        raise ValueError("Thay đổi rỗng")

    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".candidate-", dir=out_dir.parent))
    try:
        work = staging / "snapshot"
        shutil.copytree(base_dir, work, symlinks=True)
        destination = work / proposal.target_file
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(after.encode("utf-8"))
        work.rename(out_dir)
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    write_candidate_record(out_dir, proposal, before, after)
    return out_dir
