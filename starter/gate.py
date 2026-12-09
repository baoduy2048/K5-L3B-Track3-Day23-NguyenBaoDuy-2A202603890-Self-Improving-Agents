# Cho sẵn: TraceRow.from_dict (harness/contracts.py) kiểm schema, kiểu và token
# của một dòng trace. paired_bootstrap_ci (harness/stats.py) cố định cách lấy mẫu.
import math
from fractions import Fraction

from harness.contracts import TraceRow
from harness.stats import paired_bootstrap_ci


class EvidenceError(ValueError):
    pass


def _rows(rows, branch: str) -> list[TraceRow]:
    if not isinstance(rows, list):
        raise EvidenceError(f"Trace {branch} phải là danh sách")
    parsed = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise EvidenceError(f"Dòng {index} của {branch} không phải object")
        try:
            parsed.append(TraceRow.from_dict(row))
        except (TypeError, ValueError, KeyError, AttributeError) as exc:
            raise EvidenceError(f"Dòng {index} của {branch} sai hợp đồng trace: {exc}") from exc
    return parsed


def check_integrity(base: list[dict], cand: list[dict], lock: dict) -> None:
    """Nhận hai trace val và khóa tương ứng, trả None khi bằng chứng hợp lệ.

    lock có tasks (map task_id sang sha256, protected, family), lock_hash,
    base_hash, cand_hash, evaluator_hash, budget_hash. Mọi vi phạm sau, và mọi
    dòng làm TraceRow.from_dict ném lỗi, đều gây EvidenceError:

    1. Mỗi nhánh có đúng tập task_id của lock, không thiếu, trùng hoặc thừa.
    2. split là "val", version là "v0" ở base và "v1" ở cand.
    3. config_hash bằng base_hash hoặc cand_hash theo nhánh; task_hash, family,
       protected khớp mục tác vụ; evaluator_hash, budget_hash, lock_hash khớp.
    4. usage.call_ids là list gồm 1 đến 3 phần tử khác nhau.
    5. Cả hai nhánh cùng một bộ (mode, model, seed, run_id).
    6. pair_order: sắp task_id, cặp thứ i (từ 0) dùng hai số 2i và 2i+1. i chẵn
       thì v0 nhận 2i, i lẻ thì v1 nhận 2i. Ví dụ task a: v0=0, v1=1; task b:
       v1=2, v0=3.

    Ví dụ 39 trong 40 task_id là lỗi, CLI ghi ERROR và thoát 2.

    Xem docs/GUIDE.md § CP4, docs/CONTRACTS.md § Bằng chứng gate.
    """
    if not isinstance(lock, dict) or not isinstance(lock.get("tasks"), dict) or not lock["tasks"]:
        raise EvidenceError("Khóa thiếu danh sách tác vụ")
    for key in ("lock_hash", "base_hash", "cand_hash", "evaluator_hash", "budget_hash"):
        if not isinstance(lock.get(key), str) or not lock[key]:
            raise EvidenceError(f"Khóa thiếu {key}")
    tasks = lock["tasks"]
    expected_ids = set(tasks)
    ordered = sorted(expected_ids)
    position = {task_id: i for i, task_id in enumerate(ordered)}

    identities = set()
    for branch, rows, version, config_key in (("v0", base, "v0", "base_hash"), ("v1", cand, "v1", "cand_hash")):
        parsed = _rows(rows, branch)
        ids = [row.task_id for row in parsed]
        if len(ids) != len(set(ids)):
            raise EvidenceError(f"Nhánh {branch} có task_id trùng")
        if set(ids) != expected_ids:
            missing, extra = expected_ids - set(ids), set(ids) - expected_ids
            raise EvidenceError(f"Nhánh {branch} sai tập task_id (thiếu {len(missing)}, thừa {len(extra)})")
        for row in parsed:
            meta = tasks[row.task_id]
            if row.split != "val":
                raise EvidenceError(f"{row.task_id}: split phải là val")
            if row.version != version:
                raise EvidenceError(f"{row.task_id}: version phải là {version}")
            if row.config_hash != lock[config_key]:
                raise EvidenceError(f"{row.task_id}: config_hash của {branch} không khớp khóa")
            if row.task_hash != meta.get("sha256"):
                raise EvidenceError(f"{row.task_id}: task_hash không khớp khóa")
            if row.family != meta.get("family") or row.protected != meta.get("protected"):
                raise EvidenceError(f"{row.task_id}: family hoặc protected không khớp khóa")
            for key in ("evaluator_hash", "budget_hash", "lock_hash"):
                if getattr(row, key) != lock[key]:
                    raise EvidenceError(f"{row.task_id}: {key} không khớp khóa")
            call_ids = row.usage.get("call_ids")
            if (not isinstance(call_ids, list) or not 1 <= len(call_ids) <= 3
                    or not all(isinstance(item, str) and item for item in call_ids)
                    or len(set(call_ids)) != len(call_ids)):
                raise EvidenceError(f"{row.task_id}: usage.call_ids phải gồm 1–3 phần tử khác nhau")
            if type(row.pair_order) is not int:
                raise EvidenceError(f"{row.task_id}: pair_order phải là số nguyên")
            i = position[row.task_id]
            v0_first = i % 2 == 0
            want = 2 * i if (version == "v0") == v0_first else 2 * i + 1
            if row.pair_order != want:
                raise EvidenceError(f"{row.task_id}: pair_order của {branch} là {row.pair_order}, cần {want}")
            identities.add((row.mode, row.model, row.seed, row.run_id))
    if len(identities) != 1:
        raise EvidenceError("Hai nhánh không cùng mode, model, seed và run_id")


def paired_table(base, cand, protected: set[str]) -> dict:
    """Nhận hai trace đã kiểm và tập ID protected, trả bảng kết quả ghép cặp.

    Khóa kết quả gồm n11, b, c, n00, c_protected và flips. Ghép theo task_id
    dù thứ tự list khác nhau. Không có cặp đổi kết quả thì flips rỗng.
    Ví dụ 2 cặp từ trượt thành đạt và 1 cặp protected từ đạt thành trượt
    cho b=2, c=1, c_protected=1. Bằng chứng lỗi thuộc check_integrity.

    Xem docs/STATS.md § Bảng ghép cặp.
    """
    by_id = {row["task_id"]: row for row in cand}
    table = {"n11": 0, "b": 0, "c": 0, "n00": 0, "c_protected": 0, "flips": []}
    for row0 in sorted(base, key=lambda row: row["task_id"]):
        task_id = row0["task_id"]
        row1 = by_id[task_id]
        p0, p1 = bool(row0["passed"]), bool(row1["passed"])
        is_protected = task_id in protected
        if p0 and p1:
            table["n11"] += 1
        elif not p0 and not p1:
            table["n00"] += 1
        elif not p0 and p1:
            table["b"] += 1
            table["flips"].append({"task_id": task_id, "family": row0["family"], "direction": "b",
                                   "protected": is_protected})
        else:
            table["c"] += 1
            if is_protected:
                table["c_protected"] += 1
            table["flips"].append({"task_id": task_id, "family": row0["family"], "direction": "c",
                                   "protected": is_protected})
    return table


def mcnemar_exact(b: int, c: int) -> float:
    """Nhận số nguyên không âm b, c và trả xác suất McNemar exact hai phía.

    Giá trị nằm trong [0, 1]. Không có cặp bất đồng thì p=1. Đầu vào ngoài
    miền gây ValueError. Ví dụ b=10, c=4 cho p xấp xỉ 0,1796.

    Xem docs/STATS.md § McNemar exact.
    """
    for value in (b, c):
        if type(value) is not int or value < 0:
            raise ValueError("b và c phải là số nguyên không âm")
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(Fraction(math.comb(m, i), 2 ** m) for i in range(min(b, c) + 1))
    return float(min(Fraction(1), 2 * tail))


def decide(stats: dict, prereg: dict) -> tuple[str, list[str]]:
    """Nhận thống kê val hợp lệ và ngưỡng khóa, trả quyết định cùng lý do.

    ACCEPT khi thỏa mọi ngưỡng gate, danh sách lý do khi đó rỗng hoặc chứa
    ghi chú. REJECT trả đúng một chuỗi tiếng Việt cho mỗi ngưỡng bị vi phạm,
    chỉ áp alpha nếu require_significance bật. Giá trị bằng
    ngưỡng được chấp nhận. Ví dụ gain=3 với min_net_gain=4 cho REJECT,
    CLI thoát 1. EvidenceError và ERROR thuộc bước kiểm bằng chứng.

    Xem docs/BENCHMARK.md § Ngưỡng, docs/CONTRACTS.md § Bằng chứng gate.
    """
    reasons = []
    gain = stats["b"] - stats["c"]
    if gain < prereg["min_net_gain"]:
        reasons.append(f"Tăng ròng b − c = {gain} nhỏ hơn min_net_gain = {prereg['min_net_gain']}")
    if stats["c"] > prereg["max_broken"]:
        reasons.append(f"Số bài bị làm hỏng c = {stats['c']} vượt max_broken = {prereg['max_broken']}")
    if stats["c_protected"] > prereg["max_protected_broken"]:
        reasons.append(f"Số bài protected bị làm hỏng c_protected = {stats['c_protected']} vượt "
                       f"max_protected_broken = {prereg['max_protected_broken']}")
    if stats["critical"] > prereg["max_critical"]:
        reasons.append(f"Số lỗi nghiêm trọng critical = {stats['critical']} vượt max_critical = {prereg['max_critical']}")
    if stats["token_increase_pct"] > prereg["max_token_increase_pct"]:
        reasons.append(f"Token tăng {stats['token_increase_pct']:.2f} % vượt max_token_increase_pct = "
                       f"{prereg['max_token_increase_pct']} %")
    if prereg.get("require_significance") and stats["p_value"] > prereg["alpha"]:
        reasons.append(f"p = {stats['p_value']:.4f} lớn hơn alpha = {prereg['alpha']}")
    if reasons:
        return "REJECT", reasons
    return "ACCEPT", []
