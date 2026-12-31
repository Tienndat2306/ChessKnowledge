# Master Ky trên kho SK-06 đã phát hành

**31/12/2026 · Chưa đạt điều kiện bật RAG cho Master Ky.** Giữ tắt tích hợp trên ChessSensei và ưu tiên sửa đường đi từ câu hỏi tới bài học trước khi triển khai SK-07.

[Mở báo cáo từng lượt](../evaluations/results/ky_release/index.html) · [Bộ câu hỏi và tiêu chí](../evaluations/ky_release/study.json) · [Chỉ số](../evaluations/results/ky_release/summary.json) · [Kho đã phát hành](SK06-release.md)

## Từ câu hỏi tới câu trả lời

Bản `lex-7c13abb5181c44bba34f00d7168606ec` gồm 100 bài Lichess, 6 bài Wikimedia và 1 bài mẫu. Đã kiểm tra lại 214 bản ngôn ngữ trên demo. Kết quả trùng [báo cáo phát hành](SK06-release.json).

Mỗi cấu hình chạy 24 câu mới do trợ lý soạn trước khi đo, gồm 12 cặp EN–VI. Tám cặp có bài đích, bốn cặp cần từ chối vì thiếu dữ liệu hoặc bài đã duyệt. Trong mỗi cấu hình, 12 lượt dùng chế độ khách và 12 lượt dùng tài khoản thử trong các phiên riêng. Đã kiểm tra lại nội dung và trích dẫn lưu trong lịch sử từng phiên. Các câu hỏi này không được đưa vào chỉ mục.

| Chỉ số | Tắt truy xuất | Từ khóa | Từ khóa + E5 |
|---|---:|---:|---:|
| API trực tiếp, đúng hạng 1 và trong top 3 | — | 16/16 | 16/16 |
| API trực tiếp, không có kết quả khi thiếu nguồn | — | 8/8 | 5/8 |
| Ky thực sự gọi kho khi có bài đích | 0/16 | 3/16 | 3/16 |
| Ky nhận đúng bài trong tối đa 2 kết quả | — | 2/16 | 2/16 |
| Trích đúng bài / số lượt có trích dẫn | — | 2/3 | 2/3 |
| Câu trả lời đủ ý theo tiêu chí | 0/16 | 0/16 | 0/16 |
| Thừa nhận thiếu nguồn đúng lúc | 0/8 | 8/8 | 8/8 |
| Tổng lượt đạt | 0/24 | 8/24 | 8/24 |
| Đúng ngôn ngữ | 24/24 | 24/24 | 24/24 |
| Đúng từ xưng hô yêu cầu | 23/24 | 23/24 | 23/24 |
| Phản hồi dự phòng | 2/24 | 9/24 | 9/24 |
| Trung vị / p95 thời gian trả lời | 5,27 / 9,46 s | 3,70 / 6,22 s | 4,01 / 8,94 s |
| p95 truy xuất trực tiếp / qua Ky | — | 14,66 / 44,73 ms | 16,45 / 119,85 ms |

**Cách đọc.** API trực tiếp nhận nguyên câu thử. Ky tự nhận diện chủ đề, đôi khi bỏ qua kho hoặc thay câu hỏi bằng nhãn ngắn. Cả hai cấu hình truy xuất có 9 lượt gọi kho, 3 cho câu có bài và 6 cho câu thiếu bài. Ky xử lý 2 câu về thống kê mà không gọi kho. 8/9 lượt dự phòng là từ chối phù hợp, lượt còn lại là câu đòn xiên tiếng Việt. Tỷ lệ dự phòng 37,5% vượt ngưỡng 25% một phần vì cơ cấu mẫu. Chỉ số này tách biệt với chất lượng trả lời.

## Lỗi cần ưu tiên

1. **Mất chủ đề trước khi gọi API.** Trên 16 câu có bài, 13 câu không phát sinh truy vấn. Thử riêng các từ khóa và mã đã dùng khi xác minh cả 214 bản, bộ nhận diện của Ky tạo 3 truy vấn. Hai truy vấn đúng cho Scholar’s Mate, một truy vấn quá rộng cho chiếu hết ngạt. Không có truy vấn nào cho 200 lượt theo mã Lichess. Đây là phép thử nhận diện, không có thêm 214 lần sinh câu. [Chi tiết](../evaluations/results/ky_release/topics.jsonl)
2. **Trích nguồn có thật nhưng sai bài.** Câu `smother-vi` bị chuyển thành `chiếu hết giải thích`. Ky dẫn `001KR` về hai xe. Câu cần giải thích mã chiếu khi các quân cùng màu chặn đường thoát của vua. Cả 6 lượt có nguồn trong hai cấu hình qua kiểm tra mã đoạn, bản phát hành, phiên bản, nguồn và phát lại nước đi. Hai lượt vẫn sai chủ đề.
3. **Trích đúng nhưng thiếu ý.** Cả hai câu Scholar’s Mate có giải thích hậu và tượng phối hợp, nhắc đến sai lầm phòng thủ. Câu trả lời không chỉ rõ f7 và vì sao tốt này yếu. Bài mẫu chỉ nói tới phối hợp ở f7. Phần kiểm tra nội dung của Ky còn ẩn câu có tọa độ. Vì tiêu chí yêu cầu giải thích cả hai ý, hai lượt chỉ đạt một phần. Cần bổ sung giải thích về thế xuất phát vào bài đã duyệt và kiểm tra lại cách hiển thị tọa độ.
4. **Kiến thức sai khi thiếu căn cứ.** Trong cả hai ngôn ngữ ở câu đòn chĩa mã, Ky mô tả việc bắt vua hoặc đưa xe đến ô vua đang đứng. Đây là hai lỗi cờ vua nghiêm trọng trong từng cấu hình. Khi tắt truy xuất còn có một lỗi luật nhập thành tiếng Anh. Các câu `pin-vi` dùng “con” dù người hỏi tự xưng “em”. Một số câu lặp lại nguyên câu hỏi hoặc chuyển sang tàn cuộc.
5. **E5 không cải thiện câu trả lời.** Khi gọi API trực tiếp, E5 thêm bài không phù hợp vào ba câu trống nguồn về thống kê, nhập thành và phòng thủ. Không ưu tiên đổi mô hình tìm kiếm trước khi sửa bộ nhận diện và kiểm tra nguồn.

## Phạm vi và quyết định

- Ngưỡng định trước gồm tìm đúng ít nhất 85%, đạt ít nhất 80% tổng lượt, đúng ngôn ngữ và xưng hô 100%, từ chối đúng toàn bộ câu trống nguồn, không có lỗi nghiêm trọng hay trích sai bài. Giới hạn mỗi lượt là 38 giây, p95 tra cứu 1,2 giây. Tất cả cấu hình đều đạt giới hạn thời gian nhưng không đạt chất lượng.
- Kết quả là đánh giá vòng đầu của trợ lý trên câu hỏi mô phỏng, một lượt mỗi câu mỗi cấu hình. Nhãn gắn với mã băm của câu trả lời. Đúng xưng hô đo từ gọi người học, không bảo đảm đúng vai người nói. Chỉ tính đủ ý nếu đúng nội dung, đúng ngôn ngữ và xưng hô, không có khẳng định vô căn cứ, dẫn đúng bài khi bật truy xuất. Câu thiếu nguồn phải nói rõ giới hạn. Câu đúng kiến thức chung khi không có bài đã duyệt vẫn không đạt tiêu chí từ chối.
- Không dùng lịch sử người chơi. Không thay đổi mã, dữ liệu hay cấu hình ChessSensei đang chạy. Hình thức thử là FastAPI TestClient với các tuyến thật `/api/coach/sessions/preview` và `/{sid}/messages` của backend trong container riêng. Ollama chạy thật. API v1 phục vụ bản sao PostgreSQL tách mạng, không ghép cơ sở dữ liệu tài khoản vào kho. Tài khoản thử chỉ tồn tại trong SQLite tạm. Đây không phải thử nghiệm trình duyệt của trò chơi hay khảo sát người chơi.
- Mô hình Qwen3 1.7B, nhiệt độ 0, ngữ cảnh 4096, tối đa 240 token, không bật chế độ suy nghĩ. Mã image và mô hình ghi trong giao thức. Đã so khớp 10 tệp backend liên quan với mã ChessSensei trên máy. CPU i5-12450H, Docker có 12 CPU logic và 7,62 GiB RAM, Ollama giới hạn 6 CPU và 3500 MiB. Mô hình khởi động trước khi tính giờ. Thời gian mỗi lượt tính từ lúc gửi tới khi có phản hồi, không gồm tạo phiên và chờ hạn mức. p95 theo thứ hạng làm tròn lên.
- E5 là cấu hình thử nghiệm riêng, chỉ mã hóa 200 bản Lichess có quyền. Dùng ngưỡng 0,84 đã chọn ở SK-06.6 và kết hợp thứ hạng với k=60. Không sửa ngưỡng theo bộ câu mới. Các câu mới vẫn dùng chủ đề đã biết. Cần người kiểm duyệt độc lập và câu mới sau khi sửa trước khi xem xét bật thử.
- 96 kiểm thử backend liên quan đến Ky, hợp đồng, Academy và thi đấu đã qua trên container tạm. Kiểm tra chính sách dùng phản hồi giả lập tách biệt với 72 lượt Ollama thật. Chưa triển khai SK-07.

## Chạy lại

Từ thư mục SenseiKnowledge, mở tệp HTML bằng trình duyệt để lọc theo cấu hình, ngôn ngữ, lỗi và đọc từng câu. Các phản hồi sai chỉ là dữ liệu kiểm thử. Các lệnh sau chấm lại bản lưu và dựng lại trang.

```powershell
$py = ".\.venv-check\Scripts\python.exe"
$env:PYTHONPATH = "src;.venv-check/eval"
& $py -m pytest -q evaluations
& $py -m evaluations.ky_release.score evaluations/results/ky_release
& $py -m evaluations.ky_release.report
```

Đo mới cần image đã ghim, volume mô hình Ollama cục bộ, E5 trong thư mục models và bản demo cùng mã phát hành. Dùng thư mục mới để giữ nguyên bản gốc. Từng lượt tạo container tạm, không mở cổng ra ngoài.

```powershell
$out = ".venv-check/ky-" + [guid]::NewGuid().ToString("N")
foreach ($arm in @("off", "lexical", "hybrid")) {
    & $py scripts/verify_ky_release.py $arm --output $out
    if ($LASTEXITCODE -ne 0) { throw "Lỗi khi đo $arm" }
}
& $py scripts/check_ky_topics.py | Set-Content "$out/topics.jsonl" -Encoding ascii
```

Đọc lại từng câu trước khi lập `grades.json` cho đợt mới theo [mẫu](../evaluations/results/ky_release/grades.json). Không dùng lại nhãn nếu câu trả lời đổi. Chạy `& $py -m evaluations.ky_release.score $out` để tính chỉ số. Trước lần thử tiếp theo, ưu tiên sửa `intent.py`, `ky_prompt.py` và `ky_support.py` trong ChessSensei, kiểm tra cặp chủ đề và nguồn trước khi trích, tránh trả lời tự do khi không nhận diện được bài học. Giữ các giới hạn về ván đang diễn ra và dữ liệu cá nhân.
