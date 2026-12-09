# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | _(điền)_ |
| Lý do chọn ngưỡng trước val | Chốt trước khi có ứng viên, chưa xem val. min_net_gain = 4: trên 40 cặp, b − c ≥ 4 tương ứng +10 pp, đủ lớn để không phải do 1–2 bài dao động. max_broken = 2: tăng ròng không được che việc làm hỏng nhiều bài v0 vốn đạt. max_protected_broken = 0 và max_critical = 0 (cố định): không được làm hỏng bài protected hay gây lỗi chạy. max_token_increase_pct = 20: thay đổi dự kiến chỉ nối 1–3 câu vào prompt, tăng token nhỏ; trên 20 % nghĩa là đang "mua" điểm bằng context. require_significance = false, alpha = 0,10: với 40 cặp, McNemar có lực thấp nên không dùng p làm ngưỡng cứng, nhưng vẫn báo p và CI 90 % để đọc độ chắc chắn. smoke_required = 3 (cố định). |
| Có dùng ứng viên mẫu hoặc sửa tay không | _(điền)_ |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Cấu hình khóa, ứng viên và cụm dev | _(điền)_ |
| Dự đoán, bảng ghép cặp và thống kê | _(điền)_ |
| Token, quyết định và rollback | _(điền)_ |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | _(điền)_ |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | _(điền)_ |
| Δpass và Δtoken: dự đoán so với đo thật | _(điền)_ |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | _(điền)_ |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | _(điền)_ |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | _(điền)_ |
| Bước tiếp theo và cách kiểm chứng | _(điền)_ |
