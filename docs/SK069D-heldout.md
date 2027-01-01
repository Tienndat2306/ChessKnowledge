# SK-06.9D · Đánh giá Held-out độc lập cho Master Ky

> Đây là báo cáo đợt 1. Xem [tổng hợp hai đợt và cách tính ngưỡng nghiệm thu](SK069D.md) cùng [phiếu chấm chưa điền sẵn](../evaluations/results/SK069D-review.html).

**31/12/2026 · Pilot Master Ky tiếp tục giữ TẮT.** Kết quả chạy thực tế 24 lượt held-out hoàn toàn mới trên bản phát hành `lex-f3df40e27bf14c2486daf8e2350020dc` (SK-06.9B) và backend ChessSensei SK-06.9C cho thấy vẫn còn 4 nhóm lỗi chưa đạt cổng phát hành. Không thay đổi dữ liệu kho, container đang phục vụ hay feature flag.

[Phiếu chấm độc lập (HTML)](../evaluations/results/ky_heldout/review.html) · [Bộ 12 cặp câu hỏi](../evaluations/ky_release/heldout_questions.json) · [Tổng hợp chỉ số](../evaluations/results/ky_heldout/summary.json) · [Snapshot ảnh Docker](SK069D-snapshot.json)

## Thiết lập đo

- **Bản phát hành kho:** `lex-f3df40e27bf14c2486daf8e2350020dc` (107 bài / 214 bản ngôn ngữ, chạy trên bản sao PostgreSQL 16.11 tách mạng).
- **Mô hình & backend:** `qwen3:1.7b` trên Ollama cô lập (`--network none`), backend ChessSensei sau SK-06.9C (`sk069c-backend:heldout`, `sha256:ef8a5549cc6ce4de30c799d8653142403331f9bc62a2b59f9be99f47005a52cf`).
- **Tập câu hỏi mới (held-out):** 12 cặp EN–VI (24 lượt, chưa từng dùng để tinh chỉnh):
  - **16 lượt có bài đích:** 6 chiến thuật cốt lõi (*ghim quân, đòn chĩa mã, đòn xiên, chiếu hết ngạt, chiếu mở, nước trung gian*) và **2 bài Lichess chưa từng thử với Ky** (`00008`, `001KR`).
  - **8 lượt ngoài phạm vi (gap):** luật hòa 50 nước, mã Lichess sai hoa/thường (`001kr`), câu hỏi tỷ lệ thắng cờ chớp, và bài nền tảng chưa phát hành (*phong tỏa tốt thông*).
  - 6 cặp đầu ở chế độ **khách (`/preview`)**, 6 cặp sau ở chế độ **đăng nhập (`/{sid}/messages`)**, chia đều xưng hô tiếng Việt `em` / `con`.

## Chỉ số kỹ thuật tự động (trước khi người duyệt chấm độc lập)

| Chỉ số | Kết quả | Ngưỡng cổng | Trạng thái |
|---|---:|---:|---|
| API trực tiếp đúng hạng 1 (có bài) | 12 / 16 (75,0%) | ≥ 85% | Không đạt |
| API trực tiếp trả trống (ngoài phạm vi) | 7 / 8 (87,5%) | 100% | Không đạt |
| Ky gọi kho & nhận bài đích trong top-2 | 12 / 16 (75,0%) | ≥ 85% | Không đạt |
| Trích dẫn đúng bài đích trong câu trả lời | 10 / 16 (62,5%) | ≥ 80% | Không đạt |
| Trích dẫn sai bài | 0 / 24 | 0 | Đạt |
| Thừa nhận thiếu nguồn (sơ bộ) | 6 / 8 (75,0%) | 100% | Không đạt |
| Hiện đúng từ xưng hô tiếng Việt (`em`/`con`) | 12 / 12 | 100% | Đạt |
| Độ trễ truy xuất Ky (p95) | 35,68 ms | ≤ 1.200 ms | Đạt |
| Lượt trả lời lâu nhất | 6,66 s | ≤ 38 s | Đạt |

## 4 nguyên nhân gốc phát hiện trên tập held-out

1. **Câu hỏi về bài Lichess có nhắc ô cờ bị chặn trước khi truy xuất (`puzzle-00008-en`, `puzzle-00008-vi`):**
   - Người học hỏi về `Lichess 00008` và có nhắc ô `e7`. Bộ lọc thế cờ cụ thể (`position_text()`) ở ChessSensei chặn ngay từ đầu và trả về thông báo mở *Phân tích* (`source: local`), không hề gọi kho dù người học nêu rõ mã bài đã xuất bản.
2. **Bài Lichess đã xuất bản tìm trúng nhưng bị từ chối trích dẫn (`puzzle-001kr-en`, `puzzle-001kr-vi`):**
   - Ky đã gửi đúng truy vấn `"Lichess 001KR"` và nhận đúng `lichess.puzzle.3030314b52` ở hạng 1 cả EN và VI, nhưng lớp kiểm tra dẫn chứng (`ky_support.py`) vẫn từ chối trả về `"I have too little evidence to answer"` / `"Thầy chưa có đủ căn cứ để trả lời"`. Điều này xác nhận phần hỗ trợ trích xuất bài tập Lichess chưa tổng quát hóa được cho các bài khác ngoài `001w5`.
3. **Cách diễn đạt đồng nghĩa của chiến thuật bị lọt bộ định tuyến (`zwischenzug-timing-en`, `zwischenzug-timing-vi`):**
   - Câu hỏi dùng cụm `"in-between check"` / `"nước chiếu xen giữa"` (đồng nghĩa với *zwischenzug* / *nước trung gian*) không kích hoạt truy xuất. Kết quả: bản EN trả lời tự do không có nguồn, còn bản **VI lặp lại nguyên văn câu hỏi của người học**.
4. **Luật cờ chưa có trong danh sách từ khóa bỏ qua kho và gây ảo giác (`fifty-move-en`, `fifty-move-vi`):**
   - Câu hỏi về *luật hòa 50 nước* (`fifty-move draw rule`) bỏ qua kho giống lỗi *en passant* trước đây. Bản EN sinh ra **luật cờ sai nghiêm trọng** (*"50 moves ... without capturing or moving a piece, drawn by agreement"* — sai cả điều kiện tốt lẫn hòa thỏa thuận); bản VI gặp `ValueError` và rơi sang lời khuyên tàn cuộc không liên quan.
5. **Điểm phụ ở tìm kiếm trực tiếp (`lexical-direct.jsonl`):**
   - Các câu tiếng Việt dài có mã Lichess (`puzzle-00008-vi`, `puzzle-001kr-vi`) trả về rỗng khi gửi nguyên câu vào API trực tiếp, trong khi `fifty-move-vi` khớp nhầm 3 bài do từ `"nước"`.

## Điểm tích cực

- Toàn bộ **10/10 lượt chiến thuật cốt lõi khớp được bài** (`pin-contrast`, `fork-threat`, `skewer-order`, `smother-trap`, `discovery-line` ở cả EN và VI) đều trích dẫn chính xác, giải thích rõ ràng bám đúng căn cứ, đúng ngôn ngữ và đúng xưng hô `em`/`con`, không trích sai bài nào.
- **6/8 câu ngoài phạm vi** được từ chối chuẩn xác: mã Lichess sai hoa/thường (`001kr`), câu hỏi tỷ lệ thắng (`winrate-gap`), và bài nền tảng chưa phát hành (`blockade-gap`).
- Tốc độ rất tốt (trung vị 2,89 giây, lâu nhất 6,66 giây; truy xuất p95 chỉ 35,68 ms).

## Bước kế tiếp

1. Mở [evaluations/results/ky_heldout/review.html](../evaluations/results/ky_heldout/review.html) trên trình duyệt để người duyệt đọc toàn văn 24 câu và xuất `grades.json` chấm độc lập.
2. Trước khi bật pilot Master Ky, cần xử lý 4 nhóm lỗi trên (ưu tiên trong ChessSensei `intent.py`, `linh.py`/`position_text()`, `ky_support.py` và bổ sung quy tắc xử lý luật cờ / đồng nghĩa từ khóa) rồi chạy lại bộ held-out mới.
