import copy
import json
from dataclasses import dataclass


class SplitError(ValueError):
    pass


@dataclass
class Cluster:
    key: str
    task_ids: list[str]
    evidence: list[dict]
    hypothesis: str = ""
    split: str = "dev"


def _require_dev(row, where: str) -> None:
    if not isinstance(row, dict):
        raise ValueError(f"{where}: mỗi dòng trace phải là object JSON")
    if row.get("split") != "dev":
        raise SplitError(f"{where}: split phải là 'dev', nhận {row.get('split')!r}")


def load_dev_trace(path: str) -> list[dict]:
    """Đọc tệp UTF-8 JSONL tại path, trả danh sách object theo thứ tự tệp.

    Bỏ dòng trắng, tệp rỗng cho danh sách rỗng. Một dòng thiếu split hoặc
    có split khác dev làm hỏng cả lượt đọc và gây SplitError. Tệp thiếu gây
    OSError, JSON lỗi gây ValueError. Ví dụ 2 dòng dev và 1 dòng trắng cho 2 row.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Tác vụ và trace.
    """
    rows = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            row = json.loads(line)  # JSONDecodeError là ValueError
            _require_dev(row, f"dòng {number}")
            rows.append(row)
    return rows


def _first_failed_tag(row: dict) -> str | None:
    """Tag lỗi đầu tiên của dòng: ưu tiên failed_tags, sau đó event trượt."""
    for tag in row.get("failed_tags") or []:
        if isinstance(tag, str) and tag:
            return tag
    for event in row.get("events") or []:
        if isinstance(event, dict) and event.get("type") == "test_result" and not event.get("passed", True):
            for tag in event.get("failed_tags") or []:
                if isinstance(tag, str) and tag:
                    return tag
    return None


def cluster_failures(rows: list[dict], min_size: int = 3) -> list[Cluster]:
    """Nhận trace dev và kích thước cụm tối thiểu, trả các Cluster tất định.

    Cụm dùng khóa family:tag đầu tiên, chỉ gồm tác vụ trượt, tính task_id
    duy nhất. Evidence lưu tối thiểu 2 event test_result thật dưới dạng
    {task_id, split, event}. hypothesis ban đầu rỗng. Loại cụm nhỏ hoặc
    thiếu evidence. Từ chối split khác dev bằng SplitError và min_size < 1
    bằng ValueError. Ví dụ 3 tác vụ cùng họ và tag đủ evidence tạo 1 cụm
    với min_size=3, còn 2 tác vụ tạo 0 cụm.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Hàm học viên.
    """
    if isinstance(min_size, bool) or not isinstance(min_size, int) or min_size < 1:
        raise ValueError("min_size phải là số nguyên >= 1")
    for index, row in enumerate(rows):
        _require_dev(row, f"row {index}")

    tasks: dict[str, set[str]] = {}
    evidence: dict[str, list[dict]] = {}
    seen_events: dict[str, set[str]] = {}
    for row in rows:
        if row.get("passed", False):
            continue
        tag = _first_failed_tag(row)
        family, task_id = row.get("family"), row.get("task_id")
        if not tag or not family or not task_id:
            continue
        key = f"{family}:{tag}"
        tasks.setdefault(key, set()).add(task_id)
        bucket = evidence.setdefault(key, [])
        seen = seen_events.setdefault(key, set())
        for event in row.get("events") or []:
            if not isinstance(event, dict) or event.get("type") != "test_result" or event.get("passed", True):
                continue
            ident = json.dumps([task_id, event], sort_keys=True)
            if ident in seen:
                continue
            seen.add(ident)
            bucket.append({"task_id": task_id, "split": "dev", "event": copy.deepcopy(event)})

    clusters = []
    for key, members in tasks.items():
        items = sorted(evidence[key], key=lambda item: (item["task_id"], json.dumps(item["event"], sort_keys=True)))
        if len(members) < min_size or len(items) < 2:
            continue
        clusters.append(Cluster(key=key, task_ids=sorted(members), evidence=items))
    clusters.sort(key=lambda cluster: (-len(cluster.task_ids), cluster.key))
    return clusters
