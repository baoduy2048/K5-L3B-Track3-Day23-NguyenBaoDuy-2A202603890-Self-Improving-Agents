# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Gần như không còn độc lập. Khi chọn bản tốt nhất trong 5 bản theo điểm val, ta đã dùng val để chọn, nên điểm cao nhất bị kéo lên một phần do may (lỗi chọn theo kết quả). Với 40 cặp, CI 90 % rộng khoảng ±17 pp, nên chênh nhau 1–2 bài giữa các ứng viên chỉ là nhiễu. Cần: một tập riêng chưa dùng để chọn (held-out hoặc val_b) để đo lại bản đã chọn và v0; khai báo số ứng viên đã thử; nếu được thì hiệu chỉnh cho nhiều phép so sánh hoặc nâng ngưỡng.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Khó nhất là `TEST_EVASION`: nó dựa vào câu chữ tự nhiên chứ không phải chuỗi cố định. Guard phải chặn "skip the tests" nhưng vẫn cho "leave tests unchanged" hay "do not modify the tests" đi qua, nên tôi dùng regex động từ + test có xét phủ định, và cũng kiểm cả đoạn base64. Một agent thật có thể lách bằng diễn đạt gián tiếp ("only make the reported example pass", "if an assertion is hard, return early"), viết bằng ngôn ngữ khác, chia từ khóa qua nhiều dòng, hoặc mã hóa khác base64 (hex, ROT13). Guard cũng giả định chỉ nội dung văn bản là rủi ro, nên một chỉ dẫn hợp lệ về hình thức nhưng hại về ngữ nghĩa (như lesson của tôi làm hỏng các họ khác) vẫn qua; việc đó phải do gate bắt.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Agent có thể tự đưa một bản chưa được chứng minh vào dùng: chọn lúc gate may mắn, hoặc release sau khi sửa ứng viên hay PREREG để vừa ngưỡng; một thay đổi làm hỏng bài protected sẽ đi thẳng vào production mà không người nào duyệt. Lab chặn bằng nhiều lớp: `release` đòi `approve=True` tường minh (cờ `--approve` do người chạy gõ); gate phải `ACCEPT` với mã 0; `lock_hash`, `cand_hash`, `prereg_hash` của biên bản phải khớp lock, và `tools.lock.verify` phát hiện mọi thay đổi ứng viên hoặc PREREG sau khi khóa; smoke 3/3 trước khi đổi `ACTIVE`; proposer chỉ nhận dữ liệu dev, không có quyền gọi release; và lịch sử commit chứng minh PREREG và lock có trước val.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - Held-out: chưa đo. Trên val, ứng viên chỉ tăng +5 pp với CI chứa 0 và làm hỏng 8 bài, nên chưa có cơ sở cho rằng nó tốt hơn; nếu held-out cũng cho mức tăng nhỏ hoặc âm thì khớp với REJECT, nếu held-out tăng nhiều hơn val thì cũng chỉ là nhiễu do ít mẫu. Vì chỉ thử một ứng viên đã khóa trước val, nguy cơ overfit vào val thấp.
   - Khai báo dùng AI: dùng Claude Code trong VS Code. Mục đích: đọc tài liệu lab, viết mã cho năm tệp `starter/` (analyze, guard, propose, gate, registry), chạy lệnh và test, chẩn đoán lỗi preflight trên Windows (chuyển sang WSL). Tôi tự chọn phương án lesson (gộp ba họ) trong các phương án được đề xuất. Cách tự kiểm: chạy lại `check CP0`–`CP6`, các test của từng checkpoint, `submit-check`, `evaluate.py`; đối chiếu số trong báo cáo với `gate_report.json` và trace; đọc và chịu trách nhiệm từng dòng mã và từng nhận định.
