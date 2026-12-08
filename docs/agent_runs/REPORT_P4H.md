# REPORT_P4H — Himawari-9 hồng ngoại (B13 + B08) và gói REPLAY mùa 2025

Task file: `docs/agent_runs/TASK_P4H_HIMAWARI.md` (v2, 2026-11-30). Tiến độ: `P4H_PROGRESS.md`. Quyết định của người dùng: D229, D230, D233 (không ghi lại), D241 (trả lời §H0.10, H0b). Quyết định riêng của agent: D240 (H0), D242 (H0b).

## §H0 — Probe nguồn dữ liệu (2026-11-30) — **PASS, dừng chờ người dùng + hub duyệt**

Phạm vi: chỉ H0, không làm việc gì của H1. Truy cập mạng: HTTPS ẩn danh, chỉ đọc, tới `noaa-himawari9.s3.amazonaws.com` và `registry.opendata.aws`. Không truy cập R2, không cài gói, không chạy lệnh git ghi, không ghi vào `data/` ngoài `data/_scratch/p4h/` (tệp tạm, đã xoá). Tất cả số liệu dưới đây đều do agent đếm hoặc đo từ các listing và tệp đã tải; chỗ nào là ước lượng thì ghi rõ là ƯỚC LƯỢNG.

### H0.0 Kiểm tra đầu khối

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Dòng phê duyệt | `grep -n "Approved for P4H H0 probe (user, 2026-11-30)" CLAUDE.md` | `118:Approved for P4H H0 probe (user, 2026-11-30): …` → có |
| Baseline D233 (đầu khối) | `git rev-parse HEAD`; `git diff --cached --name-only` | `fc10d9bdeea7d09ff99b97e552ab415b86d7cbc1`; rỗng → PASS |
| Baseline D233 (cuối khối) | như trên | `fc10d9bd…`; 0 dòng → PASS |
| Trỏ task file | sửa dòng "Current task file" trong CLAUDE.md | `-Current task file: \`docs/agent_runs/TASK_P4F_P4G_FINAL_MODEL.md\` (since 2026-11-27; …` → `+Current task file: \`docs/agent_runs/TASK_P4H_HIMAWARI.md\` (since 2026-11-30; progress \`P4H_PROGRESS.md\`, report \`REPORT_P4H.md\`). P4F/P4G: \`TASK_P4F_P4G_FINAL_MODEL.md\` (2026-11-27; …` (phần còn lại của dòng giữ nguyên) |
| RAM / RSS | `scripts/p4fg/ram_wait.py` trước mỗi lệnh Python | RAM trống 0,56–0,76 GB lúc chạy (≥ 0,5 GB); peak RSS 0,082 GB (gate 0,4 GB) |
| Ổ D | `df -h /d` | 179 GB trống (≥ 20 GB) |

### H0.1 Kế hoạch và ngân sách request

Kế hoạch được ghi trước mọi lệnh gọi mạng: `reports/p4h/h0_request_plan.json` (28 ô + 2 ô dự phòng). Client `reports/p4h/h0_http.py` tự chặn: host ngoài danh sách, quá 30 request, quá 4 lượt tải, tệp > 60 MB, khoảng cách < 2 s (đặt 2,5 s), RSS > 0,4 GB; retry 1 lần sau 60 s. Log từng request: `reports/p4h/h0_requests.jsonl`.

- **Đã dùng 29/30 request, 4/4 lượt tải.** Tất cả HTTP 200, 0 retry, khoảng cách nhỏ nhất giữa hai lần bắt đầu = 3,0 s. Thời gian: 11:07:12 → 11:10:55 UTC.
- Thay đổi kế hoạch (D240-1): R21 2025-10-15 → 2025-10-05 (R05 cho thấy tháng 10/2025 không có ngày nào sau 11); R28 → liệt kê ngày của 2025-11 (để tìm điểm hết sự cố); R29 (ô dự phòng) → probe sản phẩm nhẹ ISatSS. R30 không dùng.

### H0.2 Mục 1 — Cấu trúc bucket, sản phẩm, segment phủ domain

- Prefix cấp gốc (R02): `AHI-L1b-FLDK/`, `AHI-L1b-Japan/`, `AHI-L1b-Target/`, `AHI-L2-FLDK-Clouds/`, `AHI-L2-FLDK-ISatSS/`, `AHI-L2-FLDK-Winds/` + object `index.html`. Năm của `AHI-L1b-FLDK` (R03): 2022–2026.
- Key: `AHI-L1b-FLDK/YYYY/MM/DD/HHMM/HS_H09_YYYYMMDD_HHMM_Bnn_FLDK_Rrr_Sss10.DAT.bz2`. Cả 13 listing giờ (R09–R21) đều có đúng 960 key = 6 lần quét × 160 object (16 band × 10 segment).
- Định dạng: JMA Himawari Standard Data (HSD), 11 block header, count uint16 little-endian, nén bzip2 theo từng segment. B13 và B08 có độ phân giải `R20` (2 km); mỗi segment 5500 cột × 550 dòng, khoảng 6,05 MB sau giải nén.
- Kích thước tệp nén (78 mẫu mỗi loại, R09–R21):

| Object | n | trung bình MB | trung vị MB | max MB |
|---|---|---|---|---|
| B13 S03 | 78 | 2,736 | 2,743 | 2,873 |
| B13 S04 | 78 | 3,001 | 3,042 | 3,094 |
| B08 S03 | 78 | 1,092 | 1,113 | 1,198 |
| B08 S04 | 78 | 1,313 | 1,339 | 1,405 |
| **4 object / lần quét** | | **8,142** | | |

- Domain lấy từ `configs/met_dataset.yaml:18-22` (`domain_bounds`: lat 19,546104–22,404762; lon 104,358410–107,073431). Chiếu geos CGMS (`reports/p4h/h0_geos_segments.py` → `h0_segments_offline.json`) cho cửa sổ **dòng 1596–1740, cột 1047–1186 (145 × 140 px)**. Cửa sổ này vắt qua **hai segment: S03 (dòng 1101–1650) và S04 (dòng 1651–2200)**, nên mỗi band cần 2 object cho mỗi lần quét.
- Đã xác nhận bằng header của 4 segment tải về: Block 3 có sub_lon 140,7, CFAC = LFAC = 20466275, COFF = LOFF = 2750,5, trùng tham số nominal dùng khi tính offline; Block 7 có first_line = 1101 (S03) và 1651 (S04).
- Sản phẩm nhẹ hơn:
  - `AHI-L2-FLDK-ISatSS` (R29, 1000 key đầu, ngày 2022-12-12): tile netCDF do NOAA đóng gói lại (`OR_HFD-020-B12-M1C13-Txxx_GH9_…nc`); có C13 và C08 ở mức 020 (2 km); trung vị 0,54 MB/tile. Tile nào phủ Hà Nội, mức đầy đủ 2024–2025 và latency: **NOT MEASURED**, cần khoảng 4 listing + 1 lần tải. LastModified của các object 2022-12 là 2023-04-26, tức là bản tải lại.
  - `AHI-L1b-Japan` / `AHI-L1b-Target`: không liệt kê (ngân sách). Theo trang registry đây là các vùng 1–5 (chu kỳ 2,5 / 0,5 phút); vùng phủ Hà Nội **NOT MEASURED**.
  - `AHI-L2-FLDK-Clouds` / `Winds`: sản phẩm dẫn xuất, theo tên thì không phải radiance B13/B08; không liệt kê.

### H0.3 Mục 2 — Cadence, khoảng trống, sự cố 2025-10

Mẫu: 1 giờ (06 UTC, ngày 15; riêng 2025-10 lấy ngày 05) cho mỗi tháng 2024-05..10 và 2025-05..10, cộng 1 giờ gần đây (2026-11-30 09 UTC) và 3 listing nguyên ngày.

| Mẫu | Ngày | Lần quét/giờ | Object/lần quét | B13+B08 × S03+S04 đủ |
|---|---|---|---|---|
| R10–R15 | 2024-05..10, 06 UTC | 6 (0600…0650) | 160 | có (cả 6 tháng) |
| R16–R21 | 2025-05..09 ngày 15, 2025-10-05; 06 UTC | 6 | 160 | có (cả 6 tháng) |
| R09 | 2026-11-30 09 UTC | 6 | 160 | có |

| Listing nguyên ngày | Số thư mục quét | Thiếu |
|---|---|---|
| 2024-07-15 (R22) | 141 / 144 | 0240, 1300, 1440 |
| 2025-07-15 (R23) | 142 / 144 | 0240, 1440 |
| 2025-10-11 (R06) | 92 (0000 → 1530) | 0240, 1440 trước 1530; 50 slot sau 1530 không có |

- Cadence 10 phút đã xác nhận. Trong cả 3 ngày có listing nguyên ngày, **0240 và 1440 đều không có**: lịch quan sát danh nghĩa trong bucket là 142 lần quét/ngày (chỉ có 3 ngày mẫu, chưa phải số đếm cả mùa). Ngoài ra có khoảng trống lẻ (2024-07-15 1300).
- **Sự cố**: lần quét cuối là **2025-10-11 15:30 UTC**. Tháng 10/2025 chỉ có ngày 01–11 (R05). Tháng 11/2025 chỉ có ngày 26–30 (R28). Như vậy Himawari-9 **không có trong bucket này từ 2025-10-11 15:40 đến hết 2025-11-25**, tức là mất khoảng 20,35 ngày cuối mùa 2025 (12–31/10). Từ 2025-12 đến 2026-11 thì có các tháng (R04, R07); tháng 2026-11 có 30 ngày (R08).
- Trang registry ghi Himawari-8 là vệ tinh dự phòng (bucket `noaa-himawari8`). Bucket này không thuộc host được phê duyệt nên chưa kiểm tra.

### H0.4 Mục 3 — Latency (LastModified − thời điểm danh nghĩa trong key)

Thời điểm quy chiếu là HHMM trong key (đầu lần quét toàn đĩa 10 phút). "Đối tượng đích" = B13/B08 × S03/S04.

| Nhóm | n | min | trung vị | p95 | p99 | max (phút) |
|---|---|---|---|---|---|---|
| Đích, gần đây (2026-11-30 09 UTC) | 24 | 10,80 | 11,81 | 12,45 | 12,51 | 12,52 |
| Đích, lưu trữ (12 giờ mẫu 2024–2025) | 288 | 10,65 | 12,65 | 14,22 | 15,82 | **16,25** |
| Mọi object, gần đây | 960 | 10,62 | 12,10 | 13,88 | 13,99 | 14,20 |
| Mọi object, lưu trữ | 11520 | 10,38 | 12,88 | 17,38 | 17,88 | 21,92 |

- Ví dụ từ header (2025-07-15 06:00, B13 S04): bắt đầu quan sát 06:02:39, kết thúc 06:04:05, tạo tệp 06:08:10, LastModified 06:11:44.
- LastModified của dữ liệu lưu trữ L1b-FLDK đều chỉ 10–22 phút sau giờ quét ở mọi mẫu 2024–2025, khớp với bản tải lên gần thời gian thực ban đầu. Vì vậy **không phải bản tải lại và dùng được làm bằng chứng latency**. Ngược lại, ISatSS 2022-12 là bản tải lại (2023-04).
- Giới hạn của bằng chứng: mẫu lưu trữ chỉ có giờ 06 UTC và mẫu gần đây chỉ có giờ 09 UTC. Biến thiên theo giờ trong ngày chưa đo.
- **Đề xuất: `available_time = key_time + 20 phút`** (biên 3,75 phút trên max đối tượng đích 16,25; cao hơn p99 mọi object lưu trữ 17,88). Hệ quả: tại t0 = hh:00 dùng được lần quét hh−1:40; tại t0 = hh:30 dùng được hh:10. Phương án bảo thủ hơn là +30 phút, khi đó mất 1 lần quét ở mỗi t0.

### H0.5 Mục 4 — Hiệu chuẩn

- satpy **không có** trong `.venv` (`importlib.util.find_spec('satpy')` → False). Không cài đặt gì.
- Parser tối giản tự viết `reports/p4h/h0_hsd_parse.py` (stdlib bz2/struct + numpy) đọc Block 1/2/3/5/7. Công thức đổi:
  - radiance = gain·count + constant (W m⁻² sr⁻¹ µm⁻¹);
  - Tb hiệu dụng Te = (h c / k λ) / ln(1 + 2 h c² / (λ⁵ I));
  - Tb = c0 + c1·Te + c2·Te².
  - Count 65535 (lỗi), 65534 (ngoài vùng quét) và ≥ 2^valid_bits bị loại.
- Hằng số đọc từ Block 5 (2025-07-15 06:00):
  - B13: λ 10,4074 µm, valid_bits 12, gain −0,0037525, constant 15,19766, c0/c1/c2 = −0,11826 / 1,00101 / −1,808e-6.
  - B08: λ 6,2479 µm, valid_bits 11, gain −0,0047949, constant 9,58974, c0/c1/c2 = −1,66802 / 1,00850 / −8,767e-6.
- Kết quả trên domain (cắt 145 × 140, 0 NaN):

| Band | Phần | min | p10 | mean | max (K) | tỷ lệ < 235 K | tỷ lệ < 220 K |
|---|---|---|---|---|---|---|---|
| B13 | S03 | 221,5 | 241,6 | 267,3 | 292,6 | 0,030 | 0,000 |
| B13 | S04 | 205,3 | 227,6 | 251,7 | 290,3 | 0,234 | 0,017 |
| B08 | S03 | 216,0 | 226,3 | 230,4 | 234,0 | 1,000 | 0,013 |
| B08 | S04 | 202,8 | 217,9 | 224,3 | 234,4 | 1,000 | 0,220 |

  Các giá trị hợp lý về vật lý: B13 có đỉnh mây lạnh khoảng 205 K; B08 là kênh hơi nước nên luôn < 235 K. Min toàn segment khoảng 70 K nằm ngoài domain (pixel rìa đĩa), cần lọc thêm khi dùng toàn segment. **Chưa so chéo với satpy `ahi_hsd`**; đề xuất làm trong smoke H2 trên cloud (cần phê duyệt thêm gói vào requirements của job). Thời gian giải nén + parse một segment: 0,16–0,21 s (laptop).

### H0.6 Mục 5 — Điều khoản và ghi nguồn

Nguồn: trang registry `https://registry.opendata.aws/noaa-himawari/` (R01, HTTP 200). Dữ liệu do JMA sản xuất; NOAA có quyền phân phối tự do. Trích (≤ 15 từ):
- "NOAA and JMA request attribution for the use or dissemination of unaltered data."
- "it is not permissible to state or imply endorsement by or affiliation with NOAA or JMA."

Diễn giải: phải ghi nguồn; không được ngụ ý NOAA/JMA bảo trợ; dữ liệu đã chỉnh sửa (ở đây là cắt vùng + hiệu chuẩn) không được trình bày như dữ liệu gốc chưa chỉnh sửa. Mẫu trích dẫn trên trang: "JMA Himawari-8/9 was accessed on DATE from https://registry.opendata.aws/noaa-himawari". Các trang JMA (`data.jma.go.jp`) nằm ngoài host được phê duyệt nên chưa đọc. **Không tìm thấy điều khoản nào cấm cách dùng của dự án** → không có điều kiện STOP. Bronze/Silver phải ghi nhãn "derived from JMA Himawari-9 via NOAA NODD".

### H0.7 Mục 6 — Ước lượng backfill (ƯỚC LƯỢNG, không phải số đếm)

`reports/p4h/h0_backfill_estimate.json`. Giả định: 142 lần quét/ngày (theo 3 listing ngày); 2025 tính hết 10/10, cộng 92 thư mục đã đếm ngày 11/10.

| Hạng mục | Mùa 2024 | Mùa 2025 | Tổng |
|---|---|---|---|
| Lần quét | 26 128 | 23 238 | 49 366 |
| Object (4/lần quét) | 104 512 | 92 952 | 197 464 |
| GB tải về (8,142 MB/lần quét) | 212,7 | 189,2 | **≈ 402 GB** |
| GB Bronze sau cắt (2 band, 145 × 140) | | | thô uint16 4,01; zlib-9 2,29; bz2-9 **1,76** |
| Silver | | | NOT MEASURED (phụ thuộc danh sách đặc trưng H1); cận trên thô ≈ 5,8 GB (840 px × 35 float32/lần quét) trước nén parquet |

- Tỷ lệ nén chỉ đo trên **một** lần quét ban ngày có đối lưu (2025-07-15 06:00): B13 40 600 → 25 591 B (bz2), B08 40 600 → 10 156 B. Trời quang và ban đêm chưa đo.
- Phút runner (tuần tự, 1 luồng): s/object = GET + giải nén/parse 0,198 s (đo trên laptop) + cắt/ghi 0,05 s (giả định).
  - GET 0,35 s (giả định cho runner us-east, **chưa đo**) → **≈ 1 966 phút**.
  - GET 2,81 s (đo cục bộ từ VN, mỗi tiến trình một kết nối mới) → ≈ 10 062 phút (cận bi quan).
  - D230: không giới hạn tổng phút.
- Đề xuất chia part: **chốt kích thước part sau smoke H2** theo `objects_per_part = floor(300 phút × 60 / s_per_object đo được)`. Khởi điểm 24 part nửa tháng (≤ 9 088 object/part; khoảng 91 phút nếu đúng giả định, khoảng 463 phút nếu bi quan → resume).
- Giới hạn mỗi part: timeout 330 phút (< 360); GET tuần tự, retry 1 lần sau 60 s; stop file sau 5 lỗi HTTP liên tiếp; marker resume theo ngày (put-if-absent); dq theo ngày (số lần quét so với 142, tỷ lệ NaN); tối đa 2 part song song (câu hỏi mở); smoke 2 ngày (khoảng 1 136 object) trước.

### H0.8 Dọn tệp tạm

Đã xoá đúng 4 tệp tải về (`reports/p4h/h0_cleanup.txt`), sau khi đối chiếu sha256 với `h0_probe.json`:

| Tệp (`data/_scratch/p4h/dl/`) | byte | sha256 |
|---|---|---|
| HS_H09_20250715_0600_B08_FLDK_R20_S0310.DAT.bz2 | 1 172 298 | 96b7c59fef73a92585dc17faa1d3f3f69b01c3a32b12fab6d7ec69d4fac88e92 |
| HS_H09_20250715_0600_B08_FLDK_R20_S0410.DAT.bz2 | 1 372 371 | a00da22ea33bd63a216fbfbda45b1dfc55b346c936fc8e43212846efbaf57496 |
| HS_H09_20250715_0600_B13_FLDK_R20_S0310.DAT.bz2 | 2 825 538 | d221226dbf2606126534a8832740cdb0f526bf5ba57ea98fd756fbb4b9ee317c |
| HS_H09_20250715_0600_B13_FLDK_R20_S0410.DAT.bz2 | 3 039 813 | e9f39ad63b2765cb343f43083cc5f673302c3244fd89096e61b0771fa6cda782 |

### H0.9 Khuyến nghị (MỘT sản phẩm + quy tắc latency)

- **Sản phẩm: `AHI-L1b-FLDK` HSD, B13 + B08, R20 (2 km), segment S03 + S04.** Lý do:
  - đầy đủ ở mọi mẫu 2024–2025;
  - định vị/hiệu chuẩn đọc trực tiếp từ header bằng parser không cần gói ngoài;
  - LastModified lưu trữ là bản gốc;
  - cắt về 145 × 140 px ngay khi tải.

  ISatSS không chọn vì chưa đo được tile phủ, độ đầy đủ và latency, và lưu trữ của nó có dấu hiệu tải lại.
- **Latency: `available_time = key_time + 20 phút`** (quy tắc cố định cho lịch sử; G2 kiểm theo quy tắc này).

### H0.10 Câu hỏi mở cho thảo luận thiết kế (H1)

1. Latency +20 phút hay +30 phút? Có nên đăng ký trước luật xác nhận tất định, ví dụ "nếu p99,9 LastModified − key_time của manifest H2 > 18 phút thì dùng +30", trước khi dựng Gold không?
2. Sự cố 2025-10-11 15:40 → 2025-11-25: 12–31/10/2025 không có Himawari-9, khoảng 11 % mùa 2025. Có ba lựa chọn:
   - (a) để đặc trưng NaN (LightGBM xử lý được; ảnh hưởng fold 2025 và các hàng REPLAY tháng 10);
   - (b) xin phê duyệt probe bucket `noaa-himawari8` (dự phòng) — host mới;
   - (c) loại 12–31/10/2025 khỏi so sánh P4H (khác bộ B → cần quyết định của người dùng).
3. Khoảng trống cố định 0240/1440 hằng ngày và khoảng trống lẻ: các đặc trưng tăng trưởng H-b (Δ10/20/30 phút) xử lý thế nào? Đề xuất: lấy lần quét gần nhất ≤ mốc, quá 10 phút thì NaN.
4. Lưu trữ: Bronze khoảng 1,8–2,3 GB cộng Silver chưa đo, so với free tier R2 10 GB. Cần biết dung lượng R2 hiện tại (agent không được đọc R2 ở H0). Có nên lưu Silver dạng float16 / ít cột hơn?
5. Mức song song (tối đa 2 part?) và nhịp truy cập lịch sự với NODD (trang registry không nêu giới hạn tốc độ).
6. Parallax: theo hình học, góc thiên đỉnh vệ tinh tại Hà Nội khoảng 46°, nên đỉnh mây 12 km bị lệch khoảng 12 km ≈ 0,1°, về phía tây bắc (xa điểm cận vệ tinh). Đây là ước lượng tính toán, chưa đo. Hai lựa chọn: hiệu chỉnh parallax, hoặc chỉ dựa vào lân cận 3×3 / 5×5 của H-a.
7. So chéo parser tự viết với satpy `ahi_hsd` trong smoke H2: cần thêm satpy (+ phụ thuộc) vào requirements của job cloud, việc này cần phê duyệt.

### BẢN TỔNG HỢP — P4H H0 (2026-11-30) — PASS, dừng chờ người dùng + hub duyệt

```
BẢN TỔNG HỢP — P4H H0 probe (2026-11-30) — PASS, DỪNG trước H1
Task: TASK_P4H_HIMAWARI.md v2 | Báo cáo: REPORT_P4H.md §H0 | Bằng chứng: reports/p4h/h0_probe.json | Quyết định: D240
Kiểm khối: phê duyệt CLAUDE.md:118; HEAD fc10d9bd… + index rỗng ở đầu và cuối; CLAUDE.md trỏ TASK_P4H.
Request: 29/30 (0 lỗi, 0 retry, khoảng cách ≥ 3 s); tải 4/4 (8,41 MB; đã xoá sau khi ghi sha256). Peak RSS 0,082 GB.
Sản phẩm:  AHI-L1b-FLDK HSD bz2, 160 object/lần quét, B13+B08 R20 2 km, 5500×550/segment; 8,142 MB/lần quét (4 object)
           ISatSS (tile netCDF NOAA, có C08/C13 2 km): NOT MEASURED tile/độ đầy đủ/latency; lưu trữ 2022 là bản tải lại
           Japan/Target: NOT MEASURED; Clouds/Winds: dẫn xuất
Segment: domain met_dataset.yaml:18-22 → dòng 1596–1740, cột 1047–1186 → S03 + S04 (header Block 3/7 khớp)
Cadence: 6/6 lần quét/giờ, 160/160 object ở 12 tháng mẫu + 1 giờ gần đây; ngày mẫu 141–142/144 (luôn thiếu 0240, 1440)
Sự cố: quét cuối 2025-10-11 15:30 UTC; không có dữ liệu tới 2025-11-26 → thiếu 12–31/10/2025
Latency (phút, LastModified − key): đích gần đây n=24 trung vị 11,8 p95 12,5 max 12,5;
           đích lưu trữ n=288 trung vị 12,7 p95 14,2 max 16,3; mọi object lưu trữ n=11520 p99 17,9 max 21,9
           Lưu trữ = bản gốc (không tải lại). Đề xuất: available_time = key_time + 20 phút
Hiệu chuẩn: Block 5 (gain/constant → radiance → Planck → c0/c1/c2); parser tự viết OK (B13 205–293 K, B08 203–234 K, 0 NaN);
           satpy không cài → so chéo hoãn sang smoke H2
Điều khoản: JMA sản xuất, NOAA phân phối tự do; ghi nguồn; không ngụ ý bảo trợ; dữ liệu sửa đổi không được gọi là gốc → dùng được
Backfill (ƯỚC LƯỢNG): 49 366 lần quét, 197 464 object, ≈ 402 GB tải, Bronze 1,8–2,3 GB (bz2/zlib), Silver NOT MEASURED;
           runner ≈ 1 966 phút (GET 0,35 s giả định) … 10 062 phút (GET 2,8 s đo ở VN); part chốt sau smoke
           (khởi điểm 24 part nửa tháng, timeout 330 phút, resume theo ngày)
Khuyến nghị: AHI-L1b-FLDK B13+B08 S03+S04, latency +20 phút
Câu hỏi: (1) +20 hay +30, luật xác nhận từ manifest H2; (2) thiếu 12–31/10/2025: NaN / probe himawari8 / loại;
           (3) xử lý khoảng trống 0240/1440 cho H-b; (4) dung lượng R2 + định dạng Silver; (5) song song/nhịp;
           (6) parallax ≈ 0,1°; (7) satpy trong job cloud (phê duyệt)
```

## §H0b — Mini-probe ISatSS và kế hoạch lưu trữ R2 (2026-11-30) — **PASS (2 điểm NEEDS_REVIEW), dừng chờ người dùng + hub duyệt**

Phạm vi: chỉ H0b. Mạng: HTTPS ẩn danh, chỉ đọc, chỉ tới `noaa-himawari9.s3.amazonaws.com`. Không truy cập R2, không cài gói, không chạy lệnh git ghi (dev và cây công khai), không ghi vào `data/` ngoài `data/_scratch/p4h/` (tệp tạm, đã xoá). Số liệu ĐẾM/ĐO từ listing và tệp tải về được ghi như vậy; số liệu ƯỚC LƯỢNG có ghi công thức (`reports/p4h/h0b_probe.json`).

### H0b.0 Kiểm tra đầu và cuối khối

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Dòng phê duyệt | `grep -n "Approved for P4H H0b ISatSS probe (user, 2026-11-30)" CLAUDE.md` | `120:Approved for P4H H0b ISatSS probe (user, 2026-11-30): network = anonymous READ-ONLY HTTPS to noaa-himawari9…` → có |
| Baseline D233 (đầu khối) | `git rev-parse HEAD`; `git diff --cached --name-only \| wc -l` | `fc10d9bdeea7d09ff99b97e552ab415b86d7cbc1`; `0` → PASS |
| Baseline D233 (cuối khối) | như trên | `fc10d9bd…`; `0` → PASS |
| Cây công khai (chỉ đọc) | `git -C "D:/hanoi-rain-lakehouse-public" status --short` | rỗng (đầu và cuối khối) |
| | `git -C … log -3 --oneline` | `96feef8 docs(metadata): event_catalog excerpt policy, licence URLs, evaluation range; cards D238-D239` / `2e86ad0 ci: add psutil==7.2.2 and 4 P4FG test files …; D236` / `7db2d58 docs: Open-Meteo availability rule FINAL …` |
| | `git -C … rev-parse HEAD origin/main` | `96feef8ec910ae6df6a8c74b99eabb26db7b2b9f` cả hai → bằng nhau; commit mới nhất là commit khối D″ → PASS |
| RAM / RSS | `scripts/p4fg/ram_wait.py` trước mọi lệnh Python | RAM trống 0,73–0,86 GB; peak RSS 0,065 GB (gate 0,4 GB) |
| Ổ D | `df -h /d` | 179 GB trống |

D0: D241 ghi 7 câu trả lời của người dùng cho §H0.10 và việc phê duyệt probe H0b. Quyết định riêng của agent trong H0b: D242.

### H0b.1 Ngân sách request

Kế hoạch ghi trước khi gọi mạng: `reports/p4h/h0b_request_plan.json` (11 ô + 1 dự trữ). Client `reports/p4h/h0b_http.py` (sửa từ `h0_http.py`: host duy nhất, 12 request, 2 lượt tải, ≤ 60 MB, khoảng cách ≥ 2,5 s, RSS ≤ 0,4 GB, retry 1 lần sau 60 s). Log: `reports/p4h/h0b_requests.jsonl`.

- **Đã dùng 12/12 request, 2/2 lượt tải** (397 280 + 217 362 byte). Tất cả HTTP 200, 0 retry, khoảng cách nhỏ nhất giữa hai lần bắt đầu 4,0 s; 11:41:25 → 11:43:57 UTC.
- Thứ tự: B01–B06, B09, B10, B07, B11, B12, B08. Thay đổi (D242-1): ô "latency gần đây" chạy dưới id B12; ô B08 dùng cho mẫu lưu trữ ban đêm 2024-09-15 18:00; ô dự trữ dùng hết vì không cần retry.

### H0b.2 Mục 1 — Cấu trúc, tên tệp, tile phủ domain, band

- Key: `AHI-L2-FLDK-ISatSS/YYYY/MM/DD/HHMM/OR_HFD-RRR-Bbb-M1Ccc-Tttt_GH9_sYYYYJJJHHMMSSt_cYYYYJJJHHMMSSt.nc`. `RRR` = độ phân giải (020 = 2 km; 005 = 0,5 km ở H0 R29). `Ccc` = kênh. `Tttt` = tile. `s`/`c` = thời điểm bắt đầu quét / tạo tệp. `Bbb` ∈ {B11: C05, C06, C08, C09, C16; B12: C10–C15; B14: C07}. Theo H0, valid_bits HSD của B08 = 11 và B13 = 12, nên `Bbb` có thể là số bit gốc (diễn giải, chưa kiểm).
- Kênh 2 km thấy trong listing (B06, B07, B08, B12; 1 000 key đầu): C05–C16, **có C13 và C08**. Mỗi kênh có 88 tile, T001–T088 liên tục. C01–C04 không có trong 1 000 key đầu (không kiểm).
- Hình học (header, `reports/p4h/h0b_nc_header.json`): tile 550 × 550 px trong lưới 5 500 × 5 500 (2 km), `number_product_tiles` = 88. Đánh số theo hàng của lưới 10 × 10, chỉ đếm tile chạm đĩa Trái Đất. Tính offline ra đúng 88 tile; header xác nhận ở hai góc: **T016 offset (dòng 1100, cột 550)**, **T027 offset (1650, 1100)**.
- Domain (`configs/met_dataset.yaml:18-22`) chiếu bằng tham số trong tệp (geos, lon_0 140,7, h 35 785 831 m, sweep y) qua pyproj: **dòng 1596–1739, cột 1047–1185 (chỉ số từ 0; 144 × 139 px)**. Cửa sổ vắt qua ranh dòng 1650 và cột 1100, nên **mỗi band cần 4 tile: T016, T017, T026, T027 → 8 object mỗi lần quét**. Số pixel domain trong từng tile: T016 2 862, T017 4 644, T026 4 770, T027 7 740 (tổng 20 016 = 144 × 139). T017/T026 suy từ cách đánh số theo hàng; offset của chúng chưa đọc từ header.

### H0b.3 Mục 2 — Kích thước

Đếm trên 4 tile đích × 4 lần quét (B06, B07, B08, B12), MB thập phân:

| Object | n | min | trung vị | trung bình | max (MB) |
|---|---|---|---|---|---|
| C13 tile | 16 | 0,30 | 0,37 | 0,356 | 0,40 |
| C08 tile | 16 | 0,16 | 0,23 | 0,221 | 0,25 |
| **8 object / lần quét** | 4 | 2,04 | | **2,31** | 2,47 |

### H0b.4 Mục 3 — Lịch sử và cadence

- Năm (B01): 2022–2026. Tháng (B02, B03): đủ 01–12 cho **2024 và 2025**, nên có 05–10 ở cả hai mùa.
- Tháng 10/2025 (B11): chỉ có ngày 01–11. Sự cố này **giống hệt L1b-FLDK**, nên ISatSS không lấp được khoảng 12–31/10/2025.
- Thư mục quét trong ngày:

| Ngày | Thư mục (mọi bước) | Thư mục 10 phút | Thiếu | So với L1b (H0) |
|---|---|---|---|---|
| 2024-07-15 (B04) | 717 | 141 / 144 | 0240, 1300, 1440 | trùng R22 |
| 2025-07-15 (B05) | 718 | 142 / 144 | 0240, 1440 | trùng R23 |

- Cadence: 6 lần quét FLDK/giờ (HH00…HH50). Các thư mục bước 2,5 phút (0602, 0604, 0607 …) không được liệt kê nội dung; giả định là sector khác (Japan/Target), **chưa kiểm**. Tile FLDK 2 km chỉ được xác nhận trong các thư mục HH00 đã liệt kê.
- NOT MEASURED: độ đầy đủ theo ngày của từng tháng (chỉ biết thư mục tháng có tồn tại) → đo bằng dq theo ngày ở H2.

### H0b.5 Mục 4 — Latency (LastModified − thời điểm bắt đầu quét `s`, = HHMM của thư mục)

| Lần quét | Đích (n = 8) trung vị / max | Mọi key liệt kê (n = 1 000) trung vị / p99 / max (phút) |
|---|---|---|
| 2025-07-15 06:00 (lưu trữ) | 12,63 / 13,93 | 12,53 / 17,13 / 17,78 |
| 2024-07-15 06:00 (lưu trữ) | 13,43 / 14,13 | 13,78 / 18,05 / 18,08 |
| 2024-09-15 18:00 (lưu trữ, ban đêm) | 13,43 / 13,65 | 13,65 / 17,82 / 17,85 |
| 2026-11-30 11:00 (gần đây) | 11,73 / 11,83 | 11,83 / 13,32 / 13,33 |
| **Gộp** | n = 32: trung vị 13,25, p95 13,99, **max 14,13** | n = 4 000: trung vị 13,23, p99 18,00, **max 18,08** |

- LastModified của dữ liệu lưu trữ 2024–2025 chỉ 11–18 phút sau giờ quét, tức là **bản tải lên gốc, không phải bản tải lại** (khác với ISatSS 2022-12 ở H0, tải lại ngày 2023-04-26).
- Theo luật D241-1 (DỪNG nếu > 1 % object dùng có latency > 20 phút hoặc có object > 30 phút): trong mẫu, 0/32 object đích và 0/4 000 key vượt 20 phút. Đây là mẫu, chưa phải kết quả kiểm trên manifest H2.

### H0b.6 Mục 5 — Nội dung tệp

- NetCDF4/HDF5 (magic `\x89HDF`), CF-1.7, netCDF 4.6.1. Thuộc tính toàn cục: title "Sectorized Full Disk Imagery", production_location "STAR", ICD `SE-08_7034704_GS_AWIPS_Ext_ICD_RevB.3`, satellite_id "GOES-H9" (nguyên văn), periodicity 10.
- Biến dữ liệu `Sectorized_CMI`: int16, 550 × 550, gzip mức 1, một chunk; `standard_name = brightness_temperature`, `units = kelvin`.
  - Đây đã là **nhiệt độ sáng**, không phải radiance, nên **không cần hiệu chuẩn**: BT = raw × scale_factor + add_offset.
  - C13: scale_factor 0,064208984375 K, add_offset 69,0. C08: scale_factor 0,12353515625 K, add_offset 69,0. Bước lượng tử tương ứng 0,064 K và 0,124 K.
  - **Không khai báo `_FillValue`**; 0 giá trị fill trong 2 tile tải về. Cần quy tắc giá trị lỗi/ngoài đĩa trong H2 (NEEDS_REVIEW).
- Chiếu: biến `fixedgrid_projection` (geostationary, lon_0 140,7, perspective_point_height 35 785 831 m, a 6 378 137, b 6 356 752,31414, sweep y). x/y là int16 có scale, đơn vị microradian: x = −153 719,917 + 55,888 · i, với i đánh số từ 0. Khoảng cách điểm ảnh 55,888 µrad bằng đúng 2¹⁶/CFAC của HSD. Tuy vậy HSD dùng cột đánh số từ 1 với COFF 2 750,5, còn ISatSS dùng i từ 0 với cùng hằng số 2 750,5, nên **có thể lệch 1 pixel (2 km) so với HSD** → NEEDS_REVIEW, kiểm trong smoke H2 (so BT trên pixel chung với độ lệch 0/±1).
- Đọc được bằng **h5py đã cài**. h5netcdf, netCDF4, xarray, satpy: không có; không cài gì. Đọc + giải nén một tile trên laptop mất 0,003–0,022 s.
- Thống kê phần domain (2025-07-15 06:00):
  - C13 T016 (2 862 px): 231,96–292,58 K, trung bình 276,8.
  - C08 T027 (7 740 px): 207,4–233,9 K, trung bình 222,0; tỷ lệ < 220 K = 0,343.
  - Hợp lý về vật lý và cùng cỡ với H0 (HSD tự parse, cùng lần quét): B13 S03 max 292,6 K, B08 S04 203–234 K. **Không phải so khớp từng pixel**, vì vùng cắt khác nhau và tệp HSD đã xoá ở H0.

### H0b.7 Mục 6 — So sánh AHI-L1b-FLDK và ISatSS (lượng tải và phút runner là ƯỚC LƯỢNG)

Giả định chung: 49 366 lần quét cho hai mùa (H0: 142 lần/ngày, 2025 đến 2025-10-11 15:30). Phút runner tính tuần tự, một luồng, theo hai mô hình:
- (i) GET cố định: 0,35 s/object (giả định cho runner) hoặc 2,81 s (đo ở VN, H0);
- (ii) độ trễ 0,10 s/request + thông lượng 50 MB/s (cả hai là giả định).

Giải nén/parse: FLDK 0,198 s/object (đo ở H0); ISatSS 0,013 s (trung bình đo được). Ghi/cắt 0,05 s/object (giả định).

| Tiêu chí | AHI-L1b-FLDK (HSD) | AHI-L2-FLDK-ISatSS |
|---|---|---|
| Object / lần quét | 4 (B13, B08 × S03, S04) | 8 (C13, C08 × T016, T017, T026, T027) |
| MB / lần quét | 8,142 | **2,31** |
| Tổng object | 197 464 | 394 928 |
| GB tải về (2 mùa) | 401,9 | **114,0** |
| Phút runner (i) 0,35 s / 2,81 s | 1 968 / 10 064 | 2 654 / 18 846 |
| Phút runner (ii) | 1 279 | **1 046** |
| Hiệu chuẩn | parser HSD tự viết: count → radiance → Planck → c0/c1/c2; so chéo satpy (D241-7) | **không cần**: BT (K) có scale/offset CF; đọc bằng h5py |
| Độ chính xác số | đầy đủ (count 11–12 bit) | lượng tử 0,064 K (C13) / 0,124 K (C08) |
| Latency đích, max (phút) | 16,25 (n = 288, chỉ giờ 06 UTC) | **14,13** (n = 32, gồm 1 giờ ban đêm) |
| Latency mọi key, max (phút) | 21,92 (lưu trữ) | 18,08 |
| Khoảng trống | 0240/1440 mỗi ngày + lẻ; sự cố 2025-10-11 15:40 → 2025-11-25 | giống hệt (cùng thư mục thiếu; tháng 10/2025 chỉ ngày 01–11) |
| Rủi ro riêng | parser tự viết; giải nén bz2 tốn CPU | sản phẩm NOAA STAR (dạng AWIPS) chứ không phải của JMA; có thể lệch 1 pixel; không có `_FillValue`; số request gấp đôi |

Diễn giải: số object gấp đôi làm ISatSS chậm hơn nếu chi phí mỗi GET là cố định. Nếu tính cả băng thông và giải nén bz2 thì ISatSS nhanh hơn một chút. Cả hai đều cỡ 1 000–3 000 phút runner, nên cần chạy song song theo part (D241-5, đo ở smoke H2).

### H0b.8 Mục 7 — Kế hoạch lưu trữ R2 (ƯỚC LƯỢNG, GB thập phân, xuất phát từ 6,21 GB người dùng báo)

Các thành phần, cùng cho mọi phương án (công thức đầy đủ trong `h0b_probe.json` → `r2_plan.formulas`):

| Thành phần | Công thức / tham chiếu | GB (thấp / giữa / cao) |
|---|---|---|
| Silver (314 px, parquet theo ngày) | 314 × 49 366 = 15 500 924 dòng × (11 float32 + 10 B khoá); tỷ lệ nén 0,30 / 0,55 / 1,0 | 0,251 / **0,460** / 0,837 |
| Gold bảng phụ Himawari (nối khi load, như table_v3_conv) | 999 936 dòng/tháng × 12 tháng × 24 float32; tỷ lệ 0,20 / 0,45 / 0,70 (table_v3_conv = 59,1 MB, S4) | 0,230 / **0,518** / 0,806 |
| Đầu ra run P4H | runs/p4fg 1,076 GB (1 296 object, mirror `reports/p4fg/cloud`) + ½ mirror p4fg_final (24,3 MB, 2 run) | 1,088 |
| Smoke | ⅓ mirror p4fg_smoke (38,0 MB, 3 run) + 2 ngày ảnh cắt | 0,026 |
| REPLAY pkg=2026-12 | pkg=2026-11b 10,31 MB (9 object, S6) × 1,5 | 0,015 |
| Manifest Bronze | 394 928 object × ~80 B/dòng (parquet theo ngày) | 0,032 |
| Bronze cắt đầy đủ | 49 366 × 2 band × 145 × 140 × 2 B = 4,009 thô; zlib-9 / bz2-9 theo H0 (một lần quét đối lưu ban ngày) | zlib 2,29; bz2 1,76 |
| Bronze ảnh cắt chỉ cho smoke + REPLAY | (2 ngày smoke + 9 ngày REPLAY: matmo 2, wet0930 1, wettest3 3, yagi 3) × 142 × 46,4 kB | 0,072 |

| Phương án Bronze | Tổng R2 giữa (thấp – cao) | So với 10 GB |
|---|---|---|
| A1 Bronze cắt đầy đủ, zlib-9 | **10,64** (10,14 – 11,30) | **VƯỢT** ở mọi mức |
| A2 Bronze cắt đầy đủ, bz2-9 | **10,11** (9,61 – 10,77) | vượt ở mức giữa |
| **B chỉ manifest + ảnh cắt cho smoke và REPLAY** | **8,42** (7,92 – 9,09) | dưới, biên 0,9–2,1 GB |
| B, không lưu bảng phụ Gold (tính từ Silver trong job huấn luyện) | 7,90 | dưới, biên 2,1 GB |

- Phần lớn nhất là đầu ra run (≈ 1,09 GB nếu P4H giống p4fg). Đây là giả định; có thể giảm nếu run P4H không lưu lại bảng tái dùng.
- Đơn vị 6,21 GB trên dashboard (GB hay GiB) chưa xác minh. Nếu là GiB thì cộng thêm khoảng 0,46 GB.
- Class A (ghi). Thiết kế theo ngày: 348 ngày backfill (2024-05-01..10-31 + 2025-05-01..10-11) × 7 thao tác (Bronze/ảnh cắt hoặc manifest, Silver, dq, marker, 2 list/HEAD có điều kiện) = **2 436**. Cộng Gold, run và REPLAY khoảng 1 412 → **≈ 3 848 thao tác Class A**. Nếu lưu một object cho mỗi lần quét: ≈ 100 472. Hạn mức miễn phí R2 theo hiểu biết của agent (chưa đọc lại trang giá, không có host được duyệt): 10 GB-tháng, 1 triệu Class A và 10 triệu Class B mỗi tháng. Cả hai thiết kế đều nằm trong hạn mức; thiết kế theo ngày ít hơn khoảng 26 lần.

### H0b.9 Dọn tệp tạm

Đã xoá đúng 2 tệp tải về, sau khi kiểm lại sha256 và kích thước (`reports/p4h/h0b_cleanup.py` → `h0b_cleanup.txt`). `data/_scratch/p4h/dl/` hiện rỗng.

| Tệp | byte | sha256 |
|---|---|---|
| OR_HFD-020-B12-M1C13-T016_GH9_s20251960600000_c20251960608100.nc | 397 280 | ae2cf922f180090c8bd0e292590db46994aacedcc83e621b1adcdec29a2646e4 |
| OR_HFD-020-B11-M1C08-T027_GH9_s20251960600000_c20251960608250.nc | 217 362 | 1d17b592998f8d430a07100f3e4e9e026b753bb02a49b8a6009095abd0f168d7 |

### H0b.10 Khuyến nghị (cần người dùng quyết định)

1. **Sản phẩm: `AHI-L2-FLDK-ISatSS`, C13 + C08, tile T016/T017/T026/T027**, FLDK giữ làm dự phòng. Lý do:
   - tải về ít hơn 3,5 lần (114 so với 402 GB);
   - không phải tự hiệu chuẩn, bỏ được rủi ro parser HSD;
   - đọc bằng h5py đã có sẵn;
   - lịch sử 2024–2025 đầy đủ ở mức tháng và là bản gốc;
   - latency mẫu thấp hơn (max 14,1 so với 16,3 phút).

   Cái giá phải trả: lượng tử 0,06/0,12 K, gấp đôi số request, sản phẩm do NOAA đóng gói lại, và có thể lệch 1 pixel.
2. **Bronze phương án B** (manifest đầy đủ + ảnh cắt cho smoke và REPLAY): ≈ 8,4 GB tổng (≤ 9,1 GB ở mức cao), trong khi Bronze đầy đủ vượt 10 GB. Có thể tải lại Bronze từ NODD bất cứ lúc nào nhờ manifest (key, etag, LastModified).
3. **Điểm cần quyết định (NEEDS_REVIEW):**
   - (a) D241-7 viết cho parser HSD. Nếu chọn ISatSS, đề xuất thay bằng so chéo ISatSS ↔ FLDK (parser tự viết) trên vài lần quét smoke, kiểm cả độ lệch 0/±1 pixel; ngưỡng ví dụ: max |ΔBT| ≤ nửa bước lượng tử + 0,1 K.
   - (b) Quy tắc pixel lỗi/ngoài đĩa khi không có `_FillValue`.
   - (c) Có lưu bảng phụ Gold hay tính lúc load.

### BẢN TỔNG HỢP — P4H H0b (2026-11-30) — PASS (2 NEEDS_REVIEW), dừng chờ người dùng + hub duyệt

```
BẢN TỔNG HỢP — P4H H0b ISatSS mini-probe + kế hoạch R2 (2026-11-30) — PASS, DỪNG
Task: TASK_P4H_HIMAWARI.md | Báo cáo: REPORT_P4H.md §H0b | Bằng chứng: reports/p4h/h0b_probe.json | D-entry: D241 (người dùng), D242 (agent)
Kiểm khối: phê duyệt CLAUDE.md:120; HEAD fc10d9bd… + index rỗng ở đầu và cuối
Cây công khai: status rỗng; HEAD = origin/main = 96feef8 "docs(metadata): event_catalog excerpt policy, licence URLs, evaluation range; cards D238-D239" (khối D″) → OK, không đổi gì
Request: 12/12 (HTTP 200, 0 retry, khoảng cách ≥ 4,0 s); tải 2/2 (0,61 MB, đã xoá sau khi ghi sha256); peak RSS 0,065 GB
ISatSS:  tile netCDF4 550×550 (lưới 10×10, 88 tile đánh số theo hàng); domain = dòng 1596–1739, cột 1047–1185 → T016 T017 T026 T027
         band 2 km C05–C16 (có C08, C13); 8 object/lần quét; C13 0,356 MB, C08 0,221 MB/tile → 2,31 MB/lần quét
         lịch sử: 2022–2026, tháng 05–10 có ở 2024 và 2025; 141–142 lần quét/ngày, thiếu 0240/1440 như L1b; sự cố 2025-10-12..31 giống L1b
         latency (phút): đích n=32 trung vị 13,3, max 14,1; mọi key n=4000 p99 18,0, max 18,1; lưu trữ = bản gốc; 0 key > 20 phút
         nội dung: Sectorized_CMI int16 gzip, brightness_temperature K, C13 scale 0,0642 / C08 0,1235, offset 69; không có _FillValue;
         chiếu geos lon_0 140,7 sweep y; đọc bằng h5py (h5netcdf/netCDF4 không có, không cài); có thể lệch 1 px so với HSD (NEEDS_REVIEW)
FLDK vs ISatSS: object/lần quét 4 vs 8 | MB/lần quét 8,14 vs 2,31 | tải 402 vs 114 GB | phút runner (0,35 s/GET) 1968 vs 2654,
         (độ trễ + 50 MB/s) 1279 vs 1046 | hiệu chuẩn: parser tự viết vs không cần | latency max 16,3 vs 14,1 | khoảng trống: giống nhau
Khuyến nghị: ISatSS C13+C08 (FLDK dự phòng); Bronze phương án B
Kế hoạch R2 (GB, từ 6,21): A1 Bronze đầy đủ zlib 10,64 (10,14–11,30) VƯỢT | A2 bz2 10,11 (9,61–10,77) VƯỢT |
         B manifest + ảnh cắt 8,42 (7,92–9,09) OK | B không lưu Gold phụ 7,90 OK
         (Silver 0,46, Gold phụ 0,52, run 1,09, REPLAY 0,015, manifest 0,03, ảnh cắt 0,07)
Class A: ≈ 3 848 (theo ngày: 348 ngày × 7 + 1 412) so với hạn mức miễn phí 1 triệu/tháng; một object/lần quét ≈ 100 472
Cần quyết định: chọn sản phẩm; Bronze A/B; thay D241-7 bằng so chéo ISatSS↔FLDK (±1 px); quy tắc pixel không có _FillValue; lưu Gold phụ hay không
```

---

## §H1 — Đăng ký trước (2026-11-30) — **PASS (3 điểm NEEDS_REVIEW không chặn), DỪNG sau H1**

Phạm vi: chỉ đọc `configs/`, `src/` và các báo cáo có sẵn; ghi `configs/model_p4h.yaml`, phụ lục task file, DECISIONS (D243, D244), STATUS, REPORT_P4H, P4H_PROGRESS, `reports/p4h/h1_*`; sync 4 tệp sang cây công khai. Không mạng, không R2, không sửa `src/` hay test, không lệnh git ghi, không ghi `data/`. Nhãn mưa là IMERG (ước lượng vệ tinh), không phải trạm đo; không có xác suất ngập.

### H1.0 Kiểm tra đầu và cuối khối

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Dòng phê duyệt | `grep -n "Approved for P4H H1 pre-registration (user, 2026-11-30)" CLAUDE.md` | dòng **122** |
| Baseline D233 (đầu) | `git rev-parse HEAD`; `git diff --cached --name-only \| wc -l` | `fc10d9bdeea7d09ff99b97e552ab415b86d7cbc1`; **0** |
| Cây công khai (đầu) | `git -C D:/hanoi-rain-lakehouse-public status --short`; `rev-parse HEAD origin/main` | rỗng; `96feef8e…` = `96feef8e…` |
| Baseline D233 (cuối) | như trên | `fc10d9bd…`; **0** |
| RAM | `scripts/p4fg/ram_wait.py` trước mỗi lệnh Python | RAM trống 0,50–0,83 GB; RSS đỉnh 0,113 GB (< 0,4) |

Sai lệch quy trình: một lệnh Python chỉ đọc danh sách khoá của `reports/p4fg/parity_check.json` chạy trước khi chèn `ram_wait`. Mọi lệnh sau đó đều qua `ram_wait` (D244-11).

D-entry: **D243** ghi 7 quyết định của người dùng sau H0b. **D244** ghi hash và quyết định riêng của agent.

### H1.1 Tập pixel (`reports/p4h/h1_pixels.py` → `h1_pixels.json`)

| Tập | Định nghĩa trong repo | Số pixel |
|---|---|---|
| Thành phố | `is_city_pixel` của IMERG Silver ngày đầu (`src/models/p4d.py:298-309`, D05). Đọc pixel_id từ OOF thành phố của B0 `b78c32e05627` | **47** |
| Vành huấn luyện | `BT2.ring_pixels`: luật `largest_margin_min_pixels`, lề 7, `max_pixels: null` (`src/gold/build_table_v2.py:87-128`, `configs/model_v2.yaml:67-75`). Tính lại bằng `ring_candidates(city, 7)`; `largest_margin_for(city, 150)` = 7 | **177** |
| Vành hiển thị | `ring_near_mask`: các pixel vành có Chebyshev ≤ 2 tới pixel thành phố gần nhất (`src/models/p4fg.py:899-911`, `configs/model_p4fg.yaml:114`) | **90** |
| **Hợp (tập pixel Silver)** | | **224** |

Ghi chú:
- 90 pixel vành hiển thị nằm trọn trong 177. Chúng trùng đúng tập `oof_ring` trong mirror (90 pixel, `oof_ring_equals_display = true`). Thành phố và vành không giao nhau.
- Hợp = 47 + 177 = **224**. Con số **314** ở D241-4 là tổng 47 + 177 + 90, không phải hợp (D244-1).
- Khung chỉ số của hợp: i 7..22, j 7..20 trên lưới 30 × 28. Lân cận 5 × 5 (±2) vẫn nằm trong domain.

### H1.2 `configs/model_p4h.yaml` — khối `pre_registered`

Đối chiếu với repo. Không có giá trị thiết kế nào của prompt mâu thuẫn với repo.

| Mục | Giá trị | Nguồn đối chiếu |
|---|---|---|
| source | run gốc `p4fg` `b78c32e05627`, spec `b15x500`, gid `a4a6329bcf13`, nid `e72f7fd94ad0` | REPORT_P4FG §S2d/S3.1; REPORT_P4E §4.3 |
| parity | 35 mục của REPORT_P4FG §S2d.2, liệt kê theo tên trong `source.parity.items`; yêu cầu 35/35 MATCH | REPORT_P4FG:713-747 |
| base_model | 99 đặc trưng theo thứ tự P4FG (danh sách đầy đủ). LightGBM 14 khoá: lr 0,06, leaves 15, min_data 500, ff 0,7, bf 0,8, bfreq 1, l2 1, seed 42, deterministic, force_row_wise, threads 4, objective binary, metric binary_logloss, verbose −1. N_max 1500, ES 75, inner CV `calendar_month` buffer 1; Platt cross-fit; cut 0,5/2,5 max_csi, 7,6 freq_bias_1.5; 7,6 lồng trong cảnh báo 2,5; không trọng số / lấy mẫu | 18 fit JSON `fit-b15x500-*` (giống nhau). Kiểm bằng máy: `b0_features_eq_p4fg_fit`, `b0_lgb_eq_p4fg_fit`, `b0_inner_cv_eq_p4fg_fit` = true; `configs/model_v2.yaml:84-105` |
| data | LOSO [2024, 2025]; 12 tháng 2024-05..10, 2025-05..10 (2025-10 phụ, IMERG Late, không dùng để chọn); frame [0, 30, 60]; ngưỡng [0,5, 2,5, 7,6]; đánh giá 47 pixel thành phố; huấn luyện thành phố + 177 vành; nhãn IMERG Final V07; pt = t0 + 10 phút | parity 25–30; `build_labels.py:84` |
| himawari_source | ISatSS `Sectorized_CMI` C13 + C08, 2 km, T016/T017/T026/T027, 8 object/lần quét, nhịp 10 phút; luật giá trị lỗi (4); scale/offset đọc từ tệp; so chéo smoke (3) | D243; `h0b_probe.json` |
| availability | `max(key_time + 20 phút, LastModified muộn nhất)`. Lần quét dùng tại pt = lần mới nhất có available_time ≤ pt. DỪNG trước Gold nếu > 1 % object có latency > 20 phút hoặc bất kỳ object nào > 30 phút. G2 = 0 | D241-1 |
| aggregation | Pixel 2 km thuộc ô 0,1° chứa tâm của nó (định vị của tile). Cửa sổ cell / 3×3 / 5×5, cắt theo domain 30 × 28. NaN nếu < 50 % pixel hợp lệ (`min_valid_share: 0.5`, đăng ký trước) | prompt; `features.py:28-41` |
| features | 27 cột (trần 35), xem dưới | — |
| outage | 2025-10-12..31 → mọi đặc trưng Himawari NaN; ở H6 cột P4H để trống với lý do `himawari_outage` | D241-2 |
| selection | H-a → H-b → H-c. `accept_all` giống hệt P4G.5 (kiểm bằng máy: `selection_accept_all_eq_p4fg` = true). Bootstrap theo ngày địa phương, 1000 lần, 90 %, seed 42. Không chỉnh lại siêu tham số | `configs/model_p4fg.yaml:64-74` |
| report_only | H-all; CSI/POD/FSS 7,6 và khoảng cách oracle mỗi bước; cổng shadow P4E (định nghĩa D189) của mô hình hiện hành cuối cùng so với v1 (B) | `configs/model_p4e.yaml:112-121` |
| never_used_for_selection | bảng sự kiện, Matmo, mọi dữ liệu 2026, kết quả P4B.6, REPLAY | — |
| final_fit | số vòng = trung vị của median_rounds LOSO (làm tròn nửa lên). Dữ liệu 2024-05..10 + 2025-05..09. Platt + cut từ inner CV trên dữ liệu cuối. Ước lượng runner có tính inner CV | `configs/model_p4fg.yaml:102-106` |
| eval_2026 | nếu có bước được nhận: ghi `configs/eval_2026_p4h_preregistered.yaml` (khoá hash, công bố) TRƯỚC khi đọc dữ liệu 2026; D215 không đổi | — |
| storage | Bronze phương án B. Silver: thống kê 0,1° theo lần quét cho 224 pixel, parquet theo ngày dưới `lake/v1/silver/himawari/`. Gold: bảng phụ `lake/v1/gold/met_training/table_v4_him*`, khoá (pixel_id, t0, lead_min = frame), join lúc load | D243-2/5 |
| guards | hạn 2026-12-20 (D229 c); điều kiện DỪNG của task file | — |

**27 đặc trưng** (tiền tố `him_`, D244-2):
- **H-a (16):**
  - cell: `him_b13_min`, `him_b13_mean`, `him_b13_p10`, `him_frac_lt235`, `him_frac_lt220`;
  - 3×3: `him_b13_min_n3x3`, `him_b13_mean_n3x3`, `him_b13_p10_n3x3`, `him_frac_lt235_n3x3`, `him_frac_lt220_n3x3`;
  - 5×5: `him_b13_min_n5x5`, `him_b13_mean_n5x5`, `him_b13_p10_n5x5`, `him_frac_lt235_n5x5`, `him_frac_lt220_n5x5`;
  - tuổi: `him_age_min`.
- **H-b (7):** `him_d_b13_min_10`, `him_d_b13_min_20`, `him_d_b13_min_30`, `him_d_b13_mean_10`, `him_d_b13_mean_20`, `him_d_b13_mean_30`, `him_d_frac_lt235_30`.
- **H-c (4):** `him_b08_mean`, `him_wv_ir_max`, `him_wv_ir_min`, `him_wv_ir_max_n3x3`.

Kiểm bằng máy (`h1_prereg.json`): 16 + 7 + 4 = 27, tên không trùng nhau và không trùng 99 cột của B0.

**Giá trị agent thêm vào khối đăng ký trước (NEEDS_REVIEW, D244-3/4/5):**
1. Một lần quét chỉ được dùng khi đủ 8 object.
2. Lần quét trước của H-b phải thoả cả `available_time ≤ pt`. Nếu không có điều kiện này, G2 có thể bị vi phạm tới ≈ 5 phút. Trong cửa sổ ±5 phút, chọn lần quét gần t_scan − Δ nhất.
3. Cửa sổ nhìn lại 60 phút: không có lần quét nào trong khoảng này thì mọi đặc trưng Himawari là NaN.

Các định nghĩa phụ (D244-6/7) cũng nằm trong khối:
- wv_ir chỉ tính khi cả hai band hợp lệ;
- mẫu số của frac là số pixel hợp lệ;
- p10 theo `numpy.percentile` nội suy tuyến tính;
- cột Himawari chỉ phụ thuộc (pixel_id, t0).

**Ngoài khối đăng ký trước** (không ràng buộc, có thể đổi mà không đổi hash): `description`, `smoke.dates` (giữ chỗ, chọn ở H2), `display_names`, `r2_estimate_gb`.

**R2 (ƯỚC LƯỢNG, `h1_r2_recalc.json`).** H0b giả định 314 pixel, 11 thống kê Silver và 24 cột Gold. Thiết kế H1 có 224 pixel, 19 thống kê Silver (15 H-a theo cửa sổ + b08_mean + 3 wv_ir; H-b và tuổi được suy ra lúc dựng Gold) và 27 cột Gold. Tổng theo phương án B: **8,55 GB (7,98–9,30)**, so với 8,42 (7,92–9,09) của H0b; vẫn dưới 10 GB. Sẽ đo lại trước H2.

### H1.3 Hash

- Cách băm: `hashlib.sha256(json.dumps(yaml.safe_load(file)["pre_registered"], sort_keys=True).encode()).hexdigest()`, tức đúng `p4fg.prereg_sha` (`src/models/p4fg.py:90-91`) mà `load_cfg` (`:94-98`) dùng để kiểm `PREREG_SHA`. Tham số json mặc định (ensure_ascii=True). Mọi ngày tháng đều để trong dấu nháy để `json.dumps` chạy được.
- **sha256 = `c991d8673b8977d00da9da4205edb1557facf8fce56a4ab7a61b100cc9bfa134`**, tính lúc 2026-11-30T12:59:42Z.
- Kiểm lại:
  - bản sao độc lập của hàm cho cùng giá trị;
  - tải lại YAML cho cùng giá trị;
  - bản trên cây công khai sau sync cũng cho `c991d867…`.
- sha256 cả tệp: `7dce6e80bfd1d7cccc5bf4c7b892cd5d1b559e17032d03d859487185b4c65c6c`.
- Hash đã ghi ở DECISIONS D244, STATUS và phụ lục task file.

### H1.4 Phụ lục task file

Đã nối mục "Addendum 2026-11-30 — decisions after H0/H0b and pre-registration" vào `docs/agent_runs/TASK_P4H_HIMAWARI.md`. Mục này gồm (1)–(7), D243/D244, đường dẫn cấu hình và sha256.

### H1.5 Chuẩn bị công bố

| Bước | Kết quả | Bằng chứng |
|---|---|---|
| Quét bí mật/PII (email, khoá AWS, private key, gán secret/token, R2_*, bearer, SĐT VN, đường dẫn thư mục người dùng, dòng dạng .env) | 0 phát hiện ở `model_p4h.yaml`, `TASK_P4H_HIMAWARI.md`, `STATUS.md`. 2 phát hiện ở `DECISIONS.md` là dương tính giả: hash đăng ký trước cũ D189/D214 khớp mẫu "key…hex" vì có chữ `sort_keys` | `h1_scan.json` |
| run_id_for TRƯỚC (dev / public) | `2949c17e1723` / `62d8a811ac58` / `0d1494a0c6bd`, giống nhau ở hai cây | `h1_runids_before_{dev,public}.json` |
| sync dry run 1 | `{"added": 2, "changed": 2, "unchanged": 0}` | `h1_sync_dry1.txt` |
| sync copy | `{"added": 2, "changed": 2, "unchanged": 0} copied` | `h1_sync_copy.txt` |
| sync dry run 2 | `{"added": 0, "changed": 0, "unchanged": 4}` | `h1_sync_dry2.txt` |
| run_id_for SAU (dev / public) | không đổi: `2949c17e1723` / `62d8a811ac58` / `0d1494a0c6bd` | `h1_runids_after_{dev,public}.json` |
| `git -C public status --short` | `M docs/agent_runs/DECISIONS.md`, `M docs/agent_runs/STATUS.md`, `?? configs/model_p4h.yaml`, `?? docs/agent_runs/TASK_P4H_HIMAWARI.md`: đúng 4 tệp; HEAD = origin/main = `96feef8e…` | `h1_public_status_after.txt` |

Danh sách sync nằm ở `reports/p4h/h1_publish_paths.txt`. Theo phê duyệt, không tạo tệp `publish_paths_*` mới trong `docs/`.

**Lệnh git cho người dùng (PowerShell; agent KHÔNG chạy):**

```powershell
git -C "D:\hanoi-rain-lakehouse-public" add -- configs/model_p4h.yaml docs/agent_runs/TASK_P4H_HIMAWARI.md docs/agent_runs/DECISIONS.md docs/agent_runs/STATUS.md
git -C "D:\hanoi-rain-lakehouse-public" commit -m "feat(p4h): pre-registration configs/model_p4h.yaml (sha256 c991d8673b89)"
git -C "D:\hanoi-rain-lakehouse-public" push origin main
```

Lưu ý: commit này đổi HEAD của cây công khai. Run id không phụ thuộc HEAD (chỉ phụ thuộc nội dung CODE_FILES), nên `run_id_for` không đổi.

### BẢN TỔNG HỢP — P4H H1 (2026-11-30) — PASS (3 NEEDS_REVIEW không chặn), DỪNG sau H1

```
BẢN TỔNG HỢP — P4H H1 đăng ký trước (2026-11-30) — PASS, DỪNG
Task: TASK_P4H_HIMAWARI.md | Báo cáo: REPORT_P4H.md §H1 | Bằng chứng: reports/p4h/h1_*.json, h1_sync_*.txt
D-entry: D243 (người dùng, 7 quyết định sau H0b), D244 (agent: hash + 11 quyết định riêng)
Kiểm khối: phê duyệt CLAUDE.md:122; HEAD fc10d9bd… + index rỗng ở đầu và cuối; public sạch, HEAD = origin/main = 96feef8
Pixel: thành phố 47 + vành huấn luyện 177 (vành hiển thị 90 ⊂ 177) → hợp Silver = 224 (không phải 314)
Đặc trưng (27, trần 35):
  H-a 16: him_b13_min him_b13_mean him_b13_p10 him_frac_lt235 him_frac_lt220
          + _n3x3 ×5 + _n5x5 ×5 + him_age_min
  H-b 7:  him_d_b13_min_{10,20,30} him_d_b13_mean_{10,20,30} him_d_frac_lt235_30
  H-c 4:  him_b08_mean him_wv_ir_max him_wv_ir_min him_wv_ir_max_n3x3
B0: Model 1-B b15x500 (99 đặc trưng, LightGBM 14 khoá, inner CV calendar_month) = fit JSON b78c32e05627; parity 35 mục S2d
Chọn: H-a → H-b → H-c, accept_all = P4G.5; H-all chỉ báo cáo
sha256 pre_registered = c991d8673b8977d00da9da4205edb1557facf8fce56a4ab7a61b100cc9bfa134
  (sha256(json.dumps(pre_registered, sort_keys=True)), src/models/p4fg.py:90-91; tải lại khớp; bản công khai khớp)
R2 (ước lượng, phương án B): 8,55 GB (7,98–9,30) < 10
Tệp: configs/model_p4h.yaml (mới), TASK_P4H_HIMAWARI.md (phụ lục), DECISIONS (D243, D244), STATUS, REPORT_P4H §H1,
     P4H_PROGRESS, reports/p4h/h1_{pixels,hash,runids,scan}.py + h1_{pixels,prereg,r2_recalc,scan,runids_*}.json,
     h1_publish_paths.txt, h1_sync_{dry1,copy,dry2}.txt, h1_public_status_after.txt
Run id (dev = public, trước = sau): p4fg_smoke 2949c17e1723 | p4fg 62d8a811ac58 | p4fg_final 0d1494a0c6bd
Public status: M DECISIONS.md, M STATUS.md, ?? configs/model_p4h.yaml, ?? TASK_P4H_HIMAWARI.md (đúng 4)
NEEDS_REVIEW: D244-3 (đủ 8 object/lần quét), D244-4 (lần quét trước H-b cũng phải có available_time ≤ pt), D244-5 (nhìn lại 60 phút)
Sai lệch: 1 lệnh Python chỉ đọc chạy trước ram_wait (D244-11)
Git (người dùng chạy, PowerShell): add -- 4 đường dẫn; commit "feat(p4h): pre-registration configs/model_p4h.yaml (sha256 c991d8673b89)"; push origin main
```

---

## §H2 — Mã backfill Himawari, test tổng hợp, chuẩn bị công bố (2026-11-30) — **PASS (2 điểm NEEDS_REVIEW không chặn), DỪNG sau H2**

Phạm vi: viết mã cho hai job đám mây `himawari_smoke` và `himawari_backfill`, test chỉ trên dữ liệu tổng hợp, đo dung lượng R2 thật (chỉ liệt kê kích thước), và đồng bộ sang cây công khai. Agent không dispatch, không tải dữ liệu NOAA, không ghi R2 và không chạy lệnh git ghi. Nhãn của dự án vẫn là IMERG (ước lượng vệ tinh), không phải mưa đo trạm. Himawari chỉ là đặc trưng đầu vào, không phải xác suất ngập.

### H2.0 Kiểm tra đầu và cuối khối (`reports/p4h/h2_start_checks.txt`, `h2_end_checks.txt`)

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Dòng phê duyệt | `grep -n "Approved for P4H H2 code (user, 2026-11-30)" CLAUDE.md` | dòng 124 |
| Baseline D233 (đầu và cuối) | `git rev-parse HEAD`; `git diff --cached --name-only \| wc -l` | `fc10d9bdeea7d09ff99b97e552ab415b86d7cbc1`; 0 ở cả hai lần |
| Cây công khai (đầu) | `git -C public status --short`; `rev-parse HEAD origin/main` | rỗng; cả hai = `2d70f940da0f26879794897294a43f83b4a614eb` |
| Hash đăng ký trước của bản public | `sha256(json.dumps(yaml.safe_load(public)["pre_registered"], sort_keys=True))` | `c991d8673b8977d00da9da4205edb1557facf8fce56a4ab7a61b100cc9bfa134`, khớp. Bản dev cũng khớp, kể cả sau khi thêm trường không ràng buộc |
| RAM | `scripts/p4fg/ram_wait.py` trước mỗi lệnh Python | RAM trống 0,66–0,85 GB; RSS đỉnh lớn nhất 0,212 GB (`test_p4e_figs`), không lần nào vượt 0,4 GB |

DECISIONS: **D245** ghi các quyết định của người dùng: (a) công bố đăng ký trước ở `2d70f940…`, 2026-11-30T20:15:35+07:00, 4 tệp; (b) hai ngày smoke là 2024-07-15 và 2025-09-30. **D246** ghi 13 quyết định agent tự đưa ra.

### H2.1 Dung lượng R2 đo thật (`reports/p4h/h2_r2_usage.py` → `h2_r2_usage.json`, `h2_r2_estimate.json`)

Cách đo: ListObjectsV2 trên toàn bucket, 21 trang, chỉ đọc khoá và kích thước. Không GET object dữ liệu nào, không ghi gì. Với các khoá nằm ngoài `lake/v1/`, script chỉ đếm và cộng dung lượng, không ghi tên khoá.

| Phạm vi | Object | GB (1e9) | GiB |
|---|---|---|---|
| **Toàn bucket** | **20 281** | **6,207** | 5,781 |
| Dashboard người dùng | 20,28k | 6,21 | — |
| `lake/v1/` tổng | 20 222 | 5,309 | 4,944 |
| · runs | 5 868 | 2,587 | 2,410 |
| · gold | 199 | 1,572 | 1,464 |
| · other (`data/…`, `models/…`, `reports/…`) | 12 389 | 1,108 | 1,032 |
| · serving | 18 | 0,020 | 0,019 |
| · realtime | 564 | 0,010 | 0,010 |
| · silver | 1 098 | 0,008 | 0,007 |
| · bronze | 86 | 0,002 | 0,002 |
| ngoài `lake/v1/` | 59 | 0,898 | 0,837 |

Số đo khớp dashboard. Tiền tố `bronze/himawari9/` và `silver/himawari/` hiện đang rỗng. Ước lượng sau P4H được tính trên tổng đo được: lấy phần tăng của H1 (`h1_r2_recalc.json`: thấp/giữa/cao = 1,77 / 2,34 / 3,09 GB) cộng thêm phần điều chỉnh ảnh cắt. Ảnh cắt nay là 15 ngày thay vì 11 và cửa sổ 156 × 149 px thay vì 145 × 140, nên tăng thêm 0,040 GB. Kết quả: **8,02 / 8,59 / 9,34 GB**, vẫn dưới 10 GB, nên không có phần trả phí vượt hạn mức. Đây vẫn là ƯỚC LƯỢNG.

### H2.2 Mã

| Tệp | Nội dung |
|---|---|
| `src/models/p4h.py` (mới) | **A)** `PREREG_SHA_P4H = c991d867…`; `load_cfg()` tính lại hash theo đúng cách của `p4fg.prereg_sha` (`src/models/p4fg.py:90-91`), nếu khác thì `RuntimeError("… stop and ask")`. Module này nhẹ (yaml + hashlib), nên runner không cần LightGBM |
| `src/ingestion/himawari_isatss.py` (mới) | **B) Reader:** dùng h5py đọc từ bytes. Đọc `Sectorized_CMI` int16 cùng `scale_factor`/`add_offset` lấy từ thuộc tính. Giá trị bị coi là lỗi nếu bằng −32768 hoặc BT nằm ngoài [150, 350] K → NaN. Từ header đọc `tile_row_offset`/`tile_column_offset`, x/y (int16 + scale/offset, đơn vị µrad) và `fixedgrid_projection`. Reader kiểm `_Unsigned`, `channel_id`, và x/y = offset + 0..n−1. **Định vị:** nghịch đảo/thuận geos dạng đóng trên ellipsoid (công thức PROJ, sweep y), vì `pyproj` không có trong `requirements-train.txt`. **Lưới:** trùng với `src/gold/features.py:28-41` (test kiểm sự đồng nhất); mỗi pixel 2 km thuộc ô 0,1° chứa tâm của nó. **Cửa sổ cắt:** dòng 1589–1744, cột 1042–1190, phủ đủ 840 ô. **D) 19 thống kê** theo các luật đăng ký trước, kèm 9 cột đếm (`n_px_*`, `n_valid_*`). Ghi ra parquet (zstd), manifest và `.npz` ảnh cắt, tất cả tất định. `silver_code_sha` = sha của chính tệp này |
| `src/ingestion/himawari_s3.py` (mới) | **C)** Client HTTPS ẩn danh dùng một `requests.Session`, các request chạy tuần tự, cách nhau ít nhất 0,05 s. Nếu lỗi thì thử lại 1 lần sau 60 s; 5 lỗi HTTP liên tiếp thì `HttpStop`. Mỗi request được đo giây và bytes. Có parser XML ListObjectsV2 (có phân trang). Liệt kê thư mục ngày (delimiter `/`, chỉ giữ HHMM bội 10 phút), sau đó 2 listing hẹp cho mỗi lần quét. Một lần quét chỉ dùng được khi có đủ 8 object (C13 + C08 × T016/T017/T026/T027, mức 020, s-time = thư mục). Bản ghi mỗi object: key, size, ETag, LastModified, sha256 của bytes đã tải; `available_time = max(key_time + 20 phút, LastModified muộn nhất của 8 object)` |
| `src/ingestion/himawari_hsd.py` (mới) | Parser HSD của H0 được chuyển vào đây (cùng phép tính, nhận bytes bz2 hoặc thô). Thêm `fldk_key`, `fldk_window`, `compare_shifts` (9 độ dịch), `crosscheck_verdict` (luật đăng ký trước) |
| `src/ingestion/himawari_backfill.py` (mới) | **E)** Mỗi ngày ghi: ảnh cắt (chỉ ngày giữ) → manifest → Silver → `dq.json` (ghi cuối, đóng vai commit). Ngày có `dq.json` cùng sha thì nhận lại, không tải lại. Áp luật sự cố. Tập 224 pixel lấy từ Silver IMERG trên R2 và đối chiếu hash H1. `latency_verdict` (luật đăng ký trước), `timing_summary` (giây/object trung bình và p95, MB/s, số phút dự kiến, số part đề xuất). **F)** `preflight`: offset của 4 tile × 2 band, so chéo với FLDK trên 6 lần quét |
| `src/models/himawari_job.py` (mới) | Job: claim theo ngày (`cloud_train.take_claim`), marker, put-if-absent, `--part i/n` cùng `parts.json`, ngân sách 300 phút, chạy tiếp được. Đơn vị `final` tổng hợp latency, timing và dq. Có các tệp STOP và mã thoát 2/4/5/6/7. Job backfill chỉ chạy sau khi có một smoke đạt |
| `src/models/fetch_run.py` (sửa) | **H)** Nhận thêm 2 job, chỉ mirror (không cài), vào `reports/p4h/cloud/<job>/<run>/`. Các job cũ giữ nguyên đường mirror |
| `.github/workflows/train.yml` (sửa) | **G)** Thêm 2 lựa chọn job; bước test chạy 3 tệp test mới; bước `Himawari backfill` chỉ nhận 4 secret R2 (`--max-minutes 300`); thêm bước `Himawari step summary`. Bước `Train` và `Step summary` cũ được giữ, chỉ thêm điều kiện `if` để loại job himawari. Dùng chung `train.yml` thay vì một workflow riêng, để giữ một form dispatch duy nhất (D246-a) |
| `requirements-train.txt` (sửa) | `h5py==3.16.0` (đúng bản trong dev .venv, HDF5 2.0.0); không thêm pyproj (dev có pyproj 3.8.0, chỉ dùng trong test để đối chiếu) |
| `configs/model_p4h.yaml` (chỉ sửa trường không ràng buộc) | `smoke.dates` = [2024-07-15, 2025-09-30]; khối `himawari_job` (0,05 s, claim 120 phút, 300 phút). Hash đăng ký trước không đổi |
| RUNBOOK §P4H | form dispatch, các dòng log cần kiểm, mã thoát |

Tiền tố R2 cho phép ghi đúng như sau: `lake/v1/runs/<job>/`, `lake/v1/bronze/himawari9/`, `lake/v1/silver/himawari/`. Ngoài các tiền tố này, store từ chối mọi khoá (test `test_r2_prefixes_exactly_approved`). `cloud_train.py` không đổi, nên `EXTRA_PREFIXES` và `JOBS` của các job cũ giữ nguyên.

Các khoá lake mà mỗi ngày ghi:
- `lake/v1/silver/himawari/date=D/part.parquet`: mỗi lần quét dùng được × 224 pixel. Cột: `pixel_id`, `scan_key_time`, `available_time`, `lastmod_max`, `n_objects`, 19 thống kê float32 (`b13_min … wv_ir_max_n3x3`, chưa có tiền tố `him_`; Gold sẽ thêm) và 9 cột đếm.
- `…/dq.json`: số lần quét liệt kê / dùng được / kỳ vọng 142, danh sách HHMM thiếu, tỷ lệ NaN từng thống kê, phân bố latency của các object đã dùng, scale/offset đã gặp, số NaN B13/B08.
- `lake/v1/bronze/himawari9/manifest/date=D/manifest.parquet`: mỗi object được liệt kê có key, size, ETag, LastModified, sha256, latency, scale/offset, offset tile và `used`.
- `lake/v1/bronze/himawari9/crops/date=D/crops.npz`: chỉ cho 15 ngày giữ.

Không ghi H-b và `him_age_min`; hai phần này thuộc Gold (H3).

Tập pixel (D): city = `is_city_pixel` của Silver IMERG Final 2024-05-01 trên R2 (cùng luật với `src/models/p4d.py:298-309`); vành = `ring_candidates(city, 7)` (`src/gold/build_table_v2.py:87-89`, đường mã mà H1 dùng ở `reports/p4h/h1_pixels.py`). Job dừng nếu hash của city, vành hoặc hợp khác `reports/p4h/h1_pixels.json` (47 / 177 / 224).

Danh sách ngày giữ ảnh cắt (nguồn trong repo: `configs/model_p4fg.yaml:111-113` cho yagi, wet_test_day và matmo; wettest3 từ `reports/p4fg_final/cloud/d1c94335a7fd/.../wettest3/event.json`): 2 ngày smoke và 10 ngày khác nhau theo prompt, khớp với repo. Tôi giữ thêm 5 ngày UTC liền trước (2024-09-05, 2025-06-20, 2025-08-25, 2025-09-28, 2025-10-05), vì ngày sự kiện là ngày giờ địa phương và bắt đầu lúc 17:00 UTC hôm trước, tổng cộng 15 ngày (D246-d, **NEEDS_REVIEW**).

Các tháng chạy: 2024-05-01..2024-10-31 và 2025-05-01..2025-10-31, tổng 368 ngày. Các ngày ≥ 2025-10-12 (20 ngày) chỉ ghi một bản dq `himawari_outage`, không tính là lỗi. Luật latency đăng ký trước: tính trên mọi object đã dùng, nếu > 1 % object có latency > 20 phút hoặc có object > 30 phút thì ghi `STOP_LATENCY.json`, exit 5, không có `done.json` (không được dựng Gold).

### H2.3 Test (chỉ dữ liệu tổng hợp, không mạng; mỗi lần một tệp, RAM trống ≥ 0,5 GB)

Lệnh: `ram_wait.py && python reports/p4h/h2_run_test.py <cây> tests/<tệp>.py reports/p4h/h2_test_<cây>_<tệp>.json`

| Tệp | Cây | Passed | Failed | Skipped | Giây | RSS đỉnh GB |
|---|---|---|---|---|---|---|
| `test_himawari_isatss.py` (mới) | dev / public | 11 / 11 | 0 / 0 | 0 / 0 | 3,2 / 2,5 | 0,149 / 0,149 |
| `test_himawari_hsd.py` (mới) | dev / public | 10 / 9 | 0 / 0 | 0 / 1 | 1,1 / 2,1 | 0,065 / 0,065 |
| `test_himawari_job.py` (mới) | dev / public | 12 / 12 | 0 / 0 | 0 / 0 | 37,3 / 31,0 | 0,185 / 0,191 |
| `test_cloud_train.py` | dev | 28 | 0 | 0 | 1,4 | 0,045 |
| `test_p4fg_job.py` | dev / public | 16 / 16 | 0 / 0 | 0 / 0 | 8,6 / 2,5 | 0,107 / 0,107 |
| `test_p4fg_rules.py` | dev | 18 | 0 | 0 | 2,5 | 0,108 |
| `test_p4b_job.py` (import fetch_run) | dev | 26 | 0 | 0 | 26,2 | 0,182 |
| `test_p4b_race.py` (kiểm workflow) | dev / public | 17 / 17 | 0 / 0 | 0 / 0 | 22,3 / 16,9 | 0,103 / 0,105 |
| `test_p4d_job.py` (kiểm workflow) | dev | 28 | 0 | 0 | 4,8 | 0,109 |
| `test_p4e_figs.py` (import fetch_run) | dev | 4 | 0 | 0 | 16,8 | 0,212 |
| `test_nwpconv_backfill.py` | dev | 5 | 0 | 0 | 5,1 | 0,131 |

Bản public có 1 skip có chủ đích: test so parser mới với `reports/p4h/h0_hsd_parse.py` bỏ qua vì cây public không có `reports/`. Trên dev, test này PASS (mảng count giống hệt).

Phạm vi kiểm tra:
- **Reader và luật pixel lỗi:** −32768; 149,99 / 150 / 350 / 350,01 K; scale/offset; từ chối `_Unsigned`, sai channel, bytes hỏng.
- **Định vị:** điểm cận vệ tinh (0°, 140,7°); tâm tile T016/T027 lấy từ header thật (< 2e-3°); so với pyproj < 1e-8°; thuận/nghịch khớp; ngoài đĩa → NaN.
- **Cắt và gán ô:** cửa sổ chứa cửa sổ H0b và nằm trong 4 tile; phủ đủ 840 ô; mọi pixel nằm đúng ô; cửa sổ bị cắt ở góc (4/9 ô) và ở trong (9/25); ghép qua ranh tile 1650/1100.
- **Thống kê:** min/mean/p10 (`numpy.percentile`) và các tỷ lệ. Luật 50 %: đúng 50 % thì tính, 49 % thì NaN. `b08_mean` theo độ hợp lệ của B08. `wv_ir` chỉ tính khi cả hai band hợp lệ.
- **Luật lần quét:** lần quét đủ 7/8 object thì không dùng được; `available_time = max(key + 20, LastModified)` (+20 và +25 phút).
- **Biên luật latency:** đúng 1 % thì đạt, 2 % thì STOP; 30,00 phút đạt, 30,01 phút STOP.
- **Sự cố:** 2025-10-11 có 51 ô sự cố (`partial_outage`); 2025-10-12 chỉ 1 listing, 0 GET, không ghi Silver.
- **Chạy tiếp:** lần dispatch thứ 2 gửi 0 request; ngày nhận lại không có request nào.
- **Put-if-absent:** byte giống thì `exists_identical`, khác thì `ObjectConflict`; sha mã khác → `DayConflict`.
- **Thử lại và dừng:** sleep 60 s; lỗi thứ 5 → `HttpStop` → `STOP_HTTP-*.json`, exit 4.
- **Ảnh cắt:** chỉ ghi cho ngày giữ (int16).
- **Parser HSD:** segment tổng hợp, có hoặc không nén bz2; count lỗi; tệp bị cắt cụt.
- **So chéo:** độ dịch (0,0), (1,0), (0,−1), (−1,1) đều được phát hiện; độ dịch tốt nhất không thống nhất → STOP; p99 > 0,5 K → STOP. Smoke đầu-cuối với FLDK dịch (0,−1) → đạt, ghi `best_shift_dr_dc = "0,-1"`.
- **Guard hash:** đổi trường không ràng buộc thì vẫn chạy; đổi `floor_min` thì báo "stop and ask".
- **Khác:** job backfill từ chối khi chưa có smoke đạt; fetch_run mirror vào `reports/p4h/cloud/…` và `verify ok` (4 marker), không tệp nào lớn hơn 2 MB; nội dung workflow; pin h5py khớp bản đã cài.

Sai lệch trong lúc làm (đã xử lý, ghi lại cho đầy đủ):
1. Lần sửa workflow đầu tiên đổi dòng `OUTCOME: ${{ steps.train.outcome }}` làm `test_p4b_race::test_workflow_appends_summary_only_on_success` FAIL (16/17). Tôi sửa workflow (giữ nguyên dòng cũ, thêm bước tóm tắt riêng cho himawari); test không bị đổi; chạy lại 17/17.
2. Có 3 lần test mới FAIL do chính kỳ vọng trong test sai (n5x5 có 19 pixel hợp lệ chứ không phải 9; danh sách giữ có 15 ngày chứ không phải 16) và 1 lỗi thật trong mã (khoá `reason` bị trùng trong log từ chối của backfill). Cả 4 đã sửa trước khi chạy để lấy bằng chứng.
3. `h2_run_test.py` ban đầu ghi JSON theo đường dẫn tương đối sau `chdir`, nên lần chạy đầu trên cây public không có JSON (pytest vẫn 9 passed, 1 skipped). Đã sửa (`resolve()`) và chạy lại tất cả trên public.

### H2.4 Run id (`reports/p4h/h1_runids.py` → `h2_runids_*.json`)

| Job | Trước (H1, dev = public) | Sau, dev | Sau, public |
|---|---|---|---|
| `p4fg_smoke` | `2949c17e1723` | `2949c17e1723` | `2949c17e1723` |
| `p4fg` | `62d8a811ac58` | `62d8a811ac58` | `62d8a811ac58` |
| `p4fg_final` | `0d1494a0c6bd` | `0d1494a0c6bd` | `0d1494a0c6bd` |
| `himawari_smoke` | — | `6ae9000af8ea` | `6ae9000af8ea` |
| `himawari_backfill` | — | `1c5be7259c62` | `1c5be7259c62` |

P4FG không đổi vì `cloud_train.py` và mọi tệp trong CODE_FILES của P4FG không bị sửa (D246-a). Run id Himawari băm tên job cùng 6 tệp mã và `configs/model_p4h.yaml`; run id sẽ đổi nếu mã hoặc trường không ràng buộc đổi.

### H2.5–H2.6 Công bố (`reports/p4h/h2_publish_paths.txt`, 17 đường dẫn)

| Bước | Kết quả | Bằng chứng |
|---|---|---|
| Bản public của 4 tệp có sẵn bị ghi đè (`fetch_run.py`, `train.yml`, `requirements-train.txt`, RUNBOOK) = bản HEAD của dev | sha khớp cả 4 → chỉ thay đổi của H2 được công bố | lệnh so sha (H2.5) |
| Quét bí mật/PII: giá trị của 8 biến bí mật (nạp lúc chạy, không in), mẫu khoá AWS, private key, email, `C:\Users\`, đường dẫn repo cục bộ, tên người dùng, bearer, gán secret/token | **0 phát hiện** trên 17 tệp | `h2_publish_scan.json` |
| sync dry run 1 | `{"added": 10, "changed": 7, "unchanged": 0}` | `h2_sync_dry1.txt` |
| sync copy | `{"added": 10, "changed": 7, "unchanged": 0} copied` | `h2_sync_copy.txt` |
| sync dry run 2 | `{"added": 0, "changed": 0, "unchanged": 17}` | `h2_sync_dry2.txt` |
| Test trên cây public | xem H2.3 (không ghi bytecode: `PYTHONDONTWRITEBYTECODE=1`) | `h2_test_public_*.json` |
| `git -C public status --short` | đúng 17 dòng = danh sách công bố (7 M, 10 ??) | `h2_public_status_after.txt` |

### H2.7 Ước lượng runner cho smoke (GIẢ ĐỊNH, chưa đo)

| Phần | Khối lượng | Giả định | Phút |
|---|---|---|---|
| Cài đặt (checkout, pip có cache) | — | như các lần smoke trước | 2–3 |
| Test offline | `test_cloud_train`, `test_metrics_pilot` + 3 tệp mới | cục bộ ≈ 45 s | 1–2 |
| Preflight | 6 lần quét × (≈ 2 listing + 8 GET ISatSS + 4 GET FLDK) ≈ 14 MB + 49 MB | GET 0,1–0,35 s; giải nén bz2 + parse ≈ 0,2 s/segment | 1–2 |
| 2 ngày | mỗi ngày ≈ 1 421 request (1 + 2 × 142 listing, 1 136 GET ≈ 328 MB) | GET 0,1–0,35 s (H0b: 0,35 s là giả định cho runner); tính toán ≈ 0,1 s/lần quét | 2 × (4–8) |
| **Tổng smoke** | | | **≈ 12–20** |

Backfill đầy đủ, dự kiến trước smoke: 348 ngày có dữ liệu × 4–8 phút ≈ 1 390–2 780 phút runner, tức 6–12 part, mỗi part ≤ 300 phút (D230: không đặt trần tổng). Smoke sẽ đo và ghi vào `timing.json` các số: giây/object trung bình và p95, MB/s, `projected_minutes_full_backfill`, `recommended_parts` (= ⌈phút × 1,2 / 300⌉). Agent sẽ báo số dự kiến cạnh số thực tế.

### H2.8 Lệnh git cho người dùng (PowerShell; agent KHÔNG chạy)

```powershell
git -C "D:\hanoi-rain-lakehouse-public" add -- src/models/p4h.py src/models/himawari_job.py src/models/fetch_run.py src/ingestion/himawari_isatss.py src/ingestion/himawari_s3.py src/ingestion/himawari_hsd.py src/ingestion/himawari_backfill.py tests/_himawari_fakes.py tests/test_himawari_isatss.py tests/test_himawari_hsd.py tests/test_himawari_job.py configs/model_p4h.yaml .github/workflows/train.yml requirements-train.txt docs/agent_runs/RUNBOOK_CLOUD_TRAINING.md docs/agent_runs/DECISIONS.md docs/agent_runs/STATUS.md
git -C "D:\hanoi-rain-lakehouse-public" commit -m "feat(p4h): H2 Himawari ISatSS backfill jobs himawari_smoke / himawari_backfill + synthetic tests (pre-registration c991d8673b89 unchanged)"
git -C "D:\hanoi-rain-lakehouse-public" push origin main
```

Sau khi push, dispatch theo RUNBOOK §P4H:
1. **#1** `himawari_smoke` / `1/1` / `false` / `false`.
2. **#2..** `himawari_backfill` / `i/n` / `false` / `false`, **CHỈ sau khi #1 xanh VÀ hub đã duyệt smoke**. Chọn n theo `recommended_parts` của smoke; mọi part phải dùng cùng một n.

### H2.9 Điểm cần hub xem (NEEDS_REVIEW, không chặn)

1. **D246-d.** Giữ thêm 5 ngày UTC liền trước các ngày sự kiện, vì sự kiện được định nghĩa theo ngày giờ địa phương. Chi phí khoảng +0,04 GB.
2. **D246-g.** Silver của 2 ngày smoke được ghi vào khoá cố định, và theo put-if-absent thì không bao giờ ghi đè. Nếu smoke lộ lỗi làm đổi byte Silver, job backfill sẽ dừng với `STOP_DAYCONFLICT` ở 2 ngày đó, và cần hub quyết định (ví dụ duyệt một tiền tố phiên bản mới).

Rủi ro đã biết, smoke sẽ trả lời:
- Reader được viết theo header thật của H0b, nhưng chưa chạy trên tệp thật trong H2. Nếu kiểu thuộc tính khác, lần quét sẽ thành "unusable" và hiện ra trong dq.
- Luật so chéo p99 ≤ 0,5 K với tệp thật chưa được kiểm (lượng tử hoá ISatSS là 0,064 K cho C13 và 0,124 K cho C08).
- Tốc độ GET thật trên runner.

### BẢN TỔNG HỢP — P4H H2 (2026-11-30) — PASS (2 NEEDS_REVIEW không chặn), DỪNG sau H2

```
BẢN TỔNG HỢP — P4H H2 mã backfill Himawari (2026-11-30) — PASS, DỪNG (chờ hub duyệt → người dùng push + dispatch smoke)
Task: TASK_P4H_HIMAWARI.md (+ phụ lục 2026-11-30) | Báo cáo: REPORT_P4H.md §H2 | Bằng chứng: reports/p4h/h2_*
D-entry: D245 (người dùng: công bố 2d70f940 lúc 20:15:35+07:00, 4 tệp; ngày smoke 2024-07-15, 2025-09-30)
         D246 (agent, 13 mục: entry point riêng, geos dạng đóng, cửa sổ 156×149, 15 ngày giữ, listing, tập 224, dq-commit + sha mã,
               HTTP/STOP, sự cố, latency, so chéo, parser HSD chuyển, trường không ràng buộc)
Kiểm khối: CLAUDE.md:124; HEAD fc10d9bd… + index rỗng (đầu và cuối); public sạch đầu khối, HEAD = origin/main = 2d70f940;
           sha pre_registered public = c991d8673b89… (khớp)
R2 đo (chỉ kích thước): bucket 6,207 GB / 20 281 obj (dashboard 6,21 / 20,28k) | lake/v1 5,309 GB: runs 2,587 | gold 1,572 |
           other(data/models/reports) 1,108 | serving 0,020 | realtime 0,010 | silver 0,008 | bronze 0,002 | ngoài lake/v1 0,898
           Ước lượng sau P4H (B, 224 px, 15 ngày ảnh cắt): 8,02 / 8,59 / 9,34 GB < 10 GB (không vượt)
Module: src/models/p4h.py, src/models/himawari_job.py, src/ingestion/himawari_{isatss,s3,hsd,backfill}.py (mới);
        src/models/fetch_run.py, .github/workflows/train.yml, requirements-train.txt, RUNBOOK §P4H, model_p4h.yaml (không ràng buộc)
        cloud_train.py KHÔNG đổi
Test (passed/failed): mới isatss 11/0, hsd 10/0 (public 9 + 1 skip), job 12/0 — dev và public;
        cũ cloud_train 28/0, p4fg_job 16/0, p4fg_rules 18/0, p4b_job 26/0, p4b_race 17/0, p4d_job 28/0, p4e_figs 4/0, nwpconv 5/0
        RSS đỉnh ≤ 0,212 GB
Requirements: + h5py==3.16.0 (HDF5 2.0.0); pyproj không thêm (geos dạng đóng)
Run id P4FG (cũ → mới, dev = public): p4fg_smoke 2949c17e1723 → 2949c17e1723 | p4fg 62d8a811ac58 → 62d8a811ac58 |
        p4fg_final 0d1494a0c6bd → 0d1494a0c6bd (không đổi)
Run id Himawari (dev = public): himawari_smoke 6ae9000af8ea | himawari_backfill 1c5be7259c62
Publish: 17 đường dẫn (10 mới, 7 sửa); quét bí mật/PII 0; sync 10/7/0 → dry 0/0/17; public status = đúng 17
Git (người dùng, PowerShell): add -- 17 đường dẫn; commit "feat(p4h): H2 Himawari ISatSS backfill jobs … (pre-registration c991d8673b89
        unchanged)"; push origin main
Smoke form: #1 himawari_smoke / 1/1 / false / false (sau push); ước ≈ 12–20 phút runner (GIẢ ĐỊNH: GET 0,1–0,35 s,
        1 421 request/ngày, 328 MB/ngày); backfill #2.. CHỈ sau #1 xanh VÀ hub duyệt (dự kiến 6–12 part ≤ 300 phút)
NEEDS_REVIEW: D246-d (5 ngày UTC liền trước), D246-g (Silver ngày smoke ở khoá cố định)
Sai lệch: test_p4b_race FAIL sau lần sửa workflow đầu → sửa workflow (test giữ nguyên) → 17/17; 3 kỳ vọng test sai + 1 lỗi log đã sửa
```

---

## §H2b — Sửa nhỏ trước push: cách ly smoke, đường dẫn Silver/Bronze có phiên bản sid (2026-11-30) — **PASS, DỪNG sau H2b**

Phê duyệt: dùng lại dòng "Approved for P4H H2 code (user, 2026-11-30)" (CLAUDE.md:124). Không mạng, không R2, không lệnh git ghi.

### H2b.0 Kiểm tra đầu và cuối khối (`reports/p4h/h2b_start_checks.txt`, `h2b_end_checks.txt`)

| Kiểm tra | Kết quả |
|---|---|
| `grep -n "Approved for P4H H2 code (user, 2026-11-30)" CLAUDE.md` | dòng 124 |
| HEAD / index (đầu và cuối) | `fc10d9bdeea7d09ff99b97e552ab415b86d7cbc1` / 0 tệp |
| Public HEAD = origin/main | `2d70f940da0f26879794897294a43f83b4a614eb` |
| Public status lúc đầu | đúng 17 tệp H2 chưa commit: M `.github/workflows/train.yml`, `configs/model_p4h.yaml`, `docs/agent_runs/DECISIONS.md`, `RUNBOOK_CLOUD_TRAINING.md`, `STATUS.md`, `requirements-train.txt`, `src/models/fetch_run.py`; ?? `src/ingestion/himawari_{backfill,hsd,isatss,s3}.py`, `src/models/himawari_job.py`, `src/models/p4h.py`, `tests/_himawari_fakes.py`, `tests/test_himawari_{hsd,isatss,job}.py` |
| Hash `pre_registered` | `p4h.load_cfg()` chạy được (khớp `c991d867…`); `configs/model_p4h.yaml` không đổi trong H2b |

### H2b.1 Quyết định hub và thay đổi (DECISIONS **D247**)

- **D246-d ACCEPTED.** Vẫn giữ ảnh cắt cho cả ngày UTC liền trước mỗi ngày sự kiện, tổng cộng 15 ngày giữ.
- **D246-g bị thay thế.**
  - `himawari_smoke` chỉ ghi dưới `lake/v1/runs/himawari_smoke/<run_id>/`. Bản lake của smoke nằm ở `<run_id>/lake/silver/himawari/sid=<sid>/…` và `<run_id>/lake/bronze/himawari9/sid=<sid>/…`, cùng với dq, timing, so chéo và kiểm latency.
  - Store của smoke chỉ được phép ghi `lake/v1/runs/himawari_smoke/`. Nếu smoke cố ghi tiền tố chính thức thì gặp `KeyRefused` (có test).
  - Chỉ `himawari_backfill` ghi tiền tố chính thức, và nó tính lại 2 ngày smoke như mọi ngày khác. Test kiểm điều này: 48 GET cho 2 ngày, không chạy preflight.
- **Đường dẫn chính thức mới:**
  - `lake/v1/silver/himawari/sid=<sid>/date=YYYY-MM-DD/part.parquet` (kèm `dq.json`)
  - `lake/v1/bronze/himawari9/sid=<sid>/manifest/date=YYYY-MM-DD/manifest.parquet`
  - `lake/v1/bronze/himawari9/sid=<sid>/crops/date=YYYY-MM-DD/crops.npz`
- **Định nghĩa sid** (`src/ingestion/himawari_backfill.py` `silver_id()`): cùng khuôn với `gold_id` (`src/models/p4d.py:121-127`), `nwp_id` (`src/models/p4e.py:199-205`) và `conv_id` (`src/models/p4fg.py:156-162`).
  - sid = 12 hex đầu của sha256 trên `json.dumps({"prereg": PREREG_SHA_P4H, "schema": SILVER_SCHEMA_VERSION}, sort_keys=True)`, nối tiếp nội dung (CRLF → LF) của `SID_CODE` đã sắp xếp: `himawari_backfill.py`, `himawari_isatss.py`, `himawari_s3.py`.
  - `SILVER_SCHEMA_VERSION = "him-silver-v1"`.
  - `himawari_hsd.py` không vào sid, vì chỉ smoke dùng nó (so chéo).
  - **Giá trị hiện tại: `9a3d4e3b1cb9`.**
- **Marker và claim gắn sid:** `day-YYYY-MM-DD-sid<sid>`, `preflight-sid<sid>`, `final-sid<sid>`. Run id băm thêm sid. `done.json` ghi `sid`. Job backfill chỉ chạy khi smoke mới nhất đạt và cùng sid.
- **Ghi chú `fetch_run`:** docstring được sửa cho đúng. Mirror của smoke nay gồm bản Silver và ảnh cắt của 2 ngày (vài MB mỗi ngày). Silver/Bronze chính thức không bao giờ nằm dưới run prefix.

Tệp sửa trong H2b: `src/ingestion/himawari_backfill.py`, `src/models/himawari_job.py`, `src/models/fetch_run.py` (chỉ docstring), `tests/test_himawari_job.py`, RUNBOOK §P4H, DECISIONS, STATUS. Danh sách công bố vẫn là 17 tệp (`reports/p4h/h2_publish_paths.txt` không thêm tệp nào).

### H2b.2 Test (một tệp một lần, sau `ram_wait`; RSS đỉnh ≤ 0,21 GB)

| Tệp | dev passed/failed | public passed/failed (skip) | Giây dev / public |
|---|---|---|---|
| `test_himawari_isatss.py` | 11/0 | 11/0 | 3,1 / 3,7 |
| `test_himawari_hsd.py` | 10/0 | 9/0 (1 skip: không có `reports/` trong public) | 3,2 / 1,2 |
| `test_himawari_job.py` | **14/0** (thêm 2) | **14/0** | 51,7 / 41,6 |
| `test_cloud_train.py` | 28/0 | — | 1,8 |
| `test_p4fg_job.py` | 16/0 | 16/0 | 2,6 / 2,5 |
| `test_p4fg_rules.py` | 18/0 | — | 2,3 |
| `test_p4b_job.py` | 26/0 | — | 15,5 |
| `test_p4b_race.py` | 17/0 | 17/0 | 17,6 / 17,5 |
| `test_p4d_job.py` | 28/0 | — | 3,2 |
| `test_p4e_figs.py` | 4/0 | — | 15,4 |
| `test_nwpconv_backfill.py` | 5/0 | — | 9,2 |

Các test mới hoặc đã sửa:
- `test_r2_prefixes_exactly_approved`: hợp các tiền tố của hai job đúng bằng 4 tiền tố đã duyệt; smoke chỉ có `runs/himawari_smoke/`, và ghi vào `silver/himawari/` hay `bronze/himawari9/` đều bị từ chối.
- Smoke đầu-cuối: mọi tệp được ghi đều nằm dưới `lake/v1/runs/himawari_smoke/`; `done.json.sid` = sid.
- `test_backfill_recomputes_smoke_days_on_official_sid_paths`: backfill tính lại 2 ngày smoke, ghi vào đường có `sid=`, và marker có `-sid<sid>`.
- `test_sid_definition_changes_with_code_and_schema`: bản sao của cây cho cùng sid; đổi mã, đổi schema hoặc đổi hash đăng ký trước đều làm sid đổi; run id đi theo sid.
- Put-if-absent theo sid: một sid khác ghi object riêng của nó, không xung đột, không ghi đè.

### H2b.3 Run id và sid

| | dev | public |
|---|---|---|
| `p4fg_smoke` / `p4fg` / `p4fg_final` | `2949c17e1723` / `62d8a811ac58` / `0d1494a0c6bd` (không đổi) | giống |
| `himawari_smoke` | `81bb7fe3a686` (H2: `6ae9000af8ea`) | giống |
| `himawari_backfill` | `3029cbd7c290` (H2: `1c5be7259c62`) | giống |
| sid | `9a3d4e3b1cb9` | giống |

### H2b.4 Đồng bộ

| Bước | Kết quả | Bằng chứng |
|---|---|---|
| Quét bí mật/PII (17 tệp, 8 tên bí mật kiểm theo giá trị) | 0 phát hiện | `h2b_publish_scan.json` |
| dry run 1 | `{"added": 0, "changed": 7, "unchanged": 10}` | `h2b_sync_dry1.txt` |
| copy | `{"added": 0, "changed": 7, "unchanged": 10} copied` | `h2b_sync_copy.txt` |
| dry run 2 | `{"added": 0, "changed": 0, "unchanged": 17}` | `h2b_sync_dry2.txt` |
| `git -C public status --short` | đúng 17 tệp của danh sách H2 (7 M, 10 ??); không có tệp lạ | `h2b_public_status_after.txt` |

### H2b.5 RUNBOOK

Các dòng form trong RUNBOOK §P4H đã có run id mới:
- #1 `himawari_smoke` / `1/1` (run `81bb7fe3a686`).
- #2.. `himawari_backfill` / `i/n` (run `3029cbd7c290`), **CHỈ sau khi #1 xanh và hub đã duyệt**.
- Fetch: `--run-id 81bb7fe3a686`.

### H2b.6 Lệnh git cho người dùng (PowerShell; agent KHÔNG chạy)

```powershell
git -C "D:\hanoi-rain-lakehouse-public" add -- src/models/p4h.py src/models/himawari_job.py src/models/fetch_run.py src/ingestion/himawari_isatss.py src/ingestion/himawari_s3.py src/ingestion/himawari_hsd.py src/ingestion/himawari_backfill.py tests/_himawari_fakes.py tests/test_himawari_isatss.py tests/test_himawari_hsd.py tests/test_himawari_job.py configs/model_p4h.yaml .github/workflows/train.yml requirements-train.txt docs/agent_runs/RUNBOOK_CLOUD_TRAINING.md docs/agent_runs/DECISIONS.md docs/agent_runs/STATUS.md
git -C "D:\hanoi-rain-lakehouse-public" commit -m "feat(p4h): H2 Himawari ISatSS backfill jobs (smoke isolated under runs/, versioned sid paths) + synthetic tests"
git -C "D:\hanoi-rain-lakehouse-public" push origin main
```

### BẢN TỔNG HỢP — P4H H2b (2026-11-30) — PASS, DỪNG sau H2b

```
BẢN TỔNG HỢP — P4H H2b cách ly smoke + đường dẫn sid (2026-11-30) — PASS, DỪNG (chờ hub → người dùng push + dispatch smoke)
D-entry: D247 (hub: D246-d ACCEPTED; D246-g thay = smoke chỉ ghi runs/himawari_smoke/<run>/, chỉ backfill ghi đường
         chính thức có sid và tính lại ngày smoke; định nghĩa sid; marker/claim/run id gắn sid)
sid: sha256(json{prereg: c991d867…, schema: "him-silver-v1"}, sort_keys) + mã [himawari_backfill.py, himawari_isatss.py,
     himawari_s3.py] (CRLF→LF), 12 hex đầu = 9a3d4e3b1cb9   (khuôn gold_id p4d.py:121-127 / nwp_id p4e.py:199-205 /
     conv_id p4fg.py:156-162)
Đường mới: lake/v1/silver/himawari/sid=9a3d4e3b1cb9/date=YYYY-MM-DD/{part.parquet,dq.json}
           lake/v1/bronze/himawari9/sid=9a3d4e3b1cb9/manifest/date=YYYY-MM-DD/manifest.parquet
           lake/v1/bronze/himawari9/sid=9a3d4e3b1cb9/crops/date=YYYY-MM-DD/crops.npz   (15 ngày giữ)
           smoke: lake/v1/runs/himawari_smoke/<run>/lake/{silver/himawari,bronze/himawari9}/sid=…/ (+ dq/timing/so chéo/latency)
Test (dev): isatss 11/0, hsd 10/0, job 14/0, cloud_train 28/0, p4fg_job 16/0, p4fg_rules 18/0, p4b_job 26/0,
            p4b_race 17/0, p4d_job 28/0, p4e_figs 4/0, nwpconv 5/0
     (public): isatss 11/0, hsd 9/0 + 1 skip, job 14/0, p4b_race 17/0, p4fg_job 16/0; RSS đỉnh ≤ 0,21 GB
Run id: p4fg_smoke 2949c17e1723 | p4fg 62d8a811ac58 | p4fg_final 0d1494a0c6bd (không đổi; dev = public)
        himawari_smoke 81bb7fe3a686 | himawari_backfill 3029cbd7c290 (dev = public); sid backfill 9a3d4e3b1cb9
Public: HEAD = origin/main = 2d70f940; status = đúng 17 tệp H2 (7 M, 10 ??); sync 0/7/10 → dry 0/0/17; quét bí mật 0
Git (người dùng, PowerShell): add -- 17 đường dẫn; commit "feat(p4h): H2 Himawari ISatSS backfill jobs (smoke isolated
     under runs/, versioned sid paths) + synthetic tests"; push origin main
Smoke form: #1 himawari_smoke / 1/1 / false / false (run 81bb7fe3a686; ≈ 12–20 phút runner, giả định);
     #2.. himawari_backfill / i/n / false / false (run 3029cbd7c290) CHỈ sau #1 xanh VÀ hub duyệt
```

---

## §H2-S — Duyệt smoke `himawari_smoke` run `81bb7fe3a686` (GitHub `train` #65, 9 phút 14 giây, success) (2026-11-30) — **PASS (4 điểm NEEDS_REVIEW không chặn), DỪNG sau duyệt — READY FOR BACKFILL: YES**

Phạm vi: phê duyệt §8 CLAUDE.md dòng 126 "P4H H2 smoke review". Chỉ đọc R2 (`lake/v1/runs/himawari_smoke/`), chỉ liệt kê (số lượng/kích thước) `lake/v1/silver/himawari/`, `lake/v1/bronze/himawari9/` và tổng `lake/v1/`; chỉ đọc IMERG Final Silver cục bộ cho kiểm tra mô tả. Không đổi mã, không ghi R2, không truy cập NOAA, không lệnh git ghi. Mọi lệnh Python chạy sau `scripts/p4fg/ram_wait.py` (RAM trống 0,67–0,77 GB); RSS đỉnh 0,128 GB (gate 0,4 GB).

### H2-S.0 Kiểm tra đầu và cuối khối

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Dòng phê duyệt | `grep -n "Approved for P4H H2 smoke review (user, 2026-11-30)" CLAUDE.md` | dòng 126 — PASS |
| Baseline D233 | `git rev-parse HEAD`; `git diff --cached --name-only \| wc -l` | `fc10d9bdeea7d09ff99b97e552ab415b86d7cbc1`; 0 (đầu và cuối, xem `reports/p4h/h2s_end_checks.txt`) — PASS |
| Cây công khai | `git -C public status --porcelain`; `rev-parse HEAD origin/main`; `log --oneline -5` | sạch; HEAD = origin/main = **`73a711edc3838b5879801f7a124171d699c74864`** = commit H2b "feat(p4h): H2 Himawari ISatSS backfill jobs (smoke isolated under runs/, versioned sid paths) + synthetic tests" — PASS |
| RAM / RSS | `ram_wait.py`; `fetch_gated.py` (watcher 0,4 GB) | RAM_OK 0,67 GB; fetch peak 0,072 GB; phân tích peak 0,128 GB — PASS |
| sid / run id (mã không đổi) | `HB.silver_id()`, `HJ.run_id_for(...)` | `9a3d4e3b1cb9`, smoke `81bb7fe3a686`, backfill `3029cbd7c290` (= H2b) |

### H2-S.1 S1 — Xác minh (`scripts/p4fg/fetch_gated.py --job himawari_smoke --run-id 81bb7fe3a686 --verify` → `reports/p4h/h2s_fetch_verify.txt`)

| Chỉ số | Giá trị |
|---|---|
| object dưới `lake/v1/runs/himawari_smoke/81bb7fe3a686/` | **26** (17 272 079 B); mirror tại `reports/p4h/cloud/himawari_smoke/81bb7fe3a686/` |
| marker = đơn vị dự kiến | **4 = 4** (`preflight-sid9a3d4e3b1cb9`, `day-2024-07-15-sid…`, `day-2025-09-30-sid…`, `final-sid…`) |
| claim | 4, tất cả `g001` (claims_superseded = []); scratch = [] |
| outputs theo marker / sha mismatch / missing / unlisted | 7 / **0 / 0 / 0** (`ok: true`) |
| `summary.json` / `done.json` | có / có: `latency_pass true`, `layout_pass true`, `crosscheck_pass true`, `best_shift_dr_dc "0,0"`, `sid 9a3d4e3b1cb9`, `silver_code_sha 48556448b7d4c7cf` |
| tệp `STOP_*` | **0** |
| `github_sha` trong cả 4 marker và 4 claim | `73a711edc3838b5879801f7a124171d699c74864` = HEAD công khai (commit H2b) — PASS; `github_run_id 46446168332` |
| `parts.json` | `parts: 1` |

Ghi chú: `--verify` kiểm các tệp dưới `files/`; bản lake của smoke (`<run>/lake/...`, 10 object) nằm ngoài `files/` nên không thuộc marker — tôi kiểm chúng trực tiếp ở S3–S7 (đọc được, nhất quán với dq).

### H2-S.2 S2 — Cách ly (`reports/p4h/h2s_r2_list.py` → `h2s_r2_list.json`; ListObjectsV2 `Prefix=lake/v1/`, chỉ key + size)

| Tiền tố | object | kích thước |
|---|---|---|
| `lake/v1/silver/himawari/` | **0** | 0 |
| `lake/v1/bronze/himawari9/` | **0** | 0 |
| `lake/v1/runs/himawari_backfill/` | 0 | 0 |
| `lake/v1/runs/himawari_smoke/81bb7fe3a686/` | 26 | 17,27 MB |
| `lake/v1/runs/himawari_smoke/` (thêm `latest.json`) | 27 | 17,27 MB |
| **Tổng `lake/v1/`** | **20 249** | **5,3259 GB** (H2.1: 20 222 / 5,3086 GB; chênh +27 object / +17,27 MB = đúng phần smoke) |

Cách ly — **PASS** (smoke không ghi tiền tố chính thức; D247-2a được tôn trọng).

### H2-S.3 S3 — Header tile (manifest 2 ngày: 2 264 object được dùng; `reports/p4h/h2s_review.json` → `headers`)

| Kênh-tile | offset (hàng, cột) của mọi object dùng | Bố cục H0b | Khớp |
|---|---|---|---|
| C13/C08-T016 | (1100, 550) | (1100, 550) | ✓ |
| C13/C08-T017 | (1100, 1100) | (1100, 1100) | ✓ |
| C13/C08-T026 | (1650, 550) | (1650, 550) | ✓ |
| C13/C08-T027 | (1650, 1100) | (1650, 1100) | ✓ |

- Mỗi (kênh, tile) chỉ có **một** cặp offset trong cả 2 ngày; offset T017/T026 (cần kiểm lại theo D243-1) xác nhận. `preflight.layout_pass = true`.
- scale_factor / add_offset (duy nhất cả 2 ngày): **C13 = 0,064208984375 / 69,0**; **C08 = 0,12353515625 / 69,0**.
- Ảnh cắt int16 gốc (cửa sổ 156 × 149, cả hai band; 141 + 142 lần quét): số giá trị −32768 = **0**; BT ngoài [150, 350] K = **0**; BT C13 182,6–295,9 K, C08 187,0–240,5 K. dq: `nan_count_b13 = nan_count_b08 = 0` trên 15 198 pixel miền/lần quét.

### H2-S.4 S4 — So chéo ISatSS ↔ FLDK (đăng ký trước D243-3; `files/.../preflight.json`)

| Lần quét (UTC) | p99 \|ΔBT\| tại độ dịch tốt nhất, C13 / C08 (K) | Độ dịch tốt nhất (dr, dc) C13 / C08 | p99 tại (0,0) C13 / C08 (K) | median tại (0,0) C13 / C08 (K) | n |
|---|---|---|---|---|---|
| 2024-07-15 06:00 | 0,0634 / 0,1169 | (0,0) / (0,0) | 0,0634 / 0,1169 | 0,0326 / 0,0536 | 15 198 |
| 2024-07-15 12:00 | 0,0635 / 0,1220 | (0,0) / (0,0) | 0,0635 / 0,1220 | 0,0331 / 0,0688 | 15 198 |
| 2024-07-15 18:00 | 0,0634 / 0,1223 | (0,0) / (0,0) | 0,0634 / 0,1223 | 0,0330 / 0,0637 | 15 198 |
| 2025-09-30 06:00 | 0,0634 / 0,1229 | (0,0) / (0,0) | 0,0634 / 0,1229 | 0,0340 / 0,0686 | 15 198 |
| 2025-09-30 12:00 | 0,0637 / 0,1229 | (0,0) / (0,0) | 0,0637 / 0,1229 | 0,0331 / 0,0724 | 15 198 |
| 2025-09-30 18:00 | 0,0634 / 0,1223 | (0,0) / (0,0) | 0,0634 / 0,1223 | 0,0342 / 0,0688 | 15 198 |

- Phán quyết theo tiêu chí (p99 ≤ 0,5 K tại độ dịch tốt nhất; độ dịch tốt nhất giống nhau ở mọi lần quét và cả hai band): **PASS** — 12/12 (quét, band), độ dịch duy nhất **(0, 0)**, p99 lớn nhất 0,1229 K. Không lần quét nào phải lùi +10/+20 phút.
- p99 ≈ 1 bước lượng tử của ISatSS (C13 0,0642 K; C08 0,1235 K): hai nguồn khác nhau ở mức làm tròn.
- Độ dịch tốt nhất là (0, 0), nên job không áp dụng dịch nào và không cần: ISatSS được định vị từ header của chính nó (nghịch đảo geos, D246-b); FLDK chỉ dùng để so chéo trong smoke.
- **max \|ΔBT\|: NOT MEASURED** — `compare_shifts` (`src/ingestion/himawari_hsd.py:103-120`) chỉ ghi p99 và median; tiêu chí đăng ký trước chỉ dùng p99, nên phán quyết không đổi (NEEDS_REVIEW-1).

### H2-S.5 S5 — Latency (luật đăng ký trước D241-1, trên MỌI object được dùng của 2 ngày)

| n | median | p95 | p99 | max | tỉ lệ > 20 phút | > 30 phút |
|---|---|---|---|---|---|---|
| **2 264** | 13,23 phút | 15,26 | 17,44 | **19,38** | **0,0 %** (0 object) | **0** |

- Theo ngày: 2024-07-15 n 1 128, median 13,58, p99 15,14, max 16,50; 2025-09-30 n 1 136, median 12,38, p99 17,93, max 19,38.
- Phán quyết: **PASS** (≤ 1 % và không object nào > 30 phút); khớp `final/latency.json` của job (`pass true`).
- Tính lại `available_time = max(key_time + 20 phút, max LastModified của 8 object)` từ manifest cho **toàn bộ 283 lần quét** (yêu cầu ≥ 20) và so với cột Silver `available_time` (và `lastmod_max`): **0 sai khác**; mọi lần quét đủ 8 object. Vì max latency 19,38 < 20, ở 283/283 lần quét `available_time` = key_time + 20 phút (sàn là số hạng ràng buộc).

### H2-S.6 S6 — dq theo ngày

| Ngày | Thư mục quét liệt kê | Dùng được (8/8) | Kỳ vọng | Thiếu (HHMM) | Lý do không dùng | NaN mỗi thống kê |
|---|---|---|---|---|---|---|
| 2024-07-15 | 141 | **141** | 142 | `0240`, **`1300`**, `1440` | không có lần quét nào bị loại; `1300` không có thư mục trên NOAA (`scans_listed` 141; Silver thiếu đúng 3 ô này) | 0,0 cho cả 19 thống kê |
| 2025-09-30 | 142 | **142** | 142 | `0240`, `1440` | không có | 0,0 cho cả 19 thống kê |

- Danh sách thiếu khớp dự đoán (kiểm từ dữ liệu, không giả định). `status ok`; `scan_notes` rỗng (không trùng lặp, không lệch s-time); 0 lỗi HTTP, 0 retry.
- Phân phối số pixel (giống hệt 2 ngày, vì chỉ phụ thuộc hình học): `n_px_cell` 14–20 (median 19), `n_px_n3x3` 154–171 (163), `n_px_n5x5` 441–464 (452); mọi `n_valid_*` = `n_px_*` ở mọi dòng (tỉ lệ hợp lệ nhỏ nhất 1,0).

### H2-S.7 S7 — Silver

- Số dòng = lần quét dùng được × 224: 141 × 224 = **31 584** ✓; 142 × 224 = **31 808** ✓; mỗi lần quét đúng 224 dòng.
- Tập pixel = hợp 224 (47 thành phố + 177 vành) — **khớp chính xác** từng id với `reports/p4h/h1_pixels.json` (`city_pixel_ids` ∪ `ring_pixel_ids`), sha `efb7fe3b5dfefcf8` = H1.
- Khoảng giá trị: mọi thống kê BT (b13_*, b08_mean) trong [150, 350] K (b13_min 182,6–294,4 K; b08_mean 192,4–240,0 K); mọi `frac_*` trong [0, 1] (đạt cả 0 và 1); `wv_ir_max` −59,2…+2,9 K (2024-07-15) và −52,1…+5,1 K (2025-09-30), `wv_ir_min` −60,3…+2,5 K — hợp lý (dương nhỏ ở đỉnh mây đối lưu sâu, âm lớn ở trời quang); 0 NaN.
- Quy tắc 50 % (NaN nếu < 50 % pixel cửa sổ hợp lệ): **chưa được kích hoạt** trên 2 ngày smoke (0 dòng dưới 50 %, 0 dòng dưới 100 %); chỉ test tổng hợp H2 bao phủ nhánh này (NEEDS_REVIEW-2).
- **Kiểm tra vật lý mô tả (KHÔNG dùng cho lựa chọn nào; IMERG Final là ước lượng vệ tinh, không phải đo mưa mặt đất).** Trung bình 47 pixel thành phố theo nửa giờ (3 lần quét Himawari trong [mốc, mốc + 30 phút) so với khoảng IMERG bắt đầu cùng mốc), 48 nửa giờ/ngày:

| Ngày | Đỉnh `him_frac_lt235` (cell) | Đỉnh mưa IMERG Final | Spearman (frac_lt235, mưa) | Spearman (b13_min, mưa) | Spearman khi mây lạnh đi trước −60 / −30 / 0 / +30 / +60 phút |
|---|---|---|---|---|---|
| 2024-07-15 | 18:30 UTC (01:30 giờ VN), 0,453 | 18:30 UTC (01:30), 1,19 mm/h | **0,478** | −0,425 | 0,264 / 0,339 / 0,478 / 0,501 / 0,348 |
| 2025-09-30 | 00:00 UTC (07:00), 1,000 — bão hoà: ≈ 1,0 suốt 00:00–12:30 UTC | 07:00 UTC (14:00), 13,17 mm/h | **0,782** | −0,893 | 0,869 / 0,824 / 0,782 / 0,729 / 0,679 |

  Mô tả: ngày 2024-07-15 đỉnh mây lạnh và đỉnh mưa rơi vào cùng nửa giờ; ngày 2025-09-30 mây lạnh phủ kín thành phố từ sáng tới chiều (frac_lt235 bão hoà ở 1,0, nên "giờ đỉnh" của frac là nửa giờ đầu tiên đạt 1,0), mưa IMERG đạt đỉnh 07:00 UTC; tương quan hạng dương ở cả hai ngày, mạnh hơn với b13_min ngày 2025-09-30. Chỉ mô tả, không ngưỡng, không kết luận.

### H2-S.8 S8 — Thời gian

| Ngày | object | MB | GET s trung bình / p95 | MB/s | listing (số / giây) | giây tường của ngày |
|---|---|---|---|---|---|---|
| 2024-07-15 | 1 128 | 342,1 | 0,148 / 0,203 | 2,05 | 283 / 16,9 | 208,6 |
| 2025-09-30 | 1 136 | 339,5 | 0,125 / 0,171 | 2,38 | 285 / 17,9 | 192,1 |
| Cả run | 2 264 | 681,6 | 0,137 / 0,188 | 2,20 | 568 | trung bình **200,3 s = 3,34 phút/ngày** |

- Actions: **9,2 phút** (9 min 14 s) so với ước lượng H2.7 12–20 phút (nhanh hơn). Lõi job ≈ 8,0 phút (`parts.json` 15:06:03 → `summary.json` 15:14:03): preflight 22 s, 2 ngày 400 s, final 16 s; còn ≈ 1,2 phút là checkout/cài gói/pytest.
- **Dự phóng backfill đầy đủ.** Job tự tính `projected_minutes_full_backfill` 1 161,9 và `recommended_parts` 5 (luật ceil(phút × 1,2 / 300)). Giả định của tôi: 348 ngày hoạt động × phút/ngày theo năm đo được (2024: 3,48; 2025: 3,20); 20 ngày sự cố ≈ 0 (1 listing + dq); +1,3 phút cài đặt mỗi part; ngày giữ ảnh cắt coi như ngày thường; NOAA/runner giữ tốc độ như smoke (chỉ 2 ngày mẫu → sai số không định lượng được). Tổng ≈ **1 175 phút runner (≈ 19,6 giờ)**.
- **Khuyến nghị: n = 6, dispatch cả 6 song song.**

| part | ngày | ngày hoạt động | ngày giữ ảnh cắt | phút dự kiến |
|---|---|---|---|---|
| 1/6 | 2024-05-01 … 2024-06-30 | 61 | 0 | ≈ 214 |
| 2/6 | 2024-07-01 … 2024-08-30 | 61 | 1 | ≈ 214 |
| 3/6 | 2024-08-31 … 2024-10-31 | 62 | 4 | ≈ 217 |
| 4/6 | 2025-05-01 … 2025-06-30 | 61 | 2 | ≈ 197 |
| 5/6 | 2025-07-01 … 2025-08-30 | 61 | 2 | ≈ 197 |
| 6/6 | 2025-08-31 … 2025-10-31 | 42 (+ 20 ngày sự cố) | 6 | ≈ 140 (+ đơn vị `final` ≈ 1–2 phút nếu part này xong cuối) |

  Lý do: (a) part lớn nhất ≈ 217 phút, dư ≈ 1,38× so với ngân sách 300 phút; n = 5 theo luật của job cho part 73–74 ngày ≈ 258 phút, chỉ dư 1,16× trên 2 ngày mẫu — quá sát; n = 8 (≈ 160 phút/part) thêm 2 form và 2 lần cài đặt mà không cần; (b) n = 6 chia đúng 2 tháng/part, dễ đối chiếu; (c) 6 part song song ≈ 6 × 7 request/s ≈ 42 request/s tới bucket công khai NOAA (rất nhỏ so với giới hạn S3); mỗi part có nhóm concurrency riêng `train-himawari_backfill-i/6`; R2 ghi ít; (d) thời gian tường ≈ 3,6–3,7 giờ; `timeout-minutes: 350` của workflow > 300 + 1 ngày (≈ 3,5 phút).
- **Class A R2 mỗi ngày** (ƯỚC LƯỢNG từ mã, không đo — `store.stats()` chỉ có trong log GitHub, không được mirror): PutObject: lake 3 (manifest, Silver, dq), 4 ở ngày giữ ảnh cắt, + run 3 (claim, `days/<ngày>.json`, marker) = 6–7; ListObjectsV2 ≈ 3–4 (claim, adopt dq, marker) → **≈ 10–11 Class A/ngày**, ≈ 4 000 cho 368 ngày (hạn mức miễn phí 1 triệu/tháng). Smoke đo được: 26 object ghi (2 ngày + preflight + final).
- **Dung lượng R2 thêm khi backfill** (đo trên smoke, ngoại suy): Silver 1,41 MB/ngày × 348 = 0,49 GB; manifest 0,088 MB × 348 = 0,03 GB; ảnh cắt 7,07 MB × 15 = 0,11 GB; tệp run ≈ 0,02 GB → **≈ 0,65 GB**, `lake/v1/` ≈ 5,98 GB sau backfill (chưa kể Gold phụ/REPLAY; nằm trong khoảng ước lượng H2.1).

### H2-S.9 S9 — Kế hoạch backfill

**Luật latency giữa các part.**
- *Toàn cục (ràng buộc, trước Gold):* đơn vị **`final-sid9a3d4e3b1cb9`** của run `3029cbd7c290` (`src/models/himawari_job.py` `run_final`, gọi `himawari_backfill.latency_verdict`). Đơn vị này chỉ được claim khi đủ cả 368 marker ngày của run (part hoàn tất ngày cuối cùng còn thiếu sẽ chạy nó; claim nguyên tử nên chỉ một part ghi). Nó đọc lại `files/reports/p4h_cloud/himawari_backfill/days/<ngày>.json` của cả 368 ngày (latency của mọi object được dùng; ngày được "nhận lại" lấy latency từ manifest, nên resume không làm mất mẫu) và áp luật trên toàn tập: đạt → `done.json` (`latency_pass true`); vi phạm → `STOP_LATENCY.json` (tất định), exit 5, không có `done.json`. Kết quả: `files/reports/p4h_cloud/himawari_backfill/final/latency.json`.
- *Theo part (giám sát, không chặn):* mỗi marker ngày mang `lat_n`, `lat_max`, `lat_n_gt20` (`day_metrics`). Sau khi mỗi part kết thúc, agent (cần dòng phê duyệt đọc R2) chạy `scripts/p4fg/fetch_gated.py --job himawari_backfill --run-id 3029cbd7c290 --verify` và cộng các marker của part đó: Σ`lat_n_gt20` / Σ`lat_n` và max `lat_max`. Một object > 30 phút ở bất kỳ part nào nghĩa là luật toàn cục chắc chắn trượt → báo hub ngay, không chờ `final`. Luật 1 % là luật trên toàn bộ, nên tỉ lệ theo part chỉ là cảnh báo sớm.
- *Chốt trước Gold:* bước Gold Himawari (H3, chưa viết) phải từ chối nếu `lake/v1/runs/himawari_backfill/3029cbd7c290/done.json` thiếu, `latency_pass ≠ true`, sid khác, hoặc có `STOP_LATENCY.json` — yêu cầu cho mã H3 (NEEDS_REVIEW-3), không phải thay đổi mã H2.
- Cơ chế toàn cục đã tồn tại → không có điều kiện DỪNG ở S9.

**Resume và hết giờ.**
- Mỗi part ngừng nhận ngày mới sau 300 phút (`--max-minutes 300`), log `time_budget_reached`, exit 0; nếu còn thiếu ngày → dispatch lại đúng part `i/6`. `parts.json` khoá n = 6 bằng put có điều kiện (`IfNoneMatch`), nên 6 part dispatch cùng lúc không xung đột; một form với n khác bị từ chối (exit 2). Ngày có marker được bỏ qua; ngày có `dq.json` cùng sid được nhận lại không tải.
- Nếu GitHub giết job (350 phút) giữa một ngày: ngày đó có claim nhưng không marker; `dq.json` ghi cuối nên ngày chưa "commit" trong lake; object đã ghi trước (manifest/Silver/ảnh cắt) sẽ được ghi lại với byte giống hệt → `exists_identical`. Claim chỉ hết hạn sau **120 phút**: dispatch lại sớm hơn thì ngày đó bị `claimed_elsewhere` (bỏ qua, các ngày khác vẫn chạy) → cần thêm một lần dispatch sau ≥ 120 phút. Rủi ro thấp: nếu listing NOAA đổi giữa hai lần (vd. object trùng xuất hiện) thì byte manifest khác → `ObjectConflict` → part dừng lỗi; khi đó báo hub (không ghi đè).
- Lỗi listing thư mục ngày (sau 1 retry) → ngày không có marker, part tiếp tục; dispatch lại part để làm ngày đó. 5 lỗi HTTP liên tiếp → `STOP_HTTP-<attempt>.json`, exit 4.
- `final` chỉ chạy khi đủ 368 marker; nếu part cuối cùng kết thúc vì hết giờ, `final` chạy ở lần dispatch lại.

**Dòng form RUNBOOK** (đã ghi vào `RUNBOOK_CLOUD_TRAINING.md` §P4H): #2–#7 = `himawari_backfill` / `1/6` … `6/6` / `false` / `false` (run `3029cbd7c290`, sid `9a3d4e3b1cb9`), **chỉ dispatch sau khi #65 (smoke) đã được hub duyệt**; không ràng buộc thứ tự giữa 6 part (dispatch cùng lúc); không bao giờ dùng n khác 6 trong run này; phút dự kiến theo bảng H2-S.8.

### H2-S.10 Điểm cần hub xem (NEEDS_REVIEW, không chặn)

1. max \|ΔBT\| của so chéo không được job ghi (chỉ p99/median); tiêu chí chỉ dùng p99 → PASS không đổi. Nếu hub muốn có max, cần sửa `compare_shifts` và chạy lại smoke (sid không đổi vì `himawari_hsd.py` không thuộc sid, nhưng run id smoke đổi).
2. Quy tắc 50 % và quy tắc −32768 / [150, 350] K chưa gặp dữ liệu thật kích hoạt (2 ngày sạch); chỉ test tổng hợp bao phủ. dq của backfill sẽ đếm.
3. Gold Himawari (H3) phải kiểm `done.json` / `STOP_LATENCY.json` của run backfill trước khi dựng (S9).
4. Dự phóng thời gian dựa trên 2 ngày mẫu (2024 chậm hơn 2025 ≈ 9 %); n = 6 chừa dư ≈ 1,38×.

### H2-S.11 Đồng bộ (`reports/p4h/h2s_publish_paths.txt`, 3 đường dẫn)

| Bước | Kết quả | Bằng chứng |
|---|---|---|
| Quét bí mật/PII (3 tệp, 8 tên bí mật kiểm theo giá trị) | 0 phát hiện | `h2s_publish_scan.json` |
| dry run 1 | `{"added": 0, "changed": 3, "unchanged": 0}` | `h2s_sync_dry1.txt` |
| copy | `{"added": 0, "changed": 3, "unchanged": 0} copied` | `h2s_sync_copy.txt` |
| dry run 2 | `{"added": 0, "changed": 0, "unchanged": 3}` | `h2s_sync_dry2.txt` |
| `git -C public status --short` | đúng 3 tệp: `M DECISIONS.md`, `M RUNBOOK_CLOUD_TRAINING.md`, `M STATUS.md` | `h2s_public_status_after.txt` |
| Kiểm tra cuối | HEAD dev `fc10d9bd…`, index rỗng; public HEAD = origin/main = `73a711ed…`; sid/run id không đổi | `h2s_end_checks.txt` |

### H2-S.12 Lệnh git cho người dùng (PowerShell; agent KHÔNG chạy)

```powershell
git -C "D:\hanoi-rain-lakehouse-public" add -- docs/agent_runs/RUNBOOK_CLOUD_TRAINING.md docs/agent_runs/STATUS.md docs/agent_runs/DECISIONS.md
git -C "D:\hanoi-rain-lakehouse-public" commit -m "docs(p4h): H2 smoke review (himawari_smoke 81bb7fe3a686 PASS), backfill plan 6 parts; D248"
git -C "D:\hanoi-rain-lakehouse-public" push origin main
```

Commit này chỉ đổi tài liệu, không đổi mã: sid `9a3d4e3b1cb9` và run id `3029cbd7c290` giữ nguyên (`CODE_FILES` không gồm tài liệu). Dispatch backfill có thể làm trước hoặc sau commit này.

### BẢN TỔNG HỢP — P4H H2-S (2026-11-30) — PASS (4 NEEDS_REVIEW không chặn), DỪNG sau duyệt

```
BẢN TỔNG HỢP — P4H H2-S duyệt smoke himawari_smoke 81bb7fe3a686 (train #65, 9 phút 14 s) — PASS — READY FOR BACKFILL: YES
Kiểm khối: CLAUDE.md:126; HEAD fc10d9bd… + index rỗng (đầu/cuối); public sạch, HEAD = origin/main = 73a711ed (H2b); RSS ≤ 0,128 GB
Verify:    26 object; marker 4 = 4 đơn vị (preflight, 2 ngày, final); claim 4 × g001; sha mismatch 0, missing 0, unlisted 0;
           STOP_* 0; done.json layout/crosscheck/latency = true, sid 9a3d4e3b1cb9; github_sha 73a711ed = HEAD công khai
Cách ly:   lake/v1/silver/himawari/ 0 object; lake/v1/bronze/himawari9/ 0 object; runs/himawari_smoke/81bb7fe3a686/ 26 obj
           17,27 MB; lake/v1/ = 20 249 obj / 5,3259 GB (+27 / +17,27 MB so với H2.1 = đúng phần smoke)
Header:    T016 (1100,550) T017 (1100,1100) T026 (1650,550) T027 (1650,1100) ở mọi object, cả 2 band = H0b;
           C13 scale 0,064208984375 offset 69; C08 0,12353515625 / 69; −32768: 0; ngoài [150,350] K: 0
So chéo:   quét 06/12/18 UTC × 2 ngày × C13/C08 = 12; độ dịch tốt nhất (0,0) ở cả 12; p99 tại tốt nhất = p99 tại (0,0):
           C13 0,0634–0,0637 K, C08 0,1169–0,1229 K; max |ΔBT| NOT MEASURED (job chỉ ghi p99/median) → PASS
Latency:   n 2 264; median 13,23; p95 15,26; p99 17,44; max 19,38 phút; > 20 phút 0 %; > 30 phút 0 → PASS;
           available_time tính lại 283/283 lần quét: 0 sai khác (sàn key_time + 20 ràng buộc ở mọi lần quét)
dq:        2024-07-15: liệt kê 141, dùng 141/142, thiếu 0240 1300 1440; 2025-09-30: 142/142, thiếu 0240 1440;
           0 lần quét bị loại; NaN 0 ở cả 19 thống kê; n_valid = n_px (cell 14–20, 3x3 154–171, 5x5 441–464)
Silver:    31 584 = 141×224, 31 808 = 142×224; pixel = hợp 224 khớp H1 (efb7fe3b5dfefcf8); BT trong [150,350];
           frac trong [0,1]; wv_ir −60,3…+5,1 K; quy tắc 50 % chưa kích hoạt.
           Mô tả (không dùng chọn lựa; IMERG Final = ước lượng vệ tinh): 2024-07-15 đỉnh mây lạnh 18:30 UTC = đỉnh mưa
           18:30 UTC, Spearman 0,478; 2025-09-30 frac bão hoà 1,0 từ 00:00 UTC, đỉnh mưa 07:00 UTC, Spearman 0,782
Thời gian: GET 0,137 s (p95 0,188), 2,20 MB/s; 1 132 object / 341 MB mỗi ngày; 3,34 phút/ngày; Actions 9,2 phút
           (ước lượng 12–20); dự phóng 348 ngày ≈ 1 175 phút runner; job đề xuất 5 part → chọn n = 6, cả 6 song song
           (part ≈ 214/214/217/197/197/140 phút); Class A ≈ 10–11/ngày (ước lượng); R2 thêm ≈ 0,65 GB
Latency toàn cục: đơn vị final-sid9a3d4e3b1cb9 của run 3029cbd7c290 (himawari_job.run_final) trên mọi object của
           368 ngày → done.json hoặc STOP_LATENCY.json (exit 5); theo part = giám sát từ marker ngày; H3 Gold phải
           từ chối nếu thiếu done.json/latency_pass hoặc có STOP_LATENCY.json
RUNBOOK:   #2..#7 himawari_backfill / 1/6..6/6 / false / false (run 3029cbd7c290, sid 9a3d4e3b1cb9) — chỉ dispatch
           sau khi #65 đã được hub duyệt; không ràng buộc thứ tự; ≈ 214/214/217/197/197/140 phút
NEEDS_REVIEW: (1) max |ΔBT| không đo; (2) quy tắc 50 %/−32768 chưa gặp dữ liệu thật; (3) chốt Gold H3;
           (4) dự phóng từ 2 ngày mẫu
D-entry:   D248
READY FOR BACKFILL: YES
Git (người dùng, PowerShell): add -- RUNBOOK_CLOUD_TRAINING.md STATUS.md DECISIONS.md; commit "docs(p4h): H2 smoke
           review (himawari_smoke 81bb7fe3a686 PASS), backfill plan 6 parts; D248"; push origin main
```

---

## §H3 — ghi chú tiếp tục (2026-12-02)

Phiên trước (2026-11-30) dừng giữa khối H3 vì hết hạn mức sử dụng. Kiểm khởi đầu lần này (`reports/p4h/h3r_start_checks.txt`): dòng phê duyệt ở dòng 128; HEAD `fc10d9bd…`; index rỗng; cây công khai sạch, HEAD = origin/main = `5352e74e` (commit H2-S đã push, có `73a711ed`); sha `pre_registered` công khai `c991d867…`; `p4h.load_cfg()` chạy được; RAM trống 0,60 GB.

Kiểm kê (chỉ đọc; so với `reports/p4h/h2s_end_checks.txt` và thời điểm sửa tệp):

| Bước | Trạng thái trước khi tiếp tục | Bằng chứng |
|---|---|---|
| H3.0 DECISIONS | CHƯA BẮT ĐẦU | mục cuối là D248; chưa có D249 |
| H3.1 Gold Himawari | PHẦN LỚN XONG (mã) | `src/gold/p4h_him.py` mới; `py_compile` OK; chưa có test |
| H3.2 job | MỘT PHẦN | `src/models/p4h_model.py` (spec, đơn vị, fit, cổng, parity) import được: 142 đơn vị / 90 fit (đầy đủ), 49 / 10 (smoke), hid `bb56e469b579`, RSS 0,088 GB; **chưa có** entry `src/models/p4h_job.py` |
| H3.3 workflow / fetch | CHƯA BẮT ĐẦU | `train.yml`, `fetch_run.py` chỉ có thay đổi H2 |
| H3.4 test | CHƯA BẮT ĐẦU | không có tệp test P4H mới |
| H3.5 run id | MỘT PHẦN | mốc "trước" `reports/p4h/h3_runids_before_{dev,public}.json` (P4FG `2949c17e1723` / `62d8a811ac58` / `0d1494a0c6bd`; himawari `81bb7fe3a686` / `3029cbd7c290`; sid `9a3d4e3b1cb9`); script `reports/p4h/h3_runids.py` |
| H3.6 publish | CHƯA BẮT ĐẦU | cây công khai không có thay đổi H3 |

Tiếp tục từ H3.0, giữ nguyên mã đã viết, không xoá tệp, không đọc R2.

## §H3 — Mã Gold Himawari + job `p4h_smoke` / `p4h` (2026-12-02)

**Kết luận: PASS — mã sẵn sàng; DỪNG sau H3.** Không dispatch, không dữ liệu thật, không đọc R2, không lệnh git ghi. Nhãn là IMERG (ước lượng vệ tinh), không phải trạm đo; đây là dự báo mưa ngắn hạn, không phải xác suất ngập.

### H3.0 Quyết định
- **D249**: hub duyệt H2-S (READY FOR BACKFILL YES, n = 6, chấp nhận 4 NEEDS_REVIEW, không chạy lại smoke). Người dùng dispatch `himawari_backfill` 1/6..6/6 lúc khoảng 22:45 +07:00 ngày 2026-11-30.
- **D250**: các quyết định riêng của agent trong H3, tóm tắt ở các mục dưới.

### H3.1 Bảng phụ Gold Himawari — `src/gold/p4h_him.py`
- **Khoá:** đúng các dòng B0 `(pixel_id, t0, lead_min)` của phân vùng Gold `table_v2` gid `a4a6329bcf13` cho từng tháng. Khoá lấy từ Gold, không lấy từ Silver. Đặc trưng chỉ phụ thuộc `(pixel_id, t0)`.
- **pt = t0 + 10 phút** theo `pre_registered.data.prediction_time` (`configs/model_v2.yaml:13` `frames.issue_offset_min`). Mã còn kiểm cột `prediction_time` của Gold trên mọi dòng (`assert_pt`).
- **Quét dùng tại pt:** quét đủ 8/8 object (`n_objects == 8`) mới nhất, với available_time ≤ pt và key_time ≥ pt − 60 phút (biên 60 phút được tính là hợp lệ). Không có quét nào thoả → mọi đặc trưng Himawari là NaN.
- **Đặc trưng (27):**
  - H-a: 15 thống kê Silver đổi tên thành `him_<stat>`, cộng `him_age_min`.
  - H-b (7): giá trị của quét đang dùng trừ giá trị của quét trước đó.
  - H-c (4): `him_b08_mean`, `him_wv_ir_max`, `him_wv_ir_min`, `him_wv_ir_max_n3x3`.
  - Tên và thứ tự đúng như `pre_registered`.
- **Luật H-b:** quét trước đó được chọn theo hai bước.
  1. Lấy quét có key gần t_scan − Δ nhất trong cửa sổ ±5 phút (tính cả biên; nếu hoà thì lấy key sớm hơn).
  2. Chỉ dùng quét đó khi available_time ≤ pt. Nếu nó lên R2 muộn thì giá trị là NaN; không thay bằng quét khác.
- **Sự cố:** pt rơi vào ngày UTC 2025-10-12..31 → toàn bộ NaN.
- **Cột kiểm tra** (không bao giờ là đặc trưng): `him_scan_key_time`, `him_scan_avail`, `him_prev_avail_max`.
- **Dữ liệu Silver đọc:** các ngày của tháng cộng thêm ngày UTC liền trước.
- **G2 cho từng tháng** (mọi số phải bằng 0):
  - số dòng có `him_scan_avail > pt` hoặc `him_prev_avail_max > pt`;
  - khoá trùng;
  - chênh lệch số dòng so với B0;
  - key nằm ngoài lookback;
  - dòng có đặc trưng nhưng không có quét.

  NaN share được ghi cho từng đặc trưng. Có vi phạm → ghi `STOP_G2-YYYY-MM.json` và không ghi gì vào Gold.
- **hid** = sha256({sid, PREREG_SHA_P4H, gid, `p4h-him-1`}) + mã `src/gold/p4h_him.py` → **`bb56e469b579`**.
  - Đường dẫn: `lake/v1/gold/met_training/table_v4_him/hid=<hid>/month=YYYY-MM/{part.parquet, meta.json}`, put-if-absent.
  - `meta.json` gồm: rows, b0_rows, g2_violations, violations, nan_share, sid.
- **Cổng backfill:** từ chối (exit 2 ở job; RuntimeError ở đơn vị) nếu:
  - thiếu `lake/v1/runs/himawari_backfill/3029cbd7c290/done.json`;
  - `latency_pass` ≠ true;
  - sid ≠ `9a3d4e3b1cb9`;
  - có bất kỳ tệp `STOP_*` nào;
  - thiếu `dq.json` của một trong 348 ngày hoạt động (2024-05-01..10-31, 2025-05-01..10-11).

### H3.2 Job
**Module:**
- `src/models/p4h_model.py`: đơn vị, fit, cổng, parity, ước lượng.
- `src/models/p4h_job.py`: entry riêng. Không sửa `cloud_train.py`, `p4fg.py` hay `p4fg_gates.py`.

**Cấu hình:** `p4fg.load_cfg` (kiểm hash D214 và D189), với `cfg["p4h"] = p4h.load_cfg()` (kiểm hash D244). Smoke dùng đúng khối `smoke` của `configs/model_p4fg.yaml` (dòng 176–192): ngày smoke P4FG, fold 2025, F30, ngưỡng 2,5 / 7,6.

**Loader:** gọi `p4fg.load` cho 99 cột B0 (Gold, NWP `e72f7fd94ad0`, ring), rồi LEFT-join bảng phụ theo `(pixel_id, t0)` với `lead_min` = khung. Số dòng phải giữ nguyên và mọi dòng phải tìm được khoá; nếu không thì RuntimeError.

**Danh sách đặc trưng:**

| Spec | Số cột |
|---|---|
| B0 | 99 |
| B0+H-a | 115 |
| hiện tại + H-b | 106 / 122 |
| hiện tại + H-c | 103 / 110 / 119 / 126 |
| H-all | 126 |

**Fit:** gọi nguyên `p4fg.run_fit` (cv_fit, inner OOF, refit, Platt, cut, w = None) và `p4fg_gates.pooled` (luật 7,6 nested). Context `patched()` chỉ thay danh sách đặc trưng, loader và thư mục ra, rồi khôi phục khi thoát (test kiểm việc khôi phục). Cách ly oracle: `assert_no_oracle` của P4FG; không spec P4H nào có cột `oracle_`.

**Đơn vị và cổng** (đầy đủ 142 đơn vị / 90 fit; smoke 49 / 10):

| Stage | Đơn vị |
|---|---|
| 0 | `preflight` (R2 ≤ 10 GB, cổng backfill, tập pixel), `parity` |
| 1 | `feat-*`, `nwp-*` (12 + 12, chỉ dùng lại), `him-*` (12) |
| 2 | `g2` |
| 3 | `base-*` (6), fit `b15x500`, `ha`, `habc` (18 mỗi spec) |
| 4 | `sel-a` |
| 5 | `sb` (18): giải theo `sel-a` thành `hb` hoặc `hab` |
| 6 | `sel-b` |
| 7 | `sc` (18): `hc` / `hac` / `hbc`; nếu là `habc` thì alias sang fit H-all |
| 8 | `sel-c` → `selection_chain.json` |
| 9 | `cmp`, `fss` |
| 10 | `figs` |
| 11 | `compare-done` → `SELECTION.json`, `COMPARE_DONE.json` (do part thắng ghi) |

- **Cổng chọn:** dùng đúng `accept_all` của `pre_registered.selection` (bằng P4G.5, có test kiểm), qua `p4fg_gates.accept_step`. Chỉ tính dòng `eval` (IMERG Final); 2025-10 không bao giờ được dùng. Mô hình hiện tại chỉ đổi khi một bước được chấp nhận.
- **Cổng báo cáo:**
  - v1 (B) và persistence lấy lại từ run nguồn `b78c32e05627` (fit JSON và OOF, sha256 ghi lại); không fit lại.
  - Run đầy đủ còn so dòng base với run nguồn; khác → `STOP_BASE`.
  - Shadow gate D189 cho `model_p4h` so với v1 (B).
  - CSI / POD / FSS ở 7,6 cho từng bước.
  - Khoảng cách tới oracle cho từng bước, tính từ `oracle_b.csv` của run nguồn (không fit lại oracle).
  - 2 hình.
  - `b0_reproduction` (chỉ báo cáo).
- **Chờ có giới hạn:**
  - Tối đa 150 phút cho nhóm cổng mở, và tối đa 150 phút cho từng cổng sel-a, sel-b, sel-c.
  - Tối đa 5 phút cho các cổng đóng.
  - Không bắt đầu đơn vị mới sau 320 phút; timeout job 350 phút.
- **Drill:** chạy trên `sel-a`, chỉ trong smoke.
- **Tiền tố ghi R2:** đúng `runs/p4h_smoke/`, `runs/p4h/` và `gold/met_training/table_v4_him/` (có test kiểm).

**Parity:** đơn vị `parity` (stage 0) chạy ở cả smoke và run đầy đủ, trước mọi Gold và fit.
- Cấu hình hiệu lực là của run đầy đủ (`load_cfg(smoke=False)`), lấy qua đúng đường mã. Ví dụ: `PE.lgb_params | hp`, `spec_features(b15x500)`, `PD.pixel_sets`, mã nguồn của `run_fit` / `cv_fit` / `pooled`.
- Tham chiếu là 18 fit JSON `fit-b15x500-*` và `g2/pixels.json` của `b78c32e05627`, cộng với giá trị đăng ký trước.
- Kết quả ghi vào `parity_check.json`. Dưới 35/35 → ghi `STOP_PARITY.json` và job lỗi.
- `p4h` từ chối chạy nếu không có `runs/p4h_smoke/<run id của cùng mã>/SMOKE_OK.json` với parity 35/35, drill ok, verify R2 ok và `code_sha` bằng nhau. Smoke chỉ ghi tệp này khi cả ba điều kiện đạt.

### H3.3 Workflow / fetch
- `train.yml`:
  - thêm lựa chọn `p4h_smoke` và `p4h`, kèm bước riêng `P4H model` và `P4H step summary` (dòng `OUTCOME` cũ giữ nguyên);
  - bước test chạy `test_p4h_gold`, `test_p4h_job`, `test_p4h_fit_synthetic`, `test_p4fg_rules`, `test_p4fg_job`;
  - bước `Train` / `Step summary` bỏ qua các job `p4h*`.
- `fetch_run.py`: thêm `P4H_JOBS` (danh sách viết thẳng, không import LightGBM). Hai job này chỉ mirror vào `reports/p4h/cloud/<job>/<run>/`, không cài mô hình.

### H3.4 Test (tổng hợp, từng tệp, `ram_wait` trước mỗi lần chạy)

| Tệp | Dev | Public |
|---|---|---|
| `tests/test_p4h_gold.py` (mới) | 8 passed, 29 s, RSS 0,102 GB | 8 passed, 16 s |
| `tests/test_p4h_job.py` (mới) | 12 passed, 12 s, 0,109 GB | 12 passed, 9 s |
| `tests/test_p4h_fit_synthetic.py` (mới, E2E: smoke → SMOKE_OK → p4h 2 part) | 1 passed, 209 s, 0,326 GB | 1 passed, 181 s, 0,347 GB |
| test_cloud_train / himawari_job / himawari_isatss / himawari_hsd | 28 / 14 / 11 / 10 passed | 28 / 14 / – / – |
| test_p4b_job / p4b_race / p4d_job / p4e_figs / p4fg_job / p4fg_rules | 26 / 17 / 28 / 4 / 16 / 18 passed | p4fg_job 16 |

- Bằng chứng: `reports/p4h/h3_test_{dev,public}_*.json`.
- Không lần nào RSS vượt 0,4 GB.
- `test_p4h_job.py` lần chạy đầu: 2 failed, đều do mã/test, không do dữ liệu. Thứ nhất, `C.log` nhận trùng tham số `reason` trong nhánh từ chối của `p4h` (đã sửa trong `p4h_job.py`). Thứ hai, regex của test parity: một fit nguồn bị đột biến làm 14 mục lgb cùng MISMATCH (21/35, đúng thiết kế), nên test đã được nới regex.

**Phạm vi phủ của test:**
- cổng backfill: 6 cách từ chối;
- luật quét: lookback 60, quét thiếu object, availability, `age`;
- cửa sổ H-b ±5 (gồm biên và trường hợp hoà) và quét trước lên muộn → NaN;
- sự cố → NaN;
- G2: vi phạm, trùng khoá, số dòng;
- hid đổi theo từng đầu vào;
- join giữ đúng số dòng và thứ tự;
- tên và thứ tự đặc trưng;
- chuỗi chọn: biên `accept_all`, hiện tại chỉ đổi khi chấp nhận, alias H-all;
- guard đăng ký trước;
- tiền tố R2;
- parity: 35/35 trên cấu hình thật; cấu hình đột biến → MISMATCH và `STOP_PARITY.json`;
- `p4h` từ chối khi không có smoke, khi smoke là của mã khác, hoặc khi parity 34/35;
- ước lượng, workflow, fetch_run, tính độc lập của run id backfill.

### H3.5 Run id (`reports/p4h/h3_runids_{before,after}_{dev,public}.json`)
- Không đổi: P4FG `2949c17e1723` / `62d8a811ac58` / `0d1494a0c6bd`; himawari `81bb7fe3a686` / `3029cbd7c290`; sid `9a3d4e3b1cb9`. Kết quả giống nhau trên dev và public.
- Mới: **`p4h_smoke` `b5d126d3aaf1`**, **`p4h` `fb99382c321a`**, hid `bb56e469b579`.

### H3.6 Publish
- `reports/p4h/h3_publish_paths.txt`: 11 tệp.
- Quét bí mật / PII: 0 hit (`h3_publish_scan.json`).
- Sync: dry run (6 added, 5 changed) → copy → dry run (11 unchanged).
- Trạng thái công khai: đúng 11 tệp (`h3_public_status_after.txt`). Ba tài liệu H2-S đã được push từ trước (HEAD `5352e74e`).
- Thêm vào RUNBOOK §P4H: các dòng #8–#10.

### Hạn chế / NEEDS_REVIEW
1. Ước lượng phút là ước lượng (1,86 phút/fit theo P4FG × số đặc trưng / 99). Số thực tế sẽ so sau khi chạy.
2. Trong E2E, cổng parity được thay bằng stub, vì cấu hình tổng hợp cố ý khác cấu hình đăng ký trước. Parity thật được kiểm trong `test_p4h_job.py` trên cấu hình thật, với 18 fit nguồn dựng lại từ giá trị đăng ký trước. Fit JSON thật của `b78c32e05627` chỉ được đọc trên cloud.
3. Smoke ghi Gold vào tiền tố chính `table_v4_him` cho 4 tháng chạm (cùng hid, put-if-absent, như D217).

```
BẢN TỔNG HỢP §H3 (P4H, 2026-12-02) — PASS, DỪNG
Tiếp tục:  phiên 11-30 dừng giữa khối; trước khi tiếp tục: p4h_him.py XONG, p4h_model.py MỘT PHẦN (thiếu entry),
           H3.0/H3.3/H3.4/H3.6 CHƯA BẮT ĐẦU, H3.5 có mốc "trước"
D-entry:   D249 (hub/người dùng), D250 (agent)
Module:    src/gold/p4h_him.py, src/models/p4h_model.py, src/models/p4h_job.py; sửa fetch_run.py, train.yml
Gold:      khoá Gold B0 (pixel_id,t0,lead_min); pt = t0+10 (model_v2.yaml:13); quét 8/8 mới nhất avail ≤ pt, key ≥ pt−60;
           H-b: gần nhất trong ±5 rồi mới kiểm avail ≤ pt (muộn → NaN); sự cố 10-12..31 NaN; audit 3 cột;
           G2 = 0 + trùng + số dòng; hid bb56e469b579; table_v4_him/hid=/month=YYYY-MM/, put-if-absent
Job:       142 đơn vị / 90 fit (54 + 18 + 18); sel-a → sb → sel-b → sc → sel-c; cmp/fss/figs/compare-done;
           chờ ≤ 150 phút mỗi cổng mở/chọn, 5 phút cổng đóng, 320 phút/part
Parity:    đơn vị stage 0 (smoke + đầy đủ), 35 mục vs 18 fit JSON + pixels.json của b78c32e05627 + pre_registered;
           STOP_PARITY; p4h cần SMOKE_OK.json (parity 35/35, drill, verify R2, code_sha)
Test:      p4h_gold 8, p4h_job 12, p4h_fit_synthetic 1; 10 tệp cũ 172; public: 3 mới + 3 cũ — PASS; RSS ≤ 0,347 GB
Run id:    P4FG 2949c17e1723/62d8a811ac58/0d1494a0c6bd, himawari 81bb7fe3a686/3029cbd7c290 KHÔNG ĐỔI;
           p4h_smoke b5d126d3aaf1, p4h fb99382c321a
Ước lượng: smoke 1/1 ≈ 69 phút; p4h n = 2 ≈ 189 / 150 phút (tổng ≈ 339)
Publish:   11 tệp, quét 0 hit, sync dry→copy→dry (11 unchanged); public status = đúng 11 tệp; HEAD 5352e74e
Git (người dùng, PowerShell):
  git -C "D:\hanoi-rain-lakehouse-public" add -- src/gold/p4h_him.py src/models/p4h_model.py src/models/p4h_job.py src/models/fetch_run.py tests/test_p4h_gold.py tests/test_p4h_job.py tests/test_p4h_fit_synthetic.py .github/workflows/train.yml docs/agent_runs/RUNBOOK_CLOUD_TRAINING.md docs/agent_runs/DECISIONS.md docs/agent_runs/STATUS.md
  git -C "D:\hanoi-rain-lakehouse-public" commit -m "feat(p4h): H3 Himawari Gold side table (table_v4_him) + jobs p4h_smoke/p4h, parity 35 items, synthetic tests; D249-D250"
  git -C "D:\hanoi-rain-lakehouse-public" push origin main
RUNBOOK:   #8 p4h_smoke 1/1 race_drill=true (chỉ sau done.json backfill 3029cbd7c290 VÀ hub duyệt backfill);
           #9–#10 p4h 1/2, 2/2 (chỉ sau khi smoke được duyệt)
```

---

## §BR — Duyệt backfill `himawari_backfill` run `3029cbd7c290`, sid `9a3d4e3b1cb9` (GitHub `train` #66–#71) (2026-12-02) — **CHỈ SỰ KIỆN: luật latency đăng ký trước đã kích hoạt (STOP_LATENCY); KHÔNG quyết định, DỪNG sau duyệt**

Phạm vi: chỉ thu thập sự kiện. Không quyết định, không sửa mã, không ghi R2, không truy cập NOAA, không sync, không lệnh git ghi. Phê duyệt §8: "Approved for P4H backfill review (user, 2026-12-02)" (CLAUDE.md:130). Lưu ý: rainfall truth của dự án vẫn là IMERG (ước lượng vệ tinh); mục này chỉ nói về dữ liệu Himawari đầu vào, không phải dự báo ngập.

### BR.0 Kiểm tra khởi đầu / kết thúc

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Dòng phê duyệt | `grep -n "Approved for P4H backfill review (user, 2026-12-02)" CLAUDE.md` | dòng 130 — PASS |
| Baseline D233 (đầu) | `git rev-parse HEAD`; `git diff --cached --name-only \| wc -l` | `fc10d9bdeea7d09ff99b97e552ab415b86d7cbc1`; 0 — PASS |
| Baseline D233 (cuối) | như trên | xem `reports/p4h/br_end_checks.txt` — PASS |
| RAM / RSS | `scripts/p4fg/ram_wait.py` trước mọi lệnh Python; RSS gate 0,4 GB (`src/models/rss_gate.py`) | RAM trống 0,58–0,77 GB; RSS đỉnh: verify 0,063, thu thập 0,168 (working set 0,205), phân tích 0,176, NaN-giờ 0,135, list 0,063 GB |
| Đọc Silver / manifest | `reports/p4h/br_collect.py` | từng ngày một (dq.json → manifest.parquet → part.parquet), 1 064 GET, 423 s |

Sai lệch quy trình: lệnh ghi STATUS đầu tiên dùng `python` hệ thống trong một heredoc ghép và bị treo; đã dừng (TaskStop) trước khi ghi gì (STATUS kiểm lại không đổi), rồi ghi bằng công cụ Edit. Không có tác động dữ liệu.

Script (đặt trong `reports/p4h/` như D240-3): `br1_parts.py` (ánh xạ part, chỉ mirror cục bộ), `br_collect.py` (đọc R2 chỉ-đọc), `br_analyze.py` (BR2–BR5, tái dùng `choose_scans` / `earlier_scan` của `src/gold/p4h_him.py` qua import, không sửa), `br5_nan_hours.py`, `br6_r2_list.py` (chỉ list), `br_tables.py`. Đầu ra: `br1_fetch_verify.txt`, `br1_parts.json`, `br_days.json`, `br_objects_used.parquet`, `br_objects_all_counts.json`, `br_scans.parquet`, `br_review.json`, `br5_nan_hours.json`, `br6_r2_list.json`, `br_tables.md`; mirror `reports/p4h/cloud/himawari_backfill/3029cbd7c290/`.

### BR1 Verify

Lệnh: `ram_wait.py && python scripts/p4fg/fetch_gated.py --job himawari_backfill --run-id 3029cbd7c290 --verify` → `reports/p4h/br1_fetch_verify.txt`.

| Mục | Giá trị |
|---|---|
| Object | 1 113 (21 721 217 B) mirror vào `reports/p4h/cloud/himawari_backfill/3029cbd7c290/` |
| verify | `ok: true`; sha mismatch 0, missing 0, unlisted 0 |
| Marker | **369** = 368 đơn vị ngày (đếm: 2024-05-01..10-31 = 184, 2025-05-01..10-31 = 184) + `final-sid9a3d4e3b1cb9` |
| Claim | 369, **tất cả `g001`**; không có claim bị thay thế, không có scratch attempt |
| Đầu ra | 372 = 368 tệp ngày + 4 tệp `final/` (latency, timing, dq_overview, summary) |
| `summary.json` | có |
| `done.json` | **KHÔNG có** |
| `parts.json` | `parts: 6`, ghi 2026-11-30T15:44:51Z |
| Tệp STOP | **1: `STOP_LATENCY.json`** (không có STOP_HTTP / STOP_LAYOUT / STOP_DAYCONFLICT) |
| github_sha (mọi claim / marker) | `5352e74ed7fd185edbb708fd0d2986d294b17d90` |
| Marker `final` | 2026-11-30T19:59:19Z, github_run_id 46453771122 (= part 5/6) |

Nội dung đầy đủ của `STOP_LATENCY.json`:

```json
{
 "any_max_min": 30.0,
 "max_min": 376.567,
 "n_gt20": 3432,
 "n_gt30": 1715,
 "n_used_objects": 393376,
 "p99_min": 19.15,
 "pass": false,
 "rule": "STOP before Gold if > 1 % of used objects have latency > 20 min or any object > 30 min",
 "share_gt20": 0.008724,
 "share_max": 0.01
}
```

Ánh xạ part (bảng T1 dưới đây): part lấy từ hậu tố `-p<i>of6` của attempt trong claim; mỗi part có đúng một github_run_id; tập ngày của mỗi part khớp `himawari_job.part_days(…, i, 6)` (6/6 khớp). Số GitHub #66–#71 **không lưu trong R2**: suy ra bằng thứ tự tăng dần của github_run_id (đơn điệu theo thứ tự dispatch); kết quả khớp với thông tin người dùng (#70 = part 5/6 chạy `final`, exit 5). "Phút" = từ claim đầu tiên đến marker cuối cùng của part (không gồm thời gian setup runner). Exit code không lưu trong R2: part 5/6 = 5 (người dùng báo; `himawari_job.py:314-317` trả 5 khi `STOP_LATENCY.json` tồn tại lúc kết thúc); 5 part còn lại kết thúc trước marker `final` nên theo mã trả 0 — **suy ra, chưa đối chiếu với giao diện GitHub**. Lỗi HTTP: 0 ở mọi part; 0 ngày được "adopt".

### T1 Part

| Part | GitHub (suy ra) | github_run_id | Ngày | Từ | Đến | Phút (claim đầu → marker cuối) | Σ phút ngày | object > 20 | max (phút) | lỗi HTTP | `final` | Exit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1/6 | #66 | 46453637001 | 61 | 2024-05-01 | 2024-06-30 | 185,6 | 182,5 | 1426 | 194,97 | 0 | không | 0 (suy ra: kết thúc trước marker `final`) |
| 2/6 | #67 | 46453673098 | 61 | 2024-07-01 | 2024-08-30 | 159,5 | 156,0 | 203 | 107,35 | 0 | không | 0 (suy ra: kết thúc trước marker `final`) |
| 3/6 | #68 | 46453702311 | 62 | 2024-08-31 | 2024-10-31 | 161,3 | 157,3 | 1012 | 376,57 | 0 | không | 0 (suy ra: kết thúc trước marker `final`) |
| 4/6 | #69 | 46453737896 | 61 | 2025-05-01 | 2025-06-30 | 240,4 | 237,4 | 121 | 32,40 | 0 | không | 0 (suy ra: kết thúc trước marker `final`) |
| 5/6 | #70 | 46453771122 | 61 | 2025-07-01 | 2025-08-30 | 253,8 | 248,0 | 438 | 138,67 | 0 | có | 5 (đã báo) |
| 6/6 | #71 | 46453795480 | 62 | 2025-08-31 | 2025-10-31 | 125,9 | 120,5 | 232 | 124,32 | 0 | không | 0 (suy ra: kết thúc trước marker `final`) |


### BR2 Latency toàn cục (luật đăng ký trước: DỪNG nếu > 1 % object dùng có latency > 20 phút HOẶC có object > 30 phút)

Latency = LastModified S3 − key_time của lần quét, chỉ object `used = true`. Ba nguồn độc lập cho cùng kết quả: `final/latency.json` của run; tính lại từ 348 manifest ngày (`br_objects_used.parquet`); tính lại từ 368 tệp ngày của run (`latencies`). Hai tập tính lại là **cùng một multiset** (393 376 giá trị, khớp ≤ 1e-4 phút).

| Thống kê | `final/latency.json` | Tính lại (manifest) |
|---|---|---|
| n object dùng | 393 376 | 393 376 |
| min / median | — | 10,65 / 13,25 phút |
| p95 | — | 15,08 |
| p99 | 19,15 | 19,15 |
| p99,9 | — | 129,63 |
| max | 376,567 | 376,567 |
| n > 20 (tỉ lệ) | 3 432 (0,8724 %) | 3 432 (0,8724 %) |
| n > 30 (tỉ lệ) | 1 715 | 1 715 (0,436 %) |
| n > 60 | — | 743 |
| n > 120 | — | 429 |

So với luật: vế (a) tỉ lệ > 20 phút = 0,8724 % ≤ 1 % → **không** kích hoạt; vế (b) có 1 715 object > 30 phút (max 376,6) → **kích hoạt**. Luật dừng vì vế (b).

Kiểm tra phụ: available_time tính lại từ manifest (max(key + 20, LastModified muộn nhất của 8 object)) so với cột `available_time` của Silver: 49 172 / 49 172 lần quét khớp, 0 sai khác; mỗi lần quét đúng 224 dòng, 1 giá trị available_time.

**Phân bố / cụm:**
- 104 / 348 ngày hoạt động có ít nhất một object > 20 phút; **30 ngày** có object > 30 phút.
- Tập trung theo ngày: ngày nhiều nhất chứa 14,0 % số object > 30 phút; 5 ngày đầu 47,3 %; **10 ngày đầu 74,8 %** (với > 20 phút: 10 ngày đầu 48,6 %).
- Theo năm: 2024 có 1 489 object > 30 (2 641 > 20 trên 207 840 = 1,27 %); 2025 có 226 object > 30 (791 > 20 trên 185 536 = 0,43 %). Theo tháng (bảng T3): 2024-05 chiếm 749 / 1 715 object > 30; 2024-10: 438; 2024-07 và 2025-05: 0.
- Theo lần quét: 546 / 49 172 lần quét có object > 20 phút, **236** có object > 30 phút; trong 236 lần quét đó, 201 có cả 8/8 object > 30 phút (35 lần quét còn lại: 4 object trễ ở 13 lần quét, 2 object ở 17, 6 object ở 2, 7 object ở 1, 1 object ở 2) → độ trễ chủ yếu ở mức cả lần quét.
- Theo kênh / tile: đều (C08 827 / C13 888 object > 30; T016 426, T017 426, T026 433, T027 430).
- Theo giờ UTC của key_time: object > 30 phút xuất hiện ở cả 24 giờ (ít nhất 8 lúc 09h, nhiều nhất 138 lúc 19h); không tập trung vào một giờ cố định.
- Đợt liên tiếp (lần quét > 30 phút cách nhau ≤ 20 phút): 38 đợt; 13 đợt chỉ 1 lần quét; đợt lớn nhất 45 lần quét **2024-10-12 19:00 → 2024-10-13 02:20 UTC** (max 376,6 phút), ngay sau khoảng trống 96 ô 02:50–18:50 UTC ngày 2024-10-12 (BR5); kế tiếp 2024-05-14 10:20–14:10 (24 lần quét, max 109,1), 2024-05-10 14:30–17:20 (17, max 187,6), 2024-05-30 15:10–17:40 (16, max 176,2), 2024-05-11 18:00–20:20 (15, max 60,0).

Top 10 ngày theo số object > 30 phút:

| # | Ngày | n > 30 | n > 20 | max (phút) |
|---|---|---|---|---|
| 1 | 2024-10-12 | 240 | 240 | 376,57 |
| 2 | 2024-05-14 | 188 | 270 | 109,07 |
| 3 | 2024-05-10 | 135 | 144 | 187,57 |
| 4 | 2024-05-30 | 128 | 140 | 176,23 |
| 5 | 2024-05-11 | 120 | 156 | 59,98 |
| 6 | 2024-10-13 | 116 | 128 | 328,60 |
| 7 | 2024-05-21 | 104 | 164 | 54,35 |
| 8 | 2024-06-20 | 89 | 120 | 98,40 |
| 9 | 2025-08-28 | 88 | 112 | 138,67 |
| 10 | 2024-10-20 | 74 | 136 | 47,82 |

Bảng theo ngày (mọi ngày có object > 20 phút) và theo tháng: T2, T3 dưới đây.

### T2 Theo ngày có object > 20 phút

| Ngày | n | n > 20 | n > 30 | n > 60 | max (phút) |
|---|---|---|---|---|---|
| 2024-05-10 | 1136 | 144 | 135 | 96 | 187,57 |
| 2024-05-11 | 1136 | 156 | 120 | 0 | 59,98 |
| 2024-05-13 | 1136 | 6 | 0 | 0 | 21,13 |
| 2024-05-14 | 1136 | 270 | 188 | 55 | 109,07 |
| 2024-05-15 | 1136 | 26 | 0 | 0 | 24,93 |
| 2024-05-16 | 1136 | 52 | 0 | 0 | 26,88 |
| 2024-05-20 | 1128 | 16 | 8 | 0 | 35,70 |
| 2024-05-21 | 1136 | 164 | 104 | 0 | 54,35 |
| 2024-05-27 | 1136 | 28 | 0 | 0 | 27,53 |
| 2024-05-28 | 1136 | 102 | 66 | 32 | 194,97 |
| 2024-05-29 | 1136 | 15 | 0 | 0 | 28,48 |
| 2024-05-30 | 1136 | 140 | 128 | 104 | 176,23 |
| 2024-06-01 | 1136 | 29 | 16 | 0 | 39,23 |
| 2024-06-06 | 1120 | 32 | 16 | 0 | 40,60 |
| 2024-06-13 | 1136 | 52 | 36 | 0 | 47,15 |
| 2024-06-16 | 1136 | 10 | 0 | 0 | 27,70 |
| 2024-06-18 | 1136 | 38 | 12 | 2 | 63,63 |
| 2024-06-20 | 1128 | 120 | 89 | 42 | 98,40 |
| 2024-06-22 | 1128 | 26 | 0 | 0 | 24,25 |
| 2024-07-06 | 1136 | 12 | 0 | 0 | 21,38 |
| 2024-07-08 | 1136 | 4 | 0 | 0 | 24,13 |
| 2024-07-10 | 1136 | 13 | 0 | 0 | 22,05 |
| 2024-07-16 | 1136 | 5 | 0 | 0 | 20,80 |
| 2024-07-18 | 1128 | 4 | 0 | 0 | 21,02 |
| 2024-07-20 | 1136 | 12 | 0 | 0 | 25,28 |
| 2024-07-21 | 1136 | 36 | 0 | 0 | 27,95 |
| 2024-07-22 | 1128 | 24 | 0 | 0 | 25,23 |
| 2024-07-23 | 1136 | 8 | 0 | 0 | 24,70 |
| 2024-08-07 | 1128 | 9 | 0 | 0 | 20,50 |
| 2024-08-11 | 1136 | 2 | 0 | 0 | 20,35 |
| 2024-08-15 | 1128 | 2 | 0 | 0 | 21,88 |
| 2024-08-21 | 1136 | 72 | 56 | 24 | 107,35 |
| 2024-09-01 | 1136 | 52 | 2 | 0 | 30,53 |
| 2024-09-08 | 1136 | 41 | 0 | 0 | 23,90 |
| 2024-09-09 | 1128 | 98 | 1 | 0 | 30,05 |
| 2024-09-25 | 1136 | 44 | 6 | 0 | 30,38 |
| 2024-09-26 | 1128 | 108 | 68 | 0 | 52,43 |
| 2024-09-29 | 1136 | 8 | 0 | 0 | 23,52 |
| 2024-10-05 | 1136 | 15 | 0 | 0 | 26,75 |
| 2024-10-06 | 1136 | 110 | 8 | 0 | 56,97 |
| 2024-10-08 | 1136 | 2 | 0 | 0 | 21,87 |
| 2024-10-10 | 1128 | 16 | 0 | 0 | 26,55 |
| 2024-10-12 | 368 | 240 | 240 | 240 | 376,57 |
| 2024-10-13 | 1136 | 128 | 116 | 36 | 328,60 |
| 2024-10-15 | 1136 | 1 | 0 | 0 | 20,02 |
| 2024-10-20 | 1136 | 136 | 74 | 0 | 47,82 |
| 2024-10-22 | 1128 | 4 | 0 | 0 | 20,57 |
| 2024-10-29 | 1136 | 8 | 0 | 0 | 24,28 |
| 2024-10-31 | 1136 | 1 | 0 | 0 | 20,07 |
| 2025-05-15 | 1136 | 2 | 0 | 0 | 20,32 |
| 2025-05-25 | 1136 | 8 | 0 | 0 | 21,53 |
| 2025-06-11 | 1136 | 4 | 0 | 0 | 21,35 |
| 2025-06-12 | 1136 | 4 | 0 | 0 | 21,95 |
| 2025-06-13 | 1136 | 5 | 0 | 0 | 22,80 |
| 2025-06-15 | 1136 | 1 | 0 | 0 | 20,03 |
| 2025-06-16 | 1136 | 10 | 0 | 0 | 23,22 |
| 2025-06-17 | 1136 | 24 | 2 | 0 | 32,40 |
| 2025-06-19 | 1128 | 2 | 0 | 0 | 24,48 |
| 2025-06-20 | 1128 | 4 | 0 | 0 | 21,55 |
| 2025-06-23 | 1136 | 12 | 0 | 0 | 24,52 |
| 2025-06-24 | 1136 | 4 | 0 | 0 | 20,78 |
| 2025-06-25 | 1136 | 6 | 0 | 0 | 24,00 |
| 2025-06-26 | 1136 | 6 | 0 | 0 | 25,85 |
| 2025-06-27 | 1136 | 9 | 0 | 0 | 21,48 |
| 2025-06-28 | 1136 | 2 | 0 | 0 | 20,90 |
| 2025-06-29 | 1136 | 6 | 0 | 0 | 23,88 |
| 2025-06-30 | 1136 | 12 | 0 | 0 | 23,77 |
| 2025-07-02 | 1136 | 9 | 0 | 0 | 21,92 |
| 2025-07-03 | 1120 | 7 | 0 | 0 | 25,67 |
| 2025-07-06 | 1136 | 4 | 0 | 0 | 21,60 |
| 2025-07-07 | 1128 | 9 | 0 | 0 | 25,57 |
| 2025-07-08 | 1136 | 32 | 14 | 0 | 39,62 |
| 2025-07-09 | 1136 | 4 | 0 | 0 | 21,83 |
| 2025-07-10 | 1136 | 6 | 0 | 0 | 22,08 |
| 2025-07-11 | 1136 | 4 | 0 | 0 | 23,45 |
| 2025-07-12 | 1136 | 8 | 0 | 0 | 21,83 |
| 2025-07-13 | 1136 | 2 | 0 | 0 | 21,68 |
| 2025-07-14 | 1128 | 169 | 16 | 0 | 55,47 |
| 2025-07-15 | 1136 | 44 | 2 | 0 | 38,50 |
| 2025-07-25 | 1136 | 2 | 0 | 0 | 23,02 |
| 2025-08-03 | 1136 | 10 | 0 | 0 | 28,47 |
| 2025-08-04 | 1136 | 12 | 0 | 0 | 24,40 |
| 2025-08-12 | 1136 | 4 | 0 | 0 | 23,88 |
| 2025-08-28 | 1120 | 112 | 88 | 64 | 138,67 |
| 2025-08-31 | 1136 | 2 | 0 | 0 | 20,95 |
| 2025-09-03 | 1136 | 34 | 16 | 0 | 49,52 |
| 2025-09-04 | 1136 | 2 | 0 | 0 | 20,28 |
| 2025-09-05 | 1136 | 2 | 0 | 0 | 20,40 |
| 2025-09-06 | 1136 | 2 | 0 | 0 | 21,70 |
| 2025-09-07 | 1128 | 6 | 0 | 0 | 21,87 |
| 2025-09-08 | 1128 | 6 | 0 | 0 | 25,58 |
| 2025-09-09 | 1136 | 4 | 0 | 0 | 26,87 |
| 2025-09-12 | 1128 | 8 | 0 | 0 | 25,68 |
| 2025-09-24 | 1136 | 40 | 40 | 40 | 124,32 |
| 2025-09-25 | 1128 | 48 | 40 | 8 | 67,27 |
| 2025-09-27 | 1136 | 16 | 0 | 0 | 24,30 |
| 2025-09-29 | 1136 | 4 | 0 | 0 | 22,85 |
| 2025-10-01 | 1136 | 10 | 0 | 0 | 22,63 |
| 2025-10-02 | 1136 | 8 | 0 | 0 | 21,00 |
| 2025-10-03 | 1136 | 2 | 0 | 0 | 21,05 |
| 2025-10-04 | 1136 | 4 | 0 | 0 | 23,27 |
| 2025-10-05 | 1136 | 8 | 0 | 0 | 22,83 |
| 2025-10-07 | 1128 | 8 | 0 | 0 | 26,35 |
| 2025-10-08 | 1136 | 18 | 8 | 0 | 32,72 |

### T3 Theo tháng (latency object dùng)

| Tháng | n | n > 20 | tỉ lệ > 20 | n > 30 | max |
|---|---|---|---|---|---|
| 2024-05 | 35120 | 1119 | 3,19 % | 749 | 194,97 |
| 2024-06 | 34032 | 307 | 0,90 % | 169 | 98,40 |
| 2024-07 | 35152 | 118 | 0,34 % | 0 | 27,95 |
| 2024-08 | 35136 | 85 | 0,24 % | 56 | 107,35 |
| 2024-09 | 34016 | 351 | 1,03 % | 77 | 52,43 |
| 2024-10 | 34384 | 661 | 1,92 % | 438 | 376,57 |
| 2025-05 | 35152 | 10 | 0,03 % | 0 | 21,53 |
| 2025-06 | 34024 | 111 | 0,33 % | 2 | 32,40 |
| 2025-07 | 35144 | 300 | 0,85 % | 32 | 55,47 |
| 2025-08 | 35144 | 140 | 0,40 % | 88 | 138,67 |
| 2025-09 | 34016 | 172 | 0,51 % | 96 | 124,32 |
| 2025-10 | 12056 | 58 | 0,48 % | 8 | 32,72 |


### BR3 Tác động lên đặc trưng (mô tả, không dùng dữ liệu mô hình)

Lưới: mọi t0 nửa giờ (:00, :30) của 348 ngày hoạt động (dq `ok` hoặc `partial_outage`) = **16 704 t0**; pt = t0 + 10 phút. Tập lần quét như nhau cho cả 224 pixel (lần quét phủ toàn domain), nên kết quả theo t0 áp dụng cho mọi pixel. Hai luật so sánh trên cùng 49 172 lần quét đủ 8/8: (1) **đăng ký trước** — quét mới nhất có available_time ≤ pt và key_time ≥ pt − 60 (`p4h_him.choose_scans`); (2) **key_time + 20 phút cố định** — như (1) nhưng available_time := key_time + 20. H-b: `p4h_him.earlier_scan` (gần t_scan − D nhất trong ±5 phút, rồi kiểm available ≤ pt). "Tuổi thêm" = key_time(luật 2) − key_time(luật 1) (phút).

Toàn cục:
- t0 mà lần quét được chọn khác nhau: **186 / 16 704 = 1,11 %**; trong đó 153 t0 cả hai luật đều có quét (tuổi thêm: 10 phút 93, 20 phút 40, 30 phút 14, 40 phút 6; trung vị 10, max 40) và 33 t0 luật đăng ký trước không có quét nào (all-NaN) còn luật key + 20 có; 0 t0 ngược lại.
- Tuổi lần quét dưới luật đăng ký trước (pt − key): trung vị 20, p95 20, p99 20, max 60 phút.
- All-NaN (không có quét trong 60 phút): đăng ký trước **0,49 %** (82 t0); key + 20: 0,29 % (49 t0). Ngày 2025-10-11 (sự cố từ 15:30): 15 / 48 t0 all-NaN ở cả hai luật.
- H-b (trên 16 622 t0 có quét dưới luật đăng ký trước): NaN D10 4,40 % / D20 0,37 % / D30 0,06 %; phần NaN **do lần quét trước lên muộn** (có trong cửa sổ ±5 nhưng available > pt): D10 4 t0 (0,024 %), D20 5 (0,030 %), D30 2 (0,012 %); phần còn lại là không có quét trong cửa sổ (D10 4,37 % — phần lớn do khoảng trống cố định 02:40 / 14:40: quét dùng 02:50 / 14:50 không có quét trước 10 phút, 2/48 t0 = 4,17 %). Dưới key + 20: NaN D10 4,41 % / D20 0,32 % / D30 0,02 %, do lên muộn = 0 theo định nghĩa.

Theo tháng: bảng T4 dưới đây.

### T4 Tác động đặc trưng theo tháng (BR3)

| Tháng | t0 | quét khác (n) | tỉ lệ khác | tuổi thêm trung vị / max (phút) | all-NaN đăng ký trước | all-NaN key+20 | H-b NaN D10 / D20 / D30 (đăng ký trước) | trong đó do lên muộn D10 / D20 / D30 | H-b NaN key+20 D10 / D20 / D30 |
|---|---|---|---|---|---|---|---|---|---|
| 2024-05 | 1488 | 51 | 3,43 % | 20 / 40 | 0,87 % | 0,07 % | 4,47 % / 0,61 % / 0,27 % | 1 / 3 / 1 | 4,51 % / 0,27 % / 0,13 % |
| 2024-06 | 1440 | 14 | 0,97 % | 20 / 30 | 0,14 % | 0,00 % | 4,45 % / 0,21 % / 0,07 % | 0 / 1 / 0 | 4,44 % / 0,14 % / 0,00 % |
| 2024-07 | 1488 | 7 | 0,47 % | 10 / 10 | 0,00 % | 0,00 % | 4,37 % / 0,34 % / 0,07 % | 0 / 0 / 0 | 4,37 % / 0,34 % / 0,00 % |
| 2024-08 | 1488 | 5 | 0,34 % | 20 / 30 | 0,07 % | 0,00 % | 4,37 % / 0,40 % / 0,00 % | 0 / 0 / 0 | 4,44 % / 0,40 % / 0,00 % |
| 2024-09 | 1440 | 14 | 0,97 % | 10 / 30 | 0,00 % | 0,00 % | 4,31 % / 0,42 % / 0,00 % | 0 / 0 / 0 | 4,31 % / 0,42 % / 0,00 % |
| 2024-10 | 1488 | 35 | 2,35 % | 10 / 30 | 3,02 % | 2,15 % | 4,37 % / 0,42 % / 0,07 % | 1 / 0 / 0 | 4,33 % / 0,34 % / 0,07 % |
| 2025-05 | 1488 | 0 | 0,00 % | — | 0,07 % | 0,07 % | 4,44 % / 0,27 % / 0,07 % | 0 / 0 / 0 | 4,44 % / 0,27 % / 0,07 % |
| 2025-06 | 1440 | 13 | 0,90 % | 10 / 20 | 0,00 % | 0,00 % | 4,31 % / 0,28 % / 0,00 % | 0 / 0 / 0 | 4,38 % / 0,28 % / 0,00 % |
| 2025-07 | 1488 | 22 | 1,48 % | 10 / 20 | 0,00 % | 0,00 % | 4,50 % / 0,34 % / 0,07 % | 2 / 0 / 0 | 4,50 % / 0,27 % / 0,00 % |
| 2025-08 | 1488 | 6 | 0,40 % | 10 / 20 | 0,20 % | 0,00 % | 4,38 % / 0,34 % / 0,00 % | 0 / 0 / 0 | 4,37 % / 0,40 % / 0,00 % |
| 2025-09 | 1440 | 16 | 1,11 % | 10 / 40 | 0,14 % | 0,00 % | 4,31 % / 0,42 % / 0,07 % | 0 / 1 / 1 | 4,38 % / 0,35 % / 0,00 % |
| 2025-10 | 528 | 3 | 0,57 % | 10 / 10 | 2,84 % | 2,84 % | 4,68 % / 0,39 % / 0,00 % | 0 / 0 / 0 | 4,68 % / 0,39 % / 0,00 % |
| **Tổng** | 16704 | 186 | 1,11 % | 10 / 40 | 0,49 % | 0,29 % | 4,40 % / 0,37 % / 0,06 % | 4 / 5 / 2 | 4,41 % / 0,32 % / 0,02 % |

### BR4 Góc nhìn thay thế (chỉ số liệu, không khuyến nghị)

- **Coi lần quét có bất kỳ object > 30 phút là không dùng được:** 236 / 49 172 lần quét bị loại. So với luật đăng ký trước: 29 / 16 704 t0 đổi (0,17 %) — 7 t0 chọn quét cũ hơn (5 cũ hơn 10 phút, 2 cũ hơn 20 phút), 22 t0 trở thành all-NaN; all-NaN 0,49 % → 0,62 %. H-b NaN: D10 4,40 → 4,43 %, D20 0,37 → 0,40 %, D30 0,06 → 0,20 %.
- **Luật cố định key_time + 30 phút:** 1 715 / 393 376 object dùng (0,436 %) có LastModified muộn hơn key + 30; chúng nằm trong 236 lần quét.

### BR5 dq theo ngày

| Mục | Giá trị |
|---|---|
| dq.json | **368 / 368** ngày có dq: `ok` 347, `partial_outage` 1 (2025-10-11), `himawari_outage` 20 |
| Ngày hoạt động | **348** = 2024-05-01..10-31 (184) + 2025-05-01..2025-10-11 (164); mọi ngày hoạt động có `part.parquet` và `manifest.parquet` |
| Ngày sự cố 2025-10-12..31 | 20 bản ghi: status `himawari_outage`, scans_usable 0, `folders_present_on_10min_grid` = 0 ở cả 20 ngày, không Silver, không manifest |
| scans_usable (348 ngày) | min 46, trung vị 142, max 142; tổng 49 172; **4 ngày < 140**: 2024-10-12 (46), 2025-10-11 (91, sự cố từ 15:30, 51 ô), 2024-05-09 (136), 2025-05-22 (139) |
| HHMM thiếu ngoài 0240/1440 (không tính ô sự cố 2025-10-11) | 89 ngày, 197 ô; 2024-10-12: 96 ô liên tiếp 0250–1850; 2024-05-09: 0400, 0410, 0420, 0430, 1010, 2210; 2025-05-22: 1000, 2040, 2200; 86 ngày khác thiếu 1 ô (80 ngày) hoặc 2 ô (6 ngày); ô thiếu thường gặp nhất 2040 (20 ngày). Danh sách đầy đủ: `reports/p4h/br_review.json` → `br5.missing_hhmm_beyond_0240_1440` |
| Lần quét không dùng được (có thư mục nhưng thiếu / hỏng object) | 0 (`unusable` rỗng ở mọi ngày; manifest không có dòng `used = false`) |
| NaN theo thống kê (max theo ngày) | 0,86 % (b13_* cell), 0,86 % (n3x3 / n5x5), 0,88 % (b08_mean, wv_ir_*) — cùng ngày 2025-09-07; NaN chỉ ở **23 ngày**: 2024-09-04..15 và 2025-09-05..15 |
| Khi nào NaN | chỉ ở lần quét **14:00 và/hoặc 14:10 UTC** (ngay trước khoảng trống 14:40): 1 lần quét/ngày (2 ở 2024-09-06, 09-07, 2025-09-07); 43–64 pixel/lần quét ở rìa đợt, 224/224 pixel ở giữa đợt (`reports/p4h/br5_nan_hours.json`) |
| Quy tắc 50 % | kích hoạt ở đúng 23 ngày đó (số dòng = số dòng NaN), không ngày nào khác |
| Đếm giá trị không hợp lệ (dq, domain) | b13 291 379, b08 291 981 pixel 2 km — cũng chỉ 23 ngày đó |
| −32768 / ngoài khoảng trong Silver | BT = −32768: 0; BT ngoài [150, 350] K: 0; frac ngoài [0, 1]: 0; BT 176,42–302,08 K; wv_ir −69,12..9,03 K; n_px_cell = 0: 0 |
| Silver | số dòng = scans_usable × 224 ở mọi ngày; 224 pixel mỗi ngày |
| scale / offset | một bộ duy nhất: C13 0,064208984375 / 69, C08 0,12353515625 / 69 |
| Offset tile (object dùng) | đúng bố cục H0b: T016 (1100, 550), T017 (1100, 1100), T026 (1650, 550), T027 (1650, 1100), cả hai kênh |
| silver_code_sha | một giá trị `48556448b7d4c7cf` (= smoke) |
| Ảnh cắt 15 ngày giữ | **15 / 15 có**, không có ảnh cắt ở ngày nào khác |

### BR6 R2 (chỉ liệt kê, 2026-12-01T20:51:08Z)

| Tiền tố | Object | Dung lượng |
|---|---|---|
| `lake/v1/` tổng | 22 464 | **5,9443 GB** (+2 215 object / +0,6184 GB so với H2-S 5,3259 GB) |
| `silver/himawari/sid=9a3d4e3b1cb9/` | 716 (348 parquet + 368 dq) | 460,06 MB |
| `bronze/himawari9/sid=9a3d4e3b1cb9/` | 363 | 136,22 MB (manifest 348 / 30,72 MB; crops 15 / 105,50 MB) |
| `runs/himawari_backfill/3029cbd7c290/` | 1 113 | 21,72 MB (`runs/himawari_backfill/` 1 114, thêm `latest.json`) |

Ngoài sid `9a3d4e3b1cb9` không có object nào dưới `silver/himawari/` hay `bronze/himawari9/`. Phần thêm 0,618 GB so với ước lượng ≈ 0,65 GB ở D248-f.

### BR7 DECISIONS

D251: chỉ ghi sự kiện (luật latency đã kích hoạt; các số liệu ở trên). Không có quyết định.

```
BẢN TỔNG HỢP §BR (P4H, 2026-12-02) — CHỈ SỰ KIỆN, KHÔNG QUYẾT ĐỊNH, DỪNG
Kiểm tra:  CLAUDE.md:130; HEAD fc10d9bd…; index rỗng (đầu + cuối); ram_wait + RSS gate 0,4 GB (đỉnh 0,176; wset 0,205)
Verify:    fetch_gated --verify ok; 1 113 object; marker 369 = 368 ngày + final; claim 369 đều g001;
           sha mismatch/missing/unlisted 0/0/0; done.json KHÔNG có; parts.json n = 6; github_sha 5352e74e
STOP:      1 tệp STOP_LATENCY.json {n 393376, share_gt20 0.008724, n_gt20 3432, n_gt30 1715, max 376.567,
           p99 19.15, pass false}
Part:      1/6 #66 2024-05-01..06-30 61 ngày 185,6 ph | 2/6 #67 07-01..08-30 61 159,5 | 3/6 #68 08-31..10-31 62 161,3
           4/6 #69 2025-05-01..06-30 61 240,4 | 5/6 #70 07-01..08-30 61 253,8 (+final, exit 5) | 6/6 #71 08-31..10-31 62 125,9
           (số #, exit 0 của 5 part còn lại: suy ra; lỗi HTTP 0; ngày adopt 0)
Latency:   n 393 376; median 13,25; p95 15,08; p99 19,15; p99,9 129,63; max 376,57 phút
           > 20: 3 432 (0,872 % ≤ 1 % → vế a KHÔNG kích hoạt); > 30: 1 715 (→ vế b KÍCH HOẠT); > 60: 743
           final/latency.json = manifest = tệp ngày (cùng multiset); available_time Silver 49 172/49 172 khớp
Cụm:       30 ngày có > 30; top 10 ngày = 74,8 % object > 30; 236 lần quét (201 trễ cả 8/8); 38 đợt;
           lớn nhất 2024-10-12 19:00→10-13 02:20 (45 quét, max 376,6; ngay sau khoảng trống 0250–1850);
           2024-05 = 749/1 715; 2024 1 489 vs 2025 226; mọi giờ UTC, mọi kênh/tile như nhau
BR3:       16 704 t0; quét khác 1,11 % (186: 153 tuổi thêm 10/20/30/40 = 93/40/14/6; 33 all-NaN chỉ ở luật đăng ký trước)
           all-NaN 0,49 % vs 0,29 % (key+20); H-b NaN D10/20/30 4,40/0,37/0,06 %, do lên muộn 4/5/2 t0
BR4:       bỏ 236 quét có object > 30 → 29 t0 đổi (7 cũ hơn, 22 all-NaN), all-NaN 0,62 %;
           key+30 cố định: 1 715 object (0,436 %) vượt
dq:        368/368 dq; 347 ok + 1 partial_outage + 20 himawari_outage (10-12..31, 0 thư mục);
           348 ngày hoạt động; scans_usable 46/142/142, < 140: 2024-10-12 46, 2025-10-11 91, 2024-05-09 136, 2025-05-22 139;
           thiếu ngoài 0240/1440: 89 ngày, 197 ô; 0 quét hỏng; NaN chỉ 23 ngày (2024-09-04..15, 2025-09-05..15),
           chỉ quét 14:00/14:10 UTC, max 0,88 %; quy tắc 50 % = đúng các dòng đó; −32768 0, ngoài [150,350] 0;
           scale/offset 1 bộ; offset tile = H0b; crops 15/15
R2:        lake/v1 22 464 / 5,9443 GB (+0,6184); silver sid 716 / 460,06 MB; bronze sid 363 / 136,22 MB;
           runs/himawari_backfill/3029cbd7c290 1 113 / 21,72 MB
D-entry:   D251 (chỉ sự kiện)
Tiếp theo: hub / người dùng quyết định cách xử lý STOP_LATENCY (agent không đề xuất); Gold/p4h_smoke vẫn bị chặn
           (không có done.json; D248-c)
```

## §H3b — Sửa đổi giao thức 1 + cập nhật mã H3 (2026-12-02)

**Kết luận: PASS — sẵn sàng để người dùng commit + push; DỪNG (không dispatch).** Chưa fit mô hình nào; không đọc kết quả mô hình. Nhãn là IMERG (ước lượng vệ tinh), không phải trạm đo; đây là dự báo mưa ngắn hạn, không phải xác suất ngập.

### H3b.0 Kiểm tra khởi đầu / kết thúc (`reports/p4h/h3b_start_checks.txt`, `h3b_end_checks.txt`)

Dòng phê duyệt: CLAUDE.md:132. HEAD dev `fc10d9bd…` (D233), index rỗng ở đầu và cuối phiên. Cây công khai: HEAD = origin/main = `5352e74e`; ở đầu phiên có đúng 11 tệp H3 chưa push (5 M: `train.yml`, DECISIONS, RUNBOOK, STATUS, `fetch_run.py`; 6 ??: `p4h_him.py`, `p4h_job.py`, `p4h_model.py`, 3 test). Sha `pre_registered` = `c991d867…a134` ở cả dev và public (đầu và cuối phiên). Mọi lệnh Python đều chạy sau `ram_wait` (RAM trống 0,57–0,74 GB); RSS đỉnh của B2 0,131 GB (cổng 0,4 GB).

### H3b.1 Sửa đổi (B0, B1)

- D252: người dùng chọn phương án B (ma trận hub: B 89, A 73, C 63; prompt không đưa tiêu chí/trọng số → NEEDS_REVIEW nếu hub muốn lưu lại). Hub chấp nhận hai mục duyệt H3 (smoke ghi Gold dưới hid chính thức; smoke chạy cả H-b/H-c).
- `configs/p4h_amendment_1.yaml`, khối `amendment`: **AMENDMENT_SHA = `c19a0d40fd5d944bd19f54215c6ffe7266b732c06e0432529f99600a413644fe`** (cùng phương pháp `p4fg.prereg_sha`). Trong khối có lý do (số liệu D251), luật, tiêu chí chấp nhận, phạm vi và cách đọc H-b. Addendum đã ghi vào task file; D253.
- **Câu đăng ký trước về H-b** (`pre_registered.features.definitions.earlier_scan`, trích nguyên văn, có test kiểm tra): "scan with key_time in [t_scan - D - 5 min, t_scan - D + 5 min] (closest to t_scan - D; tie -> earlier key_time) AND available_time <= pt; else NaN". **Cách đọc trong mã:** ứng viên là các lần quét đủ 8/8 và DÙNG ĐƯỢC có key trong cửa sổ; chọn lần gần t_scan − Δ nhất (hoà thì lấy lần sớm hơn); nếu available_time của lần đó > pt thì NaN, không thay bằng lần khác. Đây đúng là cách đọc đã ghi ở D250 (c); agent không chọn cách đọc mới. Trên dữ liệu thật không cửa sổ nào chứa quá 1 lần quét, nên cách đọc "lọc available trước rồi mới chọn gần nhất" cho kết quả giống hệt (B2 kiểm cả hai). Vì vậy không có lý do STOP.

### H3b.2 Kiểm trên dữ liệu thật (B2; chỉ đọc R2: 5 LIST + 696 GET, 0 ghi; `reports/p4h/h3b_amend_check.json`)

| Mục | Kết quả |
|---|---|
| (a) lần quét không dùng được | **236** từ 348 manifest (qua đúng hàm `amend_check_store` của đơn vị cloud). Tính độc lập từ Silver `lastmod_max` cũng ra 236, khớp cả 348/348 ngày; trùng tập BR4 (236). Cả 236 đều là lần quét đủ 8/8 trong Silver; 0 key nằm ngoài lưới 10 phút |
| luật gốc trên mọi object | 393 376; > 20: 3 432 (0,8724 %); > 30: 1 715; max 376,567 → FAIL (tái lập STOP_LATENCY) |
| (b) **luật trên object của lần quét dùng được** | 391 488 object (loại 1 888); > 20: 1 565 (**0,3998 %** ≤ 1 %); **> 30: 0**; max 29,917 → **PASS** |
| (c) tác động t0 (16 704 t0 × 224 pixel) | **29 t0 đổi lần quét** (7 sang lần cũ hơn, 22 thành không có lần quét); all-NaN 0,4909 % → **0,6226 %** (104 t0); 0 t0 dùng lần quét không dùng được. Khớp BR4 (29; 0,62 %) |
| (d) H-b NaN (trên 16 600 t0 có lần quét) | D10 **735** (4,43 %), D20 **67** (0,40 %), D30 **33** (0,20 %); tất cả do "không có lần quét dùng được trong cửa sổ"; do lên muộn: **0** (trước sửa đổi 4/5/2); lần quét trước bị loại được dùng: 0; cách đọc thay thế: cùng số NaN, cùng lựa chọn |

### H3b.3 Mã (B3)

- `src/models/p4h_amend.py` (mới): hằng `AMENDMENT_SHA`; `load_amendment()` từ chối khi hash đổi hoặc giá trị khác hằng số trong mã ("stop and ask"); các hàm luật thuần `unusable_from_manifest`, `unusable_from_silver`, `acceptance` (so sánh nano giây nguyên; đúng 30,0 vẫn dùng được).
- `src/gold/p4h_him.py`: `unusable_keys` / `exclude_unusable` loại lần quét ngay đầu `compute` và trong `scan_table`. Thiếu `lastmod_max` thì báo lỗi. hid = {sid, prereg, gid, **AMENDMENT_SHA**, `p4h-him-2`} + mã. `backfill_gate` có 2 nhánh: (A) `done.json`; (B) `STOP_LATENCY.json` là tệp STOP duy nhất, kèm hash tệp sửa đổi khớp và `amend-check` của chính run đã pass với cùng sid và cùng sha.
- `src/models/p4h_model.py`: đơn vị **`amend-check`** (gate stage 0, chạy trước `preflight` → `parity` → mọi `him-*`, trong cả smoke và job đầy đủ), ghi `reports/p4h_model/amend/amend_latency.json`; nếu thất bại thì ghi `STOP_AMEND.json`. `run_him` đối chiếu danh sách lấy từ Silver với danh sách lấy từ manifest; khác nhau thì ghi `STOP_AMEND_MISMATCH-YYYY-MM.json` và không ghi Gold. Meta Gold thêm `amendment_sha`, `n_unusable_scans`, `unusable_scan_key_times`, `backfill_gate_path`. `load_cfg` có thêm guard hash sửa đổi. Hai tệp mới thuộc `P4H_CODE`.
- `src/models/p4h_job.py`: bước kiểm trước khi chạy cho đi qua nhánh B khi chưa có `amend-check` (`amendment_1_pending_check`); từ chối nếu run đã có `STOP_AMEND*`; `SELECTION.json` ghi thêm `amendment_sha`. Không đổi `train.yml`, `fetch_run.py` hay `cloud_train.py`.

### H3b.4 Test (tổng hợp; mỗi tệp chạy riêng sau `ram_wait`; `reports/p4h/h3b_test_{dev,public}_*.json`)

| Tệp | Dev | Public |
|---|---|---|
| `test_p4h_gold.py` (8 → 16: guard hash, 31 phút bị loại / 30,0 giữ, không bao giờ là lần quét hiện tại hay lần quét trước, cách đọc H-b không thay thế, biên chấp nhận 1 % / 2 %, manifest = Silver, G2 = 0, bảng chân trị cổng 17 trường hợp, hid đổi theo sửa đổi) | 16/16 | 16/16 |
| `test_p4h_job.py` (12 → 16: đồ thị có `amend-check`, guard `load_cfg`, đơn vị pass / fail → STOP_AMEND, `amend_result` + đối chiếu chéo → STOP_AMEND_MISMATCH, từ chối nhánh sửa đổi) | 16/16 | 16/16 |
| `test_p4h_fit_synthetic.py` (e2e chuyển sang trạng thái thật: STOP_LATENCY, một lần quét trễ 45 phút không bao giờ được dùng, ở cả smoke và job đầy đủ) | 1/1 (182 s) | 1/1 (173 s) |
| Test cũ: himawari_job 14, himawari_isatss 11, himawari_hsd 10, cloud_train 28, p4fg_job 16, p4fg_rules 18, p4b_job 26, p4b_race 17, p4d_job 28, p4e_figs 4 | 172/172 | — (không đổi) |

### H3b.5 Run id (`reports/p4h/h3b_runids_{before,after}_{dev,public}.json`)

P4FG `2949c17e1723` / `62d8a811ac58` / `0d1494a0c6bd`, himawari `81bb7fe3a686` / `3029cbd7c290`, sid `9a3d4e3b1cb9`: **không đổi** (dev = public). `p4h_smoke` `b5d126d3aaf1` → **`99a0e88b71fb`**; `p4h` `fb99382c321a` → **`13716a08e31b`**; hid `bb56e469b579` → **`e5bc12ea4f6b`**.

### H3b.6 Publish (`reports/p4h/h3b_publish_paths.txt`, `h3b_publish_scan.json` 0 phát hiện, `h3b_sync_{dry1,copy,dry2}.txt`, `h3b_public_status_after.txt`)

Sync chạy theo thứ tự dry → copy → dry (2 thêm, 10 đổi, 2 không đổi → 14 không đổi). Trạng thái công khai có đúng 14 mục: 11 tệp H3, `configs/p4h_amendment_1.yaml`, `src/models/p4h_amend.py` và `docs/agent_runs/TASK_P4H_HIMAWARI.md`.

Lệnh git cho người dùng (PowerShell; agent KHÔNG chạy):

```powershell
cd D:\hanoi-rain-lakehouse-public
git add -- src/gold/p4h_him.py src/models/p4h_model.py src/models/p4h_job.py src/models/p4h_amend.py src/models/fetch_run.py tests/test_p4h_gold.py tests/test_p4h_job.py tests/test_p4h_fit_synthetic.py .github/workflows/train.yml configs/p4h_amendment_1.yaml docs/agent_runs/RUNBOOK_CLOUD_TRAINING.md docs/agent_runs/DECISIONS.md docs/agent_runs/STATUS.md docs/agent_runs/TASK_P4H_HIMAWARI.md
git status
git commit -m "feat(p4h): protocol amendment 1 (exclude scans with objects > 30 min late, sha c19a0d40fd5d) + H3 Gold/jobs updated"
git push origin main
```

RUNBOOK §P4H bước H3b: **#8b** `p4h_smoke` / `1/1` / `false` / `true` (run `99a0e88b71fb`, hid `e5bc12ea4f6b`), chỉ sau khi commit này đã push, ≈ 73 phút. **#9b/#10b** `p4h` `1/2`, `2/2` (run `13716a08e31b`), chỉ sau khi hub duyệt smoke, ≈ 193 / 154 phút (tổng ≈ 347). Các dòng #8–#10 của §H3 đã được đánh dấu là thay thế.

### Hạn chế / NEEDS_REVIEW

1. Tiêu chí và trọng số của ma trận hub không có trong prompt nên chỉ ghi tổng điểm (D252).
2. Gọi R2 thật cho `amend-check` (348 GET manifest, ≈ 4 phút theo ước lượng) chỉ được kiểm qua đúng hàm đó chạy cục bộ ở B2; trên runner nó sẽ chạy lần đầu trong smoke.
3. Vì luật mới loại các lần quét có object > 30 phút, NaN của H-b do lên muộn về 0 trên lưới 10 phút. NaN H-b tăng nhẹ (D10 731 → 735; D30 10 → 33) vì một phần lần quét trước bị loại.

```
BẢN TỔNG HỢP §H3b (P4H, 2026-12-02) — PASS, DỪNG chờ người dùng commit + push (không dispatch)
Kiểm tra:  CLAUDE.md:132; HEAD fc10d9bd…; index rỗng (đầu + cuối); public HEAD = origin/main = 5352e74e;
           prereg c991d867… dev = public (đầu + cuối); ram_wait; RSS đỉnh 0,131 GB (B2), 0,317 (e2e)
D-entry:   D252 (người dùng: phương án B; ma trận B 89 / A 73 / C 63; chấp nhận 2 mục duyệt H3),
           D253 (sửa đổi 1 + 7 quyết định cài đặt)
H-b:       "scan with key_time in [t_scan - D - 5 min, t_scan - D + 5 min] (closest to t_scan - D; tie -> earlier
           key_time) AND available_time <= pt; else NaN" → gần nhất trong các lần quét DÙNG ĐƯỢC, rồi kiểm
           available ≤ pt, không thay thế (= D250 c); 0 cửa sổ > 1 lần quét → hai cách đọc giống nhau
AMENDMENT_SHA: c19a0d40fd5d944bd19f54215c6ffe7266b732c06e0432529f99600a413644fe
Dữ liệu thật: 236 lần quét không dùng được (manifest = Silver = BR4; 348/348 ngày); luật trên lần quét dùng được
           391 488 object, > 20 0,3998 %, > 30 0, max 29,92 → PASS; 29 t0 đổi; all-NaN 0,49 → 0,62 %;
           H-b NaN D10/20/30 = 735/67/33, do lên muộn 0
Mã:        p4h_amend.py (mới); p4h_him.py (loại lần quét, hid + AMENDMENT_SHA, cổng 2 nhánh); p4h_model.py
           (amend-check, đối chiếu chéo, meta); p4h_job.py (cổng trước chạy, STOP_AMEND)
Test:      dev 13 tệp: p4h_gold 16, p4h_job 16, e2e 1, cũ 172 — toàn PASS; public: 16/16/1 PASS
Run id:    p4fg/himawari/sid không đổi; p4h_smoke b5d126d3aaf1→99a0e88b71fb; p4h fb99382c321a→13716a08e31b;
           hid bb56e469b579→e5bc12ea4f6b
Publish:   14 tệp; quét 0 phát hiện; dry → copy → dry (14 không đổi); trạng thái công khai = đúng 14 mục
Git:       lệnh PowerShell ở §H3b.6 (agent không chạy)
RUNBOOK:   #8b p4h_smoke 1/1 race_drill true (sau push, ≈ 73 ph); #9b/#10b p4h 1/2, 2/2 (sau khi hub duyệt smoke,
           ≈ 193/154 ph)
```


## §H3b-S — Phần 0: chép lại kết quả H3b cho hub + duyệt smoke `p4h_smoke` run `99a0e88b71fb` (GitHub `train` #72) (2026-12-04)

**Kết luận: PASS — CHỈ SỰ KIỆN; READY FOR p4h `13716a08e31b`: YES (chờ hub duyệt báo cáo này); DỪNG (không dispatch, không sửa mã).** Số liệu mô hình của smoke (CSI, logloss, quyết định chấp nhận / từ chối của sel-a/b/c) chỉ dùng để kiểm đường mã chạy đúng, **không phải kết quả**: smoke chỉ dùng các ngày smoke, một fold 2025, một khung F30. Nhãn là IMERG (ước lượng vệ tinh), không phải trạm đo; đây là dự báo mưa ngắn hạn, không phải xác suất ngập.

### H3b-S.0 Kiểm tra khởi đầu / kết thúc + kiểm lại H3b (`reports/p4h/h3bs_end_checks.txt`)

- Dòng phê duyệt: CLAUDE.md:134. HEAD dev `fc10d9bdeea7d09ff99b97e552ab415b86d7cbc1` (D233), nhánh `feat/met-dataset`, index rỗng ở đầu và cuối phiên. Trước mỗi lệnh Python đều chạy `ram_wait` (RAM trống 0,57–0,90 GB). RSS đỉnh: fetch 0,062 GB; kiểm Gold 0,251–0,266 GB (cổng 0,4 GB).
- Cây công khai (chỉ đọc): `git status --short` rỗng; HEAD = origin/main = `daf186a7379383bc23bf8e400f7563c919ecc76e`. `git log -5`:
  - `daf186a7379383bc23bf8e400f7563c919ecc76e 2026-12-02T04:59:08+07:00 feat(p4h): protocol amendment 1 (exclude scans with objects > 30 min late, sha c19a0d40fd5d) + H3 Gold/jobs updated`
  - `5352e74ed7fd185edbb708fd0d2986d294b17d90 2026-11-30T22:36:58+07:00 docs(p4h): H2 smoke review (himawari_smoke 81bb7fe3a686 PASS), backfill plan 6 parts; D248`
  - `73a711edc3838b5879801f7a124171d699c74864 2026-11-30T21:56:51+07:00 feat(p4h): H2 Himawari ISatSS backfill jobs (smoke isolated under runs/, versioned sid paths) + synthetic tests`
  - `2d70f940da0f26879794897294a43f83b4a614eb 2026-11-30T20:15:35+07:00 feat(p4h): pre-registration configs/model_p4h.yaml (sha256 c991d8673b89)`
  - `96feef8ec910ae6df6a8c74b99eabb26db7b2b9f 2026-11-30T18:02:53+07:00 docs(metadata): event_catalog excerpt policy, licence URLs, evaluation range; cards D238-D239`
- **Commit công bố H3 + sửa đổi 1: `daf186a7379383bc23bf8e400f7563c919ecc76e`, 2026-12-02T04:59:08+07:00.** Commit chứa đúng 14 tệp của danh sách H3b.6 (11 tệp H3, `configs/p4h_amendment_1.yaml`, `src/models/p4h_amend.py`, `TASK_P4H_HIMAWARI.md`). Mã H3 chưa từng có commit riêng: H3 và H3b lên cùng một commit. Các tệp mã/cấu hình P4H ở dev và ở public trùng sha256 (`p4h_amend.py`, `p4h_him.py`, `p4h_job.py`, `p4h_model.py`, `p4h_amendment_1.yaml`, `train.yml`).
- Hash tính trên nội dung của commit đã push (`git show daf186a:<path>`, cùng phương pháp `p4fg.prereg_sha`):
  - `pre_registered` của `configs/model_p4h.yaml` = **`c991d8673b8977d00da9da4205edb1557facf8fce56a4ab7a61b100cc9bfa134`**: khớp giá trị yêu cầu.
  - `amendment` của `configs/p4h_amendment_1.yaml` = **`c19a0d40fd5d944bd19f54215c6ffe7266b732c06e0432529f99600a413644fe`**, bằng hằng `AMENDMENT_SHA` trong `src/models/p4h_amend.py` của cùng commit: khớp.
- Smoke chạy 2026-12-01T22:11Z, tức 2026-12-02 05:11 giờ +07, khoảng 12 phút sau commit. Hub chưa duyệt §H3b trước khi push và dispatch (sai lệch quy trình, D254). Phần 0 dưới đây chép nguyên văn để hub duyệt.

#### Phần 0a — BẢN TỔNG HỢP §H3b (chép nguyên văn từ REPORT_P4H §H3b)

```
BẢN TỔNG HỢP §H3b (P4H, 2026-12-02) — PASS, DỪNG chờ người dùng commit + push (không dispatch)
Kiểm tra:  CLAUDE.md:132; HEAD fc10d9bd…; index rỗng (đầu + cuối); public HEAD = origin/main = 5352e74e;
           prereg c991d867… dev = public (đầu + cuối); ram_wait; RSS đỉnh 0,131 GB (B2), 0,317 (e2e)
D-entry:   D252 (người dùng: phương án B; ma trận B 89 / A 73 / C 63; chấp nhận 2 mục duyệt H3),
           D253 (sửa đổi 1 + 7 quyết định cài đặt)
H-b:       "scan with key_time in [t_scan - D - 5 min, t_scan - D + 5 min] (closest to t_scan - D; tie -> earlier
           key_time) AND available_time <= pt; else NaN" → gần nhất trong các lần quét DÙNG ĐƯỢC, rồi kiểm
           available ≤ pt, không thay thế (= D250 c); 0 cửa sổ > 1 lần quét → hai cách đọc giống nhau
AMENDMENT_SHA: c19a0d40fd5d944bd19f54215c6ffe7266b732c06e0432529f99600a413644fe
Dữ liệu thật: 236 lần quét không dùng được (manifest = Silver = BR4; 348/348 ngày); luật trên lần quét dùng được
           391 488 object, > 20 0,3998 %, > 30 0, max 29,92 → PASS; 29 t0 đổi; all-NaN 0,49 → 0,62 %;
           H-b NaN D10/20/30 = 735/67/33, do lên muộn 0
Mã:        p4h_amend.py (mới); p4h_him.py (loại lần quét, hid + AMENDMENT_SHA, cổng 2 nhánh); p4h_model.py
           (amend-check, đối chiếu chéo, meta); p4h_job.py (cổng trước chạy, STOP_AMEND)
Test:      dev 13 tệp: p4h_gold 16, p4h_job 16, e2e 1, cũ 172 — toàn PASS; public: 16/16/1 PASS
Run id:    p4fg/himawari/sid không đổi; p4h_smoke b5d126d3aaf1→99a0e88b71fb; p4h fb99382c321a→13716a08e31b;
           hid bb56e469b579→e5bc12ea4f6b
Publish:   14 tệp; quét 0 phát hiện; dry → copy → dry (14 không đổi); trạng thái công khai = đúng 14 mục
Git:       lệnh PowerShell ở §H3b.6 (agent không chạy)
RUNBOOK:   #8b p4h_smoke 1/1 race_drill true (sau push, ≈ 73 ph); #9b/#10b p4h 1/2, 2/2 (sau khi hub duyệt smoke,
           ≈ 193/154 ph)
```

#### Phần 0b — Câu đăng ký trước về H-b và cách đọc (chép nguyên văn từ §H3b.1)

- **Câu đăng ký trước về H-b** (`pre_registered.features.definitions.earlier_scan`, trích nguyên văn, có test kiểm tra): "scan with key_time in [t_scan - D - 5 min, t_scan - D + 5 min] (closest to t_scan - D; tie -> earlier key_time) AND available_time <= pt; else NaN". **Cách đọc trong mã:** ứng viên là các lần quét đủ 8/8 và DÙNG ĐƯỢC có key trong cửa sổ; chọn lần gần t_scan − Δ nhất (hoà thì lấy lần sớm hơn); nếu available_time của lần đó > pt thì NaN, không thay bằng lần khác. Đây đúng là cách đọc đã ghi ở D250 (c); agent không chọn cách đọc mới. Trên dữ liệu thật không cửa sổ nào chứa quá 1 lần quét, nên cách đọc "lọc available trước rồi mới chọn gần nhất" cho kết quả giống hệt (B2 kiểm cả hai). Vì vậy không có lý do STOP.

#### Phần 0c — Kiểm sửa đổi trên dữ liệu thật (`reports/p4h/h3b_amend_check.json`, số liệu chính)

| Mục | Giá trị |
|---|---|
| Lần quét không dùng được | **236** (manifest 236 = Silver 236 = BR4 236; khớp 348/348 ngày; 0 key lệch lưới 10 phút) |
| Luật gốc trên mọi object dùng | 393 376 object; > 20 phút 3 432 (0,8724 %); > 30 phút 1 715; max 376,567 → FAIL |
| **Luật trên object của lần quét dùng được** | n = **391 488** (loại 1 888); > 20 phút 1 565 = **0,3998 %** (≤ 1 %); **> 30 phút 0**; max 29,917 → **PASS** |
| Tác động t0 (16 704 t0 × 224 pixel) | 29 t0 đổi lần quét (7 sang lần khác, 22 thành không có lần quét); 0 t0 dùng lần quét không dùng được |
| Tỷ lệ all-NaN | 0,4909 % → **0,6226 %** (104 t0) |
| H-b NaN (16 600 t0 có lần quét) | D10 **735** (4,43 %), D20 **67** (0,40 %), D30 **33** (0,20 %); tất cả do không có lần quét dùng được trong cửa sổ; do available > pt: 0; lần quét trước là lần không dùng được: 0; trước sửa đổi 731 / 61 / 10; cách đọc thay thế cho cùng số NaN và cùng lựa chọn |
| R2 khi kiểm | 5 LIST + 696 GET, 0 ghi; RSS đỉnh 0,131 GB |

### H3b-S.1 Verify (`reports/p4h/h3bs_fetch_verify.txt`, mirror `reports/p4h/cloud/p4h_smoke/99a0e88b71fb/`)

Lệnh: `python scripts/p4fg/fetch_gated.py --job p4h_smoke --run-id 99a0e88b71fb --verify` (2026-12-03T18:23Z).

- `fetched`: **173 object**, 2 175 059 B; installed 0 (chỉ mirror). `verified`: **ok true**; 51 marker; 63 output; sha lệch **0**; thiếu **0**; không có trong danh sách **0**; `summary.json` có; `COMPARE_DONE.json` có; `claims_superseded` rỗng; `scratch_attempts` = 2 lượt của drill (`…-drillA`, `…-drillB`); `first_problems` rỗng.
- **51 marker = 51 claim = 51 đơn vị dự kiến của smoke** (`h3bs_review.json` part1): `amend-check`, `preflight`, `feat-*` ×12, `nwp-*` ×12 (2024-05..10, 2025-05..10), `parity`, `him-2024-09`, `him-2024-10`, `him-2025-07`, `him-2025-10`, `g2`, `base-s2025-lead30`, 10 fit (`b15x500`, `ha`, `sb`, `sc`, `habc` × thr 2.5 / 7.6, s2025, lead30), `sel-a`, `sel-b`, `sel-c`, `cmp`, `fss`, `figs`, `compare-done`, `drill-sel-a-r1`. **Mọi claim đều là `g001`.**
- Tệp `STOP_*`: **không có**. `SMOKE_OK.json`: **có** (`parity 35/35`, `verify_ok true`, `stop_files 0`, `drill_ok true`, `code_sha a6cae5a6…`). `SELECTION.json`: có, ở gốc run.
- `github_sha` của mọi marker và mọi claim = **`daf186a7379383bc23bf8e400f7563c919ecc76e`**, đúng commit đã push. `github_run_id` = 46756660507, workflow `train`.
- GitHub run **#72, success, 16 phút 3 giây**: theo lời người dùng. Agent không truy cập GitHub; số run (#) và thời lượng không kiểm được từ marker.

### H3b-S.2 AMEND-CHECK (`files/reports/p4h_model/amend/amend_latency.json`)

| Mục | Cloud (`amend_latency.json`) | Cục bộ H3b (`h3b_amend_check.json`) |
|---|---|---|
| AMENDMENT_SHA | `c19a0d40fd5d…44fe` | `c19a0d40fd5d…44fe` |
| sid / ngày manifest | `9a3d4e3b1cb9` / 348 (2024-05-01..2025-10-11) | `9a3d4e3b1cb9` / 348 |
| Lần quét không dùng được | **236**; danh sách key **trùng hoàn toàn** `h3b_unusable_scans.json` (236) | 236 |
| Luật gốc, mọi object | 393 376; > 20 phút 0,8724 %; > 30 phút 1 715; FAIL | giống |
| Luật trên lần quét dùng được | 391 488; > 20 phút **0,3998 %**; **> 30 phút 0**; max 29,917 | giống |

0 object > 30 phút và tỷ lệ > 20 phút ≤ 1 %, `pass true` → **AMEND-CHECK PASS**.

### H3b-S.3 PARITY (`parity_check.json`)

**35/35 MATCH**, `pass true`, không lệch mục nào. Tham chiếu: B0 b15x500 của p4fg `b78c32e05627`; cấu hình hiệu lực là `load_cfg(smoke=False)`, tức cấu hình của run đầy đủ. 35 mục gồm: số đặc trưng, tên và thứ tự đặc trưng, B0 không có cột conv / oracle / him, 14 tham số LightGBM, `lgb_params_full_dict`, early stopping, luật median rounds, inner CV, hiệu chỉnh, luật cắt, luật 7,6 lồng, pixel train / đánh giá, fold LOSO, tháng NWP bộ B, nhãn, khung, ngưỡng, kế hoạch 18 fit B0, gid, nid, không trọng số lớp, bootstrap.

### H3b-S.4 Gold `table_v4_him` hid `e5bc12ea4f6b` (đọc từng phân vùng một từ R2; `reports/p4h/h3bs_gold_check.py` → `h3bs_gold_YYYY-MM.json`)

Cách kiểm độc lập: đọc `part.parquet` thật vào bộ nhớ (không lưu bản sao cục bộ) và đọc từng cột một. Số dòng B0 lấy từ `g2/partitions.csv` của chính smoke; Gold `table_v2` không được đọc vì nằm ngoài phê duyệt. pt = t0 + 10 phút. Danh sách lần quét không dùng được lấy từ `amend_latency.json`. Mỗi tháng tốn 2 GET.

| Tháng | Dòng = B0 | Trùng khóa | scan_avail > pt | prev_avail_max > pt | key ∈ không dùng được | Lần quét không dùng được (meta = danh sách amend) | 27 cột = pre_registered | Dòng có lần quét | NaN H-a / H-b / H-c (%) | meta: g2_violations / dup | RSS |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024-09 | 967 680 = 967 680 | 0 | 0 | 0 | 0 | 14 (khớp) | đúng (tên + thứ tự) | 99,861 % | 0,139 / 0,347–4,623 / 0,139 | 0 / 0 | 0,263 |
| 2024-10 | 999 264 = 999 264 | 0 | 0 | 0 | 0 | 59 (khớp) | đúng | 96,638 % | 3,363 / 3,699–7,599 / 3,363 | 0 / 0 | 0,262 |
| 2025-07 | 999 936 = 999 936 | 0 | 0 | 0 | 0 | 9 (khớp) | đúng | 100,000 % | 0,000 / 0,336–4,503 / 0,000 | 0 / 0 | 0,266 |
| 2025-10 | 999 264 = 999 264 | 0 | 0 | 0 | 0 | 1 (khớp) | đúng | 34,499 % | 65,501 / 65,568–67,115 / 65,501 | 0 / 0 | 0,251 |

- Mọi tháng: 224 pixel; `lead_min` ∈ {0, 30, 60}; số cột 33 = 3 khóa + 27 đặc trưng (đúng thứ tự `h_a` + `h_b` + `h_c` của `pre_registered`) + 3 cột kiểm toán. Có 0 khóa lần quét > pt và 0 khóa nằm trước pt − 60 phút. Có 0 giá trị đặc trưng ở dòng không có lần quét. NaN share tính lại lệch meta tối đa 4,2e-7 (do meta làm tròn 6 chữ số). `meta.json` trên R2 trùng bản mirror. Meta: `amendment_sha c19a0d40…`, `amendment_id 1`, `sid 9a3d4e3b1cb9`, `gold_id a4a6329bcf13`, `prereg_sha_p4h c991d867…`, `build_version p4h-him-2`, `backfill_gate_path amendment_1`, `row_count_diff 0`, `violations 0`.
- 2025-10: 644 448 dòng nằm trong thời gian mất dữ liệu đã đăng ký trước (2025-10-12..31). Ở các dòng này có 0 lần quét và 0 giá trị khác NaN, đúng luật "all Himawari features NaN". NaN khoảng 65 % là do quy định này.
- Giới hạn: Gold chỉ lưu khóa của lần quét hiện tại (`him_scan_key_time`), không lưu khóa lần quét trước mà H-b dùng. Vì vậy điều kiện "H-b không dùng lần quét không dùng được" chỉ kiểm được gián tiếp: `him_prev_avail_max ≤ pt` ở mọi dòng; H3b.2 trên dữ liệu thật cho `earlier_scan_is_unusable = 0`; có test `test_p4h_gold`. Xem NEEDS_REVIEW 1.

### H3b-S.5 Fit / cổng (chỉ đường mã; không đọc số liệu như kết quả)

| Fit (s2025, lead30, thr 2.5 và 7.6) | spec | Số đặc trưng | Bằng danh sách kỳ vọng | Cột `oracle_*` |
|---|---|---|---|---|
| `fit-b15x500-*` | b15x500 | **99** | đúng: B0 theo đúng thứ tự P4FG (`fit-b15x500-s2025-lead30-thr2p5.json` của `b78c32e05627`) | 0 |
| `fit-ha-*` | ha | **115** = 99 + H-a 16 | đúng (B0 + `h_a` theo thứ tự) | 0 |
| `fit-sb-*` | hb | **106** = 99 + H-b 7 | đúng (B0 + `h_b`; cổng sel-a đã chọn current = B0) | 0 |
| `fit-sc-*` | hc | **103** = 99 + H-c 4 | đúng (B0 + `h_c`; sel-b chọn current = B0) | 0 |
| `fit-habc-*` (H-all, chỉ báo cáo) | habc | **126** = 99 + 27 | đúng | 0 |

- Không fit nào có cột `nwp_conv_*` hay `oracle_*`. Cả 10 fit có `oracle false`, `train_rows` 96 768, `held_rows` 18 048. Smoke không có đơn vị oracle; P4H không fit lại oracle. `compare/oracle_gap.csv` lấy Oracle B của run nguồn (sha ghi trong `selection.json` → `source_sha256.oracle_b.csv`) và gắn cờ `smoke_not_comparable true`. **Cô lập oracle: đạt.**
- Cổng `sel-a`, `sel-b`, `sel-c`: cả ba có marker và đều ghi `compare/sel_{a,b,c}.json` (`complete true`, `smoke true`, có `checks` 5 tiêu chí, `rule`, `never_used_for_selection`). `selection_chain.json` và `selection.json` đã ghi. **`SELECTION.json` ở gốc run có `amendment_sha c19a0d40…`**, hid `e5bc12ea4f6b`, sid, `prereg_sha_p4h`, `prereg_sha_p4fg`. Trạng thái từng bước của smoke không phải kết quả, nên không báo ở đây.
- Race drill: marker `drill-sel-a-r1` có; 2 lượt scratch (A/B); `sel_a.json` của drill bằng bản thật ở `accept`, `status`, `pooled_logloss`, `checks`, `current_after`; `SMOKE_OK.drill_ok true`. **Drill: ok.**
- Đơn vị còn lại: `g2` (18 phân vùng Gold table_v2, 17 802 624 dòng, violations 0, duplicates 0, `a1_equal true`, `inner_cv_ok true`), `base-s2025-lead30`, `cmp`, `fss`, `figs`, `compare-done` đều có marker.

### H3b-S.6 Chi phí + kế hoạch (`reports/p4h/h3bs_estimate.py` → `h3bs_estimate.json`; `h3bs_r2_list.py` → `h3bs_r2_list.json`)

- **Actions: 16,05 phút** (16 phút 3 giây, người dùng báo). Ước trước khi chạy: ≈ 69 phút (§H3), ≈ 73 phút sau H3b (RUNBOOK #8b, gồm amend-check 4 phút). Tỷ lệ thực tế / ước ≈ 0,22. Theo marker, đơn vị chạy từ ≈ 22:11:22Z (`amend-check` bắt đầu) đến 22:23:59Z, tức ≈ 12,6 phút. Phần còn lại ≈ 3,4 phút là cài đặt runner và mirror.
- Giây theo đơn vị (marker `metrics.seconds`): amend-check 165,7; preflight 31,2; parity 85,1; feat / nwp 0,3 mỗi đơn vị (dùng lại); him 31,0 / 30,9 / 33,5 / 17,0 (mỗi đơn vị là một tháng đủ dòng); g2 17,4; base 1,1; fit thr 2.5: 15,3 / 12,0 / 13,3 / 11,2 / 15,2 (b15x500 / ha / sb / sc / habc); fit thr 7.6: 3,1 / 4,3 / 3,4 / 3,4 / 4,4; sel-a/b/c 0,1; cmp 6,6; fss 1,3; figs 0,5; drill 0,1. Thời gian phụ trội median giữa hai marker liên tiếp là 4,3 s. RSS của fit trên runner 0,96–1,03 GB (máy runner, không phải laptop).
- **Ước lại `p4h` `13716a08e31b` (n = 2; 143 đơn vị: 90 fit, 12 feat, 12 nwp, 12 him, 6 base, 11 gate):**
  - A (công thức đã công bố trong mã, `plan_estimate`): part 1/2 **192,8**, part 2/2 **153,8** phút (tổng 347).
  - B (thay bằng số đo của smoke): part 1/2 **186,0**, part 2/2 **147,0** phút (tổng 333). Cả hai phương án ≤ 250 (mục tiêu) và ≤ 320 (giới hạn cứng).
  - Cách quy đổi của B: phút mỗi fit = 1,86 phút (P4FG đầy đủ `b78c32e05627`, đo thật, có inner CV) × r × n_features / 99 + 4,3 s. Trong đó r = 8,56 s / 8,05 s = **1,063**: thời gian fit trung bình của P4H smoke (10 fit) chia cho của ba lượt P4FG smoke (`8a88b62a0cd7`, `aa19c5b5fe2f`, `db0c4d8a01db`; 42 fit LightGBM thật), cùng 96 768 dòng train. him = 33,5 s mỗi tháng đo được (đơn vị smoke đã là tháng đủ dòng). amend-check, preflight, parity lấy số đo. Các gate khác giữ giá trị trong mã (bảo thủ).
  - Ước smoke (73) cao hơn nhiều so với thực tế vì công thức smoke trong mã (0,5 + 0,15 × fit đầy đủ, him 3 phút, g2 6 phút, …) rất bảo thủ. Với run đầy đủ, phần lớn thời gian là fit, mà phút fit trong công thức là số **đo trên P4FG đầy đủ**, nên không bị thổi phồng theo cùng cách.
- RUNBOOK #9b / #10b **giữ nguyên** (≈ 193 / 154 phút). Phiên này không được phép sửa RUNBOOK; số ước lại chỉ ghi ở báo cáo.
- **R2** (chỉ liệt kê, 2026-12-03T18:26:56Z): `lake/v1/` **6,0843 GB** (22 682 object; BR6 là 5,9443 GB). `table_v4_him/hid=e5bc12ea4f6b/` **136,874 MB** (8 object: 4 × `part.parquet` + `meta.json`). `runs/p4h_smoke/99a0e88b71fb/` **2,175 MB** (173 object). `runs/p4h/` 0 object. `table_v4_him/` chỉ có hid này. Preflight của smoke ghi `bucket_total_bytes` 6,843 GB (toàn bucket, không chỉ `lake/v1/`) + dự kiến 0,150 GB = 6,993 GB ≤ 10.

### H3b-S.7 DECISIONS

D254: chỉ ghi sự kiện, kèm sai lệch quy trình "bản tổng hợp H3b không được hub duyệt trước khi push / dispatch (đã gửi sang một chat khác); được duyệt lại sau trong H3b-S".

### Hạn chế / NEEDS_REVIEW (không chặn)

1. Không kiểm trực tiếp được lần quét trước của H-b trên Gold, vì Gold không lưu khóa của nó; chỉ có bằng chứng gián tiếp (H3b-S.4).
2. Số run GitHub #72, trạng thái success và thời lượng 16 phút 3 giây lấy theo lời người dùng; marker chỉ cho `github_run_id` 46756660507 và `github_sha`.
3. Sai lệch quy trình (D254): smoke được dispatch khi hub chưa duyệt §H3b. Kết quả smoke không làm thay đổi gì trong §H3b.
4. READY = YES nghĩa là mọi điều kiện kỹ thuật của RUNBOOK #9b đều đạt (smoke xanh, `SMOKE_OK.json`, verify, parity 35/35, `amend_latency` pass). Điều kiện "hub đã duyệt smoke" vẫn là việc của hub, dựa trên báo cáo này.

```
BẢN TỔNG HỢP §H3b-S (P4H, 2026-12-04) — PASS (chỉ sự kiện), DỪNG; READY FOR p4h 13716a08e31b: YES
Phần 0:   commit công bố H3 + sửa đổi 1 = daf186a7379383bc23bf8e400f7563c919ecc76e (2026-12-02T04:59:08+07:00),
          public HEAD = origin/main, status rỗng; 14 tệp H3b đều có trong commit (H3 không có commit riêng)
          prereg (trong commit) c991d8673b8977d00da9da4205edb1557facf8fce56a4ab7a61b100cc9bfa134 = yêu cầu
          amendment (trong commit) c19a0d40fd5d944bd19f54215c6ffe7266b732c06e0432529f99600a413644fe = AMENDMENT_SHA
          tóm tắt H3b + câu H-b + cách đọc (= D250 c) + kiểm dữ liệu thật: chép nguyên văn ở §H3b-S.0 (0a–0c):
          236 lần quét không dùng được; luật trên lần quét dùng được n 391 488, > 20 0,3998 %, > 30 0 → PASS;
          29 t0 đổi; all-NaN 0,49 → 0,62 %; H-b NaN D10/20/30 = 735/67/33 (do lên muộn 0)
Kiểm:     CLAUDE.md:134; dev HEAD fc10d9bd… index rỗng (đầu + cuối); ram_wait; RSS đỉnh 0,266 GB (cổng 0,4)
Verify:   ok; 173 object; 51 marker = 51 đơn vị dự kiến; claim toàn g001; sha lệch / thiếu / thừa 0/0/0;
          không STOP_*; SMOKE_OK.json có; github_sha = daf186a7 (marker + claim); GitHub #72 success 16:03 (người dùng báo)
Amend:    sha c19a0d40…, sid 9a3d4e3b1cb9, 236 lần quét không dùng được (danh sách = h3b_unusable_scans.json),
          > 30 phút 0, > 20 phút 0,3998 % ≤ 1 % → PASS
Parity:   35/35 MATCH, không lệch
Gold:     hid e5bc12ea4f6b, 4 tháng (2024-09/10, 2025-07/10): dòng = B0; trùng khóa 0; scan_avail > pt 0;
          prev_avail_max > pt 0; key thuộc lần quét không dùng được 0; 27 cột = pre_registered; meta g2_violations 0;
          lần quét không dùng được 14/59/9/1 = danh sách amend; thời gian mất dữ liệu 2025-10-12..31 toàn NaN
Fit/cổng: B0 99 (thứ tự P4FG) / H-a 115 / H-b 106 / H-c 103 / H-all 126 — đều đúng spec; 0 cột oracle_/conv;
          sel-a/b/c đã chạy và ghi bản ghi; SELECTION.json (có amendment_sha); drill ok
Chi phí:  Actions 16,05 phút (người dùng báo) so với ước ≈ 69 (H3) / 73 (H3b); p4h 13716a08e31b ước lại 186 / 147 phút
          (mã: 193 / 154) ≤ 250, cứng 320; RUNBOOK không đổi
R2:       lake/v1 6,0843 GB; table_v4_him/hid=e5bc12ea4f6b 136,9 MB; runs/p4h_smoke/99a0e88b71fb 2,2 MB
D-entry:  D254 (sự kiện + sai lệch quy trình: §H3b chưa được hub duyệt trước push/dispatch; duyệt lại ở H3b-S)
READY FOR p4h 13716a08e31b: YES (dispatch 1/2 + 2/2 chỉ sau khi hub duyệt báo cáo này; agent không dispatch)
```

## §H4-fix — `b0_reproduction` tải OOF của fit chạy ở part kia (train #73/#74, run `13716a08e31b`) (2026-12-04)

Phê duyệt: CLAUDE.md:136 ("Approved for P4H H4 fix (user, 2026-12-04)"). Không truy cập R2, không mạng, không lệnh git ghi, không dispatch.

**Sự kiện.** Run `p4h` `13716a08e31b` (GitHub `train` #73 = part 1/2, #74 = part 2/2, commit `daf186a7`) chạy xong 45 fit mỗi part, rồi CẢ HAI part lỗi ở cổng `sel-a`: `FileNotFoundError` tại `src/models/p4h_model.py:828` trong `b0_reproduction()`. Hàm đọc `reports/p4h_model/oof/<B0 uid>.parquet` từ đĩa cục bộ, nhưng với n = 2 thì một nửa số fit B0 chạy ở part kia nên OOF chỉ có trên R2. `p4fg_gates.fold_pred` đã fetch-if-missing; `b0_reproduction` (chỉ báo cáo, chỉ chạy ở run đầy đủ, bỏ qua ở smoke) thì không, nên smoke #72 không phát hiện được. Không có marker `sel-a`, không có tệp STOP. ≈ 188 phút runner bị mất.

| Bước | Kết quả | Bằng chứng (lệnh → đầu ra chính) |
|---|---|---|
| 1 Kiểm tra khởi đầu | PASS | `reports/p4h/h4_start_checks.txt`: dev HEAD `fc10d9bd…` (không đổi so với D233), index rỗng; public HEAD = origin/main = `daf186a7…`, status rỗng; prereg `c991d867…`, AMENDMENT_SHA = sha tệp = `c19a0d40…` (dev = public) |
| 2 Run id TRƯỚC | PASS | `h3_runids.py` → `h4_runids_before_{dev,public}.json`: p4h_smoke `99a0e88b71fb`, p4h `13716a08e31b`, hid `e5bc12ea4f6b`; P4FG `2949c17e1723`/`62d8a811ac58`/`0d1494a0c6bd`, himawari `81bb7fe3a686`/`3029cbd7c290`, sid `9a3d4e3b1cb9` |
| 3 Sửa | PASS | đúng một dòng được thay bằng khối fetch-if-missing do hub chỉ định (`diff` với `daf186a7`: chỉ dòng 828 → 828-832) |
| 4 Test hồi quy | PASS | `test_b0_reproduction_fetches_oof_of_other_part` được thêm nguyên văn vào cuối `tests/test_p4h_job.py` |
| 5 Chứng minh test | PASS | `reports/p4h/h4_prove_test.txt`: bản cũ (`daf186a7`, sha256 `98185644…`) → `FileNotFoundError: …\reports\p4h_model\oof\fit-b15x500-s2024-lead0-thr2p5.parquet` (FAIL); bản sửa (sha256 `3ca5e85d…`) → `1 passed` |
| 6 Test | PASS | dev: test_p4h_gold 16/16, test_p4h_job 17/17, test_p4h_fit_synthetic 1/1, test_p4fg_rules 18/18, test_p4fg_job 16/16, test_cloud_train 28/28, test_himawari_job 14/14; public: test_p4h_job 17/17, test_p4h_gold 16/16, test_p4h_fit_synthetic 1/1; RSS đỉnh ≤ 0,375 GB (`h4_test_*.json`) |
| 7 Run id SAU | PASS | dev = public: p4h_smoke **`ccd2d8fa19bd`**, p4h **`c1858f5d8e56`**, hid `e5bc12ea4f6b` (không đổi); P4FG/himawari/sid không đổi — đúng kỳ vọng |
| 8 Quét đọc cục bộ | PASS | `reports/p4h/h4_scan_local_reads.md`: cmp / fss / figs / compare-done / stage_v1b / sel đều đọc qua `read_json`, `fold_pred`, `base_rows`, `_local_csv` (fetch-if-missing) hoặc `source_get` (luôn tải từ run nguồn P4FG); không còn lệnh đọc nào thiếu fetch |
| 9 Tài liệu | PASS | RUNBOOK §P4H bước H4 fix (#8c/#9c/#10c; #9b/#10b = thất bại/đã thay thế); DECISIONS D255; STATUS; P4H_PROGRESS |
| 10 Công bố | PASS | `h2_publish_scan.py` → `h4_publish_scan.json` 0 phát hiện; sync dry (5 changed) → copy → dry (0 changed); public status = đúng 5 tệp (`h4_public_status_after.txt`) |

Ghi chú (quyết định riêng của agent, D255):
- `src/models/p4h_model.py` chưa được theo dõi ở dev HEAD `fc10d9bd`, nên bản "cũ" lấy từ `HEAD:` của cây công khai (`daf186a7`, trùng từng byte với bản dev trước khi sửa). Lệnh hoán tệp trong cây làm việc bị từ chối quyền, nên bản cũ được nạp làm module `src.models.p4h_model` thay thế trong một tiến trình riêng (script ở scratchpad); cây làm việc không bị đụng tới.
- `test_p4h_fit_synthetic` in ra `ValueError: I/O operation on closed file` SAU dòng RESULT (lúc tắt interpreter, logging); exit 0, 1/1 passed. Không phải lỗi test. NEEDS_REVIEW (nhỏ, có từ trước).
- Đồng bộ DECISIONS/STATUS cũng đưa lên public dòng D254 và khối STATUS H3b-S (phiên H3b-S không có quyền sync).
- `git diff` (tracked) ở dev không đổi so với lúc bắt đầu: 2 tệp sửa chưa được theo dõi ở dev; thay đổi chỉ chạm 2 tệp mã/test này (đối chiếu với `daf186a7`: `p4h_job.py`, `p4h_him.py`, `p4h_amend.py`, `p4h.py` không đổi).

**Lệnh cho người dùng (PowerShell; agent KHÔNG chạy):**

```powershell
cd D:\hanoi-rain-lakehouse-public
git add -- src/models/p4h_model.py tests/test_p4h_job.py docs/agent_runs/RUNBOOK_CLOUD_TRAINING.md docs/agent_runs/DECISIONS.md docs/agent_runs/STATUS.md
git commit -m "fix(p4h): b0_reproduction fetches OOF of fits run in the other part (train #73/#74); run ids ccd2d8fa19bd / c1858f5d8e56"
git push origin main
```

Sau khi push: dispatch `p4h_smoke` / `1/1` / `false` / `true` (RUNBOOK #8c, run `ccd2d8fa19bd`). `p4h` 1/2 + 2/2 (#9c/#10c, run `c1858f5d8e56`) chỉ sau khi hub duyệt smoke. Không dispatch lại `13716a08e31b`.

### BẢN TỔNG HỢP — P4H H4 fix (2026-12-04)

- **Kết quả: PASS.** Dừng chờ người dùng commit + push; không dispatch.
- Nguyên nhân lỗi #73/#74: `b0_reproduction` (cổng `sel-a`, chỉ ở run đầy đủ) đọc OOF B0 từ đĩa cục bộ, trong khi với 2 part một nửa fit B0 nằm ở part kia, tức chỉ có trên R2. Mất ≈ 188 phút runner; không marker, không STOP.
- Sửa: fetch-if-missing (cùng mẫu với `fold_pred`), 1 dòng → 5 dòng; thêm 1 test hồi quy (FAIL trên `daf186a7`, PASS sau sửa).
- Test: dev 7 tệp (110/110), public 3 tệp (34/34) đều PASS; RSS ≤ 0,375 GB.
- Run id mới: `p4h_smoke` `ccd2d8fa19bd`, `p4h` `c1858f5d8e56`; hid `e5bc12ea4f6b` không đổi (Gold dùng lại); prereg `c991d867…`, amendment `c19a0d40…`, P4FG/himawari không đổi.
- Quét: không còn lệnh đọc cục bộ nào thiếu fetch trong các cổng cmp/fss/figs/compare-done/stage_v1b.
- Công bố: 0 phát hiện bí mật/PII; public có đúng 5 tệp thay đổi.
- Việc tiếp theo: người dùng chạy 3 lệnh git ở trên → dispatch #8c → hub duyệt smoke → #9c/#10c.

---

## §H4 — Duyệt run đầy đủ `p4h` `c1858f5d8e56` (GitHub `train` #76 part 1/2, #77 part 2/2) (2026-12-05)

Phê duyệt: CLAUDE.md:138 "Approved for P4H H4 review (user, 2026-12-05)". Chỉ sự kiện: áp dụng nguyên văn luật đăng ký trước; không đề xuất, không tinh chỉnh, không diễn giải. Nhãn mưa là IMERG (ước lượng vệ tinh), không phải trạm đo; đây là dự báo mưa tức thời 30/60 phút, không phải xác suất ngập. Không đọc dữ liệu 2026; không ghi R2; không sửa mã; không lệnh git ghi; không dispatch; không sync. Mọi lệnh Python chạy sau `scripts/p4fg/ram_wait.py`; cổng RSS 0,4 GB (đỉnh ≤ 0,091 GB).

### H4.0 Kiểm tra đầu / cuối (`reports/p4h/h4r_checks.py` → `h4r_start_checks.txt`, `h4r_end_checks.txt`) — PASS

| Mục | Kết quả (đầu = cuối) |
|---|---|
| Dòng phê duyệt | CLAUDE.md:138 có mặt |
| Dev | HEAD `fc10d9bdeea7d09ff99b97e552ab415b86d7cbc1`, nhánh `feat/met-dataset`, index rỗng (0 tệp staged) |
| Public | HEAD = origin/main = `780be07f2bc3aa8a2533bf07dc6b41ec92324ee6` (2026-12-04T21:26+07, "fix(p4h): b0_reproduction …"); status rỗng |
| prereg sha | `c991d867…a134` tại HEAD và tại `2d70f940` (khớp) |
| amendment sha | `c19a0d40…44fe` tại HEAD và tại `daf186a7` (khớp) |
| run id (cây public) | `p4h_job.run_id_for('p4h')` = **`c1858f5d8e56`** (khớp); `p4h_smoke` `ccd2d8fa19bd`, hid `e5bc12ea4f6b`, himawari_backfill `3029cbd7c290`, p4fg `62d8a811ac58` |

Ghi chú quy trình: lần chạy đầu của script gọi nhầm `cloud_train.run_id_for('p4h')` (hàm chung, không phải hàm của job P4H) → `f445ada2de93`; đã sửa script dùng `p4h_job.run_id_for` như `reports/p4h/h3_runids.py`; tệp kết quả bị ghi đè bằng lần chạy đúng.

### H4.1 Verify (`fetch_gated.py --job p4h --run-id c1858f5d8e56 --verify` → `reports/p4h/h4r_fetch_verify.txt`; mirror `reports/p4h/cloud/p4h/c1858f5d8e56/`; `h4r_markers.py` → `h4r_markers.json`) — PASS

- 585 object (436 909 074 B); `ok: true`; marker **143** = 143 đơn vị dự kiến; outputs 279; sha_mismatch 0, missing 0, unlisted 0; `summary.json` có; `COMPARE_DONE.json` có; `SELECTION.json` có; `done.json` không (đúng thiết kế, run dừng ở COMPARE_DONE); không tệp `STOP_*`.
- Claim: 143 thư mục claim = 143 marker, tất cả `g001`; claims_superseded []. 3 scratch attempt của part 2 (`47364352724-1-3290-…`: figs, compare, g2 — các đơn vị part 1 thắng).
- `github_sha` của toàn bộ 143 marker và claim = `780be07f…`. `parts.json`: parts = 2.
- Marker theo part: part 1 (#76, `47364306453`) 73, part 2 (#77, `47364352724`) 70; mỗi part 36 fit thật + 9 alias `sc` = 45 fit (khớp log người dùng báo 45 + 45).
- Part ghi marker cổng: **part 1** — `g2`, `sel-a`, `sel-c`, `cmp`, `fss`, `figs`, `compare-done`; **part 2** — `preflight`, `amend-check`, `parity`, `sel-b`.
- Các dòng log (end lines missing 0, lost 0, output_mismatch 0, compare_complete true) là số người dùng báo; agent chỉ kiểm được `compare_complete: true` trong `summary.json`.

### H4.2 Tiền kiểm do run ghi — PASS

- `amend/amend_latency.json`: 348 ngày manifest (2024-05-01..2025-10-11); luật đăng ký trước trên mọi object: > 30 phút 1 715, > 20 phút 0,8724 % → `pass false` (như BR); chấp nhận theo sửa đổi 1 trên lần quét dùng được: **236** lần quét không dùng được (1 888 object loại), > 20 phút 1 565 = **0,3998 %**, **> 30 phút 0**, max 29,917 phút → `pass true`.
- `preflight.json`: backfill_gate path `amendment_1`, amend_check pass, 348 ngày, missing_dq 0, `ok_budget` true (dự kiến 7,827 GB ≤ 10), `ok_backfill` true; 47 pixel thành phố + 177 ring.
- `parity_check.json`: **35/35** MATCH (tham chiếu B0 b15x500 của p4fg `b78c32e05627`), pass true.
- `g2/summary.json`: 18 phân vùng, 17 802 624 hàng, **violations 0**, duplicates 0, a1_equal true (max |diff| 0), inner_cv_ok true.
- Gold `table_v4_him` hid `e5bc12ea4f6b` — 12 `meta.json` đọc trực tiếp từ R2 (`h4r_r2.py` → `h4r_r2.json`) và so từng trường với bản job ghi (`gold_him/meta-*.json`): khớp 12/12; rows = b0_rows 12/12; g2_violations 0 12/12; amendment_sha = `c19a0d40…` 12/12; số lần quét không dùng được theo tháng 98/24/0/7/14/59 (2024-05..10), 0/1/9/11/12/1 (2025-05..10), tổng 236.

### H4.3 Fit (`h4r_tables.py` → `h4r_fits.json`)

| spec | đơn vị | n_features | resolved_spec | resolved_from | cột Himawari | cột oracle | cột conv | inner_at_cap max |
|---|---|---|---|---|---|---|---|---|
| b15x500 (B0) | 18 | 99 | b15x500 | — | 0 | 0 | 0 | 0 |
| ha | 18 | 115 | ha | — | 16 | 0 | 0 | 0 |
| sb | 18 | 122 | **hab** | **sel-a** | 23 | 0 | 0 | 0 |
| sc | 18 (alias) | — | **habc** (alias `fit-habc-…`) | **sel-b** | — | — | — | — |
| habc (H-all) | 18 | 126 | habc | — | 27 | 0 | 0 | 0 |

- sb được resolve từ trạng thái sel-a chọn (H-a accepted → ab = `hab`); sc được resolve từ trạng thái sel-b chọn (ab accepted → abc = `habc`, trùng H-all nên dùng alias, thời gian 0 s). Mọi fit: `oracle` false, `dataset.conv` rỗng.
- `median_rounds` theo fold/frame/ngưỡng (s2024 F0/F30/F60 × 0,5/2,5/7,6 rồi s2025):
  - b15x500: 102 140 104 · 103 109 161 · 130 117 164 | 122 106 65 · 98 78 54 · 93 93 70
  - ha: 143 137 63 · 128 87 160 · 116 95 237 | 85 134 112 · 94 100 78 · 82 99 89
  - sb: 102 132 74 · 132 105 388 · 136 122 142 | 91 199 116 · 78 166 91 · 80 122 69
  - habc: 247 170 86 · 289 186 147 · 188 184 215 | 172 193 168 · 172 191 198 · 171 185 78
  - sc: alias habc (18/18).

### H4.4 Chọn mô hình (trọng tâm; `compare/sel_{a,b,c}.json`, `selection_chain.json`; tái đánh giá độc lập `h4r_sel_recheck.py` → `h4r_sel_recheck.json`)

Luật (nguyên văn `pre_registered.selection`, giống P4G.5): pooled log-loss 2,5 CI90 trên < 0,0; mỗi frame log-loss 2,5 CI90 trên ≤ 0,0005; mỗi frame CSI 2,5 CI90 dưới ≥ −0,005; mỗi frame ΔPOD 7,6 ≥ −0,02; mỗi frame ΔCSI 7,6 ≥ −0,01 (Δ = ứng viên − hiện tại; bootstrap block local_day, 1 000 lần, CI 0,90, seed 42).

**sel-a** — ứng viên `Model1-B+H-a` (ha) vs hiện tại `Model1-B` (b15x500)
- pooled Δlog-loss −0,028313 [−0,033452; **−0,023198**] < 0 ✔
- 2,5: F0 Δlog-loss −0,030760 [−0,036318; −0,025430] ✔, ΔCSI +0,08767 [**+0,06897**; +0,10765] ✔ · F30 −0,029343 [−0,034713; −0,023978] ✔, +0,08840 [+0,06959; +0,10764] ✔ · F60 −0,024835 [−0,029736; −0,019884] ✔, +0,07847 [+0,06144; +0,09578] ✔
- 7,6: ΔPOD F0 +0,20275 / F30 +0,18154 / F60 +0,15456 ✔; ΔCSI F0 +0,12318 / F30 +0,09378 / F60 +0,07549 ✔
- 13/13 đạt → **accept = true**; current_after = `Model1-B+H-a` (ha).

**sel-b** — ứng viên `Model1-B+H-ab` (sb → hab) vs hiện tại `Model1-B+H-a`
- pooled Δlog-loss −0,000653 [−0,000977; **−0,000344**] < 0 ✔
- 2,5: F0 −0,000174 [−0,000546; **+0,000218**] ≤ 0,0005 ✔, ΔCSI +0,00316 [**−0,0000574**; +0,00655] ≥ −0,005 ✔ · F30 −0,000350 [−0,000830; +0,000121] ✔, +0,00055 [−0,00232; +0,00361] ✔ · F60 −0,001434 [−0,001906; −0,001010] ✔, +0,00523 [+0,00249; +0,00789] ✔
- 7,6: ΔPOD F0 +0,02402 / F30 +0,00370 / F60 **−0,00701** (≥ −0,02 ✔); ΔCSI F0 +0,00243 / F30 +0,00339 / F60 +0,00185 ✔
- 13/13 đạt → **accept = true**; current_after = `Model1-B+H-ab` (sb).

**sel-c** — ứng viên `Model1-B+H-abc` (sc → habc) vs hiện tại `Model1-B+H-ab`
- pooled Δlog-loss −0,005174 [−0,006433; **−0,004006**] < 0 ✔
- 2,5: F0 −0,006591 [−0,008126; −0,005187] ✔, ΔCSI +0,00908 [+0,00348; +0,01523] ✔ · F30 −0,005894 [−0,007351; −0,004525] ✔, +0,01021 [+0,00422; +0,01654] ✔ · F60 −0,003036 [−0,003979; −0,002136] ✔, +0,00509 [+0,00144; +0,00865] ✔
- 7,6: ΔPOD F0 **−0,03815** (< −0,02 ✘) / F30 **−0,02367** (< −0,02 ✘) / F60 −0,00609 ✔; ΔCSI F0 −0,00995 ✔ / F30 +0,00094 ✔ / F60 −0,00912 ✔
- 11/13 đạt; trượt `F0_pod76`, `F30_pod76` → **accept = false** (rejected); current_after = `Model1-B+H-ab` (sb).

**selection_chain.json:** steps h_a accepted, h_b accepted, h_c rejected; `model_p4h` = `Model1-B+H-ab`; specs 2024 = sb, 2025 = sb.

**Tái đánh giá độc lập:** luật đọc từ `git show HEAD:configs/model_p4h.yaml` của cây public (sha `c991d867…` kiểm lại), số lấy từ sel_*.json, quy ước hậu tố `_lt` = <, `_max` = ≤, `_min` = ≥; kiểm thêm ΔPOD/ΔCSI 7,6 = new − cur. Kết quả: 13/13, 13/13, 11/13 (trượt F0_pod76, F30_pod76); từng mục check, accept, current_before/after và chuỗi đều **trùng với job; disagreements = []**. Không có bất đồng → không STOP.

**Verdict (luật đăng ký trước, nguyên văn): `model_p4h = Model1-B+H-ab`.**

### H4.5 Bảng chỉ báo cáo (`reports/p4h/h4r_tables.md`; nguồn `compare/comparison_table_full.csv`, `oracle_gap.csv`, `fss/fss_models.csv`, `selection.json`) — *report only, not a selection input*

47 pixel thành phố, hàng eval IMERG Final, LOSO 2024 + 2025. Trong bảng của job, "H-b" (sb) là model_p4h; "H-c" (sc) trùng hệ số với "H-all" (habc) vì alias. Oracle không có hàng riêng trong bảng so sánh; CSI oracle (B) lấy từ `oracle_gap.csv`.

2,5 mm/h — CSI / POD / 1−FAR / bias / log-loss (cal) / BSS (cal):

| model | F0 | F30 | F60 |
|---|---|---|---|
| v1 (B) | 0,3005 / 0,5313 / 0,4089 / 1,299 / 0,16446 / 0,2324 | 0,2774 / 0,4987 / 0,3847 / 1,296 / 0,17039 / 0,2059 | 0,2528 / 0,4778 / 0,3493 / 1,368 / 0,17651 / 0,1783 |
| Model 1-B (B0) | 0,3083 / 0,5317 / 0,4231 / 1,257 / 0,16197 / 0,2446 | 0,2828 / 0,4908 / 0,4002 / 1,226 / 0,16828 / 0,2149 | 0,2569 / 0,4708 / 0,3612 / 1,304 / 0,17389 / 0,1902 |
| H-a | 0,3959 / 0,6029 / 0,5356 / 1,126 / 0,13121 / 0,3716 | 0,3712 / 0,5623 / 0,5220 / 1,077 / 0,13893 / 0,3395 | 0,3354 / 0,5329 / 0,4750 / 1,122 / 0,14906 / 0,2950 |
| H-b = model_p4h | 0,3991 / 0,5878 / 0,5542 / 1,061 / 0,13103 / 0,3731 | 0,3717 / 0,5697 / 0,5169 / 1,102 / 0,13858 / 0,3401 | 0,3406 / 0,5347 / 0,4840 / 1,105 / 0,14762 / 0,3017 |
| H-c = H-all | 0,4082 / 0,6306 / 0,5364 / 1,176 / 0,12444 / 0,3915 | 0,3820 / 0,6098 / 0,5055 / 1,206 / 0,13269 / 0,3574 | 0,3457 / 0,5560 / 0,4775 / 1,164 / 0,14459 / 0,3093 |
| persistence | 0,2760 / 0,4213 / 0,4445 / 0,948 / — / — | 0,2464 / 0,3852 / 0,4061 / 0,949 / — / — | 0,2112 / 0,3943 / 0,3125 / 1,262 / — / — |
| CSI oracle (B) | 0,3540 | 0,3482 | 0,3507 |

7,6 mm/h — CSI / POD / 1−FAR / bias (log-loss, BSS trong `h4r_tables.md`):

| model | F0 | F30 | F60 |
|---|---|---|---|
| v1 (B) | 0,0642 / 0,1419 / 0,1051 / 1,351 | 0,0560 / 0,1252 / 0,0921 / 1,360 | 0,0452 / 0,0925 / 0,0813 / 1,137 |
| Model 1-B (B0) | 0,0846 / 0,2199 / 0,1208 / 1,820 | 0,0808 / 0,2254 / 0,1119 / 2,014 | 0,0644 / 0,1826 / 0,0905 / 2,018 |
| H-a | 0,2077 / 0,4227 / 0,2901 / 1,457 | 0,1746 / 0,4070 / 0,2342 / 1,738 | 0,1399 / 0,3372 / 0,1930 / 1,747 |
| H-b = model_p4h | 0,2102 / 0,4467 / 0,2842 / 1,572 | 0,1780 / 0,4107 / 0,2391 / 1,718 | 0,1417 / 0,3302 / 0,1990 / 1,659 |
| H-c = H-all | 0,2002 / 0,4085 / 0,2820 / 1,449 | 0,1789 / 0,3870 / 0,2497 / 1,550 | 0,1326 / 0,3241 / 0,1833 / 1,768 |
| persistence | 0,0962 / 0,2896 / 0,1259 / 2,300 | 0,0786 / 0,2408 / 0,1045 / 2,304 | 0,0594 / 0,2404 / 0,0731 / 3,289 |
| CSI oracle (B) | 0,1040 | 0,1101 | 0,1071 |

Oracle gap (CSI oracle (B) − CSI; `oracle_gap.csv`): 2,5 F0/F30/F60 — Model 1-B 0,0458/0,0654/0,0938; H-a −0,0419/−0,0230/0,0153; H-b −0,0451/−0,0236/0,0101; H-c = H-all −0,0541/−0,0338/0,0050. 7,6 — Model 1-B 0,0194/0,0293/0,0427; H-a −0,1038/−0,0645/−0,0328; H-b −0,1062/−0,0679/−0,0347; H-c = H-all −0,0963/−0,0688/−0,0255. (Giá trị âm = CSI mô hình vượt CSI oracle (B) theo đúng số của job; không diễn giải thêm.)

B0 reproduction (`sel_a.json`): **identical = false**; 18 fit; **max |p_raw diff| = 0,0** ở cả 18; median_rounds bằng 18/18, số hàng bằng 18/18; Platt bằng 13/18 (khác: s2024 F0 0,5; s2024 F30 7,6; s2024 F60 0,5; s2025 F60 0,5; s2025 F60 2,5); cut bằng 16/18 (khác: s2024 F30 7,6; s2025 F60 2,5). Ghi chú job: "report only (not a selection input)".

Shadow gate (D189; `selection.json`) model_p4h vs v1 (B): mục 2,5 trên toàn bộ hàng eval; mục 7,6 trên tập ngày sự kiện gộp (Yagi + các ngày ướt nhất mỗi mùa, theo `p4fg_gates.shadow_for_model2`, đúng định nghĩa D189).

| frame | log-loss CI90 trên (≤ 0,0005) | CSI CI90 dưới (≥ −0,005) | BSS cal (> 0) | ΔPOD 7,6 sự kiện (≥ −0,02) | ΔCSI 7,6 sự kiện (≥ −0,01) | tất cả |
|---|---|---|---|---|---|---|
| F0 | −0,02795 | +0,0784 | 0,3731 | +0,3810 | +0,2010 | ✔ |
| F30 | −0,02634 | +0,0750 | 0,3401 | +0,3465 | +0,1733 | ✔ |
| F60 | −0,02375 | +0,0700 | 0,3017 | +0,2915 | +0,1384 | ✔ |

→ pass = true, complete = true. Matmo (nhãn Late, cờ cho hub, không bao giờ tự động fail): csi76_F0_drop = −0,0335, flag = false.

FSS 7,6 mm/h (339 ngày; CI90 trong `h4r_tables.md`) 3×3 / 5×5:

| model | F0 | F30 | F60 |
|---|---|---|---|
| v1 (B) | 0,1623 / 0,1866 | 0,1479 / 0,1743 | 0,1213 / 0,1437 |
| persistence | 0,2277 / 0,2543 | 0,1913 / 0,2166 | 0,1431 / 0,1604 |
| Model 1-B | 0,2052 / 0,2283 | 0,1919 / 0,2127 | 0,1544 / 0,1714 |
| H-a | 0,4503 / 0,4994 | 0,3878 / 0,4317 | 0,3259 / 0,3660 |
| H-b = model_p4h | 0,4457 / 0,4920 | 0,3976 / 0,4426 | 0,3339 / 0,3782 |
| H-c = H-all | 0,4418 / 0,4936 | 0,4053 / 0,4583 | 0,3176 / 0,3608 |

### H4.6 2025-10 thứ cấp (IMERG Late; Himawari NaN 10-12..31 theo outage đăng ký trước)

Job không ghi bảng chỉ số riêng cho 2025-10. Giá trị duy nhất có dùng vai trò `secondary` là cờ Matmo của shadow gate (−0,0335, flag false) ở trên. Không tính lại: **NOT MEASURED**. 2025-10 không đi vào bất kỳ phép chọn nào (`selection_months` "2025-10 never"; fit JSON: "held-out: IMERG Final (Late for 2025-10, secondary)").

### H4.7 Chi phí (`h4r_markers.json`, `h4r_cost.txt`, `h4r_r2.json`)

- Actions (người dùng/GitHub báo): 1 h 40 m 45 s = **100,75 phút mỗi part** (tổng 201,5). Ước lượng: theo mã (`plan_estimate`) 192,8 / 153,8 phút; theo smoke 186 / 147 phút.
- Tổng giây đơn vị từ marker: part 1 85,18 phút (73 đơn vị), part 2 87,35 phút (70 đơn vị); marker đầu 15:27:10Z, cuối 17:04:02Z (2026-12-04).
- Giây trung bình / đơn vị: fit b15x500 105,2 (max 142,4); ha 132,5 (202,8); sb 137,2 (208,1); habc 175,9 (248,3); sc alias 0,0; him 0,6; nwp 0,2; feat 0,2; base 2,5. Cổng: preflight 27,4; amend-check 76,0; g2 27,4; parity 29,0; sel-a 79,6; sel-b 27,6; sel-c 34,2; cmp 82,9; fss 23,8; figs 0,5; compare-done 0,0.
- R2 (ListObjectsV2, chỉ khoá + kích thước, 2026-12-05T01:05Z): `lake/v1/` **7,1885 GB** (23 879 object); `runs/p4h/c1858f5d8e56/` **0,4369 GB** (585 object); tất cả `runs/p4h/` 0,7655 GB (984 object, gồm run `13716a08e31b` đã thay thế); `table_v4_him/hid=e5bc12ea4f6b/` 0,4728 GB (24 object). (`preflight.json` ghi `bucket_total_bytes` 7 649 774 880 lúc bắt đầu run — con số do job đo, không cùng phạm vi tiền tố với phép list `lake/v1/` này; không đối chiếu thêm.)

### H4.8 Hình do job ghi (`files/reports/p4h_model/figs/`)

- `csi_models.png`: hai ô cột CSI 2,5 và 7,6 mm/h theo F0/F30/F60 cho v1B, Model 1-B, +H-a, +H-b, +H-c, Model 1-B + toàn bộ Himawari (chỉ báo cáo), persistence. Chú giải đặt đè lên phần trên các cột F30/F60 của ô 2,5.
- `selection_steps.png`: Δlog-loss 2,5 (ứng viên − hiện tại) kèm CI90 cho h_a (accepted), h_b (accepted), h_c (rejected).

### H4.9 Tệp bằng chứng

`reports/p4h/h4r_checks.py`, `h4r_start_checks.txt`, `h4r_end_checks.txt`, `h4r_fetch_verify.txt`, `h4r_markers.py`, `h4r_markers.json`, `h4r_r2.py`, `h4r_r2.json`, `h4r_sel_recheck.py`, `h4r_sel_recheck.json`, `h4r_tables.py`, `h4r_fits.json`, `h4r_tables.md`, `h4r_cost.txt`; mirror `reports/p4h/cloud/p4h/c1858f5d8e56/`. DECISIONS D256. Tệp phụ `reports/p4h/_status_tmp` (bản sao tạm của STATUS.md mới, tạo khi chèn mục STATUS lên đầu) được để lại vì quy tắc cấm xoá tệp (CLAUDE.md §5.3); không có nội dung mới.

### BẢN TỔNG HỢP — P4H H4 review (2026-12-05)

- **Kết quả: PASS (chỉ sự kiện).** Run `p4h` `c1858f5d8e56` hợp lệ; DỪNG, không dispatch.
- Kiểm tra đầu/cuối: dev `fc10d9bd…`, index rỗng; public HEAD = origin/main = `780be07f…`, status rỗng; prereg `c991d867…` và amendment `c19a0d40…` khớp trong commit đã push; `run_id_for('p4h')` = `c1858f5d8e56`.
- Verify: 585 object, 143/143 marker, claim đều `g001`, sha_mismatch / missing / unlisted = 0/0/0, không STOP; có SELECTION.json và COMPARE_DONE.json; github_sha = `780be07f…`; parts = 2.
- Tiền kiểm: amend-check PASS (236 lần quét không dùng được; > 30 phút 0; > 20 phút 0,3998 %); parity 35/35; g2 violations 0; Gold 12 tháng: rows = B0, g2_violations 0, amendment_sha đúng; bản R2 khớp bản job ghi.
- Fit: B0 99 cột, ha 115, sb → hab 122 (resolve từ sel-a), sc → alias habc (resolve từ sel-b), habc 126; cột oracle / conv = 0.
- Chọn: sel-a accepted (13/13), sel-b accepted (13/13), sel-c rejected (11/13; trượt ΔPOD 7,6 F0 −0,0381 và F30 −0,0237 so với ngưỡng −0,02). Tái đánh giá độc lập trùng khớp hoàn toàn với job.
- Chỉ báo cáo: shadow gate D189 model_p4h vs v1 (B) pass; B0 reproduction identical = false (p_raw khác 0,0; Platt khác 5/18, cut khác 2/18); 2025-10: job không ghi bảng riêng (NOT MEASURED).
- Chi phí: 100,75 phút mỗi part (ước lượng 192,8 / 153,8 theo mã; 186 / 147 theo smoke); R2 `lake/v1/` 7,1885 GB; run 0,4369 GB.
- Verdict (pre-registered, verbatim): model_p4h = Model1-B+H-ab
- Next decision belongs to hub + user (H5 / eval_2026_p4h if a step was accepted; otherwise Model 1-B remains challenger)

## §H5-prep — Đăng ký trước đánh giá 2026 có model_p4h + mã job final fit `p4h_final_smoke` / `p4h_final` (2026-12-05)

Phạm vi: CLAUDE.md §8 "Approved for P4H H5-prep (user, 2026-12-05)" (dòng 140). Không R2, không mạng, không đọc/liệt kê dữ liệu 2026, không lệnh git ghi, không dispatch. Mọi lệnh Python chạy sau `scripts/p4fg/ram_wait.py`; RSS đỉnh của mọi bước ≤ 0,331 GB (< 0,4). Nhãn là IMERG (ước lượng vệ tinh), không phải trạm đo; đây là dự báo tức thời mưa ngắn hạn, không phải xác suất ngập.

Ghi chú về bằng chứng (D258-1): dòng phê duyệt không liệt kê `reports/p4h/`, nên các tệp bằng chứng của khối này (`start_checks.txt`, `end_checks.txt`, `b0_repro.json`, `estimate.json`, `test_*.json`, `runids_*.json`, `publish_scan.json`, `sync_*.txt`, `public_status_after.txt`) nằm ở scratchpad phiên (ngoài repo, có thể bị xoá khi khởi động lại); số liệu chính được chép dưới đây. Các script đã có `reports/p4h/h2_run_test.py` và `h2_publish_scan.py` chỉ được chạy (đầu ra ghi ra scratchpad).

### H5P.0 Kiểm tra đầu khối — PASS

| Mục | Kết quả |
|---|---|
| Dòng phê duyệt | CLAUDE.md:140 |
| Dev | HEAD `fc10d9bdeea7…`, nhánh `feat/met-dataset`, index rỗng (0 tệp staged) |
| Public | HEAD = origin/main = `780be07f2bc3…`, status rỗng |
| `configs/model_p4h.yaml` pre_registered | `c991d8673b89…` (dev = public) |
| `configs/p4h_amendment_1.yaml` amendment | `c19a0d40fd5d…` (dev = public) |
| `configs/eval_2026_preregistered.yaml` (D215, cả tệp) | `06c4131e3268…` = giá trị trong DECISIONS D215; sha byte tệp `fcd8da98c74b…` |

Lệnh: `python <scratchpad>/h5p/checks.py <out>` (git rev-parse / diff --cached / status; sha256(json.dumps(yaml, sort_keys=True))).

### H5P.1 `configs/eval_2026_p4h_preregistered.yaml` — PASS

Tệp mới, viết 2026-12-05 trước khi đọc bất kỳ dữ liệu 2026 nào. **sha256(json.dumps(yaml, sort_keys=True)) = `8eeceb6a45cae936a29cc99d8281eab39b6ee19d0ffd2352ad44c227f4661fb1`** (tính hai lần, trùng; tính lại trên bản công khai sau sync: trùng). DECISIONS D257.

| Khối | Nội dung (dạng dữ liệu) |
|---|---|
| references | D215 (đường dẫn + sha `06c4131e…`, vai trò R1, không đổi); prereg `c991d867…`; amendment 1 `c19a0d40…`; run H4 `c1858f5d8e56`, commit `780be07f`, verdict nguyên văn "model_p4h = Model1-B+H-ab", spec sb → hab, 122 cột; shadow gate D189 pass |
| period / inputs | 2026-05-01..10-31; GSMaP NOW + NWP như D215; Himawari `noaa-himawari9` AHI-L2-FLDK-ISatSS Sectorized_CMI C13 + C08, tile T016/T017/T026/T027, cùng mã Silver (`himawari_backfill.silver_id()` phải ra sid huấn luyện `9a3d4e3b1cb9`, khác → dừng và hỏi), availability = luật đăng ký trước + sửa đổi 1 |
| version_check_first | (a) GSMaP V8/V9 của D215 nguyên văn; (b) Himawari: satellite_id `GOES-H9` (nguyên văn H0b/H2-S), offset tile (1100,550)/(1100,1100)/(1650,550)/(1650,1100), tile 550 × 550, scale/offset C13 0,064208984375/69,0 và C08 0,12353515625/69,0, chấp nhận amendment 1 trên object 2026 (> 20 phút ≤ 1 %, > 30 phút = 0 trong lần quét dùng được); sai → dừng, báo cáo trước đánh giá |
| labels | như D215 (primary `imerg_late_v07`, secondary `imerg_final_v07`, không trộn; độ phủ theo tháng) |
| models | v1 (chính thức); model2 = Model 1-B (ứng viên D215); model_p4h = Model1-B+H-ab final fit (`models/v2_candidate/model_p4h/`); persistence |
| evaluation | như D215 (47 pixel city, khung 0/30/60, ngưỡng 2,5 chính + 7,6 mô tả, bootstrap local_day 1000 / 0,90 / seed 42, cut riêng cố định trước của mỗi mô hình); hàng = mọi (pixel, t0) có nhãn và đầu vào set B của mọi mô hình; hàng thiếu Himawari KHÔNG bị loại; báo cáo độ phủ Himawari theo tháng + chỉ báo cáo trên tập con có Himawari |
| decision_rule | R1 = luật thay thế D215 (model2 vs v1); R2 = cùng luật cho model_p4h vs v1; R3 = cùng luật cho model_p4h vs model2. R2 trượt → theo R1; R2 đạt + R1 trượt → model_p4h; cả hai đạt → model_p4h nếu R3 đạt, ngược lại model2; 7,6 chỉ mô tả |
| report_only / never_used | tách nguồn mưa IMERG (nếu có trường), 7,6, tập con có Himawari / event days, Matmo, REPLAY |

### H5P.2 Độ lớn sai khác tái lập B0 (chỉ báo cáo) — PASS

So 18 fit `fit-b15x500-*` của mirror `reports/p4h/cloud/p4h/c1858f5d8e56/` với mirror P4FG `reports/p4fg/cloud/b78c32e05627/`; từng tệp một (RSS đỉnh 0,221 GB). Nhãn từ `base/s<f>_lead<L>.parquet` của mirror p4h; mỗi run dùng Platt + cut của chính nó trên cùng p_raw held-out.

- p_raw held-out: max |Δ| = **0,0** ở cả 18 fit (6 841 602 hàng eval + 629 001 hàng secondary 2025-10).
- Platt / cut: 13/18 trùng tuyệt đối; 5 fit khác ở mức **epsilon máy**: max |Δa| = 2,44e-15, max |Δb| = 4,75e-15, max |Δcut| = 4,72e-16 (cut khác ở 2 fit).
- Hàng yhat khác nhau: **0** (eval, secondary và cảnh báo 7,6 lồng); **ΔCSI = 0,0** ở cả 18 fit.

| Fit | \|Δa\| | \|Δb\| | \|Δcut\| | Hàng eval | yhat khác |
|---|---|---|---|---|---|
| s2024 F0 0,5 | 0 | 3,47e-17 | 0 | 415 104 | 0 |
| s2024 F30 7,6 | 3,33e-16 | 4,36e-15 | 4,72e-16 | 415 057 | 0 (lồng: 0) |
| s2024 F60 0,5 | 2,22e-16 | 1,46e-16 | 0 | 415 010 | 0 |
| s2025 F60 0,5 | 2,22e-16 | 1,11e-16 | 0 | 345 074 | 0 |
| s2025 F60 2,5 | 2,44e-15 | 4,75e-15 | 3,05e-16 | 345 074 | 0 |

Diễn giải: cờ "B0 reproduction identical = false" của H4 (D256) chỉ do sai số dấu phẩy động khi khớp Platt / chọn cut; không đổi bất kỳ quyết định cảnh báo nào trên dữ liệu held-out.

### H5P.3 Khả thi trường nguồn mưa IMERG (chỉ báo cáo) — PASS (kết luận: chưa lưu trong Silver)

- Schema Parquet (chỉ metadata, không đọc hàng), đường dẫn cố định không liệt kê thư mục: `data/silver/met/imerg_final/date=2025-07-15/part.parquet` (40 320 hàng, 10 cột) và `imerg_late/...` (11 cột). Cột: `pixel_id, lat, lon, interval_start_utc, interval_end_utc, rain_rate_mm_h, precipitation_quality_index, source_file, is_city_pixel, is_core9_pixel` (+ `label_status` ở Late). **Chỉ có `precipitation_quality_index`; không có IRinfluence, MWprecipSource, MWobservationTime, IRprecipitation, MWprecipitation.**
- Mã: `src/processing/met_silver_builder.py:165-167` chỉ đọc `Grid/precipitation` + `Grid/precipitationQualityIndex`. Mã crop vùng giữ mọi biến 3D của lưới (`src/lake/regional_crop.py:158-165` `imerg_variables`), và đường backfill OPeNDAP yêu cầu 10 biến gồm `Intermediate/IRinfluence, IRprecipitation, MWobservationTime, MWprecipSource, MWprecipitation, precipitationUncal` (`src/ingestion/imerg_subset_collector.py:192-194`). Như vậy theo mã, các trường nguồn **có trong tệp crop Bronze vùng**, chỉ không được đưa vào Silver. Chưa mở tệp crop để xác nhận (ngoài phạm vi phê duyệt) → NOT VERIFIED trên tệp.
- Biến cần: `Grid/Intermediate/MWprecipSource` (cảm biến vi ba / 0 = không có MW), `Grid/Intermediate/IRinfluence` (trọng số IR, %), `Grid/Intermediate/MWobservationTime`; tuỳ chọn `IRprecipitation`, `MWprecipitation`.
- Chi phí ước lượng (không tải gì): không cần tải lại nếu crop có biến như mã cho thấy. Trích báo cáo-riêng từ crop cục bộ: dựng Silver IMERG mất ≈ 0,3 s/ngày (REPORT_P2B §P2B) → 521 ngày Final + 552 ngày Late ≈ 1 073 ngày ≈ 5–10 phút, RAM ≤ 0,2 GB. **Không nên sửa `met_silver_builder.py`** (mã này nằm trong chuỗi định danh Gold → đổi gold id / run id); đề xuất một bảng phụ chỉ-báo-cáo đọc trực tiếp crop. Với 2026: collector Late lấy sẵn `DAY_VARS` nên không tốn thêm request. Nếu crop thiếu biến: phải tải lại qua OPeNDAP ≈ 48 request/ngày × 1 073 ngày (khối lượng tương đương backfill IMERG ban đầu) — chỉ là ước lượng.

### H5P.4 Ước lượng runner H5 (gồm CV trong) — PASS

Hàng final: tổng `rows` của `g2/partitions.csv` (mirror `c1858f5d8e56`) cho 2024-05..10 + 2025-05..09 = 10 868 928 (3 khung) → **R_f = 3 622 976 hàng/khung** (city + vành 177). Hàng train LOSO: 1 645 056 (fold 2024, train 2025-05..09) và 1 978 368 (fold 2025, train 2024-05..10).

Công thức: sec_final = mean_f(sec_LOSO,f / W_LOSO,f) × W_final; W = Σ_khối-trong (hàng train × vòng chạy) + hàng train × median_rounds; W_final = 11 khối calendar_month × (R_f × 10/11) × trung bình vòng chạy trong của LOSO + R_f × vòng final. Giây LOSO đo từ marker của 18 fit sb (= hab, 122 cột).

| Khung | Ngưỡng | median_rounds LOSO (2024, 2025) | **Vòng final (trung vị, nửa lên)** | Giây LOSO | Ước lượng final |
|---|---|---|---|---|---|
| F0 | 0,5 | 102, 91 | **97** | 127,3 / 156,5 | 9,84 phút |
| F0 | 2,5 | 132, 199 | **166** | 111,1 / 208,1 | 11,01 |
| F0 | 7,6 | 74, 116 | **95** | 87,2 / 169,2 | 8,96 |
| F30 | 0,5 | 132, 78 | **105** | 122,0 / 137,5 | 8,93 |
| F30 | 2,5 | 105, 166 | **136** | 116,4 / 160,6 | 9,59 |
| F30 | 7,6 | 388, 91 | **240** | 165,9 / 122,1 | 11,56 |
| F60 | 0,5 | 136, 80 | **108** | 125,8 / 136,2 | 8,96 |
| F60 | 2,5 | 122, 122 | **122** | 120,6 / 152,1 | 9,25 |
| F60 | 7,6 | 142, 69 | **106** | 127,0 / 124,9 | 9,50 |

Tổng 9 fit ≈ **87,6 phút** (≈ 4,1–4,8 × một fit LOSO). Kế hoạch trong mã (`p4h_final.plan_estimate`): overhead 6 + cổng `src` 2 + `final-done` 2 → **n = 1, ≈ 97,6 phút** (≤ 0,8 × 250 = 200). Smoke: 2 fit × (0,5 + 0,15 × full) ≈ 14,2 phút.

### H5P.5 Mã (mới) — PASS

| Tệp | Nội dung |
|---|---|
| `src/models/p4h_final.py` (mới) | Kiểm tĩnh (`check_static`: sha prereg/amendment, hash `eval_2026_p4h` = D257, dải final của hàm P4FG = dải P4H, 11 tháng không có 2025-10/2026, id gold/nwp/hid/sid, CV trong calendar_month/1 ngày cho job đầy đủ, `p4h_job.run_id_for('p4h')` = `c1858f5d8e56`); kiểm run nguồn (`check_source`: COMPARE_DONE + SELECTION, không STOP_*, SELECTION đúng model/specs/sha/ids, 18 fit `fit-sb-*` resolved `hab`, 122 cột đúng thứ tự B0 + h_a + h_b → bảng vòng); meta Himawari các tháng final sạch; đơn vị `src` → `final-lead<L>-thr<t>` (9; smoke 2) → `final-done` (manifest + MODEL_CARD_draft + final_summary); final fit = `p4fg_replay.final_fit` nguyên trạng trong `p4h_model.patched()` + hoán tạm `spec_def`/`MODEL_DIRS`; meta bổ sung prob_scale `platt_final`, tháng huấn luyện, sha đầu vào và fit nguồn, AMENDMENT_SHA, prereg sha, eval sha, phụ thuộc Himawari (13–20 phút, NaN khi mất) |
| `src/models/p4h_final_job.py` (mới) | Driver như `p4h_job` (drive / commit_unit_single / parts_lock / race_drill_single của cloud_train, không sửa cloud_train); store chỉ ghi `lake/v1/runs/<job>/`; run id = sha256(job + code sha)[:12]; `p4h_final` từ chối nếu không có `SMOKE_OK.json` của `p4h_final_smoke` cùng mã; smoke ghi SMOKE_OK chỉ khi drill ok + tự kiểm R2 ok |
| `src/models/fetch_run.py` | `P4H_FINAL_JOBS`; mirror `reports/p4h/cloud/<job>/<run_id>/`; `p4h_final_smoke` chỉ mirror; `p4h_final` chỉ cài `models/v2_candidate/model_p4h/` |
| `.github/workflows/train.yml` | 2 lựa chọn job; dòng test `test_p4h_final.py …`; bước "P4H final fit" + "P4H final step summary"; `if` của "P4H model"/"P4H step summary" loại `p4h_final*` (D258-7) |

Không sửa: `p4h_model.py`, `p4h_job.py`, `p4h_him.py`, `p4h_amend.py`, `cloud_train.py`, `p4fg*.py`, 3 config đóng băng.

### H5P.6 Test (tổng hợp, từng tệp) — PASS

| Cây | Tệp | Kết quả | Giây | RSS đỉnh (GB) |
|---|---|---|---|---|
| dev | `test_p4h_final.py` (mới) | 22/22 | 111,7 | 0,331 |
| dev | `test_p4h_job.py` | 17/17 | 18,4 | 0,118 |
| dev | `test_p4h_gold.py` | 16/16 | 40,1 | 0,109 |
| dev | `test_p4h_fit_synthetic.py` | 1/1 | 158,9 | 0,316 |
| dev | `test_p4fg_job.py` | 16/16 | 4,4 | 0,107 |
| dev | `test_p4fg_rules.py` | 18/18 | 2,3 | 0,109 |
| dev | `test_cloud_train.py` | 28/28 | 8,6 | 0,046 |
| dev | `test_p4b_race.py` | 17/17 | 17,0 | 0,104 |
| public | `test_p4h_final.py` | 22/22 | 99,9 | 0,313 |
| public | `test_p4b_race.py` | 17/17 | 14,6 | 0,104 |

`test_p4h_final.py` gồm: luật vòng (nửa lên: [102, 91] → 97, [388, 91] → 240, [0, 0] → 1); 122 cột đúng thứ tự; 11 tháng, không 2025-10/2026 (cấu hình đột biến → từ chối); từ chối tĩnh (hash eval sai/thiếu tệp, amendment/prereg sha, mã P4H lệch); từ chối của job (thiếu SELECTION, STOP_*, model/specs/sha/hid/smoke sai, fit resolved `hb`, 126 cột, đảo thứ tự cột, meta Himawari bẩn, `--race-drill` trên `p4h_final`, thiếu / sai SMOKE_OK); tiền tố R2 đúng 2 tiền tố được duyệt; `fetch_run` chỉ cài `model_p4h/`, không đụng `models/v1/` và `model1b/`; kế hoạch n = 1; workflow; run id độc lập; **chạy end-to-end trên lake tổng hợp**: smoke (race drill, SMOKE_OK) rồi `p4h_final` 2 part, vòng = luật, cột = hab, `platt_final`, dải < 2025-10-01, manifest + card, không ghi khoá nào ngoài `runs/p4h_final*/`, trạng thái module được khôi phục.

Lệnh: `ram_wait.py && python reports/p4h/h2_run_test.py <cây> tests/<tệp>.py <scratchpad>/h5p/test_<cây>_<tệp>.json`.

### H5P.7 Run id (trước = cây công khai `780be07f`; sau = dev = công khai sau sync) — PASS

| Job | Trước | Sau |
|---|---|---|
| p4fg_smoke / p4fg / p4fg_final | 2949c17e1723 / 62d8a811ac58 / 0d1494a0c6bd | không đổi |
| nwpconv_backfill | 924247dc65e3 | không đổi |
| himawari_smoke / himawari_backfill / sid | 81bb7fe3a686 / 3029cbd7c290 / 9a3d4e3b1cb9 | không đổi |
| p4h_smoke / **p4h** / hid | ccd2d8fa19bd / **c1858f5d8e56** / e5bc12ea4f6b | không đổi |
| **p4h_final_smoke** | — | **56382df29c75** |
| **p4h_final** | — | **d06c50445fa9** |

### H5P.8 Sổ sách

RUNBOOK §P4H bước H5 (#11 `p4h_final_smoke` 1/1 false true sau push; #12 `p4h_final` 1/1 false false chỉ sau khi hub duyệt smoke); DECISIONS D257 (quyết định người dùng + sha eval) và D258 (quyết định của agent); STATUS; P4H_PROGRESS (H5P.0–H5P.9).

### H5P.9 Công bố + kiểm tra cuối — PASS

- Quét bí mật / PII (9 tệp, 8 tên bí mật so giá trị lúc chạy, không in): **0 hit**.
- Sync: dry (4 thêm, 5 đổi) → copy (4 + 5) → dry (9 không đổi). `git status` cây công khai đúng 9 tệp: `M` train.yml, DECISIONS.md, RUNBOOK_CLOUD_TRAINING.md, STATUS.md, fetch_run.py; `??` eval_2026_p4h_preregistered.yaml, p4h_final.py, p4h_final_job.py, test_p4h_final.py. (DECISIONS/STATUS công khai nhận cả D256 / mục H4 review vốn chưa sync.)
- sha `eval_2026_p4h` tính lại trên bản công khai: `8eeceb6a45ca…` = dev.
- Kiểm cuối: 3 config đóng băng không đổi (prereg `c991d867…`, amendment `c19a0d40…`, D215 `06c4131e…`; sha byte tệp như đầu khối); dev HEAD `fc10d9bd…`, index rỗng; public HEAD = origin/main = `780be07f…` (chưa commit).

Lệnh git cho người dùng (PowerShell; agent KHÔNG chạy):

```powershell
git -C "D:\hanoi-rain-lakehouse-public" add -- configs/eval_2026_p4h_preregistered.yaml src/models/p4h_final.py src/models/p4h_final_job.py tests/test_p4h_final.py .github/workflows/train.yml src/models/fetch_run.py docs/agent_runs/RUNBOOK_CLOUD_TRAINING.md docs/agent_runs/DECISIONS.md docs/agent_runs/STATUS.md
git -C "D:\hanoi-rain-lakehouse-public" commit -m "feat(p4h): eval_2026_p4h pre-registration (sha 8eeceb6a45ca) + H5 final-fit jobs p4h_final_smoke/p4h_final"
git -C "D:\hanoi-rain-lakehouse-public" push origin main
```

### BẢN TỔNG HỢP — P4H H5-prep (2026-12-05)

- **Kết quả: PASS.** DỪNG chờ người dùng commit + push; không dispatch.
- Bước 0: dòng phê duyệt CLAUDE.md:140; dev `fc10d9bd…` index rỗng; public HEAD = origin/main = `780be07f…`, sạch; hash 3 config đóng băng đúng (D215 `06c4131e…` = DECISIONS D215).
- Bước 1: `configs/eval_2026_p4h_preregistered.yaml`, **sha `8eeceb6a45cae936a29cc99d8281eab39b6ee19d0ffd2352ad44c227f4661fb1`**, viết trước mọi dữ liệu 2026; R1 (D215) / R2 (model_p4h vs v1) / R3 (model_p4h vs model2); D215 không đổi; D257.
- Bước 2 (chỉ báo cáo): B0 tái lập — p_raw trùng hệt; Platt/cut khác chỉ ở epsilon máy (≤ 4,75e-15) ở 5/18 fit; 0 hàng yhat khác; ΔCSI 0.
- Bước 3 (chỉ báo cáo): Silver IMERG không lưu trường nguồn mưa (chỉ `precipitation_quality_index`); theo mã, crop Bronze vùng có `Intermediate/IRinfluence, MWprecipSource, MWobservationTime…` (chưa xác nhận trên tệp); trích riêng ≈ 5–10 phút cục bộ, không tải lại; không sửa builder Silver.
- Bước 4: R_f = 3 622 976 hàng/khung; vòng final F0 97/166/95, F30 105/136/240, F60 108/122/106 (0,5/2,5/7,6); 9 fit ≈ 87,6 phút; n = 1 ≈ 98 phút.
- Bước 5–6: `p4h_final.py`, `p4h_final_job.py` (mới), `fetch_run.py`, `train.yml`; test dev 8 tệp PASS (gồm `test_p4h_final` 22/22 có chạy end-to-end tổng hợp), public 2 tệp PASS.
- Bước 7: run id P4FG / himawari / sid / `p4h c1858f5d8e56` / hid không đổi; mới `p4h_final_smoke` **56382df29c75**, `p4h_final` **d06c50445fa9**.
- Bước 9: quét 0 hit; sync 9 tệp; public status đúng 9 tệp; sha eval trên bản công khai trùng.
- Tiếp theo: người dùng chạy 3 lệnh git ở trên; dispatch RUNBOOK #11 `p4h_final_smoke` / 1/1 / false / true; #12 `p4h_final` chỉ sau khi hub duyệt smoke.

## §H5 — Duyệt final fit `p4h_final` `d06c50445fa9` + cài model_p4h (GitHub `train` #78 smoke, #79 full) (2026-12-05)

Phê duyệt: CLAUDE.md §8 "Approved for P4H H5 review (user, 2026-12-05)". Nhãn IMERG (ước lượng vệ tinh), không phải trạm đo; dự báo tức thời mưa, không bao giờ là xác suất ngập. Không đổi mã, không ghi R2, không dữ liệu 2026, không lệnh git ghi, không dispatch.

### H5.0 Kiểm tra đầu / cuối — PASS
- Đầu: dòng phê duyệt có; dev HEAD `d0e148b7069301d48b98112f195220d5aaf0d0c0`, index rỗng (D259; `CLAUDE.md` M có từ trước, không thuộc index); public HEAD = origin/main = `3f423368bfe28206010d1cfc94cfa11a58b393ce`.
- Hash đóng băng (cách băm của dự án, `json.dumps(…, sort_keys=True)`): prereg `model_p4h` `c991d8673b89…` ✔, amendment `c19a0d40fd5d…` ✔, D215 `06c4131e3268…` ✔, eval_2026_p4h `8eeceb6a45ca…` ✔.
- sha256 101 tệp `models/v1/` + `models/v2_candidate/` trước khối: `reports/p4h/h5r_protected_sha_before.txt`. Cuối khối: xem H5.7.

### H5.1 Verify smoke + full (`reports/p4h/h5r_fetch_verify.txt`) — PASS
| Run | Object | Marker / đơn vị kỳ vọng | Claim | sha_mismatch / missing / unlisted | STOP_* | github_sha |
|---|---|---|---|---|---|---|
| `p4h_final_smoke` `56382df29c75` (#78) | 28 | 5 / 5 (src, drill-src-r1, 2 fit F30, final-done) | 5 × g001 | 0 / 0 / 0 | không | `3f423368…` |
| `p4h_final` `d06c50445fa9` (#79) | 56 | 11 / 11 (src, 9 fit, final-done) | 11 × g001 | 0 / 0 / 0 | không | `3f423368…` |

- `SMOKE_OK.json`: `verify_ok` true (markers 5, outputs 11, 0/0/0, stop_files 0), `drill_ok` true, `code_sha` `0eb2f48f…` (= `code_sha256_p4h_final` trong meta của full run). Smoke: mirror, không cài.
- Full: verify trước vào dest-root tạm ở scratchpad, rồi fetch thật: 29 tệp cài chỉ vào `models/v2_candidate/model_p4h/` (installed 29, identical 0, archived 0); bản cài trùng hệt bản verify trước (`diff -r`). sha256 các tệp cài: `reports/p4h/h5r_installed_sha256.txt`. RSS đỉnh 0,062 GB.

### H5.2 Artifact (`reports/p4h/h5r_artifact_check.txt`) — PASS (9/9, 0 sai khác)
- Mỗi `meta.json` + `model.txt` (nạp bằng lightgbm): khung, ngưỡng, `rounds` = bảng đăng ký trước = `num_trees`; `n_features` = `num_feature` = 122; thứ tự đặc trưng (meta, manifest, tên đặc trưng booster) = 99 B0 (từ `fit-b15x500-*` của `c1858f5d8e56`) + 16 h_a + 7 h_b (`configs/model_p4h.yaml` pre_registered) = `features` của cả 18 fit `fit-sb-*` (resolved `hab`); `training_months` = 2024-05..10 + 2025-05..09 (không 2025-10, không 2026); Platt a/b có; cut có; `prob_scale` = `platt_final`; `amendment_sha` `c19a0d40…`, `prereg_sha_p4h` `c991d867…`, eval `8eeceb6a…`, hid `e5bc12ea4f6b`, gold `a4a6329bcf13`, nwp `e72f7fd94ad0`; run `d06c50445fa9`; spec `hab`, `Model1-B+H-ab`.

| Khung | 0,5: vòng / cut | 2,5: vòng / cut | 7,6: vòng / cut | Hàng train |
|---|---|---|---|---|
| F0 | 97 / 0,3439 | 166 / 0,3037 | 95 / 0,1557 | 3 623 424 |
| F30 | 105 / 0,3144 | 136 / 0,3092 | 240 / 0,1402 | 3 622 976 |
| F60 | 108 / 0,2952 | 122 / 0,2796 | 106 / 0,1268 | 3 622 528 |

- Luật cut: 0,5 / 2,5 `max_csi`, 7,6 `freq_bias_1.5`. 7,6 lồng trong 2,5: `heavy_rule` = "nested (7.6 alarm needs the 2.5 alarm of the same model)" ở cả 3 khung. Cut 7,6 < cut 2,5 ở cả 3 khung — không phải lỗi: luật lồng nhau là trên cảnh báo, hai cut áp lên hai xác suất khác nhau.
- Hàng train đúng số người dùng báo (F0/F30/F60).

### H5.3 Sanity tổng hợp (`reports/p4h/h5r_synthetic_sanity.txt`) — PASS (chỉ báo cáo)
- Khung tổng hợp 24 hàng (8 / khung; 4 hàng mọi cột Himawari NaN, 3 hàng có giá trị, 1 hàng toàn NaN), 122 cột; không dữ liệu thật, không số đánh giá. `predict_v2_candidate` (Platt + cut + lồng nhau) chạy được: xác suất hữu hạn, min 0,00018, max 0,541, tất cả trong [0, 1]; yhat_7p6 ≤ yhat_2p5.
- Ghi chú: `load_v2_candidate` chỉ nhận `model2`/`model1b` (V2_MODELS), nên sanity dựng `V2Version` thủ công từ các tệp đã cài; nạp model_p4h qua API cần thay đổi mã được duyệt riêng (NEEDS_REVIEW, không chặn).

### H5.4 MODEL_CARD — PASS
`models/v2_candidate/model_p4h/MODEL_CARD.md` (mới; `MODEL_CARD_draft.md` của job giữ nguyên): nhãn IMERG không phải trạm; không phải mô hình ngập; bảng H4 (LOSO OOF của `c1858f5d8e56`, ghi rõ không phải final fit); đánh giá 2026 đã đăng ký trước (sha `8eeceb6a…`), chưa chạy; phụ thuộc Himawari (ISatSS qua NOAA NODD, trễ 13–20 phút, sửa đổi 1, outage 2025-10-12..31 → NaN); lưu ý nguồn chung IR; 7,6 vẫn "experimental" trên web; ghi nguồn JMA/NOAA (không bảo trợ).

### H5.5 Chi phí (`reports/p4h/h5r_cost.py` → `h5r_cost.json`) — PASS
- Actions #79: 02:25:52Z → 04:38:42Z = **132,8 phút** vs ước 98 (×1,36). Marker: src 02:28:12Z (17,3 s), final-done 04:38:34Z.
- Giây từng fit (marker): F0 1 136,7 / 973,2 / 655,9; F30 949,8 / 858,1 / 718,7; F60 935,3 / 801,8 / 720,9 (0,5/2,5/7,6). Tổng 7 750,4 s = **129,2 phút** vs ước 87,6 (×1,47; từng fit ×1,04–1,93; lệch lớn nhất ở ngưỡng 0,5). Ước lượng H5P.4 ngoại suy tuyến tính theo hàng × vòng từ fit LOSO; thực tế final fit chậm hơn ~1,5 lần (ghi để hiệu chỉnh ước lượng sau, không diễn giải thêm).
- R2 (ListObjectsV2, chỉ khoá + kích thước, 2026-12-05): `lake/v1/` **7,1916 GB** (23 969 object); `runs/p4h_final/d06c50445fa9/` 2,335 MB (56); `runs/p4h_final_smoke/56382df29c75/` 0,747 MB (28). Trong hạn mức 10 GB.

### H5.6 Sổ sách + đồng bộ
DECISIONS D259 (điền hash `d0e148b7…`) + D260; RUNBOOK #11/#12 đánh dấu xong; STATUS; báo cáo này. Đồng bộ DECISIONS / STATUS / RUNBOOK sang cây công khai (H5.7).

### H5.7 Kiểm tra cuối (`reports/p4h/h5r_end_checks.txt`) — PASS
- dev HEAD `d0e148b7…`, index 0 mục; public HEAD = origin/main = `3f423368…`; 4 hash đóng băng như đầu khối.
- sha256 101 tệp `models/v1/` + `models/v2_candidate/` (ngoài `model_p4h/`) trước = sau (`h5r_protected_sha_{before,after}.txt`); 20 sha256 tệp đã cài kiểm lại OK.
- Đồng bộ công khai: quét bí mật 3 tệp 0 hit (`h5r_publish_scan.json`); dry 3 changed → copy 3 → dry 3 unchanged; `git status` công khai = đúng 3 tệp M (`h5r_public_status_after.txt`).

Lệnh git cho người dùng (PowerShell; agent KHÔNG chạy):

```powershell
git -C "D:\hanoi-rain-lakehouse-public" add -- docs/agent_runs/DECISIONS.md docs/agent_runs/STATUS.md docs/agent_runs/RUNBOOK_CLOUD_TRAINING.md
git -C "D:\hanoi-rain-lakehouse-public" commit -m "docs(p4h): H5 final fit verified and installed (D259 hash, D260)"
git -C "D:\hanoi-rain-lakehouse-public" push origin main
```

### BẢN TỔNG HỢP — P4H H5 review + cài đặt (2026-12-05)

- **Kết quả: PASS.** DỪNG; không dispatch.
- Kiểm đầu/cuối: baseline D259 `d0e148b7…` + index rỗng (hash đã điền vào D259); public HEAD = origin/main = `3f423368…`; prereg `c991d867…`, amendment `c19a0d40…`, D215 `06c4131e…`, eval_2026_p4h `8eeceb6a…` khớp; `models/v1/` và Model 1-B sha256 không đổi.
- Verify: smoke `56382df29c75` 28 object, 5/5 marker, SMOKE_OK (verify_ok, drill_ok); full `d06c50445fa9` 56 object, 11/11 marker; cả hai: claim g001, 0/0/0, không STOP, github_sha `3f423368…`.
- Cài: 29 tệp chỉ vào `models/v2_candidate/model_p4h/` (verify trước ở dest-root tạm).
- Artifact 9/9 khớp tuyệt đối: vòng F0 97/166/95, F30 105/136/240, F60 108/122/106 (= num_trees); 122 đặc trưng = B0 + h_a + h_b; 11 tháng 2024-05..10 + 2025-05..09; Platt, cut, platt_final, hid/gid/nid/sha đúng. Cut: F0 0,3439/0,3037/0,1557; F30 0,3144/0,3092/0,1402; F60 0,2952/0,2796/0,1268; 7,6 lồng trong 2,5.
- Sanity tổng hợp: xác suất trong [0,1], kể cả hàng Himawari NaN.
- MODEL_CARD.md hoàn thiện (IMERG không phải trạm; không phải mô hình ngập; bảng H4 = LOSO OOF; đánh giá 2026 đã đăng ký trước, chưa chạy; Himawari + lưu ý nguồn chung IR; 7,6 experimental; ghi nguồn JMA/NOAA).
- Chi phí: 132,8 phút vs ước 98 (×1,36); 9 fit 129,2 phút vs 87,6 (×1,47); R2 `lake/v1/` 7,1916 GB; run 2,3 MB.
- NEEDS_REVIEW (không chặn): `predict.load_v2_candidate` chưa nhận "model_p4h".
- Tiếp theo: người dùng chạy 3 lệnh git ở trên; bước sau (đánh giá 2026 hoặc nối model_p4h vào predict/REPLAY) cần task + phê duyệt mới.

## §H6-code — Gói REPLAY cả mùa `pkg=2026-12` (schema `replay-v2`): mã job `h6_smoke` / `h6` / `h6_publish` (2026-12-05)

Phạm vi: chỉ mã + test tổng hợp + tài liệu. Không truy cập R2, không mạng, không dữ liệu 2026, không lệnh git ghi, không dispatch. Nhãn mưa là IMERG (ước lượng vệ tinh, không phải trạm đo); gói là dữ liệu hiển thị/phân tích, không phải dự báo lũ.

### 0. Kiểm đầu — PASS
Lệnh: `scratchpad/h6c/checks.py` (chỉ đọc). Kết quả: dòng phê duyệt "Approved for P4H H6 code" ở CLAUDE.md:146; dev HEAD `d0e148b7069301d48b98112f195220d5aaf0d0c0` (= baseline D259), nhánh `feat/met-dataset`, staged 0; public HEAD `5ad6e19c…` = origin/main, status rỗng; prereg `c991d867…`, amendment `c19a0d40…`, D215 `06c4131e…`, eval_2026_p4h `8eeceb6a…` — dev = public.

### 1. Kiểm kê nguồn — PASS (`reports/p4h/h6_inventory.json`, chỉ mirror cục bộ, RSS đỉnh 0,142 GB)

| Mô hình | 2025-05..09 (153 ngày UTC) | 2025-10-01..11 | 2025-10-12..31 | Yagi (ngày địa phương 2024-09-06..08) | Pixel |
|---|---|---|---|---|---|
| v1 | P4B `c0df12477947` `test_*` (345 168 hàng/F0; F30/F60 thiếu 1/2 t0 cuối khối) | P4B `secondary_*` (69 936 hàng/F0) | P4B `secondary_*` | P4B `oof2024_*` (4 ngày UTC phủ) | chỉ 47 city (ring rỗng, `v1_city_only`) |
| m1b | OOF fold 2025 `p4fg/b78c32e05627` `b15x500` (học 2024-05..10), Platt + cut trong fit JSON | final `p4fg_final/0d1494a0c6bd` model1b (oos; data range 2024-05-01..2025-09-30) | final `0d1494a0c6bd` | OOF fold 2024 (học 2025-05..09) | 47 + 90 |
| p4h | OOF fold 2025 `p4h/c1858f5d8e56` spec sb (resolved `hab`, 122 đặc trưng) | final `p4h_final/d06c50445fa9` model_p4h (oos) | **RỖNG**, reason `himawari_outage` | OOF fold 2024 | 47 + 90 |

- OOF m1b và p4h: 18 đơn vị mỗi mô hình (2 fold × 3 khung × 3 ngưỡng), city 47 và ring 90 (= ring gần Chebyshev ≤ 2), cùng tập pixel giữa hai mô hình; fold 2025 phủ đủ 184 ngày mùa; không trùng khoá. `model.txt` của fold không có và không cần (OOF đã tính).
- Final fit: model1b và model_p4h đều 9/9 đã cài, sha256 18 `model.txt` được ghim trong `h6_replay.FINAL_MODEL_SHA`.
- Bảng phụ Himawari hid `e5bc12ea4f6b` có tháng 2025-10 (tỉ lệ NaN `him_b13` 0,655, do mất dữ liệu từ 2025-10-11 15:40 UTC).
- Kiểm v1: `yhat == (p ≥ cut)` khớp hoàn toàn; 7,6 đã lồng trong 2,5.
- Nhận định: không thiếu nguồn bắt buộc nào.

### 2–4. Mã — PASS
- `src/models/h6_replay.py` (mới): bản đồ nguồn `SOURCES` (9 khoá, mỗi khoá có scale, tháng huấn luyện, khoảng hợp lệ, lý do), `assert_no_in_sample` (STOP nếu tháng của hàng ∈ tháng huấn luyện nguồn), `model_block` / `alias_block` / `assemble`, bất biến `invariants` (số hàng = t0 × 137, khoá duy nhất, dự báo trong mẫu = 0, p ∈ [0,1], alarm = (p ≥ cut), lồng 7,6 ⊂ 2,5, p4h rỗng đúng các ngày outage và chỉ ở đó, reason khớp giá trị rỗng, cột tập cha `pkg=2026-11b`, ngân sách hàng trống, parity với `pkg=2026-11b`), `check_static` / `check_sources`, đơn vị + ước lượng kế hoạch, `gate_src` / `run_group` / `gate_pkg`. Dùng lại nguyên trạng các hàm `p4fg_replay`.
- `src/models/h6_job.py` (mới): `h6_smoke` (SMOKE_OK chỉ khi verify + drill + mọi bất biến đạt), `h6` (từ chối nếu không có SMOKE_OK cùng mã; staging + `_manifest.json` + `PKG_READY.json`; không bao giờ ghi serving), `h6_publish` (cần `PKG_READY.json` + `PKG_APPROVED.json` khớp sha; kiểm lại sha, chép put-if-absent vào `serving/replay/pkg=2026-12/`, kiểm lại sau chép).
- `src/models/predict.py`: `V2_MODELS` thêm `model_p4h`; mặc định vẫn `model1b` (`resolve_v2_default`).
- `src/models/fetch_run.py`: `H6_JOBS = (h6_smoke, h6)` chỉ mirror, không cài.
- `.github/workflows/train.yml`: 3 lựa chọn job, dòng test riêng cho h6, bước "H6 REPLAY" + "H6 step summary"; bước Train / Step summary thêm `!startsWith(inputs.job, 'h6')`.
- Kiểm trên metadata thật (store cục bộ dựng từ mirror, không R2): `check_static` + `check_sources` PASS (18 fit fold mỗi mô hình, tháng huấn luyện đúng hằng số, 18 fit final, union = false); sửa 1 byte `model.txt` final → từ chối "sha256 differs". Đường fold m1b của `Loaders.get` = cột m2 của `pkg=2026-11b`: wet0930 6 576 hàng, Yagi 19 728 hàng, **0 sai khác** (p, p_raw, alarm, rain_class); p4h phủ đủ, 0 vi phạm lồng; RSS đỉnh 0,215 GB.

### 5. Test tổng hợp — PASS

| Test | Dev | Public |
|---|---|---|
| test_h6_replay | 31/31 (sau sửa rò: 413 s, RSS 0,252) | 31/31 (408 s, RSS 0,235) |
| test_predict_v2_candidate | 4/4 | 4/4 |
| test_p4b_race | 17/17 | 17/17 |
| test_p4fg_rules / test_p4fg_job / test_cloud_train / test_p4h_final | 18/18 / 16/16 / 28/28 / 22/22 (RSS ≤ 0,331) | — |

Sự cố tự phát hiện ở kiểm cuối: `test_h6_publish_refusals_and_copy` không patch `CT.ROOT`, nên ghi `cloud_out/step_summary_h6_publish.md` vào gốc repo dev và cây công khai. Đã sửa test (không nới lỏng assert nào). Hai thư mục được CHUYỂN (không xoá) vào `_archive/h6c_test_leak_20261205/{dev,public}/`. Chạy lại 31/31 ở cả hai cây, không còn `cloud_out/` (D261 (5)).

### 6. Run id — PASS
Trước (public `5ad6e19c`) = sau (dev và public): p4fg_smoke `2949c17e1723`, p4fg `62d8a811ac58`, p4fg_final `0d1494a0c6bd`, nwpconv `924247dc65e3`, himawari `81bb7fe3a686` / `3029cbd7c290`, sid `9a3d4e3b1cb9`, p4h_smoke `ccd2d8fa19bd`, p4h `c1858f5d8e56`, hid `e5bc12ea4f6b`, p4h_final_smoke `56382df29c75`, p4h_final `d06c50445fa9`. Mới (dev = public):

| Job | Run id | Số part | Ước lượng |
|---|---|---|---|
| `h6_smoke` | `91296ed38ecb` | 1 | 47 phút |
| `h6` | `343175a6f67c` | 2 | 128 / 116 phút |
| `h6_publish` | `21df6b21b081` | 1 | vài phút |

Part chậm nhất ≤ 0,8 × 250 = 200 phút. Dự kiến R2: ≈ 0,48 GB staging + ≈ 0,48 GB serving; `lake/v1/` hiện ≈ 7,19 GB (đo ở H5); job tự từ chối nếu vượt 10 GB.

### 7. Tài liệu — PASS
RUNBOOK §"P4H bước H6" (#13 / #14 / #15 + mã từ chối), DECISIONS D261, STATUS, mục này, P4H_PROGRESS.

### 8. Công bố cây công khai — PASS
- Danh sách công bố: 9 tệp (scratchpad `h6c/h6c_publish_paths.txt`): `src/models/h6_replay.py`, `src/models/h6_job.py`, `src/models/predict.py`, `src/models/fetch_run.py`, `.github/workflows/train.yml`, `tests/test_h6_replay.py`, `docs/agent_runs/RUNBOOK_CLOUD_TRAINING.md`, `docs/agent_runs/DECISIONS.md`, `docs/agent_runs/STATUS.md`.
- Quét bí mật/PII: 0 hit.
- Sync: dry 3 thêm + 6 đổi → copy → dry 9 unchanged. Sau khi sửa test: 1 đổi → copy → dry 9 unchanged; lần sync cuối mang DECISIONS có D261 (5).
- Kiểm cuối: hash đóng băng không đổi (dev = public); dev HEAD `d0e148b7…`, staged 0; public HEAD = origin/main `5ad6e19c…`; public status = 9 tệp trên.

Lệnh PowerShell cho người dùng (agent KHÔNG chạy):
```powershell
Set-Location "D:\hanoi-rain-lakehouse-public"
git status --short
git add -- src/models/h6_replay.py src/models/h6_job.py src/models/predict.py src/models/fetch_run.py .github/workflows/train.yml tests/test_h6_replay.py docs/agent_runs/RUNBOOK_CLOUD_TRAINING.md docs/agent_runs/DECISIONS.md docs/agent_runs/STATUS.md
git commit -m "P4H H6 code: full-season REPLAY package pkg=2026-12 (jobs h6_smoke/h6/h6_publish, D261)"
git push origin main
```
Sau push: dispatch `train` với `h6_smoke` / `1/1` / `false` / `true` (RUNBOOK #13).

### BẢN TỔNG HỢP (H6-code)

| Bước | Kết quả | Bằng chứng |
|---|---|---|
| 0 Kiểm đầu | **PASS** | CLAUDE.md:146; HEAD `d0e148b7…`, staged 0; public = origin/main `5ad6e19c…`, status rỗng; 4 hash đóng băng khớp |
| 1 Kiểm kê | **PASS** | `reports/p4h/h6_inventory.json`; ma trận nguồn ở trên; không thiếu nguồn bắt buộc |
| 2 Mã h6_replay / h6_job | **PASS** | `check_static` + `check_sources` PASS trên metadata thật; sửa `model.txt` → từ chối; parity m1b = m2 `pkg=2026-11b` 0 sai khác (26 304 hàng) |
| 3 predict.py | **PASS** | test_predict_v2_candidate 4/4; test h6 "loads model_p4h, default model1b" |
| 4 fetch_run / train.yml | **PASS** | test mirror-only + workflow guards trong test_h6_replay |
| 5 Test tổng hợp | **PASS** | dev: 31/4/18/17/16/28/22; public: 31/17/4; RSS ≤ 0,331 GB |
| 6 Run id | **PASS** | cũ không đổi; mới `91296ed38ecb` / `343175a6f67c` / `21df6b21b081` (dev = public) |
| 7 Tài liệu | **PASS** | RUNBOOK #13–#15, D261, STATUS, §H6-code |
| 8 Công bố | **PASS** | 0 hit; sync dry → copy → dry 9 unchanged; public status 9 tệp; lệnh git in ra, không chạy |
| Sự cố rò `cloud_out/` do test | **PASS (đã khắc phục)** | sửa test; chuyển vào `_archive/h6c_test_leak_20261205/`; chạy lại 31/31 ở hai cây, không rò |
| Lookback Silver 2025-04-29/30 cho icon A6h/A24h của ngày 2025-05-01 | **NEEDS_REVIEW** (không chặn) | bản sao Silver cục bộ thiếu 2 ngày này; job đọc từ R2 (chưa kiểm vì không có quyền R2); ngày smoke không gồm 05-01 → hub kiểm cột icon `date=2025-05-01` khi duyệt `h6` |

Kết luận: mã H6 sẵn sàng. DỪNG — chờ người dùng commit + push cây công khai, rồi dispatch `h6_smoke` (#13). `h6` (#14) chỉ chạy sau khi hub duyệt smoke. `h6_publish` (#15) chỉ chạy sau khi người dùng duyệt gói và ghi `PKG_APPROVED.json`.

## §H6-review — Duyệt gói REPLAY `pkg=2026-12` (h6 `fdf02cc8a32a`, h6_smoke `be6a7c1799ed`) (2026-12-06)

Phạm vi: phê duyệt của người dùng qua hub ngày 2026-12-06 (ghi trong prompt task; chưa có dòng tương ứng ở CLAUDE.md §8). R2 chỉ đọc `runs/h6/fdf02cc8a32a/` và `runs/h6_smoke/be6a7c1799ed/`; parity dùng bản mirror cục bộ của `pkg=2026-11b` (`reports/p4fg_final/cloud/0d1494a0c6bd`, sha256 4/4 khớp `_manifest.json` của gói đó). Không ghi R2, không ghi git, không ghi `PKG_APPROVED.json`. Mỗi lần đọc một phân vùng; RSS đỉnh 0,198 GB (< 0,4). Nhãn là IMERG (ước lượng vệ tinh, không phải trạm đo); đây là replay dự báo tức thời mưa, không phải dự báo ngập. Bằng chứng: `reports/p4h/h6_review/` (summary.json, scan_h6.json, scan_h6_smoke.json, step1_*.txt, step2_*.json, step5_icon_season.json, các script).

1. **Fetch + verify — PASS.** `scripts/p4fg/fetch_gated.py --job h6_smoke --run-id be6a7c1799ed --verify`: 39 object, 9 012 027 B, 8 marker / 16 output, sha_mismatch 0, missing 0, unlisted 0, ok. `--job h6 --run-id fdf02cc8a32a --verify`: 396 object, 324 098 203 B, 9 marker / 375 output, 0/0/0, ok. (`done_json` false ở cả hai: job H6 ghi `PKG_READY.json`/`SMOKE_OK`, đúng thiết kế.)
2. **Manifest — PASS.** `PKG_READY.json` manifest_sha256 `5c243a40…` = sha256 tệp `_manifest.json`; 185 phân vùng = 184 ngày UTC liên tục 2025-05-01..10-31 + `events/yagi`; số hàng (metadata parquet) 6 576/ngày, Yagi 19 728, tổng 1 229 712; sha256 manifest = marker = tệp mirror cho 185/185; 3 tệp phụ khớp; column_dictionary 163 cột (87 cột mới). Smoke: 5 phân vùng, 32 880 hàng, khớp.
3. **Bất biến (chạy lại `h6_replay.invariants` trên cả 185 phân vùng) — PASS.** counts = {alarm_vs_cut 0, partial_frames 0, reason_vs_value 0, prob_scale 0, oos 0, in_sample_values 0, heavy_nesting 0, gaps_over_budget 0, parity_11b 0}; alarm_boundary 0; vi phạm lồng heavy = {}. Hàng trống `no_source_row` (t0, mùa / tối đa một phân vùng): v1 F30 2/1, F60 4/2 (chỉ 47 pixel city); m1b F30 2/1, F60 4/2; p4h F30 1/1, F60 2/2; F0 = 0 — chỉ ở 2025-09-30 (cuối OOF) và 2025-10-31 (cuối mùa); ngân sách ≤ 4 / ≤ 8. Khoảng p: v1 [0,00089; 0,9647], m1b = m2 [0,00032; 0,9887], p4h [0,000028; 0,9849].
4. **Parity với `pkg=2026-11b` — PASS.** rows_compared 59 184 (= wet0930 6 576 + wettest3 19 728 + Matmo 13 152 + Yagi 19 728), columns_compared 73, mismatch {}. `oos_rows_without_value_skipped`: oos_v1 38 880 = 432 t0 × 90 (chỉ hàng ring; 0 hàng city; 0 t0 không bội số 90), oos_m2 0.
5. **Icon 2025-05-01 (mục NEEDS_REVIEW của D261) — NEEDS_REVIEW.** 00:00–05:30 UTC (12 t0): a6h/a24h (vận hành và hindsight) NaN ở cả 137 pixel → icon `no_data` (1 644 hàng). 06:00–23:30 (36 t0): A6h có đủ cửa sổ (10 slot GC / 12 slot IMERG), A24h vẫn NaN (cần 46/48 slot; có từ 2025-05-02 00:00) → icon do `flood_indicator.indicator_levels` tính chỉ từ A6h (tiêu chí A24h không thể kích hoạt; 4 932 hàng, đều `none`). Không có cửa sổ bị cắt cụt (rolling `min_periods` = cả cửa sổ). 2025-05-02 00:00–05:30: đủ cửa sổ ở mọi t0 (a24h city tối đa 3,19 mm, ring 9,75 mm; icon `none`). Quét cả mùa: chỉ `date=2025-05-01` có `no_data` hoặc A24h-NaN (Yagi đủ). Tổng icon vận hành: none 1 217 028, possible 3 964, high 7 076, no_data 1 644. `column_dictionary.json` và `_manifest.json` **không** ghi hành vi này → cần hub quyết: ghi chú trong tài liệu gói / web, hoặc chấp nhận như hiện tại.
6. **Bản đồ nguồn — PASS.** 2025-07-15: v1 `v1:test` (city 2 256; ring rỗng `v1_city_only` 4 320), m1b `m1b:fold2025`, p4h `p4h:fold2025`, reason rỗng. 2025-10-08: v1 `v1:secondary`, m1b `m1b:final` (0d1494a0c6bd), p4h `p4h:final`. 2025-10-20: v1 `v1:secondary`, m1b `m1b:final`, p4h rỗng + `himawari_outage` 6 576 ở F0/F30/F60. Yagi: `v1:oof2024` (city), `m1b:fold2024`, `p4h:fold2024`. Ngày p4h rỗng = đúng 2025-10-12..31.
7. **Sanity mô tả (pixel city, mùa 2025, không đặt ngưỡng trước) — PASS.** Tần suất nhãn IMERG tại t0: ≥0,5 0,163; ≥2,5 0,067; ≥7,6 0,0125. Không cặp mô hình × khung × ngưỡng nào có tỉ lệ cảnh báo 0 hoặc 1. Ví dụ (mean p / tỉ lệ cảnh báo): v1 F0 0,171/0,199 · 0,061/0,076 · 0,0083/0,014; m1b F60 0,174/0,232 · 0,064/0,073 · 0,0097/0,021; p4h F30 0,190/0,241 · 0,075/0,076 · 0,011/0,020 (p4h trên 369 984 hàng có giá trị, không gồm đợt mất Himawari; nhãn trên cùng hàng ≥0,5 0,171). Bảng đủ ở `summary.json`. Lưu ý: F30/F60 so với nhãn tại t0 (xấp xỉ theo mùa).
8. **Dung lượng R2 — NEEDS_REVIEW (suy ra, không liệt kê).** Phê duyệt lần này không gồm LIST `lake/v1/`, nên không gọi list. Job đo toàn bucket lúc bắt đầu `h6` src: 8,1039 GB (smoke: 8,0949). Hiện ước ≈ 8,43 GB (bucket) / ≈ 7,53 GB (`lake/v1/`, = 7,1916 đo ở H5 + 0,009 smoke + 0,324 h6; chưa tính phần dư nhỏ của `91296ed38ecb`). `h6_publish` thêm ≈ 0,323 GB → ≈ 8,75 GB bucket / ≈ 7,85 GB `lake/v1/`; dưới hạn 10 GB.

Kết luận: không bước nào FAIL; gói đạt mọi bất biến, sha256 và parity. Hai mục NEEDS_REVIEW (icon 2025-05-01 chưa được ghi trong tài liệu gói; dung lượng R2 là số suy ra). DỪNG — người dùng quyết việc duyệt gói (`PKG_APPROVED.json`). STATUS/DECISIONS chưa cập nhật vì không nằm trong danh sách ghi của phê duyệt này.

## §H6-approve — Người dùng duyệt gói REPLAY `pkg=2026-12` (h6 `fdf02cc8a32a`), ghi `PKG_APPROVED.json` (2026-12-06)

Phạm vi: dòng §8 "Approved for P4H H6 package approval (user, 2026-12-06)". Quyết định của người dùng (chat, qua hub): A1 (icon 2025-05-01 giữ nguyên) + B1 (dung lượng R2 theo số suy ra); gói ĐÃ DUYỆT (D263). R2: đọc `runs/h6/fdf02cc8a32a/`, ghi đúng một object. Không ghi git, không dispatch. Script `reports/p4h/h6_review/h6_approve.py`; kết quả `reports/p4h/h6_review/h6_approve_precheck.json` (chỉ đọc) và `h6_approve_result.json` (ghi + kiểm). RAM trống lúc bắt đầu 0,851 GB; RSS cuối 0,047 GB.

0. **Kiểm đầu — PASS.** `grep -c` hai dòng §8 "Approved for P4H H6 package approval (user, 2026-12-06)" và "Approved for P4H H6-review (user, 2026-12-06)": 1 và 1.
1. **`PKG_READY.json` — PASS (kèm diễn giải).** Khoá `lake/v1/runs/h6/fdf02cc8a32a/PKG_READY.json`, 613 B; giống bản mirror `reports/p4h/cloud/h6/fdf02cc8a32a/PKG_READY.json` từng byte; `run_id` = `fdf02cc8a32a`, `package` = `pkg=2026-12`, manifest_sha256 `5c243a40d83df1ff4f4ed71129031a9b132041d344a8d82ec72f447c3740e2c9`. Tệp CÓ khoá `"smoke": false`. Prompt ghi "không có khoá smoke", nên lần chạy đầu dừng ở bước này. Agent hiểu ý phép kiểm là "không phải gói smoke" (cùng quy tắc với `check_publish`, chỉ từ chối khi `smoke` truthy), rồi chạy lại (D263 (4), NEEDS_REVIEW).
   **S = sha256 byte thô của `PKG_READY.json` = `3fd98f228e1a2f6c065829ebf45e314d1528e59e8ac3c06010f46ba2caf8e789`.**
2. **`PKG_APPROVED.json` chưa tồn tại — PASS.** `store.list(key)` không có khoá.
3. **Ghi — PASS.** `h6_job.open_job_store("r2", "h6")` (chỉ cho ghi `lake/v1/runs/h6/`), `put_json(pkg_approved_key("fdf02cc8a32a"), …)` put-if-absent (`If-None-Match: *`) → `uploaded`. Khoá: **`lake/v1/runs/h6/fdf02cc8a32a/PKG_APPROVED.json`**, 385 B, sha256 `9afff3be5c61236a1d0af291d547ce5f0575cdac31ba0bb13bc745d96e14d59b`. Nội dung: run_id, package, approved true, pkg_ready_sha256 = S, approved_by "user (chat, via hub)", approved_on 2026-12-06, decisions ["D263"], notes (icon 2025-05-01; R2 số suy ra).
4. **Đọc lại + `check_publish` — PASS.** Đọc lại = nội dung đã ghi. `h6_job.check_publish(store, "fdf02cc8a32a")` (chỉ đọc) không lỗi: 189 tệp (185 phân vùng + 3 tệp phụ + `_manifest.json`), mọi sha256 khớp manifest, 0 sai khác; manifest_sha256 = giá trị trong `PKG_READY.json`. `h6_job.run_id_for("h6_publish")` = `0a442075d180` (đúng giá trị mong đợi). Thao tác store: 1 object ghi (385 B), class A 5, class B 194.
5. **Tài liệu — PASS.** D263, STATUS, mục này; sao chép từng byte sang `D:\hanoi-rain-lakehouse-public\docs\agent_runs\` (REPORT_P4H.md là tệp mới ở cây công khai, theo dòng phê duyệt).

Ghi chú A1 (cho web): ngày 2025-05-01, 00:00–05:30 UTC (12 t0) icon `no_data`; 06:00–23:30 UTC (36 t0) icon chỉ từ A6h, A24h NaN. Chỉ ngày này bị ảnh hưởng; `column_dictionary.json` của gói không ghi điều này.

Kết luận: gói đã duyệt, `check_publish` PASS. DỪNG — người dùng dispatch `h6_publish` (RUNBOOK #15, run id `0a442075d180`).
