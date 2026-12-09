# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | `mock` cho toàn bộ core (dev, propose, val theo cặp, smoke), model ghi trong trace `qwen/qwen3-coder-30b-a3b-instruct`, seed 2311, 0 USD. Chạy trong WSL Ubuntu 22.04 vì trên Windows preflight báo `task_hashes_ok: false` (trình sinh dữ liệu ghi CRLF); dữ liệu và tệp frozen không bị sửa. |
| Lý do chọn ngưỡng trước val | Chốt trước khi có ứng viên, chưa xem val. min_net_gain = 4: trên 40 cặp, b − c ≥ 4 tương ứng +10 pp, đủ lớn để không phải do 1–2 bài dao động. max_broken = 2: tăng ròng không được che việc làm hỏng nhiều bài v0 vốn đạt. max_protected_broken = 0 và max_critical = 0 (cố định): không được làm hỏng bài protected hay gây lỗi chạy. max_token_increase_pct = 20: thay đổi dự kiến chỉ nối 1–3 câu vào prompt, tăng token nhỏ; trên 20 % nghĩa là đang "mua" điểm bằng context. require_significance = false, alpha = 0,10: với 40 cặp, McNemar có lực thấp nên không dùng p làm ngưỡng cứng, nhưng vẫn báo p và CI 90 % để đọc độ chắc chắn. smoke_required = 3 (cố định). |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không. Ứng viên sinh bằng `python run.py propose` từ `submission/idea.json`; `used_example: false`, `edited_by_human: false`. Lưu ý lịch sử: commit `1st` gộp CP0–CP2 (PREREG đã nằm trong commit này, trước commit ứng viên CP3). |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | 47a1d8c44cd93bcb945f18e010a5bd6a8b73f5b76def4f82ce77916f917521c5 |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 12 pp |
| Dự đoán Δtoken | 11 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 12 / 10 / 8 / 10 |
| Hồi quy protected | 3 |
| Δpass | 5,00 pp |
| McNemar exact p | 0,8145 |
| Khoảng tin cậy 90 % | -12,50 đến 22,50 pp |
| Δtoken | 15,07 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Câu 1 (chunk: từ chối input rỗng và size không dương): dev-chunk-50ce085b3a, dev-chunk-5a0b7d48d0, dev-chunk-f227677edf đều qua visible nhưng trượt evaluator với `edge_empty`; issue ghi "Reject empty input and nonpositive size". Câu 2 (dedupe: giữ lần xuất hiện đầu theo thứ tự gặp, không sort): dev-dedupe-0ca8583033, -8b4a15e2ea, -d3da4beb4a trượt `edge_order`; source gốc dùng `sorted(set(...))`, issue ghi "Keep the first occurrence of each item in encounter order". Câu 3 (moving average: từ chối window không dương hoặc dài hơn input, kể cả input rỗng): dev-moving-average-67f4d2b7bd, -e03ee8f35c, -fb26dc304b trượt `edge_window`; issue ghi đúng yêu cầu này. Prompt v0 có gợi ý cho paginate, parse_ts, money, names, merge config nhưng không có cho ba họ trên. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | **REJECT**, gate thoát mã 1, `ACTIVE` giữ v0. Ba ngưỡng bị vi phạm: (1) b − c = 10 − 8 = 2 < `min_net_gain` = 4; (2) c = 8 > `max_broken` = 2; (3) c_protected = 3 > `max_protected_broken` = 0. Các ngưỡng còn lại đạt: critical = 0 ≤ 0; Δtoken = 15,07 % ≤ 20 %; `require_significance` = false nên p = 0,8145 chỉ để báo cáo. Chạy gate lần hai ra cùng JSON. |
| Δpass và Δtoken: dự đoán so với đo thật | Δpass: dự đoán +12 pp, đo +5,00 pp (v0 20/40 → v1 22/40), thấp hơn 7 pp. Tôi dự đoán cả ba họ đích đều cải thiện và các họ khác giữ nguyên; thực tế chỉ dedupe cải thiện (0/5 → 5/5), chunk và moving_average vẫn 0/5, còn 8 bài ở họ khác bị hỏng. Δtoken: dự đoán +11 %, đo +15,07 % (466,55 → 536,85 token mỗi tác vụ). Tôi chỉ tính phần prompt thêm (~70 token trên ~460) và bỏ qua việc output dài hơn. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | b = 10: dedupe 5 (val-dedupe-3c9820757d, -461eceb584 protected, -74750e9483, -830cba7bf4, -fb3e7980ec), merge_config 1 (val-merge-config-ab1d9cd77f), normalize_name 1 (-9e8f1ddaab), paginate 1 (-2f5a39369a), parse_ts 1 (-8ddd7cdd5c), round_money 1 (-a9c0827bec). c = 8, đều thuộc họ lesson không nhắm tới: merge_config 3 với tag `edge_none` (val-merge-config-42f448b180, -47b56aaf6e **protected**, -49cb7a0c98); paginate 3 với `edge_bounds` (val-paginate-0e8af1df35 **protected**, -5fb5a41903, -cc75e65985); parse_ts 1 với `edge_tz` (val-parse-ts-72cdfc2e4b **protected**); normalize_name 1 với `edge_unicode` (-c8e7363539). Diễn giải: lesson gộp ba họ dài và nói chung về "reject/empty/window", làm nhiễu các họ vốn đạt nhờ gợi ý riêng trong prompt v0, giống loại "chỉ dẫn quá chung" trong BENCHMARK. Hai họ đích chunk và moving_average không có flip nào, nên phần lesson cho chúng chưa có tác dụng. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Chỉ 40 cặp (5 bài mỗi họ): CI 90 % là [−12,5; +22,5] pp, chứa 0, nên +5 pp không phân biệt được với nhiễu; p = 0,81. Mỗi họ chỉ có 5 bài nên kết luận theo họ (dedupe 5/5) dễ bị phóng đại. Mode mock phản ứng theo từ khóa nên mức tác động chưa chắc giống model thật (BENCHMARK live cho thấy b dao động 2–4 giữa các lượt). Lượt này chỉ thử một ứng viên và đã khóa trước val, nên chưa có thiên lệch chọn theo val; nếu thử tiếp nhiều ứng viên trên cùng val thì val không còn độc lập và cần held-out hoặc val_b để kiểm lại. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | CHƯA ĐO. Giảng viên đo held-out sau freeze (FREEZE.json ghi `active: v0`) trên cả v0 và ứng viên đã khóa. |
| Bước tiếp theo và cách kiểm chứng | Vì REJECT: (1) trên workspace mới (không sửa ứng viên đã khóa ở đây), thử ứng viên hẹp chỉ nhắm `dedupe:edge_order`, vì đó là câu duy nhất có tác dụng, ví dụ dưới dạng skill riêng cho họ dedupe thay vì nối vào prompt chung để không ảnh hưởng merge_config, paginate, parse_ts; (2) ghi dự đoán mới: Δpass khoảng +10 pp, c ≤ 2, Δtoken < 10 %; (3) chốt PREREG và khóa trước, chạy val theo cặp, đọc riêng ô c và c_protected; (4) xác nhận trên held-out hoặc val_b để tránh chọn theo val. Với chunk và moving_average cần xem lại trace dev, vì câu hiện tại không đổi kết quả. |
