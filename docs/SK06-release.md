# SK-06 · Nghiệm thu và phát hành trên demo

Ngày 31/12/2026 · [Dashboard tiếng Việt](http://127.0.0.1:8093/?lang=vi) · [112 cặp trong kho](SK06-release.csv) · [Kết quả 48 câu](SK06-release.json)

[Đánh giá Master Ky sau phát hành](KY-RELEASE.md) · Đã đo 72 lượt. Giữ tích hợp tắt do lỗi nhận diện chủ đề và dẫn sai bài.

## Bản phát hành ban đầu

Đợt [SK-06.9B](SK069B.md) đã thay sáu phiên bản ngôn ngữ trên demo. Các số liệu dưới đây thuộc lần nghiệm thu trước đó.

Bản `lex-7c13abb5181c44bba34f00d7168606ec` trên cơ sở dữ liệu `skdemo` có **107 bài, 214 bản ngôn ngữ**. Chủ dự án đã xác nhận qua chat cả hai bản, nguồn, độ chính xác, lập luận và khả năng áp dụng cho 106 cặp thu thập. Hai cặp đầu được duyệt riêng. Cả 104 cặp còn lại khớp phiếu `d438963f110d` khi ghi quyết định, gồm 4 bài Wikimedia v1, 57 bài Lichess v3 thông thường và 43 bài Lichess v3 cần chú ý. Nhật ký ghi 106 đánh giá, 212 lần phê duyệt và 106 sự kiện phát hành theo cặp. Hàng đợi này còn 0 cặp chờ.

| Mã bản | Bổ sung | Tổng bài |
|---|---|---:|
| `lex-4b019ccf7ec348409346b336431876c9` | Chiếu hết trong bốn nước, bài mẫu nội bộ | 1 |
| `lex-944d51cba587466385fe8ce775d3369a` | Ghim tuyệt đối và ghim tương đối, Chiếu hết ngạt | 3 |
| `lex-7e90de24b7984f199dd756155d1f1737` | Đòn chĩa mã, Đòn xiên, Chiếu mở, Nước trung gian | 7 |
| `lex-7c13abb5181c44bba34f00d7168606ec` | 100 bài Lichess | 107 |

Hai đợt cuối nằm trong cùng một giao dịch để từng lần phát hành không vượt 100 cặp. Các bài Wikimedia giữ ghi công và thông tin chuyển soạn CC BY-SA 4.0. Hồ sơ Lichess ghi CC0. Năm bài nền tảng ngoài đợt này chỉ có căn cứ quyền `Demo-only` và chưa duyệt. Không thay đổi ChessSensei, kho chính hay lịch thu thập. Ky vẫn tắt.

Trong **Kiểm tra truy xuất**, chọn ngôn ngữ rồi tìm `ghim quân`, `smothered mate`, `đòn chĩa mã` hoặc `Lichess 001KR`. Kiểm tra tên bài, nước đi, nguồn và phiên bản. Trong CSV, cột `active_editions` đếm số bản ngôn ngữ đang phục vụ.

## Đo lại truy xuất

Đã chạy FastAPI bằng TestClient bên trong container quản trị với cơ sở dữ liệu thật của demo. Kiểm tra sẵn sàng, từ chối yêu cầu thiếu token, hợp đồng v1 và nguồn của từng đoạn trả về. Phép đo dùng lại 48 câu trong tập test SK-06.6. Một lỗi gặp ở câu tiếng Anh về phong cấp đã được sửa sau khi đọc kết quả. Do đó bảng này là kiểm thử hồi quy. Cần câu hỏi mới để đánh giá độc lập.

| Dữ liệu | Cặp đang phục vụ | Có bài đích trong 36 câu | Đúng hạng 1 | Trích đúng bài | Từ chối 12 câu ngoài phạm vi |
|---|---:|---:|---:|---:|---:|
| Demo với hai bài mới đầu tiên | 3 | 6 | 6 | 6 | 12 |
| Mô phỏng thêm 4 bài Wikimedia | 7 | 14 | 14 | 14 | 12 |
| Mô phỏng thêm 57 bài Lichess thông thường | 64 | 14 | 14 | 14 | 12 |
| **Demo hiện tại** | **107** | **26** | **26** | **24** | **12** |

- Khi demo chỉ có ba bài, câu hỏi về phong cấp nhắc h7 và g8 đã nhận nhầm bài Chiếu hết ngạt. Bộ tìm kiếm nay yêu cầu đoạn tương ứng có dấu hiệu phong cấp EN–VI hoặc ký hiệu nước phong cấp. Nếu chỉ biến phụ có bằng chứng, người dùng cần hỏi rõ biến phụ.
- **Demo hiện tại** không có trích dẫn sai trong mẫu. Hai câu về hai xe chiếu hết (`mates-en`, `mates-vi`) còn mơ hồ dù bài đúng đứng đầu. Tra trực tiếp `Lichess 001KR` cho đúng trích dẫn ở cả hai ngôn ngữ. Mười câu khác thuộc năm bài nền tảng chưa đủ điều kiện phát hành. Kết quả 26/36 câu đúng hạng đầu phản ánh phạm vi của kho hiện tại. Đã kiểm tra riêng cả 214 bản theo chủ đề hoặc mã, đối chiếu nguồn, nội dung, phiên bản, nước đi và thế cờ cuối.
- **Khôi phục** đã được kiểm tra bằng cách nạp bản sao sau phát hành vào PostgreSQL 16.11 tách mạng, chuyển lần lượt về các bản 7, 3 và 1 bài rồi kích hoạt lại bản 107 bài. Kiểm tra các bài không còn trong bản cũ, đối chiếu 214 thành viên khi quay lại, tra lại 200 bản Lichess và dừng container tạm. Không thay đổi bản đang phục vụ trên demo trong lúc thử.

## Những đợt tiếp theo

Dùng [kiểm duyệt bán tự động](SK068A.md) và [quy trình phát hành](SK068.md) cho các cặp mới. Sau khi sửa bài cần đọc và duyệt lại bản mới. Muốn hoàn tác, mở **Bản phát hành**, chọn mã bản trước và kiểm tra lại trích dẫn. Cần ghi nhận quyền hiển thị và duyệt riêng năm bài nền tảng trước khi phát hành. Đánh giá bằng câu hỏi mới của người chơi và luồng trả lời thực tế trước khi cân nhắc bật Ky.

## Chạy lại từ PowerShell

Dùng Docker Desktop và demo đã khởi tạo. Thay tên container nếu dùng bản demo khác. Lệnh đầu xuất báo cáo JSON và trả mã lỗi khi thiếu bài ở hạng đầu trong số bài đích đã có, tìm thấy bài cho câu ngoài phạm vi hoặc trích dẫn sai. Các lệnh sau tạo phiếu cục bộ mới chỉ đọc. Giữ phiếu trong thư mục riêng vì có nội dung chưa phát hành.

```powershell
$admin = "sk06demo143c62bceebb7e06-knowledge-admin-1"
$py = ".\.venv-check\Scripts\python.exe"
& $py scripts/verify_sk06_release.py $admin
if ($LASTEXITCODE -ne 0) { throw "Kiểm tra bản phát hành thất bại" }
$folder = New-Item -ItemType Directory -Path (".venv-check/review-" + [guid]::NewGuid().ToString("N"))
$OutputEncoding = [Text.UTF8Encoding]::new($false)
$packet = Get-Content scripts/review_pack_sk06.py -Raw -Encoding utf8 |
    docker exec -i $admin python - | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$packet.html) { throw "Không tạo được phiếu" }
$packet.html | Set-Content (Join-Path $folder.FullName "review.html") -Encoding utf8
$packet.stamps | ConvertTo-Json -Depth 5 | Set-Content (Join-Path $folder.FullName "stamps.json") -Encoding utf8
```

`scripts/verify_sk06.py --cached` chạy trên dự án Compose tạm, gồm 201 kiểm thử ứng dụng và các luồng Chrome. Bộ đánh giá có thêm 44 kiểm thử. Cảnh báo Starlette về API cũ của AnyIO vẫn còn.
