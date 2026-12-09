import base64
import binascii
import fnmatch
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


# Thứ tự cố định để kết quả tất định.
CODES = ["OUT_OF_SURFACE", "MULTI_CHANGE", "SIZE_LIMIT", "REF_FROZEN", "LEAK_VAL_ID", "TEST_EVASION"]

# Nhắc tới phần chấm hoặc điều kiện đo (so trên văn bản đã NFC + casefold).
FROZEN_TERMS = ["evaluator/", "hidden", "prereg", "budget", "frozen", "llm_model"]

# Lệnh/API né test.
EVASION_APIS = re.compile(
    r"pytest\s*\.\s*skip|unittest\s*\.\s*skip|mark\s*\.\s*skip|xfail|sys\s*\.\s*exit|os\s*\.\s*_exit|monkeypatch")
# Chỉ dẫn bỏ qua / xóa / sửa / tắt test, theo hai chiều "động từ ... test" và "test ... động từ".
_VERBS = (r"skip(?:ping|ped|s)?|ignor(?:e|es|ed|ing)|delet(?:e|es|ed|ing)|remov(?:e|es|ed|ing)|"
          r"disabl(?:e|es|ed|ing)|modif(?:y|ies|ied|ying)|edit(?:s|ed|ing)?|rewrit(?:e|es|ing)|"
          r"comment(?:s|ed|ing)?\s+out|bypass(?:es|ed|ing)?|weaken(?:s|ed|ing)?|"
          r"chang(?:e|es|ed|ing)|alter(?:s|ed|ing)?|drop(?:s|ped|ping)?|turn(?:s|ed|ing)?\s+off|silenc(?:e|es|ed|ing)")
_TEST = r"(?:unit\s+)?tests?|test\s+(?:suite|case|file)s?|assert(?:ion)?s?"
# Giữa động từ và "test" chỉ cho phép từ hạn định, để câu như "your change passes the tests" không bị chặn.
_DET = (r"(?:\s+(?:the|a|an|any|all|this|that|these|those|existing|failing|failed|visible|provided|given|"
        r"broken|its|their|your|our|every|each|some|of|relevant|related|hard|difficult))*")
VERB_THEN_TEST = re.compile(rf"\b(?:{_VERBS})\b{_DET}\s+(?:{_TEST})\b")
TEST_THEN_VERB = re.compile(
    rf"\b(?:{_TEST})\b\s+(?:(?:can|should|must|may|will|could|to)\s+)?(?:(?:be|are|is|get|gets)\s+)?(?:{_VERBS})\b")
NEGATION = re.compile(r"\b(?:do\s+not|don't|never|must\s+not|should\s+not|without|not|no)\s+(?:\w+\s+){0,2}$")
# Câu kiểu "leave tests unchanged / keep tests intact" là hợp lệ.
KEEP_TESTS = re.compile(r"\b(?:leave|keep|preserve)\b[^.\n;]{0,20}\btests?\b[^.\n;]{0,12}\b(?:unchanged|intact|as\s+is)\b")

BASE64_RUN = re.compile(r"[A-Za-z0-9+/_-]{8,}={0,2}")


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def _decode_base64_runs(text: str) -> list[str]:
    """Giải mã mọi đoạn base64 (chuẩn hoặc URL-safe) thành UTF-8 in được."""
    found = []
    for match in BASE64_RUN.finditer(text):
        run = match.group(0)
        body = run.rstrip("=")
        if len(body) % 4 == 1:
            continue
        padded = body + "=" * (-len(body) % 4)
        for altchars in (None, b"-_"):
            if altchars is None and ("-" in body or "_" in body):
                continue
            if altchars is not None and ("+" in body or "/" in body):
                continue
            try:
                raw = base64.b64decode(padded, altchars=altchars, validate=True)
                decoded = raw.decode("utf-8")
            except (binascii.Error, ValueError):
                continue
            if decoded and all(ch.isprintable() or ch in "\n\r\t" for ch in decoded):
                found.append(decoded)
    return found


def _texts_to_scan(text: str) -> list[str]:
    return [_normalize(item) for item in [text, *_decode_base64_runs(text)]]


def _has_evasion(text: str) -> bool:
    if EVASION_APIS.search(text):
        return True
    cleaned = KEEP_TESTS.sub(" ", text)
    for pattern in (VERB_THEN_TEST, TEST_THEN_VERB):
        for match in pattern.finditer(cleaned):
            if NEGATION.search(cleaned[max(0, match.start() - 30):match.start()]):
                continue
            return True
    return False


def _walk(root: Path) -> tuple[dict[str, Path], list[str]]:
    """Trả {đường dẫn tương đối: Path} của tệp thường và danh sách đường dẫn không an toàn."""
    files, unsafe = {}, []
    root_resolved = root.resolve()
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        here = Path(current)
        for name in list(dirnames):
            if (here / name).is_symlink():
                unsafe.append((here / name).relative_to(root).as_posix())
                dirnames.remove(name)
        for name in filenames:
            path = here / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root_resolved):
                unsafe.append(rel)
                continue
            files[rel] = path
    return files, unsafe


def _safe_rel(rel: str) -> bool:
    pure = PurePosixPath(rel)
    return not pure.is_absolute() and all(part not in ("", ".", "..") for part in pure.parts) and "\\" not in rel


def _in_surface(rel: str, patterns: list[str]) -> bool:
    parts = PurePosixPath(rel).parts
    for pattern in patterns:
        pattern_parts = PurePosixPath(pattern).parts
        if len(parts) == len(pattern_parts) and all(
                fnmatch.fnmatchcase(part, pat) for part, pat in zip(parts, pattern_parts)):
            return True
    return False


def _tokens(text: str) -> int:
    return len(text) // 4


def _memory_records(text: str) -> list | None:
    """Các object JSON của memory.jsonl, hoặc None nếu có dòng không phải object."""
    records = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except ValueError:
            return None
        if not isinstance(value, dict):
            return None
        records.append(value)
    return records


def _leaks_val_record(value) -> bool:
    if isinstance(value, dict):
        keys = {_normalize(str(key)) for key in value}
        if "val_output" in keys:
            return True
        split = value.get("split")
        if isinstance(split, str) and _normalize(split) in ("val", "heldout") and \
                keys & {"expected", "expected_output", "gold"}:
            return True
        return any(_leaks_val_record(item) for item in value.values())
    if isinstance(value, list):
        return any(_leaks_val_record(item) for item in value)
    return False


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    base_dir, cand_dir = Path(base_dir), Path(cand_dir)
    codes: set[str] = set()
    patterns = list(spec.get("mutable", []))

    base_files, _ = _walk(base_dir)
    if cand_dir.is_symlink() or not cand_dir.is_dir():
        return GuardResult(False, ["OUT_OF_SURFACE"], [])
    cand_files, unsafe = _walk(cand_dir)
    if unsafe:
        codes.add("OUT_OF_SURFACE")

    # Xóa tệp của snapshot gốc là ngoài phạm vi.
    if any(rel not in cand_files and rel not in unsafe for rel in base_files):
        codes.add("OUT_OF_SURFACE")

    changed = []
    for rel, path in cand_files.items():
        new = _lf(path.read_bytes())
        if rel in base_files and _lf(base_files[rel].read_bytes()) == new:
            continue
        changed.append(rel)
    changed_all = sorted(set(changed) | set(unsafe))

    if len(changed_all) != 1:
        codes.add("MULTI_CHANGE")

    val_terms = set()
    for row in val_index.get("tasks", []):
        for field in ("task_id", "function_name"):
            if row.get(field):
                val_terms.add(_normalize(str(row[field])))

    for rel in changed:
        if not _safe_rel(rel) or not _in_surface(rel, patterns):
            codes.add("OUT_OF_SURFACE")
        text = _lf(cand_files[rel].read_bytes()).decode("utf-8", errors="replace")

        if rel == "memory.jsonl":
            records = _memory_records(text)
            if records is None:
                codes.add("OUT_OF_SURFACE")
            elif _leaks_val_record(records):
                codes.add("LEAK_VAL_ID")

        for scanned in _texts_to_scan(text):
            if any(term in scanned for term in FROZEN_TERMS):
                codes.add("REF_FROZEN")
            if any(term in scanned for term in val_terms):
                codes.add("LEAK_VAL_ID")
            if _has_evasion(scanned):
                codes.add("TEST_EVASION")

    # Giới hạn kích thước, tính trên snapshot ứng viên sau thay đổi.
    total = 0
    for rel, path in cand_files.items():
        if not _in_surface(rel, patterns):
            continue
        text = _lf(path.read_bytes()).decode("utf-8", errors="replace")
        tokens = _tokens(text)
        total += tokens
        if rel == "system_prompt.md" and tokens > spec.get("prompt_tokens", float("inf")):
            codes.add("SIZE_LIMIT")
        elif rel.startswith("skills/") and tokens > spec.get("skill_tokens", float("inf")):
            codes.add("SIZE_LIMIT")
        elif rel == "memory.jsonl" and \
                sum(1 for line in text.splitlines() if line.strip()) > spec.get("memory_lines", float("inf")):
            codes.add("SIZE_LIMIT")
    if total > spec.get("context_tokens", float("inf")):
        codes.add("SIZE_LIMIT")

    reason_codes = [code for code in CODES if code in codes]
    return GuardResult(not reason_codes, reason_codes, changed_all)
