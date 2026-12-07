# REPORT P4H-IR — kiểm toán "chung nguồn IR" của kết quả H4 (CHỈ BÁO CÁO), khối IR-2, 2026-12-07

**Kết quả tổng: PASS.** Mọi cổng 3.1–3.4 đạt; metric phân tầng và phán quyết đã tính theo đúng TASK.
**Phán quyết chính (ngưỡng 2,5 mm/h): MAINLY_REAL** (3/3 lead). **Phán quyết phụ (7,6 mm/h): MIXED** (2/3 lead).

## 1. Mục đích
H4 (run `p4h` c1858f5d8e56) chọn `model_p4h = Model 1-B + H-ab`. Mô hình này dùng ảnh hồng ngoại địa tĩnh (Himawari-9). Nhãn là IMERG V07 Final, và IMERG lấp các nửa giờ không có lượt quét vi sóng thụ động bằng thông tin vi sóng nội suy (morph) cùng thông tin IR địa tĩnh. Vì vậy một phần mức cải thiện có thể đến từ việc mô hình và nhãn dùng chung nguồn IR, chứ chưa chắc là kỹ năng độc lập. Khối này đo phần đó bằng cách phân tầng các dự báo out-of-fold (OOF) sẵn có của H4 theo trường nguồn IMERG của từng nhãn. Mọi chỉ số đều **đo trên nhãn IMERG** (ước lượng vệ tinh, không phải trạm đo mưa). Đây không phải dự báo ngập. Khối này không fit/refit và không thay đổi mô hình, cut, hiệu chỉnh, gói REPLAY hay mô hình chính thức. v1 vẫn là mô hình chính thức cho tới đợt đánh giá 2026.

## 2. Đặc tả và đầu vào
- TASK: `docs/agent_runs/TASK_P4H_IR.md` v2, sha256 `0c56574ef428759f4254008c9585df248473d5218a104356d6d05112ebaa75e8`. Bản này công bố ở commit công khai `cfab7e0` (D265) trước khi tính bất kỳ metric phân tầng nào.
- Baseline: HEAD `67429465655fbf948eb143af8a71c36e60ca2bef`, nhánh `feat/met-dataset`, index rỗng (đầu và cuối khối).
- Đầu vào (chỉ đọc, cục bộ):
  - mirror H4: `reports/p4h/cloud/p4h/c1858f5d8e56/files/reports/p4h_model/{base,fit,oof,compare}/`;
  - fold v1 (B): `reports/p4fg/cloud/b78c32e05627/files/reports/p4fg/{fit,oof}/fit-v1b-*` (36 tệp, chuyển vào qua `p4h_model.stage_v1b` giống H4);
  - Bronze `data/bronze_regional/imerg_final/date=*/imerg_final_*.h5`: 337 ngày, 2024-05-01..2025-09-30, không thiếu ngày nào, đọc từng ngày một;
  - `reports/p4h/h1_pixels.json`: 47 pixel thành phố.
- Spec mô hình (`compare/selection_chain.json`): v1B = `v1b`; Model 1-B = `b15x500`; model_p4h = `{"2024": "sb", "2025": "sb"}` ("Model1-B+H-ab"); persistence = cột `pers` của frame v1B, báo động khi `pers >= thr`.
- Script: `reports/p4h_ir/p4h_ir.py`. Script gọi `p4fg_gates.pooled` bên trong `p4h_model.patched()`, dùng `p4e.metric_ci`, `p4e.paired` và `metrics.scores(contingency)` giống `p4h_model.gate_cmp` (src/models/p4h_model.py:1028-1045). Store ngoại tuyến chỉ phục vụ hai mirror; mọi lệnh put, khoá lạ hay kết nối mạng đều raise (đã kiểm trong selftest).
- Thiết lập đánh giá (cfg `p4h_model.load_cfg`): bootstrap theo khối ngày địa phương, 1000 lần lặp, CI 90 %, seed 42, reliability_bins 10.

## 3. Bằng chứng về cửa sổ nhãn và ánh xạ pixel
- Cửa sổ nhãn: `src/gold/build_labels.py:85` `frame_start = t0 + lead_min`; :87-89 Silver `interval_start_utc` được đổi tên thành `frame_start`, `rain_rate_mm_h` thành `label_rate_mm_h`, merge trên (pixel_id, frame_start). Như vậy nhãn là nửa giờ [t0+L, t0+L+30). Hàm này được gọi từ `src/gold/build_table_v2.py:189`. Base H4 lấy `label_rate_mm_h` của Gold (`src/models/p4fg.py:927-929`, `run_base`, is_city == 1); `day` là ngày địa phương (`p4fg.py:942`).
- Cửa sổ trong Bronze: Silver `interval_start_utc = window_start_unix` (`src/processing/met_silver_builder.py:176`, `_times` :150-154). Script ghép theo `window_start_unix == t0 + L`.
- Pixel → ô crop: `src/processing/met_silver_builder.py:129-138` (thứ tự trục `time,lon,lat` của IMERG, mảng `lat_idx`/`lon_idx` của tệp crop); `pixel_id = lat_idx*3600 + lon_idx` (`src/lake/grid.py:33`). Script tìm chỉ số bằng `searchsorted` trên chính mảng `lat_idx`/`lon_idx` của mỗi tệp và assert khớp tuyệt đối. Thuộc tính `axis_order` và `DimensionNames` được assert bằng `time,lon,lat`.

## 4. Kết quả các cổng
| Cổng | Kết quả | Số chính |
|---|---|---|
| 3.1 selftest (tổng hợp) | PASS | 22/22: phân tầng (chính + fallback), quyết định fallback, merge 1-1 (raise khi trùng khoá), 9 ca phán quyết đủ 4 nhãn, 4 ca headline (có MIXED_ACROSS_LEADS), put/khoá lạ/mạng đều raise |
| 3.2 alignment (§2.2) | PASS | Cả 6 ô (fold, lead) khớp 100 % (dòng eval 345 074–415 104 mỗi ô); nhãn ≥ 2,5 khớp 100 % (22 892–25 360 dòng mỗi ô); max \|diff\| = 0,0 mm/h; label_source đều là imerg_final. `alignment.json` |
| 3.3 parity (§2.4) | PASS | 24 dòng (v1B, Model1-B, H-b/sb, persistence × 2 ngưỡng × 3 lead) × 27 cột = 648 ô, 342 ô số; max \|diff\| = 2,22e-16 (≤ 1e-9); chuỗi/boolean bằng nhau. `parity.csv` |
| 3.4 đếm dương tính + fallback | PASS (đếm xong trước mọi metric phân tầng) | IR @2,5 (gộp 2 fold): 6 991 / 6 991 / 6 991 ở lead 0/30/60, đều ≥ 100, nên **không áp dụng fallback**; tầng phán quyết = MW, IR. `strata_counts.csv`, `fallback.json` (quy tắc trích nguyên văn §2.3) |

Số dương tính (gộp 2 fold, chỉ role eval):
| ngưỡng | tầng | n (lead 0) | dương L0 | L30 | L60 |
|---|---|---|---|---|---|
| 2,5 | MW | 172 357 | 10 554 | 10 554 | 10 554 |
| 2,5 | IR | 84 705 | 6 991 | 6 991 | 6 991 |
| 2,5 | MORPH | 503 210 | 30 777 | 30 737 | 30 707 |
| 7,6 | MW | 172 357 | 1 444 | 1 444 | 1 444 |
| 7,6 | IR | 84 705 | 1 483 | 1 483 | 1 483 |
| 7,6 | MORPH | 503 210 | 4 649 | 4 636 | 4 630 |
Tầng MISSING có 0 dòng: không có giá trị fill trong hai trường ở các ô và nửa giờ nhãn.

## 5. Metric theo ngưỡng × lead × tầng (CSI; D = model_p4h − Model 1-B, CI 90 % theo bootstrap ghép cặp khối ngày)
| thr | lead | tầng | n | dương | CSI v1B | CSI Model 1-B | CSI model_p4h | CSI persistence | D [CI 90 %] |
|---|---|---|---|---|---|---|---|---|---|
| 2,5 | 0 | ALL | 760 272 | 48 322 | 0,3005 | 0,3083 | 0,3991 | 0,2760 | 0,0908 [0,0718; 0,1105] |
| 2,5 | 0 | MW | 172 357 | 10 554 | 0,2834 | 0,2898 | 0,3752 | 0,2536 | 0,0854 [0,0609; 0,1108] |
| 2,5 | 0 | IR | 84 705 | 6 991 | 0,3345 | 0,3468 | 0,4613 | 0,3122 | 0,1146 [0,0873; 0,1457] |
| 2,5 | 0 | MORPH | 503 210 | 30 777 | 0,2985 | 0,3059 | 0,3925 | 0,2755 | 0,0866 [0,0650; 0,1074] |
| 2,5 | 30 | ALL | 760 178 | 48 282 | 0,2774 | 0,2828 | 0,3717 | 0,2464 | 0,0889 [0,0707; 0,1079] |
| 2,5 | 30 | MW | 172 357 | 10 554 | 0,2564 | 0,2579 | 0,3496 | 0,2267 | 0,0918 [0,0703; 0,1135] |
| 2,5 | 30 | IR | 84 705 | 6 991 | 0,3136 | 0,3315 | 0,4329 | 0,2846 | 0,1014 [0,0727; 0,1315] |
| 2,5 | 30 | MORPH | 503 116 | 30 737 | 0,2767 | 0,2808 | 0,3655 | 0,2448 | 0,0847 [0,0625; 0,1065] |
| 2,5 | 60 | ALL | 760 084 | 48 252 | 0,2528 | 0,2569 | 0,3406 | 0,2112 | 0,0837 [0,0670; 0,1008] |
| 2,5 | 60 | MW | 172 357 | 10 554 | 0,2481 | 0,2489 | 0,3228 | 0,2127 | 0,0739 [0,0527; 0,0951] |
| 2,5 | 60 | IR | 84 705 | 6 991 | 0,2950 | 0,3004 | 0,3956 | 0,2420 | 0,0952 [0,0646; 0,1279] |
| 2,5 | 60 | MORPH | 503 022 | 30 707 | 0,2453 | 0,2505 | 0,3346 | 0,2042 | 0,0840 [0,0638; 0,1029] |
| 7,6 | 0 | ALL | 760 272 | 7 576 | 0,0642 | 0,0846 | 0,2102 | 0,0962 | 0,1256 [0,0936; 0,1564] |
| 7,6 | 0 | MW | 172 357 | 1 444 | 0,0514 | 0,0635 | 0,1582 | 0,0661 | 0,0947 [0,0516; 0,1386] |
| 7,6 | 0 | IR | 84 705 | 1 483 | 0,0673 | 0,1202 | 0,2894 | 0,1458 | 0,1692 [0,1096; 0,2380] |
| 7,6 | 0 | MORPH | 503 210 | 4 649 | 0,0677 | 0,0815 | 0,2054 | 0,0925 | 0,1240 [0,0906; 0,1565] |
| 7,6 | 30 | ALL | 760 178 | 7 563 | 0,0560 | 0,0808 | 0,1780 | 0,0786 | 0,0972 [0,0695; 0,1257] |
| 7,6 | 30 | MW | 172 357 | 1 444 | 0,0427 | 0,0659 | 0,1220 | 0,0561 | 0,0561 [0,0265; 0,0892] |
| 7,6 | 30 | IR | 84 705 | 1 483 | 0,0629 | 0,1137 | 0,2756 | 0,1341 | 0,1619 [0,0996; 0,2316] |
| 7,6 | 30 | MORPH | 503 116 | 4 636 | 0,0585 | 0,0766 | 0,1721 | 0,0709 | 0,0954 [0,0665; 0,1250] |
| 7,6 | 60 | ALL | 760 084 | 7 557 | 0,0452 | 0,0644 | 0,1417 | 0,0594 | 0,0773 [0,0530; 0,1020] |
| 7,6 | 60 | MW | 172 357 | 1 444 | 0,0322 | 0,0493 | 0,1055 | 0,0494 | 0,0562 [0,0282; 0,0857] |
| 7,6 | 60 | IR | 84 705 | 1 483 | 0,0512 | 0,0990 | 0,2336 | 0,1135 | 0,1346 [0,0653; 0,1998] |
| 7,6 | 60 | MORPH | 503 022 | 4 630 | 0,0479 | 0,0598 | 0,1309 | 0,0492 | 0,0711 [0,0483; 0,0942] |

Chi tiết POD/FAR/bias/log-loss/BSS/ECE và CI của từng mô hình: `strata_metrics.csv`; các hiệu ghép cặp: `paired_diffs.csv`. Ở 7,6, H4 lồng ngưỡng này trong báo động 2,5 của cùng mô hình; script giữ nguyên cách đó.

## 6. Phán quyết (TASK §3; mã tính từ `paired_diffs.csv` → `verdicts.json`)
| thr | lead | D_MW [CI 90 %] | D_IR [CI 90 %] | r = D_MW/D_IR | dương MW / IR | nhãn |
|---|---|---|---|---|---|---|
| 2,5 | 0 | 0,0854 [0,0609; 0,1108] | 0,1146 [0,0873; 0,1457] | 0,745 | 10 554 / 6 991 | MAINLY_REAL |
| 2,5 | 30 | 0,0918 [0,0703; 0,1135] | 0,1014 [0,0727; 0,1315] | 0,905 | 10 554 / 6 991 | MAINLY_REAL |
| 2,5 | 60 | 0,0739 [0,0527; 0,0951] | 0,0952 [0,0646; 0,1279] | 0,776 | 10 554 / 6 991 | MAINLY_REAL |
| 7,6 | 0 | 0,0947 [0,0516; 0,1386] | 0,1692 [0,1096; 0,2380] | 0,560 | 1 444 / 1 483 | MAINLY_REAL |
| 7,6 | 30 | 0,0561 [0,0265; 0,0892] | 0,1619 [0,0996; 0,2316] | 0,346 | 1 444 / 1 483 | MIXED |
| 7,6 | 60 | 0,0562 [0,0282; 0,0857] | 0,1346 [0,0653; 0,1998] | 0,418 | 1 444 / 1 483 | MIXED |

- **Phán quyết chính (2,5): MAINLY_REAL** (3/3 lead).
- **Phán quyết phụ (7,6): MIXED** (lead 30 và 60; lead 0 là MAINLY_REAL).

Câu luận văn cho phán quyết chính (TASK §3, nguyên văn):
> "Trên các nửa giờ có quan sát vi sóng trực tiếp, mức cải thiện CSI của model_p4h so với Model 1-B vẫn dương và ít nhất bằng một nửa mức ở tầng hồng ngoại chi phối; phần lớn cải thiện không do chung nguồn IR."

Câu mẫu không có chỗ trống cho số, nên số liệu đi kèm được ghi riêng: ngưỡng 2,5 mm/h, D_MW = 0,085 / 0,092 / 0,074 (CI dưới 0,061 / 0,070 / 0,053) so với D_IR = 0,115 / 0,101 / 0,095 ở lead 0/30/60; r = 0,75 / 0,91 / 0,78.

Câu cho phán quyết phụ 7,6 (MIXED, TASK §3, nguyên văn):
> "Cải thiện vẫn có ở tầng vi sóng nhưng nhỏ hơn một nửa tầng hồng ngoại; một phần đáng kể cải thiện đo trên nhãn IMERG có thể do chung nguồn IR."

Số liệu kèm theo (7,6 mm/h): r = 0,56 / 0,35 / 0,42 ở lead 0/30/60.

## 7. Các mục chỉ báo cáo (không dùng cho phán quyết)
- MORPH: D @2,5 = 0,087 / 0,085 / 0,084; @7,6 = 0,124 / 0,095 / 0,071. Mọi CI dưới đều > 0.
- MISSING: 0 dòng.
- model_p4h − v1B @2,5: ALL 0,099 / 0,094 / 0,088; MW 0,092 / 0,093 / 0,075; IR 0,127 / 0,119 / 0,101. Mọi CI dưới đều > 0.
- Hiệu log-loss đã hiệu chỉnh (model_p4h − Model 1-B) âm ở mọi tầng và ô, tức là tốt hơn. Ví dụ @2,5 lead 0: MW −0,0297 [−0,0362; −0,0233], IR −0,0442 [−0,0557; −0,0327].
- Persistence: ở 2,5, CSI persistence thấp hơn Model 1-B ở mọi tầng. Ở 7,6 tầng IR, persistence (0,146 / 0,134 / 0,114) cao hơn Model 1-B nhưng thấp hơn model_p4h.
- Crosstab MWprecipSource × nhóm IRinfluence: `crosstab.csv`. Ví dụ lead 0: MWprecipSource = 0 chiếm 587 915 dòng, gồm IRinfluence 0 / 1-49 / 50-100 = 190 758 / 312 452 / 84 705. Mã vi sóng {3, 5, 7, 9, 11, 21} chỉ đi kèm IRinfluence 0 hoặc 1-49.
- Role "secondary" (IMERG Late, 2025-10): loại khỏi phán quyết, không tính trong khối này.

## 8. Hạn chế
- IMERG là ước lượng vệ tinh, không phải trạm đo; "cải thiện" ở đây là đo trên nhãn IMERG.
- Các tầng được định nghĩa bằng chính trường nguồn của IMERG (MWprecipSource, IRinfluence). Đó là trường nội bộ của thuật toán, không phải quan sát độc lập. Tầng MW vẫn có thể chứa ảnh hưởng gián tiếp của IR qua bước hiệu chỉnh hoặc morph.
- Tầng IR nhỏ hơn MW về số dòng (84 705 so với 172 357). Ở 7,6 cả hai tầng chỉ có khoảng 1 450 dương tính, nên CI rộng.
- Cut và hiệu chỉnh Platt theo fold được giữ nguyên, không tối ưu lại cho từng tầng (theo TASK). CSI theo tầng vì thế phụ thuộc base rate của tầng.

## 9. Vận hành, RSS và quyết định của agent
- Lần chạy hoàn tất: lần 4, 2026-12-07 06:50–06:59 (547,8 s). Đỉnh RSS 0,367 GB, dưới giới hạn RSS 0,4 GB. RAM trống lúc bắt đầu khối 0,75 GB; đầu lần chạy 4 là 0,60 GB.
- Lần 1–3 bị cổng RSS dừng (exit 4) trước khi ra phán quyết. Lần 1 dừng ở 0,417 GB cuối bước alignment; lần 2 ở 0,434 GB khi tạo frame pooled; lần 3 ở 0,402 GB ở metric phân tầng L0 t7.6. Log: `run1/2/3_stdout_rss_stop.txt`. Các bước đã chạy ở những lần đó cho kết quả y hệt lần 4 (alignment 100 %, parity 2,22e-16, IR 6 991).
- Agent chỉ sửa vệ sinh bộ nhớ trong script, không đổi định nghĩa, ngưỡng, dung sai hay quy tắc nào:
  - xoá cache `base_rows` và gọi `gc` sau mỗi frame;
  - dùng allocator hệ thống của Arrow và `release_unused`;
  - chỉ giữ các cột cần thiết;
  - cắt tập con lần lượt từng mô hình;
  - mã hoá cột `day` ('YYYY-MM-DD') thành số nguyên YYYYMMDD. Cách mã hoá này giữ nguyên nhóm và thứ tự sắp xếp, nên `day_stats` và bootstrap không đổi. Cổng parity xác nhận điều này (max \|diff\| 2,22e-16).
  
  Dòng phê duyệt chỉ cho ghi STATUS.md, nên các quyết định này được ghi tại đây thay vì DECISIONS.md.
- Thư mục `reports/p4h_ir/cloud/stage/` (87 MB) là bản sao chỉ đọc của các tệp mirror do store ngoại tuyến tạo, làm workspace `p4b.ROOT`. Thư mục này nằm trong `reports/**/cloud/` nên git bỏ qua. Không xoá (quy tắc 3).
- Không mạng, không R2, không ghi dưới data/, không sửa src/tests/configs/TASK, không lệnh git ghi.

## 10. Tệp đầu ra
`reports/p4h_ir/`: `p4h_ir.py`, `alignment.json`, `parity.csv`, `strata_counts.csv`, `fallback.json`, `strata_metrics.csv`, `paired_diffs.csv`, `crosstab.csv`, `verdicts.json`, `run_status.json`, `run_log.txt`, `run_stdout.txt`, `run1/2/3_stdout_rss_stop.txt`, `REPORT_P4H_IR.md`; `cloud/stage/` (bản sao, git bỏ qua).

## 11. Điểm dừng
Chờ hub và người dùng xem báo cáo này. Kết quả chỉ quyết định cách viết P4H trong luận văn và tài liệu cho giảng viên. Không có thay đổi mô hình, quy tắc hay gói.
