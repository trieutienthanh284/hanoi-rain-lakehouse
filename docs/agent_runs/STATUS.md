# STATUS — Phiên 5: khối chốt F1 — baseline mới D270 sau dev checkpoint 5, kiểm push, đóng test chập chờn, hướng Phiên 6 Web (2026-12-08; trước đó: C1)

**Trạng thái (2026-12-08, F1, D270): Phiên 5 ĐÃ ĐÓNG, chờ báo cáo hub. Baseline mới D270 (thay D264): HEAD `91222d53ad3dbcb7d8161f97a6833b934bf3f27f` + index rỗng, nhánh `feat/met-dataset`; không có ref theo dõi từ xa cho `feat/met-dataset` (chỉ ref cục bộ). Test chập chờn đóng theo phương án A. Sync công khai: CHỈ dry run (`reports/session5/f1_dryrun.txt`).**
- Mọi khối agent từ nay kiểm baseline D270 ở đầu và cuối khối.
- Tài liệu giảng viên (mục 6) tạm bỏ; sản phẩm cuối = web, làm ở Phiên 6.

Điểm tiếp tục: (1) người dùng chạy bản chép thật `.venv/Scripts/python.exe scripts/publish/sync_public.py --dst D:/hanoi-rain-lakehouse-public --paths reports/session5/f1_publish_paths.txt`; (2) tiếp theo = Phiên 6 Web: đọc `claude/WEB_DESIGN_V1.md`, `claude/WEB_SYSTEM_DESIGN_V1.md`, `docs/metadata/datasets/replay.yaml`; cần task + dòng phê duyệt mới.

---

# STATUS — Phiên 5: dọn dẹp khối C1 — upload-artifact@v6, sửa RedactingStream, chẩn đoán test chập chờn, luật ước phút runner, D269 (2026-12-08; trước đó: M1 + M1b)

**Trạng thái (2026-12-08, C1, D269): C1 XONG — `train.yml` upload-artifact@v4 → @v6; `RedactingStream.flush` bỏ qua khi stream trong đã đóng + test hồi quy (fail mã cũ / pass mã mới); 19 tệp test liên quan PASS từng tệp; test `test_p4h_final::test_smoke_then_final_synthetic` 10/10 PASS (không tái hiện, chẩn đoán `reports/cleanup/c1/flaky_diagnosis.md`, CHƯA sửa); RUNBOOK thêm luật ước phút runner; run id không đổi (`reports/cleanup/c1/runids_check.txt`). Sync công khai: CHỈ dry run (`reports/cleanup/c1/dryrun.txt`).**
- Baseline D264 giữ nguyên (HEAD `67429465655fbf948eb143af8a71c36e60ca2bef`, index rỗng).

Điểm tiếp tục: người dùng chạy bản chép thật `.venv/Scripts/python.exe scripts/publish/sync_public.py --dst D:/hanoi-rain-lakehouse-public --paths reports/cleanup/c1_publish_paths.txt`; chờ hub OK để người dùng commit + push cây công khai.

---

# STATUS — Phiên 5: metadata khối M1 + M1b — thẻ himawari9 + replay (giấy phép phương án A), sửa imerg_late / hanoi_city_reference, D267–D268 (2026-12-08; trước đó: IR-3)

**Trạng thái (2026-12-08, M1b, D268): M1 + M1b SẴN SÀNG — `replay.yaml` đã điền license (theo nhóm cột, phương án A), license_url, citation, attribution_on_web và kết quả h6_publish (theo SESSION_REPORT_P4 §2(l), ngoài repo); 0 null, 0 todo trên dòng trường, quét bí mật/PII 0 (`reports/metadata/m1b/`). M1: 2 thẻ mới (`himawari9.yaml`, `replay.yaml`), 2 thẻ sửa đúng dòng được phép (`imerg_late.yaml` gỡ cờ verify DOI; `hanoi_city_reference.yaml:25` đóng todo ADM1) (`reports/metadata/m1/`). Sync công khai: CHỈ dry run (`reports/metadata/m1b/dryrun.txt`).**
- Baseline D264 giữ nguyên (HEAD `67429465655fbf948eb143af8a71c36e60ca2bef`, index rỗng).
- Sự cố M1b (tự khắc phục): script của agent lỡ cắt STATUS.md về 0 byte; đã dựng lại từ bản sao trước M1 (file-history Claude Code) + phát lại đúng lệnh Edit của M1, sha256 khớp dry run M1 (`4bd7b3a43853ab6b…`), rồi mới áp cập nhật M1b.

Điểm tiếp tục: người dùng chạy bản chép thật `.venv/Scripts/python.exe scripts/publish/sync_public.py --dst D:/hanoi-rain-lakehouse-public --paths reports/metadata/m1_publish_paths.txt`; chờ hub OK để người dùng commit + push cây công khai.

---

# STATUS — Phiên 5: P4H-IR khối IR-3 — D266 + đồng bộ công khai kết quả + đo R2 (2026-12-07; trước đó: IR-2)

**Trạng thái (cập nhật 2026-12-08): IR-3 DONE (public 7a96c70); R2 measured 7.853 GB lake/v1** (24 651 object, 7 853 244 180 byte; `reports/r2_measure/r2_lake_v1_2026-12-07.json`; D267). Trạng thái cũ (2026-12-07): NEEDS_REVIEW — bước chép và đo R2 bị bộ phân loại quyền chặn; người dùng đã tự chạy cả hai.
- IR-2 XONG và hub duyệt PASS (D266): chính 2,5 = MAINLY_REAL (3/3 lead), phụ 7,6 = MIXED; baseline D264 giữ nguyên.
- IR-3: 12 tệp (DECISIONS, STATUS, 10 tệp kết quả reports/p4h_ir/) trong `reports/p4h_ir/publish_paths_ir3.txt`; dry run sync_public = 10 added + 2 changed; quét: 0 bí mật/PII, 0 đường dẫn tuyệt đối (`reports/p4h_ir/ir3/scan_review.md`); CHƯA chép; R2 `lake/v1/`: script LIST-ONLY `reports/r2_measure/r2_measure.py` đã viết, chưa chạy.

Điểm tiếp tục: (1) người dùng cho phép (hoặc tự chạy) `scripts/publish/sync_public.py --dst D:/hanoi-rain-lakehouse-public --paths reports/p4h_ir/publish_paths_ir3.txt` và `.venv/Scripts/python.exe reports/r2_measure/r2_measure.py` (LIST-ONLY); sau khi chép, STATUS ở cây công khai sẽ chứa đúng nội dung này; (2) chờ hub OK để người dùng commit + push cây công khai (kết quả P4H-IR); không đổi mô hình/gói REPLAY.

---

# STATUS — Phiên 5: P4H-IR khối IR-2 — chạy kiểm toán chung nguồn IR (2026-12-07; trước đó: IR-1b)

**Trạng thái (2026-12-07, P4H-IR IR-2): XONG — PASS; DỪNG. Báo cáo `reports/p4h_ir/REPORT_P4H_IR.md`.**
- TASK v2 sha256 `0c56574e…75e8` (công khai cfab7e0); baseline D264 giữ nguyên.
- Cổng: selftest 22/22; alignment 100 % (6 ô); parity 648 ô, max |diff| 2,22e-16; IR dương tính @2,5 = 6 991 mỗi lead → không fallback.
- Phán quyết chính 2,5: MAINLY_REAL (3/3 lead); phụ 7,6: MIXED. Đỉnh RSS 0,367 GB (lần 4; lần 1–3 dừng bởi cổng RSS, chỉ sửa vệ sinh bộ nhớ của script).

Điểm tiếp tục: chờ hub + người dùng xem REPORT_P4H_IR.md (chỉ quyết định cách viết P4H trong luận văn); không đổi mô hình/gói; DECISIONS/STATUS chưa sync.

---

# STATUS — Phiên 5: P4H-IR khối IR-1b — TASK v2 + D265 + đồng bộ công khai (2026-12-07; trước đó: D264 + P4H-IR probe)

**Trạng thái (2026-12-07, P4H-IR IR-1b, D265): XONG — xem `reports/p4h_ir/ir1/recheck.md`, `reports/p4h_ir/ir1/sync.txt`; DỪNG.**
- `docs/agent_runs/TASK_P4H_IR.md` v2 (sha256 `0c56574e…75e8`, 10 494 byte) thay v1 (`a9151055…`, chưa công bố); 4 dẫn chiếu đã sửa kiểm lại chỉ đọc: OK.
- Chưa tính chỉ số nào; không đọc data/; baseline D264 giữ nguyên.

Điểm tiếp tục: chờ hub OK để người dùng commit + push TASK v2 (cùng DECISIONS/STATUS) trên cây công khai; tiếp theo khối IR-2 (chạy script P4H-IR) cần dòng phê duyệt mới.

---

# STATUS — Phiên 5: D264 baseline + P4H-IR probe (2026-12-07; trước đó: P4H H6-approve)

**Trạng thái (2026-12-07, D264 + P4H-IR probe): XONG — NEEDS_REVIEW; DỪNG. Xem `reports/p4h_ir/probe/summary.md`.**
- Baseline mới D264 (thay D259): dev HEAD `67429465655fbf948eb143af8a71c36e60ca2bef` + index rỗng, nhánh `feat/met-dataset`, không push. Mọi khối agent kiểm baseline này ở đầu và cuối khối.
- P4H-IR probe (CHỈ kiểm kê dữ liệu, không tính chỉ số kỹ năng, không ghép OOF với nhãn/trường nguồn): Bronze IMERG regional (Final/Late V07B), trường IR/MW/nguồn, cấu trúc OOF H4 `c1858f5d8e56`, R2 LIST-ONLY.

Điểm tiếp tục: hub đọc `reports/p4h_ir/probe/summary.md`; task P4H-IR (phân tầng theo nguồn IMERG) cần task + dòng phê duyệt mới. DECISIONS/STATUS chưa đồng bộ sang cây công khai (không sync trong khối này).

---

# STATUS — P4H H6-approve: người dùng duyệt gói REPLAY pkg=2026-12 (2026-12-06; trước đó: P4H H6-review)

**Trạng thái (2026-12-06, P4H H6-approve, D263): XONG — PASS (1 NEEDS_REVIEW không chặn); DỪNG (không dispatch).** Báo cáo: REPORT_P4H §H6-approve; bằng chứng `reports/p4h/h6_review/h6_approve_result.json`.
- Kiểm đầu: hai dòng §8 "Approved for P4H H6 package approval (user, 2026-12-06)" và "Approved for P4H H6-review (user, 2026-12-06)" có mặt.
- Người dùng chọn A1 (icon 2025-05-01 giữ nguyên, ghi tài liệu) + B1 (dung lượng R2 theo số suy ra); gói `pkg=2026-12` của h6 `fdf02cc8a32a` ĐÃ DUYỆT.
- `PKG_READY.json` (613 B) = bản mirror từng byte; run_id/package đúng; `smoke` = false. S = sha256 byte thô = `3fd98f228e1a2f6c065829ebf45e314d1528e59e8ac3c06010f46ba2caf8e789`.
- Đã ghi đúng một object `lake/v1/runs/h6/fdf02cc8a32a/PKG_APPROVED.json` (put-if-absent, `uploaded`, 385 B, sha256 `9afff3be…`); đọc lại khớp. `h6_job.check_publish` chỉ đọc: PASS, 189 tệp (185 + 3 phụ + manifest), 0 sai khác.
- NEEDS_REVIEW (không chặn): prompt ghi "không có khoá smoke", tệp có `"smoke": false`; agent hiểu là "không phải gói smoke" (D263 (4)).

Điểm tiếp tục: người dùng dispatch `h6_publish` (RUNBOOK #15) run id `0a442075d180` → `lake/v1/serving/replay/pkg=2026-12/`. Web phải hiện ghi chú icon cho ngày 2025-05-01 (D263 (1)).

---

# STATUS — P4H H6 code: gói REPLAY cả mùa pkg=2026-12 (2026-12-05; trước đó: P4H H5 review)

**Trạng thái (2026-12-05, P4H H6 code, D261): XONG — PASS (1 NEEDS_REVIEW không chặn); DỪNG chờ người dùng commit + push cây công khai (không dispatch).** Báo cáo: REPORT_P4H §H6-code (BẢN TỔNG HỢP ở cuối); kiểm kê `reports/p4h/h6_inventory.json`.
- Kiểm đầu: dòng phê duyệt CLAUDE.md:146; dev HEAD `d0e148b7…` (D259), index rỗng; public HEAD = origin/main = `5ad6e19c…`, status rỗng; hash đóng băng prereg `c991d867…` / amendment `c19a0d40…` / D215 `06c4131e…` / eval_2026_p4h `8eeceb6a…` dev = public.
- Mã mới `src/models/h6_replay.py`, `src/models/h6_job.py` (job `h6_smoke` / `h6` / `h6_publish`); sửa tối thiểu `src/models/predict.py` (`V2_MODELS` thêm `model_p4h`, mặc định vẫn `model1b`), `src/models/fetch_run.py` (mirror h6, không cài), `.github/workflows/train.yml` (3 lựa chọn, bước H6 REPLAY, guard `startsWith`); test mới `tests/test_h6_replay.py` (31).
- Không dự báo trong mẫu (bất biến chặn); p4h 2025-10-12..31 rỗng (`himawari_outage`); m1b fold = cột m2 của `pkg=2026-11b` (0 sai khác trên wet0930 + Yagi); `check_static` + `check_sources` PASS trên metadata thật (store cục bộ từ mirror).
- Test dev: test_h6_replay 31/31 (RSS 0,252 GB), predict_v2_candidate 4/4, p4fg_rules 18/18, p4b_race 17/17, p4fg_job 16/16, cloud_train 28/28, p4h_final 22/22.
- Run id mới (sau D262, 2026-12-06): `h6_smoke` `be6a7c1799ed` (1 part ≈ 47 phút), `h6` `fdf02cc8a32a` (2 part ≈ 128/116 phút), `h6_publish` `0a442075d180`; run cũ `91296ed38ecb` (train #80) thất bại, không dispatch lại; mọi run id P4H cũ không đổi.
- NEEDS_REVIEW (không chặn): bản sao Silver cục bộ thiếu 2025-04-29/30 (lookback A24h/A6h của 2025-05-01); job đọc Silver từ R2 — hub kiểm cột icon của `date=2025-05-01` khi duyệt `h6`.

Điểm tiếp tục: người dùng commit + push cây công khai (lệnh PowerShell ở REPORT_P4H §H6-code), dispatch `h6_smoke` 1/1 race_drill true (RUNBOOK #13); `h6` 2 part (#14) chỉ sau khi hub duyệt smoke; `h6_publish` (#15) chỉ sau khi người dùng duyệt gói và ghi `PKG_APPROVED.json`.

---

# STATUS — P4H H5 review: verify + cài final fit model_p4h (2026-12-05; trước đó: dev checkpoint 3)

**Trạng thái (2026-12-05, P4H H5 review, D260): XONG — PASS; DỪNG (không dispatch).** Báo cáo: REPORT_P4H §H5 (BẢN TỔNG HỢP ở cuối); bằng chứng `reports/p4h/h5r_*`.
- Baseline D259 = HEAD `d0e148b7069301d48b98112f195220d5aaf0d0c0` + index rỗng (hash đã điền vào D259); public HEAD = origin/main = `3f423368…`; hash đóng băng prereg / amendment / D215 / eval_2026_p4h khớp.
- Smoke `p4h_final_smoke` `56382df29c75`: 28 object, 5/5 marker, g001, 0/0/0, SMOKE_OK (verify_ok, drill_ok). Full `p4h_final` `d06c50445fa9`: 56 object, 11/11 marker, g001, 0/0/0, không STOP, github_sha `3f423368…`.
- Cài `models/v2_candidate/model_p4h/` (29 tệp; verify trước ở dest-root tạm). 9 artifact khớp bảng vòng đăng ký trước (= num_trees), 122 đặc trưng đúng thứ tự, 11 tháng huấn luyện, Platt + cut + platt_final + sha/ID đúng. `models/v1/` + `model1b/` sha256 không đổi.
- `MODEL_CARD.md` (tiếng Việt) hoàn thiện; sanity tổng hợp: xác suất trong [0,1], kể cả khi Himawari NaN.
- Chi phí: 132,8 phút thực tế vs ước 98; 9 fit 129,2 phút vs 87,6; R2 `lake/v1/` 7,1916 GB.
- NEEDS_REVIEW (không chặn): `predict.load_v2_candidate` chưa nhận "model_p4h" (cần thay đổi mã được duyệt riêng).

Điểm tiếp tục: v1 vẫn chính thức; model_p4h là ứng viên. Bước sau (đánh giá 2026 theo `configs/eval_2026_p4h_preregistered.yaml`, hoặc nối model_p4h vào predict/REPLAY) cần task + dòng phê duyệt mới của người dùng.

---

# STATUS — dev checkpoint 3: chuẩn bị commit local P4H H0–H5-prep (2026-12-05; trước đó: P4H H5-prep)

**Trạng thái (2026-12-05, dev checkpoint 3, D259 DRAFT): XONG — PASS; DỪNG chờ người dùng commit local (không push).** Báo cáo: `reports/checkpoint3/summary.md` (BẢN TỔNG HỢP).
- Kiểm đầu: dòng phê duyệt có; HEAD `fc10d9bdeea7d09ff99b97e552ab415b86d7cbc1`, nhánh `feat/met-dataset`, index rỗng (D233 khớp).
- Bằng chứng H5-prep đã CHÉP từ scratchpad vào `reports/p4h/h5p/` (28 tệp, sha256 khớp: `reports/checkpoint3/h5p_copy_sha256.txt`).
- Tập ứng viên: 11 M + các tệp ?? không ignore (số cuối ở `reports/checkpoint3/inventory.json`); 0 D; 0 hit bí mật (8 tên kiểm theo giá trị), 0 tệp > 5 MB, 0 nhị phân; loại `reports/p4h/_status_tmp`.
- Lệnh đề xuất: `git add --pathspec-from-file=reports/checkpoint3/add_list.txt` rồi commit "checkpoint 3: P4H H0–H5-prep (D229–D258), local only".

Điểm tiếp tục: người dùng commit local, báo hash → một khối sau điền hash vào D259 (thay D233) và kiểm baseline mới; cloud job `p4h_final` đang chạy không bị đụng tới.

---

# STATUS — P4H H5-prep: pre-registration đánh giá 2026 có model_p4h + job final fit (2026-12-05; trước đó: P4H H4 review)

**Trạng thái (2026-12-05, P4H H5-prep, D257/D258): XONG — PASS; DỪNG chờ người dùng commit + push cây công khai (không dispatch).** Báo cáo: REPORT_P4H §H5-prep (BẢN TỔNG HỢP ở cuối).
- `configs/eval_2026_p4h_preregistered.yaml` (mới, viết trước mọi dữ liệu 2026): sha256(json.dumps(yaml, sort_keys=True)) = `8eeceb6a45cae936a29cc99d8281eab39b6ee19d0ffd2352ad44c227f4661fb1`; luật R1 (D215, model2 vs v1) / R2 (model_p4h vs v1) / R3 (model_p4h vs model2). D215 không đổi (`06c4131e…`).
- Mã mới `src/models/p4h_final.py`, `src/models/p4h_final_job.py` (job `p4h_final_smoke` / `p4h_final`; final fit = `p4fg_replay.final_fit` nguyên trạng, spec `hab` 122 cột, vòng = trung vị 2 median_rounds LOSO làm tròn nửa lên); `fetch_run.py` (cài `p4h_final` chỉ vào `models/v2_candidate/model_p4h/`), `train.yml` (2 job + bước riêng). Test dev 8 tệp PASS.
- Run id: `p4h_final_smoke` `56382df29c75`, `p4h_final` `d06c50445fa9`; P4FG / himawari / sid / `p4h` `c1858f5d8e56` / hid `e5bc12ea4f6b` không đổi. Ước lượng `p4h_final` n = 1 ≈ 98 phút.
- Chỉ báo cáo: B0 reproduction — sai khác Platt/cut chỉ ở mức epsilon máy (≤ 4,7e-15), 0 hàng yhat khác, ΔCSI 0; IMERG Silver không lưu trường nguồn mưa (chỉ `precipitation_quality_index`), crop Bronze theo mã có đủ `Intermediate/*`.

Điểm tiếp tục: người dùng commit + push cây công khai (lệnh PowerShell ở REPORT_P4H §H5-prep), dispatch `p4h_final_smoke` 1/1 race_drill true (RUNBOOK #11); `p4h_final` 1/1 (#12) chỉ sau khi hub duyệt smoke.

---

# STATUS — P4H H4 review: duyệt run đầy đủ p4h c1858f5d8e56 (2026-12-05; trước đó: P4H H4 fix)

**Trạng thái (2026-12-05, P4H H4 review, D256): XONG — PASS (chỉ sự kiện); DỪNG (không dispatch, không sync).** Báo cáo: REPORT_P4H §H4 (BẢN TỔNG HỢP ở cuối); bằng chứng `reports/p4h/h4r_*`, mirror `reports/p4h/cloud/p4h/c1858f5d8e56/`.
- Verify ok: 585 object, 143/143 marker, g001, 0/0/0, không STOP, SELECTION + COMPARE_DONE có, github_sha `780be07f`, parts = 2; amend-check PASS (236), parity 35/35, g2 0, Gold 12 tháng ok.
- Chọn: sel-a accepted, sel-b accepted, sel-c rejected (ΔPOD 7,6 F0/F30 < −0,02); tái đánh giá độc lập trùng job.
- **Verdict (pre-registered, verbatim): model_p4h = Model1-B+H-ab.** Shadow gate D189 vs v1 (B) pass (chỉ báo cáo).
- Chi phí 100,75 phút mỗi part; R2 `lake/v1/` 7,1885 GB.

Điểm tiếp tục: hub + người dùng quyết định bước tiếp theo (H5 / `eval_2026_p4h`, vì có bước được chấp nhận). Agent không viết tệp eval_2026_p4h, không dispatch.

---

# STATUS — P4H H4 fix: b0_reproduction tải OOF của fit chạy ở part kia (2026-12-04; trước đó: P4H H3b-S)

**Trạng thái (2026-12-04, P4H H4 fix, D255): XONG — PASS; DỪNG chờ người dùng commit + push (không dispatch).** Báo cáo: REPORT_P4H §H4-fix (BẢN TỔNG HỢP ở cuối); bằng chứng `reports/p4h/h4_*`.
- Sự kiện: run `p4h` `13716a08e31b` (GitHub `train` #73/#74, commit `daf186a7`) xong 45 fit mỗi part rồi cả hai part lỗi ở `sel-a` (`FileNotFoundError`, `b0_reproduction` đọc OOF B0 cục bộ trong khi fit chạy ở part kia); ≈ 188 phút runner bị mất; không marker `sel-a`, không STOP.
- Sửa: fetch-if-missing (như `fold_pred`) + 1 test hồi quy (FAIL trên `daf186a7`, PASS sau sửa). Test dev 7 tệp PASS; public 3 tệp PASS.
- Run id: `p4h_smoke` → `ccd2d8fa19bd`, `p4h` → `c1858f5d8e56`; hid `e5bc12ea4f6b` không đổi (Gold dùng lại); P4FG/himawari/sid không đổi; prereg `c991d867…`, amendment `c19a0d40…` không đổi.

Điểm tiếp tục: người dùng commit + push cây công khai (lệnh ở REPORT_P4H §H4-fix), dispatch `p4h_smoke` 1/1 race_drill true (RUNBOOK #8c); `p4h` 1/2 + 2/2 (#9c/#10c) chỉ sau khi hub duyệt smoke. #9b/#10b (`13716a08e31b`) không dispatch lại.

---

# STATUS — P4H H3b-S duyệt smoke p4h_smoke 99a0e88b71fb (2026-12-04; trước đó: P4H H3b)

**Trạng thái (2026-12-04, P4H H3b-S, D254): XONG — PASS (chỉ sự kiện); READY FOR p4h `13716a08e31b`: YES; DỪNG (không dispatch).** Báo cáo: REPORT_P4H §H3b-S (BẢN TỔNG HỢP ở cuối); bằng chứng `reports/p4h/h3bs_*`, mirror `reports/p4h/cloud/p4h_smoke/99a0e88b71fb/`.
- Phần 0: commit công bố H3 + sửa đổi 1 `daf186a7` (2026-12-02T04:59+07); sha prereg `c991d867…` và amendment `c19a0d40…` (= AMENDMENT_SHA) khớp trong commit; tóm tắt H3b chép lại cho hub.
- Verify ok (51 marker, g001, 0/0/0, không STOP, SMOKE_OK có, github_sha = daf186a7); amend-check PASS (236; 0,3998 %; > 30 phút 0); parity 35/35; Gold 4 tháng đạt mọi kiểm tra độc lập; fit 99/115/106/103/126 đúng spec; cổng + drill ok.
- Chi phí: 16,05 phút (người dùng báo) so với ước 69/73; `p4h` ước lại 186 / 147 phút (≤ 250). R2 `lake/v1/` 6,0843 GB.
- Sai lệch quy trình (D254): §H3b chưa được hub duyệt trước push/dispatch; duyệt lại ở H3b-S.

Điểm tiếp tục: hub duyệt REPORT_P4H §H3b-S (gồm phần 0); sau đó người dùng dispatch `p4h` 1/2 và 2/2 (RUNBOOK #9b/#10b). Agent không dispatch.

---

# STATUS — P4H H3b sửa đổi giao thức 1 + cập nhật mã H3 (2026-12-02; trước đó: P4H BR)

**Trạng thái (2026-12-02, P4H H3b, D252/D253): XONG — PASS; DỪNG chờ người dùng commit + push (không dispatch).** Báo cáo: REPORT_P4H §H3b (BẢN TỔNG HỢP ở cuối); bằng chứng `reports/p4h/h3b_*`.
- Người dùng chọn phương án B (D252). Sửa đổi 1: `configs/p4h_amendment_1.yaml`, **AMENDMENT_SHA `c19a0d40fd5d944bd19f54215c6ffe7266b732c06e0432529f99600a413644fe`**; `pre_registered` không đổi (`c991d867…`).
- Dữ liệu thật (chỉ đọc R2): 236 lần quét không dùng được (manifest = Silver = BR4); luật trên lần quét dùng được: > 20 phút 0,3998 %, > 30 phút 0 → PASS; 29 t0 đổi lần quét, all-NaN 0,62 %; H-b NaN 735/67/33 (D10/20/30), lên muộn 0.
- Mã: đơn vị `amend-check`, cổng backfill hai nhánh, Gold loại lần quét trễ, hid gồm AMENDMENT_SHA; test 13 tệp dev PASS. Run id: P4FG/himawari không đổi; `p4h_smoke` → `99a0e88b71fb`, `p4h` → `13716a08e31b`, hid → `e5bc12ea4f6b`.

Điểm tiếp tục: người dùng commit + push cây công khai (lệnh ở REPORT_P4H §H3b), rồi dispatch `p4h_smoke` 1/1 race_drill true (RUNBOOK #8b); `p4h` chỉ sau khi hub duyệt smoke.

---

# STATUS — P4H BR duyệt backfill Himawari (2026-12-02; trước đó: P4H H3)

**Trạng thái (2026-12-02, P4H BR, D251): XONG — CHỈ SỰ KIỆN; luật latency đăng ký trước ĐÃ KÍCH HOẠT; không quyết định, DỪNG.** Báo cáo: REPORT_P4H §BR (BẢN TỔNG HỢP ở cuối); bằng chứng `reports/p4h/br*`, mirror `reports/p4h/cloud/himawari_backfill/3029cbd7c290/`.
- Verify ok: 1 113 object, 369 marker (368 ngày + final), claim g001, 0/0/0; không `done.json`; 1 tệp `STOP_LATENCY.json`.
- Latency 393 376 object: > 20 phút 0,872 % (≤ 1 %), **1 715 > 30 phút** (max 376,6) → luật dừng vì vế "bất kỳ object > 30"; 10 ngày chứa 74,8 %, đợt lớn nhất 2024-10-12/13.
- Tác động mô tả: quét chọn khác luật key + 20 ở 1,11 % t0; all-NaN 0,49 %; dq 368/368, NaN chỉ 23 ngày (quét 14:00/14:10 UTC); R2 `lake/v1/` 5,9443 GB.

Điểm tiếp tục: hub / người dùng quyết định xử lý STOP_LATENCY (REPORT_P4H §BR). Gold Himawari / `p4h_smoke` bị chặn cho tới khi có quyết định (D248-c).

---

# STATUS — P4H H3 mã Gold Himawari + job p4h_smoke / p4h (2026-12-02; trước đó: P4H H2-S)

**Trạng thái (2026-12-02, P4H H3, D249–D250): PASS — mã sẵn sàng, DỪNG sau H3 (không dispatch, không dữ liệu thật, không đọc R2).** Báo cáo: REPORT_P4H §H3 (ghi chú tiếp tục + BẢN TỔNG HỢP); bằng chứng: `reports/p4h/h3_*`, `h3r_*`.
- Phiên 2026-11-30 dừng giữa khối (hết hạn mức); phiên 2026-12-02 tiếp tục theo kiểm kê (REPORT_P4H §H3 — ghi chú tiếp tục).
- Module mới: `src/gold/p4h_him.py` (bảng phụ Gold `table_v4_him`, hid `bb56e469b579`), `src/models/p4h_model.py` (đơn vị, fit qua `p4fg.run_fit`, cổng sel-a/b/c, parity 35 mục, báo cáo), `src/models/p4h_job.py` (entry). Sửa nhỏ: `fetch_run.py` (mirror P4H), `train.yml` (job `p4h_smoke`, `p4h`).
- Test (dev, từng tệp): p4h_gold 8, p4h_job 12, p4h_fit_synthetic 1 (E2E smoke → SMOKE_OK → full 2 part) + 10 tệp cũ 172 — PASS; RSS đỉnh 0,326 GB.
- Run id: P4FG `2949c17e1723` / `62d8a811ac58` / `0d1494a0c6bd`, himawari `81bb7fe3a686` / `3029cbd7c290`, sid `9a3d4e3b1cb9` không đổi; mới `p4h_smoke` **`b5d126d3aaf1`**, `p4h` **`fb99382c321a`**.
- Ước lượng: smoke 1/1 ≈ 69 phút; `p4h` n = 2 (≈ 189 / 150 phút, tổng ≈ 339).

Điểm tiếp tục: hub duyệt §H3; người dùng commit + push cây công khai (lệnh PowerShell trong BẢN TỔNG HỢP §H3). `p4h_smoke` (RUNBOOK #8) chỉ dispatch sau `done.json` của backfill `3029cbd7c290` VÀ hub duyệt backfill (cần dòng phê duyệt đọc R2 để verify backfill); `p4h` (#9–#10) chỉ sau khi smoke được duyệt.

---

# STATUS — P4H H2-S duyệt smoke Himawari (2026-11-30; trước đó: P4H H2b)

**Trạng thái (2026-11-30, P4H H2-S, D248): PASS (4 NEEDS_REVIEW không chặn) — READY FOR BACKFILL: YES — DỪNG sau duyệt.** Báo cáo: REPORT_P4H §H2-S (BẢN TỔNG HỢP ở cuối); bằng chứng: `reports/p4h/h2s_*`, mirror `reports/p4h/cloud/himawari_smoke/81bb7fe3a686/`.
- Smoke `81bb7fe3a686` (GitHub `train` #65, 9 phút 14 s, `github_sha` 73a711ed = HEAD công khai): verify 26 object, 4/4 marker, 0 lỗi; cách ly PASS (0 object ở `silver/himawari/`, `bronze/himawari9/`); `lake/v1/` 5,3259 GB.
- Offset tile = H0b; so chéo ISatSS↔FLDK 12/12 độ dịch (0,0), p99 ≤ 0,123 K; latency 2 264 object max 19,38 phút, 0 > 20 → PASS; available_time tính lại 283/283 khớp.
- dq: 2024-07-15 141/142 (thiếu 0240, 1300, 1440), 2025-09-30 142/142; NaN 0; Silver = quét × 224, tập pixel = H1.
- Thời gian 3,34 phút/ngày → backfill ≈ 1 175 phút runner; **n = 6**, dispatch cả 6 song song (≈ 140–217 phút/part).

Điểm tiếp tục: hub duyệt §H2-S; người dùng chạy lệnh git (PowerShell) ở BẢN TỔNG HỢP §H2-S cho 3 tệp công khai, rồi dispatch `himawari_backfill` `1/6` … `6/6` (RUNBOOK #2–#7). Sau backfill: agent cần dòng phê duyệt đọc R2 để verify run `3029cbd7c290`.

---

# STATUS — P4H H2b sửa nhỏ trước push (2026-11-30; trước đó: P4H H2)

**Trạng thái (2026-11-30, P4H H2b, D247): PASS — DỪNG sau H2b: mã sẵn sàng để người dùng commit/push cây công khai rồi dispatch `himawari_smoke` 1/1.** Báo cáo: REPORT_P4H §H2b (BẢN TỔNG HỢP ở cuối); bằng chứng: `reports/p4h/h2b_*`.
- Hub: D246-d ACCEPTED; D246-g thay bằng: smoke chỉ ghi dưới `lake/v1/runs/himawari_smoke/<run>/`; chỉ backfill ghi đường chính thức có phiên bản `sid=<sid>` và tính lại 2 ngày smoke.
- sid = 12 hex đầu sha256({PREREG_SHA_P4H, schema `him-silver-v1`} + mã `himawari_backfill.py`, `himawari_isatss.py`, `himawari_s3.py`) = **`9a3d4e3b1cb9`**.
- Đường mới: `lake/v1/silver/himawari/sid=9a3d4e3b1cb9/date=…/part.parquet` (+ `dq.json`); `lake/v1/bronze/himawari9/sid=9a3d4e3b1cb9/{manifest,crops}/date=…/`.
- Test (dev, từng tệp): himawari_isatss 11, himawari_hsd 10, himawari_job 14, cloud_train 28, p4fg_job 16, p4fg_rules 18, p4b_job 26, p4b_race 17, p4d_job 28, p4e_figs 4, nwpconv_backfill 5 — PASS; public xem REPORT_P4H §H2b.
- Run id: P4FG không đổi `2949c17e1723` / `62d8a811ac58` / `0d1494a0c6bd`; `himawari_smoke` `81bb7fe3a686`, `himawari_backfill` `3029cbd7c290`.

Điểm tiếp tục: hub duyệt §H2b; người dùng chạy lệnh git (PowerShell) ở REPORT_P4H §H2b.6 rồi dispatch `himawari_smoke` / `1/1`; backfill CHỈ sau smoke xanh + duyệt.

---

# STATUS — P4H H2 mã backfill Himawari (2026-11-30; trước đó: P4H H1)

**Trạng thái (2026-11-30, P4H H2, D245 + D246): PASS (2 NEEDS_REVIEW không chặn) — DỪNG sau H2: mã sẵn sàng để người dùng commit/push cây công khai rồi dispatch `himawari_smoke` 1/1 (agent không dispatch, không tải dữ liệu thật).** Báo cáo: REPORT_P4H §H2 (BẢN TỔNG HỢP ở cuối); bằng chứng: `reports/p4h/h2_*`.
- Kiểm khối: phê duyệt §8 ở CLAUDE.md:124; HEAD `fc10d9bd…` + index rỗng (đầu và cuối); cây công khai sạch, HEAD = origin/main = `2d70f940…`; hash `pre_registered` của bản public = `c991d867…` (khớp).
- R2 đo (chỉ liệt kê kích thước): toàn bucket **6,207 GB / 20 281 object** (khớp dashboard 6,21 GB / 20,28k); `lake/v1/` 5,309 GB (runs 2,587; gold 1,572; data/… 1,108; khác < 0,03); ngoài `lake/v1/` 0,898 GB. Ước lượng sau P4H (phương án B, 224 px): **8,02 / 8,59 / 9,34 GB** (thấp/giữa/cao) < 10 GB.
- Mã mới: `src/models/p4h.py` (guard hash), `src/ingestion/himawari_isatss.py` (reader, geos dạng đóng, ô 0,1°, 19 thống kê), `himawari_s3.py` (S3 ẩn danh, thử lại, STOP), `himawari_hsd.py` (parser HSD chuyển từ H0 + so chéo), `himawari_backfill.py` (ngày, ngoài vùng sự cố, latency, timing), `src/models/himawari_job.py` (job); sửa `fetch_run.py`, `train.yml`, `requirements-train.txt` (+ `h5py==3.16.0`), RUNBOOK §P4H; `cloud_train.py` KHÔNG đổi.
- Test (một tệp một lần, RAM trống ≥ 0,5 GB, RSS đỉnh ≤ 0,212 GB): mới `test_himawari_isatss` 11, `test_himawari_hsd` 10, `test_himawari_job` 12 — PASS; cũ `test_cloud_train` 28, `test_p4fg_job` 16, `test_p4fg_rules` 18, `test_p4b_job` 26, `test_p4b_race` 17, `test_p4d_job` 28, `test_p4e_figs` 4, `test_nwpconv_backfill` 5 — PASS.
- Run id P4FG không đổi (dev = public): `2949c17e1723` / `62d8a811ac58` / `0d1494a0c6bd`. Himawari: `himawari_smoke` `6ae9000af8ea`, `himawari_backfill` `1c5be7259c62`.
- NEEDS_REVIEW (D246): (d) giữ thêm 5 ngày UTC liền trước ngày sự kiện (ngày địa phương); (g) ngày smoke ghi vào khoá Silver cố định — nếu smoke lộ lỗi làm đổi byte Silver thì cần hub quyết.

Điểm tiếp tục: hub duyệt §H2; người dùng chạy lệnh git (PowerShell) ở REPORT_P4H §H2.8 rồi dispatch `himawari_smoke` / `1/1`; agent fetch + verify smoke (cần dòng phê duyệt mới); backfill đầy đủ CHỈ sau khi smoke xanh và được duyệt.

---

# STATUS — P4H H1 đăng ký trước (2026-11-30; trước đó: P4H H0b)

**Trạng thái (2026-11-30, P4H H1, D243 + D244): PASS (3 NEEDS_REVIEW không chặn) — DỪNG sau H1, chờ hub duyệt và người dùng commit/push cây công khai.** Báo cáo: REPORT_P4H §H1 (BẢN TỔNG HỢP ở cuối); bằng chứng: `reports/p4h/h1_pixels.json`, `h1_prereg.json`, `h1_r2_recalc.json`, `h1_scan.json`, `h1_runids_*.json`, `h1_sync_*.txt`.
- Kiểm khối: phê duyệt §8 ở CLAUDE.md:122; HEAD `fc10d9bd…` và index rỗng ở đầu khối; cây công khai sạch, HEAD = origin/main = `96feef8`.
- `configs/model_p4h.yaml`: khối `pre_registered` sha256 **`c991d8673b8977d00da9da4205edb1557facf8fce56a4ab7a61b100cc9bfa134`** (2026-11-30T12:59:42Z; cách băm của `src/models/p4fg.py:90-91`; tải lại khớp).
- Tập pixel Silver = **224** (47 thành phố + 177 vành; 90 pixel vành hiển thị nằm trong 177 — 314 của D241-4 là tổng, không phải hợp).
- 27 đặc trưng Himawari: H-a 16 (gồm `him_age_min`), H-b 7, H-c 4; B0 = Model 1-B (99 đặc trưng, khớp fit JSON của `b78c32e05627`); quy tắc chọn = P4G.5.
- R2 tính lại cho thiết kế H1: 8,55 GB (7,98–9,30), ước lượng.
- NEEDS_REVIEW (D244): ba giá trị agent thêm vào khối đăng ký trước — lần quét cần đủ 8 object; lần quét trước của H-b cũng phải có available_time ≤ pt; cửa sổ nhìn lại 60 phút.
- Run id (dev = public, không đổi trước/sau sync): `p4fg_smoke` `2949c17e1723`, `p4fg` `62d8a811ac58`, `p4fg_final` `0d1494a0c6bd`.

Điểm tiếp tục: hub duyệt §H1; người dùng chạy lệnh git (PowerShell) trong REPORT_P4H §H1 để commit + push 4 tệp trên cây công khai; H2 (mã backfill + smoke) cần dòng phê duyệt §8 mới.

---

# STATUS — P4H H0b ISatSS mini-probe (2026-11-30; trước đó: P4H H0)

**Trạng thái (2026-11-30, P4H H0b, D241 + D242): PASS (2 NEEDS_REVIEW) — DỪNG chờ người dùng + hub duyệt.** Báo cáo: REPORT_P4H §H0b (BẢN TỔNG HỢP ở cuối); bằng chứng: `reports/p4h/h0b_probe.json`, `h0b_requests.jsonl`, `h0b_request_plan.json`, `h0b_nc_header.json`, `h0b_cleanup.txt`.
- Kiểm khối: phê duyệt §8 ở CLAUDE.md:120; HEAD `fc10d9bd…` và index rỗng ở đầu lẫn cuối khối; cây công khai sạch, HEAD = origin/main = `96feef8` (commit khối D″). D241 ghi 7 câu trả lời của người dùng cho §H0.10.
- 12/12 request, 2/2 lượt tải (đã xoá sau khi ghi sha256), 0 lỗi; peak RSS 0,065 GB. Không R2, không cài gói, không lệnh git ghi.
- ISatSS: 8 tile/lần quét (C13 + C08 × T016/T017/T026/T027), 2,31 MB/lần quét (tải 114 GB so với 402 GB của FLDK), BT (K) sẵn, đọc bằng h5py, latency max 14,1 phút, lịch sử 2024–2025 đầy đủ ở mức tháng, sự cố 2025-10-12..31 giống L1b.
- Kế hoạch R2 từ 6,21 GB: Bronze đầy đủ 10,1–10,6 GB (vượt 10 GB); Bronze chỉ manifest + ảnh cắt 8,42 GB (7,92–9,09); Class A ≈ 3 848.
- Khuyến nghị: ISatSS (FLDK dự phòng) + Bronze phương án B. NEEDS_REVIEW: có thể lệch 1 pixel so với HSD; không có `_FillValue`.

Điểm tiếp tục: người dùng + hub chọn sản phẩm, phương án Bronze, thay D241-7 (so chéo ISatSS↔FLDK), quy tắc pixel lỗi, có lưu bảng phụ Gold hay không; H1 cần dòng phê duyệt §8 mới.

---

# STATUS — P4H H0 probe (2026-11-30; trước đó: Session 3 khối D″)

**Trạng thái (2026-11-30, P4H H0, D240): PASS — DỪNG chờ người dùng + hub duyệt.** Báo cáo: REPORT_P4H §H0 (BẢN TỔNG HỢP ở cuối); bằng chứng: `reports/p4h/h0_probe.json`, `h0_requests.jsonl`, `h0_request_plan.json`.
- Kiểm khối: phê duyệt §8 ở CLAUDE.md:118; HEAD `fc10d9bd…` và index rỗng ở đầu lẫn cuối khối. CLAUDE.md "Current task file" → `TASK_P4H_HIMAWARI.md`.
- 29/30 request, 4/4 lượt tải (đã xoá sau khi ghi sha256), 0 lỗi; peak RSS 0,082 GB. Không R2, không cài gói, không lệnh git ghi.
- Khuyến nghị: `AHI-L1b-FLDK` B13 + B08 (2 km), segment S03 + S04; `available_time = key_time + 20 phút`. Himawari-9 thiếu trong bucket từ 2025-10-11 15:40 đến 2025-11-25.

Điểm tiếp tục: người dùng + hub duyệt §H0 và trả lời 7 câu hỏi mở (§H0.10); H1 (đăng ký trước) cần thảo luận thiết kế và dòng phê duyệt §8 mới.

---

# STATUS — Session 3 khối D″ (2026-11-30; trước đó: khối D′)

**Trạng thái (2026-11-30, S3 khối D″, D239): PASS (1 NEEDS_REVIEW: D239-a, slug trong source_uri).** Báo cáo: REPORT_S3_CLEANUP §D″; bằng chứng: `reports/s3_cleanup/dpp1_facts.json`, `dpp2_event_catalog.diff`, `dpp3_validate.txt`, `dpp4_*`.
- event_catalog: dòng 2 (câu trích đoạn nội bộ), :28 license_url (CC BY 4.0 + ODbL + OSM), :30 quy tắc ≤ 15 từ cho đầu ra công khai, :57 (trước là :56) phạm vi đánh giá 2023-06-24 → 2025-10-14 + 16 dòng lịch sử 1991-06-11 → 2013-08-08, known_limits +1 mục ràng buộc P5. D″1: không có cột tiêu đề bài báo → nhóm license không đổi. Todo còn lại: hanoi_city_reference:25.
- Sync sang cây công khai: 3 thẻ (event_catalog, hanoi_city_reference, imerg_late) + DECISIONS + STATUS. run_id_for không đổi, dev = public. Không truy cập mạng/R2, không chạy lệnh git ghi. HEAD `fc10d9bd…`, index rỗng ở đầu và cuối khối.

Điểm tiếp tục: người dùng chạy các lệnh git công khai ở REPORT_S3_CLEANUP §D″ (add 5 tệp, commit, push); P5 cần dòng phê duyệt riêng cho prefix R2 của bảng "Bản tin (U1)" công khai.

---

# STATUS — Session 3 khối D′ (2026-11-30; trước đó: khối D)

**Trạng thái (2026-11-30, S3 khối D′, D238): PASS (1 NEEDS_REVIEW: D238-1).** Báo cáo: REPORT_S3_CLEANUP §D′; bằng chứng: `reports/s3_cleanup/dp1_facts.json`, `dp2_*.diff`, `dp3_validate.txt`.
- Đã điền: event_catalog:27 license (A-bảo thủ), :29 citation; hanoi_city_reference:27, :73; imerg_late:25. Todo còn lại: event_catalog:28, :30, :56; hanoi_city_reference:25.
- Không sync, không truy cập mạng/R2, không chạy lệnh git ghi. HEAD `fc10d9bd…`, index rỗng ở đầu và cuối khối; peak RSS 0,105 GB.

Điểm tiếp tục: người dùng quyết định dòng 30 (độ dài trích dẫn), dòng 56 (phạm vi ngày) và câu ở dòng 2 của event_catalog, rồi cho phép sync 3 thẻ + DECISIONS + STATUS.

---

# STATUS — Session 3 khối D (2026-11-30; trước đó: khối C′)

**Trạng thái (2026-11-30, S3 khối D, D237): STOP ở D1 — NEEDS_REVIEW.** 10 cột catalog trộn nguồn gốc (OSM/geoBoundaries/dự án/nguyên văn báo), nên không nêu rõ được cách chia của phương án A theo cột. Không sửa thẻ, không sync. Báo cáo: REPORT_S3_CLEANUP §D; bằng chứng `reports/s3_cleanup/d1_origin.json`.

Điểm tiếp tục: người dùng chọn B / A′ / A-bảo thủ (REPORT_S3_CLEANUP §D, bản tổng hợp) và cho biết có chạy riêng D3 + D4 hay không.

---

# STATUS — Session 3 khối C′ (2026-11-30; trước đó: khối C)

**Trạng thái (2026-11-30, S3 khối C′, phương án 1a, D236): PASS.** Báo cáo: REPORT_S3_CLEANUP §C′; bằng chứng `reports/s3_cleanup/cp*`.
- Kiểm khối: phê duyệt §8 ở CLAUDE.md:114; HEAD = `fc10d9bd…` và index rỗng ở đầu lẫn cuối khối.
- C′1/C′2: `psutil==7.2.2` (trùng `.venv` dev và `docs/agent_runs/env.txt:79`) thêm thành dòng cuối của `requirements-ci.txt` công khai.
- C′3 (cây công khai, chỉ stdlib + requirements-ci mới + module cục bộ): rss_gate 4, p4fg_rules 18, p4fg_job 16, nwpconv_backfill 5 passed; 0 failed, 0 skipped; tổng 10,81 s.
- C′4: thêm 4 tệp vào dòng pytest `.github/workflows/tests.yml:34` công khai (11 tệp; YAML parse được). `test_predict_v2_candidate.py` chỉ ở `train.yml`.
- C′5: sync DECISIONS/STATUS sang cây công khai; run id không đổi (2949c17e1723 / 62d8a811ac58 / 0d1494a0c6bd, dev = public).

Điểm tiếp tục: người dùng chạy các lệnh git in ở REPORT_S3_CLEANUP §C′5 (cây công khai: 4 tệp), rồi xem lần chạy `tests.yml` trên GitHub Actions.

---

# STATUS — Session 3 khối C (2026-11-30; trước đó: khối B)

**Trạng thái (2026-11-30, S3 khối C): STOP ở C2 (FAIL 2/5) — `tests.yml` công khai KHÔNG sửa.** Báo cáo: REPORT_S3_CLEANUP §C; bằng chứng `reports/s3_cleanup/c1_deps.json`, `c2_*.json`, `c_runids_*.json`.
- Kiểm khối: phê duyệt §8 ở CLAUDE.md:112. Baseline mới D233: CKPT `fc10d9bd…` (cha `dfeffc4b…`, 122 files changed, 0 đường dẫn cấm); HEAD = CKPT và index rỗng ở cả đầu lẫn cuối khối.
- C0: D233 (baseline, ACCEPTED), D234 (quyết định người dùng: thêm 5 test; repo Flood-Lakehouse vẫn công khai, không push feat/met-dataset; không dùng git bundle, chấp nhận rủi ro chỉ có trên ổ D), D235 (quyết định riêng của agent).
- C1/C2: khi chỉ có gói CI thì rules 18, job 16, nwpconv 5 passed. `test_rss_gate.py` 3 passed + 1 failed (psutil); `test_predict_v2_candidate.py` lỗi collect (lightgbm, `tests/test_predict_v2_candidate.py:5`).
- C3/C4: không sửa, không sync. Run id không đổi (2949c17e1723 / 62d8a811ac58 / 0d1494a0c6bd, dev = public). Cây công khai sạch (HEAD `7db2d58f…`).
- NEEDS_REVIEW: 11 tệp JSON bằng chứng nằm trong `reports/s3_cleanup/`, ngoài danh sách ghi của khối C.

Điểm tiếp tục: người dùng chọn phương án ở REPORT_S3_CLEANUP §C5 (đề xuất 1a: thêm `psutil==7.2.2` vào requirements-ci.txt + 4 tệp). Phương án 1/1a/2 cần dòng phê duyệt §8 mới.

---

# STATUS — Session 3 khối B (2026-11-30; trước đó: khối A a1–a3)

**Trạng thái (2026-11-30, S3 khối B): PASS.** Báo cáo: REPORT_S3_CLEANUP §B; bằng chứng: `reports/s3_cleanup/`.
- Kiểm khối: phê duyệt §8 ở CLAUDE.md:110; D222 đạt lúc bắt đầu khối (HEAD `dfeffc4b…`, index rỗng). Khối A đã được người dùng commit lên cây công khai (`721c2dd9…`).
- B1: còn 7 todo, chưa sửa trường nào. Session 2 báo 24 todo vì đếm cả 6 dòng chú thích quy ước ở đầu thẻ; 24 = 18 trường + 6 dòng chú thích.
- B2: D229 viết lại: ba rào chắn áp dụng cho mọi vòng mô hình từ P4H. `openmeteo.yaml` đổi `license_url` → `/en/license` (giữ `/en/terms` trong chú thích) và thêm chú thích availability. Quy tắc 530 = ceil(p90 496,3 + 30) và chỉ xấp xỉ p95. Giá trị quy tắc không đổi.
- B3: sync `configs/openmeteo_availability.yaml`, `openmeteo.yaml`, DECISIONS, STATUS sang cây công khai. Giá trị delay giống bản công khai. Run id không đổi (xem REPORT §B3).
- B4: đánh giá mức sẵn sàng checkpoint của repo dev (chỉ dùng git đọc) ở REPORT §B4.

Điểm tiếp tục: người dùng chạy các lệnh git in ở REPORT §B3 (cây công khai) và §B4 (checkpoint dev, nếu READY), rồi ghi nhận baseline D222 mới.

---

# STATUS — Session 3 khối A: dọn dẹp a1–a3 (2026-11-30; trước đó: P4FG S6 — ĐÓNG)

**Trạng thái (2026-11-30, S3 a1–a3, D229–D232): PASS với các điểm NEEDS_REVIEW nhỏ (xem REPORT_S3_CLEANUP).** Báo cáo: `docs/agent_runs/REPORT_S3_CLEANUP.md`; bằng chứng: `reports/s3_cleanup/`.
- Kiểm khối: phê duyệt §8 có ở CLAUDE.md:108. D222 đạt ở đầu khối (HEAD `dfeffc4b…`, index rỗng); kết quả kiểm cuối khối ghi trong REPORT_S3_CLEANUP.
- a1 (D231): quy tắc availability Open-Meteo **FINAL**, giá trị không đổi: GFS 420, ECMWF 530 phút. Dữ liệu: 114 manifest R2 (chỉ đọc, 0 upload), 15 ngày run mỗi mô hình. Delay nằm dưới cận rò rỉ 1350/990 phút, nên đặc trưng lịch sử không rò rỉ; nwp_conv không bị ảnh hưởng. Silver/Gold không dựng lại. Đã cập nhật thẻ `openmeteo.yaml`.
- a2: điền 11/18 trường todo của 6 thẻ (và 3 trường điền một phần); còn 7 todo. 6 thẻ parse được, khoá khớp template; `gsmap_now.yaml` parse được và có `business.license`.
- a3: sửa dòng 2,5/7,6 trong BẢN TỔNG HỢP của REPORT_P4FG (1 dòng). Thêm D229 (quyết định người dùng 2026-11-29), D230 (backfill Himawari không có trần phút runner), D231, D232. Sync STATUS/DECISIONS/6 thẻ sang `D:\hanoi-rain-lakehouse-public` (chỉ copy, người dùng tự chạy git).

Điểm tiếp tục: người dùng chạy các lệnh git in trong REPORT_S3_CLEANUP để commit/push cây công khai; sau đó là khối a5 (checkpoint) hoặc mở task P4H (cần dòng phê duyệt §8 mới).

---

# STATUS — P4F/P4G (2026-11-30, S6 — P4FG ĐÓNG; trước đó: S5)

**Trạng thái (2026-11-30, S6, D228): P4F/P4G — ĐÓNG, PASS. VERIFY p4fg_final `0d1494a0c6bd` (#64, run id 46241351429, sha công khai `4ff9619a…`): OK; 9/9 `model.txt` giống byte với `d1c94335a7fd` (Platt/cut ≤ 1,5e-13). REPLAY `pkg=2026-11b` HIỆN HÀNH: 9 đối tượng, sha = manifest = mirror, vi phạm lồng 0 / 355 104 (gói cũ 245 + v1 35), icon / A6h / A24h / nhãn / xác suất giống gói cũ; `pkg=2026-11` SUPERSEDED, sha không đổi. Bảng accuracy đã viết (`reports/p4fg/accuracy_table.csv`, khớp chính xác bảng S3).** REPORT_P4FG §S6 + BẢN TỔNG HỢP; bằng chứng `reports/p4fg/s6_check.json`.
- Kiểm khối: phê duyệt §8 dòng 98/100/104/106; D222 đạt đầu và cuối khối (HEAD `dfeffc4b…`, index rỗng); hash `fbc7ec89…` không đổi; cây công khai `4ff9619a…` sạch; run id công khai = dev.
- #64 = 106,6 phút: 9 final fit tuần tự 99,8 phút (mỗi fit có inner CV cho Platt/cut), overhead 3,4; chậm hơn #63 21 % do runner (cùng byte đầu ra). #63: Actions chưa có số (≈ 90 phút ước từ R2).
- `load_v2_candidate()` → `model1b` (run `0d1494a0c6bd`); `load_v2_candidate("model1b")` 9 mô hình.
- MODEL_CARD: run id, REPLAY → `pkg=2026-11b`, bảng accuracy rút gọn. Chưa sync công khai (S6 không có phê duyệt sync; STATUS/DECISIONS công khai cũ hơn dev).
- Quyết định người dùng 2026-11-29 (ghi trong BẢN TỔNG HỢP): giữ GC 110/220/270; gỡ luật "vòng mô hình cuối"; vòng tiếp P4H Himawari-9 (B13 + B08, 2024–2025, bộ B; chỉ thông tin mới; chọn đăng ký trước so với Model 1-B; mô hình tới 2026-12-20); demo người hướng dẫn = REPLAY cả mùa 2025 (`pkg=2026-12`, cuối P4H).
- RSS cục bộ ≤ 0,262 GB.

Điểm tiếp tục: người dùng mở task P4H (cần dòng phê duyệt §8 mới); nếu muốn đưa STATUS/DECISIONS bản S6 lên cây công khai thì cần phê duyệt sync.

---

# STATUS — P4F/P4G vòng mô hình cuối (2026-11-29, S5; trước đó: S4)

**Trạng thái (2026-11-29, S5, D224–D227): P4F/P4G — DỪNG, PASS. FIX: luật lồng heavy OK (test fail trên mã cũ, pass trên mã mới). Run id mới của p4fg_final: `0d1494a0c6bd` (nguồn p4fg `b78c32e05627`, Model 2 = Model 1-B). Gói REPLAY mới `lake/v1/serving/replay/pkg=2026-11b/` (chưa publish, R2 hiện 0 đối tượng); `pkg=2026-11` SUPERSEDED, chỉ đọc.** REPORT_P4FG §S5.
- Quyết định người dùng: D224 (phương án A), D225 (giữ GC 110/220/270; web và luận văn ghi rằng icon vận hành có thể bật trễ hoặc báo động dư), D226 (không chạy smoke trước khi chạy lại). Quyết định của agent: D227.
- Mã: `p4fg_replay.py` (`nest_heavy`, `rain_class`, lồng ở `model_preds` / `v1_preds`, cột `alarm_*`, `assert_heavy_nested` trước khi ghi và publish, `PACKAGE` = `pkg=2026-11b`); `cloud_train.py` (tiền tố cho phép); `predict.py` (`load_v2_candidate()` mặc định → `model1b` qua bản ghi lựa chọn, hoặc lỗi rõ ràng).
- Test, chạy từng tệp: rules 18, job 16, drill 8, predict_v2_candidate 4, predict_v1 14, cloud_train 28, e2e 2 passed. Ba test mới FAIL trên `p4fg_replay.py` của HEAD.
- Thẻ `gsmap_now.yaml`: sửa thụt dòng, `business.license` parse được; 9/9 YAML OK.
- Publish: 11 tệp sync sang `D:\hanoi-rain-lakehouse-public` (1 thêm, 10 đổi; dry run lần hai 0 đổi). Quét 0 kết quả thật. Test công khai passed. Run id công khai = dev.
- D222 đạt ở đầu và cuối khối; hash `fbc7ec89…` không đổi.

Điểm tiếp tục: người dùng commit/push cây công khai rồi chạy lại `p4fg_final` 1/1 (run `0d1494a0c6bd`). Sau đó, S6: `fetch_gated.py --job p4fg_final --run-id 0d1494a0c6bd --verify`, kiểm bất biến trên 4 sự kiện `pkg=2026-11b`, so `p_*` với `pkg=2026-11`, cập nhật MODEL_CARD (run id).

**Trạng thái (2026-11-29, S4, D223): P4F/P4G — DỪNG, PASS với 2 NEEDS_REVIEW. VERIFY p4fg_final d1c94335a7fd: OK. REPLAY pkg=2026-11: 4 sự kiện, 9 đối tượng, sha khi tải lại OK; prob_scale OK. ICON TABLE: sẵn sàng — người dùng cần quyết định ngưỡng GC 110/220/270.** REPORT_P4FG §S4; bằng chứng `reports/p4fg/s4_check.json`.
- Kiểm khối: phê duyệt §8 dòng 98/100/104; D222 đạt ở đầu và cuối khối (HEAD `dfeffc4b…`, index rỗng); hash đăng ký trước `fbc7ec89…` không đổi.
- Verify: 77 đối tượng, 16 marker (sel + 9 final + 4 replay + replay-publish + final-done), 43 output, 0 lệch/thiếu/unlisted, 16 claim g001; nguồn `b78c32e05627`, Model 2 = Model 1-B; GitHub run id 46181631748. 27 tệp cài chỉ vào `models/v2_candidate/model1b/`.
- Final fit 9/9: vòng = trung vị làm tròn nửa lên của LOSO b15x500 (112/123/85, 101/94/108, 112/105/117); 15×500; 99 đặc trưng cùng thứ tự B0; 2024-05…10 + 2025-05…09 IMERG Final (3 623 424 dòng F0); Platt và cut từ inner CV.
- Smoke: `load_v2_candidate("model1b")` 9/9; `|p − Platt|` 4,5e-9; lồng 0 vi phạm.
- REPLAY R2 (liệt kê chỉ đọc): 9 đối tượng, sha = manifest = mirror; Yagi / 30-9 / 3 ngày ướt nhất (08-26, 09-29, 06-21, tính lại khớp) / Matmo (Late); prob_scale platt_fold / platt_final / v1_serving_raw / raw đúng đến ≤ 6,1e-8.
- `table_v3_conv`: 24 đối tượng, một cid `4e5f3ddb0727`; đóng NEEDS_REVIEW của S3.
- NEEDS_REVIEW: (1) `rain_class_m2` / `display_heavy` chưa lồng 7,6 với 2,5 ở 3 sự kiện LOSO (32/77/136 dòng; Matmo 0; v1 Yagi F60 35 dòng); nguyên nhân `p4fg_replay.py:265,277`; số liệu S3 không bị ảnh hưởng. (2) `load_v2_candidate()` mặc định `model2` không có thư mục.
- Icon: 2025 (30/9, Matmo) GC bật muộn hơn IMERG 7,5 h / 14 h và ít mốc hơn; Yagi GC bật nhiều hơn (7/9 12:00: 11 pixel so với 1); 26/8 bị bỏ sót bởi cả hai. Matmo: drop = CSI v1B − CSI M1B = −0,157 (Model 2 tốt hơn; cờ khi > 0,05).
- `models/v2_candidate/MODEL_CARD.md` đã viết.
- RSS cục bộ ≤ 0,181 GB.

Điểm tiếp tục: người dùng quyết định (a) ngưỡng GC (giữ / tính lại trên 2024–2025 / khác) và (b) xử lý lỗi lồng REPLAY (sửa + gói mới / giữ + ghi hạn chế / khác). Sau đó mới viết BẢN TỔNG HỢP và chuẩn bị publish.

**Trạng thái (2026-11-29, S3): P4F/P4G — DỪNG, PASS (1 NEEDS_REVIEW không chặn). VERIFY p4fg b78c32e05627: OK. MODEL 2 = Model 1-B (không bước nào được chấp nhận). SHADOW GATE: PASS 15/15. UNION RULE: NOT ADOPT. READY FOR p4fg_final d1c94335a7fd: YES sau khi hub duyệt S3.** REPORT_P4FG §S3; bằng chứng `reports/p4fg/s3_check.json`. D222 đạt ở đầu và cuối khối (HEAD `dfeffc4b…`, index rỗng); hash đăng ký trước `fbc7ec89…` không đổi. Verify: 1 296 đối tượng, 297 marker = 297 đơn vị (228 fit), 668 output, 0 lệch/thiếu/unlisted, 297 claim g001, SELECTION + COMPARE_DONE có, 0 STOP. Part ↔ run: #53…#62 = part 1…10, 0 claim ngoài part; Actions 624,6 phút so với dự báo 1 148 (0,54; kỳ vọng 610–770). Parity B0 run đầy đủ so với P4E fit-m1b: MATCH 18/18 (99 đặc trưng cùng thứ tự, lgb 14/14). hp: 2024 → 15×2000, 2025 → 15×500; hp_tuned REJECT (Δ LL gộp +0,00017, CI trên +0,00039), G-a REJECT (CI trên +0,00037; F60 Δ POD 7,6 −0,0209), G-b DROPPED, G-c REJECT; Model 2 = b15x500, final fit 15×500. Union F30 Δ CSI +0,0023 [−0,0079; +0,0128], bias 3,48 → NOT ADOPT. Vùng 3×3: đạt kỹ năng ở 2,5 và 7,6 (chỉ báo cáo). Oracle: 95–98 % khoảng trống mưa lớn còn lại. NEEDS_REVIEW: `table_v3_conv` suy ra 24 đối tượng (8 cũ dùng lại + 16 do 8 đơn vị conv của run dựng mới, tiền tố đã duyệt), không phải 8; serving chỉ kiểm gián tiếp; phụ lục 0,5 chỉ có inner-OOF. `runs/p4fg_final/d1c94335a7fd/` rỗng. RSS cục bộ ≤ 0,091 GB. Không D223. Điểm tiếp tục: hub duyệt §S3; sau đó người dùng dispatch `p4fg_final` 1/1 (final false, race_drill false), agent `fetch_gated.py --job p4fg_final --run-id d1c94335a7fd --verify` rồi viết BẢN TỔNG HỢP.

**Trạng thái (2026-11-28, S2d + PARITY): P4F/P4G — DỪNG, PASS. READY FOR p4fg b78c32e05627: YES. PARITY: MATCH 35/35.** REPORT_P4FG §S2d; bằng chứng `reports/p4fg/s2d_check.json`, `reports/p4fg/parity_check.json`. Baseline D222 (ACCEPTED): HEAD `dfeffc4bbdabaa4d8b0fb1ed10175500456b2651`, index rỗng — đạt ở đầu và cuối khối (STAGED_SAME cũ ngừng dùng). `env.txt` = pip freeze (121 dòng `pkg==ver`), không có thông tin xác thực. Smoke `aa19c5b5fe2f` (#51 14,5 phút, #52 14,2 phút): verify ok (73 marker, 112 output, 0 lệch/thiếu/unlisted, 73 claim g001). Drill `drill-cmp-r1`: 1 claim (part 1 B), byte cuối = marker = payload claimant, không ghi sau marker, 3 contender khác chỉ ở scratch; part 2 committed_by_other_part. Hình P4E ok (3 PNG). REPLAY: icon_windows (dịch 30 phút), prob_scale + prob_scales, p_raw_*; max|p_m1b − Platt_fold(p_raw)| 2,9e-08 (2,5) / 9,3e-10 (7,6), max|p − p_raw| 0,257 / 0,033; v1 = v1_serving_raw. R2: serving 0, runs/p4fg và runs/p4fg_final không có, table_v3_conv 8 (không ghi lại), STOP 0. dtcheck ok 1,305; G2 0; oracle cô lập. Parity B0 so với P4E Model 1-B (18 fit JSON): đặc trưng 99 cùng thứ tự, tham số LightGBM 14/14, N_max 1500 / ES 75, calendar_month, Platt + cut max_csi/max_csi/freq_bias_1.5, nested 7,6, 47 + 177 pixel (lề 7), LOSO 2024/2025, F0/F30/F60 × 0,5/2,5/7,6, gid a4a6329bcf13, nid e72f7fd94ad0, không trọng số, bootstrap ngày địa phương / 1000 / 90 % / seed 42. Hash đăng ký trước fbc7ec89… không đổi; run id tính từ cây công khai 2727b8e = dev: aa19c5b5fe2f / b78c32e05627 / d1c94335a7fd. P4FG_PROGRESS không cập nhật (ngoài danh sách ghi). Điểm tiếp tục: người dùng dispatch `p4fg` 1/10…10/10 (`b78c32e05627`, bảng part §S2.10), sau đó agent chạy `fetch_gated.py --job p4fg --run-id b78c32e05627 --verify`.

**Trạng thái (2026-11-28, S2c, D220–D221): P4F/P4G — DỪNG, chờ người dùng push + smoke lại. PASS (mã + test tổng hợp + publish).** REPORT_P4FG §S2c. Quyết định người dùng 2026-11-28: (D) phương án (i) → cột REPLAY `p_{m1b,m2}_*` = Platt fold (dòng OOF) / Platt final-fit (Matmo), v1 = xác suất phục vụ (raw), thêm `p_raw_*`, `prob_scale` theo cột trong manifest (D220); quyết định 3 của TASK "raw probabilities" là lỗi diễn đạt của hub, khối đăng ký trước ghi `platt_crossfit_as_p4e`, hash `fbc7ec89…` không đổi. D219 áp dụng theo điều kiện xuyên part của người dùng (D221; `cloud_train.drill_check`, `tests/test_p4fg_drill.py` 8 passed). Test (từng tệp, RAM ≥ 0,5 GB): drill 8, job 16, e2e 2, rules 13, cloud_train 28, p4e_race 15, p4b_race 17 passed. Run id mới: `p4fg_smoke` `aa19c5b5fe2f`, `p4fg` `b78c32e05627`, `p4fg_final` `d1c94335a7fd` (`nwpconv_backfill` không chạy lại; `9900e8d4f8af` vẫn dùng được). STAGED_SAME (11). Điểm tiếp tục: người dùng chạy lệnh git (REPORT_P4FG §S2c), dispatch `p4fg_smoke` 1/2 + 2/2 (race_drill true), agent `fetch_gated.py --job p4fg_smoke --run-id aa19c5b5fe2f --verify`; KHÔNG dispatch `p4fg` trước khi agent kiểm.

**Trạng thái (2026-11-28, S2b, D219): P4F/P4G — DỪNG (NEEDS_REVIEW). READY FOR p4fg 82b2df2b97bb: NO.** REPORT_P4FG §S2b, `reports/p4fg/s2b_check.json`. Smoke `8a88b62a0cd7` verify ok (73 marker, 112 output, 0 lệch). (A) race drill: part 2 lỗi là báo động giả, single-writer giữ vững (1 claim g001 của part 1 B; byte cuối = marker = part 1 B; bên nhường chỉ ghi scratch); đề xuất sửa D219, áp dụng sau `p4fg_final`. (B) hình P4E ok (3 PNG), (C) manifest có `icon_windows` (dịch 30 phút), (E) All-NaN = `metrics.bootstrap_ci` trên FAR 7,6 (0 cảnh báo), không NaN do lỗi. (D) STOP: B0 = P4E Model 1-B (Platt), nhưng cột REPLAY `p_m1b/p_m2` = p_raw, còn đánh giá/alarm/`predict.py` dùng Platt; quyết định 3 của task ghi "raw probabilities", trái với P4E. Không sửa mã. Điểm tiếp tục: người dùng chọn (i) REPLAY ghi p_cal hay (ii) giữ p_raw và ghi rõ trong manifest; sau đó agent sửa + test, smoke lại nếu mã đổi. STAGED_SAME (11).

**Trạng thái (2026-11-28, D218): P4F/P4G — DỪNG tại S2 (NEEDS_REVIEW → đã sửa mã, cần smoke lại).** REPORT_P4FG §S2. `nwpconv_backfill` `9900e8d4f8af` PASS (43/43 khối, 549 ngày, 1 067 256 hàng, HTTP 200 ×43, 0 retry / 429, sha256 Bronze 43/43, Silver dq 549/549). P4F.0 chính thức **OK** (GC/IMERG gộp 1,305; 2024 1,291; 2025 1,322; Δt 1 h sẽ là 2,61). Smoke `db0c4d8a01db` verify ok (74 marker, 114 output); G2 conv 0; oracle cô lập; race drill PASS; Model 2 smoke = Model 1-B. Sự cố: lần thử 1 của smoke chạy khi backfill chưa xong → 2 part lỗi ở conv (guard đúng); không đơn vị conv nào thành công ở lần 1, không claim/đầu ra dở dang. Hai lỗi mã đã sửa (D218): vẽ lại hình P4E (`p4e_out`) và manifest REPLAY ghi độ dịch D217-5 (`icon_windows`); test passed. Run id mới: smoke `8a88b62a0cd7`, `p4fg` `82b2df2b97bb`, final `1a99d786dae9`. STAGED_SAME (11). Điểm tiếp tục: người dùng chạy lệnh git (REPORT_P4FG §S2.10), dispatch `p4fg_smoke` 1/2 + 2/2 (race_drill true), agent `fetch_gated.py --job p4fg_smoke --run-id 8a88b62a0cd7 --verify`, rồi `p4fg` 1/10…10/10.

**Trạng thái (2026-11-27, D213–D217): P4F/P4G — DỪNG tại S1 (PASS mã + test tổng hợp).** Task `TASK_P4F_P4G_FINAL_MODEL.md`, báo cáo `REPORT_P4FG.md`, tiến độ `P4FG_PROGRESS.md`. P4F.0 **OK** (mã Δt 0,5 h; G3 GC/IMERG gộp 1,305; xác nhận bằng `dtcheck` trên cloud). Probe đối lưu **dương tính** (GFS `cape`, `lifted_index` previous_day1 từ 2024-01-19; CIN, TCWV rỗng; 14/20 yêu cầu). Pre-registration D214 (`fbc7ec89…`) và D215 đánh giá 2026 (`06c4131e…`). Mã: `src/models/p4fg.py`, `p4fg_gates.py`, `p4fg_replay.py`, `rss_gate.py`, `src/ingestion/openmeteo_conv_backfill.py`, `cloud_train` (4 job), `fetch_run`, `predict.load_v2_candidate`, `train.yml`. Test: 6 tệp P4FG 40 passed (gồm 2 e2e tổng hợp) + test cũ bị ảnh hưởng passed. STAGED_SAME (11). Điểm tiếp tục: người dùng chạy lệnh git (REPORT_P4FG §6), dispatch `nwpconv_backfill` 1/1, rồi `p4fg_smoke` 1/2 + 2/2 (race_drill = true); agent `fetch_run --verify` → báo cáo S2.

**Trạng thái (2026-11-27, D209–D212): XONG — PASS với 2 điểm NEEDS_REVIEW. DỪNG.** REPORT_U1 §22. Phê duyệt CLAUDE.md §8 dòng 96 có. Danh sách `publish_paths_u1.txt` 29 tệp (+29 vào `publish_paths_p3.txt`). Quét bản quyền: 372 đoạn ≥ 60 ký tự; `REPORT_U1.md` 7 lần trùng (dòng 310, 314, 1314) → **không publish (NEEDS_REVIEW)**; các tệp khác 0. Sync 29 thêm → 29 unchanged; test công khai từng tệp: event_catalog 24 passed / 2 skipped (cần `data/`), flood_indicator 36, auto_review 29, ai_review 8 passed, cả khi chặn gói ngoài `requirements-ci.txt`. NEEDS_REVIEW: module pipeline cần 7 gói ngoài `requirements-ci.txt` và 4 module `flood_evidence_*` chưa publish; `tests.yml` chưa chạy test U1. R2: 5 đối tượng dưới `lake/v1/gold/event_catalog/snapshot=2026-11-27/` (events 215 dòng, event_days 45, review_overlay 214, schema.json, `_manifest.json`), tải lại khớp sha256 5/5. STAGED_SAME (11). Điểm tiếp tục: người dùng chạy 3 lệnh `git -C "D:\hanoi-rain-lakehouse-public"` (REPORT_U1 §22.6) và quyết định về REPORT_U1 (bản công khai rút gọn hay không publish) và `tests.yml`.

---

# STATUS — Phase 4E v2 challenger (`TASK_P4E_MODEL_V2_CHALLENGER.md`)

Nhánh: `feat/met-dataset`. Tiến độ: `P4E_PROGRESS.md`. Báo cáo: `REPORT_P4E.md`.

**Trạng thái (2026-11-24, D200): run `p4e` `ae8fd71879ba` XONG — DỪNG tại P4E.6, hub quyết định shadow mode cho Model 1-B.** REPORT_P4E §6. Verify PASS (193 marker, 355 output, 0 lệch/thiếu/thừa, 193 claim thế hệ 1, COMPARE_DONE có); part 5/7 (#43) chạy gate kết; race thật g2/cmp-2stage/cmp xử lý đúng. Model 1-B − v1 (B): log-loss 2,5 −0,0021…−0,0026*, CSI 7,6 +0,019…+0,025*; use_two_stage false; R-near/W-out không đề xuất; Model 1 không thiếu tự tin hơn M0. **Shadow gate PASS 15/15**, Matmo không gắn cờ. Runner ≈ 578 phút vs ước 953 (101 đơn vị ước quá cao > 1,5×). NEEDS_REVIEW: RSS cục bộ 0,544 GB > 0,4 (script KTC sự kiện); thiếu FSS của v1 trên dữ liệu P4B; persistence ngang/hơn ở CSI 7,6 F0. STAGED_SAME (11). Điểm tiếp tục: hub đọc REPORT_P4E §6.13 và quyết định; không có run cloud nào đang chờ.

**Cập nhật (2026-11-23): smoke `a98f99cc8388` verify ok (32 marker, 107 output, 0 lệch). Drill PASS; race thật đầu tiên (`cmp-diag`, `figs`) được xử lý đúng, byte trùng. Bộ B: NWP 224 px, NaN 0, CV trong theo ngày dùng 4 khối, v1 (B)/Model 1-B có OOF. R-near 90 px, W-out trọng số đúng. Hai tầng vi phạm 0,000. Tỉ lệ khô 2024-07 là 0. Shadow gate `complete = false` chỉ vì thiếu bộ B 7,6. NEEDS_REVIEW: nhãn hình là `v1B`/`Model1-B`/`Model1-A`. Run `p4e` vẫn `ae8fd71879ba`, 7 part. Điểm tiếp tục: người dùng duyệt REPORT_P4E §5 (gồm quyết định có sửa nhãn hình hay không; nếu sửa thì run id đổi) rồi mới dispatch `p4e` 1/7…7/7.**

**Cập nhật (2026-11-23, D198–D199): người dùng duyệt smoke `048a2def9cf8` PASS. P4E.1 không chạy, downsampling tắt; NWP vành phương án A (bảng phụ `table_v2_nwp`); R-near 90 pixel trong config; P4E.5 bỏ. Đã cài: smoke mở rộng (vành 177 px, gid `620730fc8d8d`, NWP 224 px, v1 (B)/Model 1-B fold 2025 ở 2,5, R-near, W-out, hai tầng, dry 1 tháng, gate `cmp-diag`/`cmp-2stage`/`cmp`) và job đầy đủ `p4e` (193 đơn vị, 129 fit, 7 part ≈ 196 phút max, ≈ 953 phút runner) trong `train.yml`. Test dev + công khai passed; sync 7 đổi → 43 unchanged; STAGED_SAME. Điểm tiếp tục: người dùng chạy lệnh git (REPORT_P4E §4.7), dispatch `p4e_smoke` 1/2 và 2/2 (race_drill = true), run `a98f99cc8388` → agent `fetch_run --job p4e_smoke --run-id a98f99cc8388 --verify` → báo cáo → người dùng duyệt. KHÔNG dispatch `p4e` (run `ae8fd71879ba`, 1/7…7/7) trước khi duyệt.**

**Cập nhật (2026-11-23): smoke `048a2def9cf8` verify ok (19 marker, 52 output, 0 lệch); drill PASS; downsampling đúng định nghĩa D196 (smoke 23,5 % t0 khô, bỏ 9 996 dòng); hai tầng vi phạm 0; 6 PNG. NEEDS_REVIEW: tháng 2024-07 đầy đủ 0 % cảnh khô (224 pixel/cảnh) → downsampling gần như không tiết kiệm. Job `p4e` chưa có trong `train.yml`. Điểm tiếp tục: người dùng duyệt REPORT_P4E §3; không bắt đầu P4E.1.**

**Cập nhật (2026-11-23, D196–D197): người dùng duyệt smoke `d62d80e2f956` có điều kiện. Đã sửa định nghĩa cảnh khô (NaN `adv_*`/`upwind_*` chỉ tương thích khô khi mọi cửa sổ mưa thô không NaN và = 0; Gold smoke 23,5 % t0 khô), thêm đơn vị `dry-full-2024-07` (tỉ lệ khô một tháng Gold đầy đủ, đo trên cloud), gate `figs` (hình P4E.6 trên cloud, chép về `reports/p4e/figs/`), cờ chi phí > 1,5×. Test dev + 18 tệp công khai passed; sync 43 unchanged; STAGED_SAME. Điểm tiếp tục: người dùng chạy lệnh git (REPORT_P4E §2.6), dispatch `p4e_smoke` 1/2 và 2/2 (race_drill = true), run `048a2def9cf8` → agent `fetch_run --job p4e_smoke --run-id 048a2def9cf8 --verify` → báo cáo → người dùng duyệt. Không bắt đầu P4E.1 trước đó.**

**Cập nhật (2026-11-23, D194–D195): smoke `d62d80e2f956` verify ok; một-writer + drill PASS; downsampling vô hiệu (0 cảnh khô vì `upwind_*` NaN) → NEEDS_REVIEW, chờ người dùng duyệt sửa định nghĩa (REPORT_P4E §1.5). Không sửa code/config. R-near = 90 pixel (D194). NWP vành: phương án A (81 điểm, không tải thêm).**

**Trạng thái (2026-11-23, D189–D193): P4E.0 XONG (PASS mã + test tổng hợp) — DỪNG trước smoke cloud.** Pre-registration D189 (hash mục `58eb5a7e…`, mã chặn nếu đổi). Sửa D188: claim nguyên tử, một writer, bên thua exit 0; race drill mở rộng (D192). lr 0,06 / N_max 1 500 / ES 75 (D190). Mô hình thời gian s = 167,6 + 31,94·W (D191). Job `p4e_smoke` run `d62d80e2f956` / gold `f889057f41ac`. Test dev + 16 tệp công khai passed; sync 41 unchanged; STAGED_SAME. Mở: R-near "lề 3" mâu thuẫn (NEEDS_REVIEW); NWP vành P4E.4 chưa kiểm. Điểm tiếp tục: người dùng chạy lệnh git (REPORT_P4E §0.7), dispatch `p4e_smoke` 1/2 và 2/2 (race_drill = true) cùng lúc, báo agent → `fetch_run --job p4e_smoke --run-id d62d80e2f956 --verify` → dự báo/thực tế phút, rồi định nghĩa job `p4e` (P4E.1).

---

# STATUS — Phase 4D Model v2 cut vs weight (`TASK_P4D_MODEL_V2_CUT_VS_WEIGHT.md`)

Nhánh: `feat/met-dataset`. Tiến độ: `P4D_PROGRESS.md`. Báo cáo: `REPORT_P4D.md`.

**Trạng thái (2026-11-23, D186–D188): P4D.3 → P4D.7 XONG — DỪNG tại điểm dừng P4D.7, người dùng chọn Model 1 hay Model 2.** REPORT_P4D §3. Run `p4d` `650b5ed0d051` (gold `a4a6329bcf13`), 2 lượt × 13 part. `fetch_run --verify`: 251 marker, 468 output, missing 0, sha_mismatch 6 (`cmp-main`, race part 12/#31) → chấp nhận R2 (lệch ≤ 9,9e-17, D186); `COMPARE_DONE.json` có. M1a (cắt) không giữ; M1b (+ vành) giữ → Model 1 = M0 + vành, không cắt; Model 2 chọn g5 (k 3, α 0, β 0). Cả hai tốt hơn M0 ở 2,5 mm/h (log-loss −0,0012…−0,0016*); Model 2 − Model 1 không phân biệt về log-loss. Khuyến nghị: Model 1. Race còn sót D188 (NEEDS_REVIEW). STAGED_SAME (11). Điểm tiếp tục: người dùng đọc REPORT_P4D §3.11 và chọn; sau đó P4D.9 / bước tiếp theo theo hub.

**Cập nhật (2026-11-23, D184–D185): smoke `793004743201` hỏng ("no usable inner fold": khối 2023-05-13…18 không có sự kiện ≥ 2,5). Đã sửa: khối smoke 2023-05-10…20 / 2024-10-14…19 / 2025-07-01…06 (+ 2025-10 Late), kiểm tra fail-fast lúc lập kế hoạch (≥ 2 khối, ≥ 2 tháng dương lịch) và ở g2 (nhãn). Test dev 9 tệp + công khai 13 tệp passed, sync 36 unchanged, STAGED_SAME. ID mới: `p4d_smoke` `72224a82daba` / gold `0f172efca37b`; `p4d` `650b5ed0d051` / gold `a4a6329bcf13`; 13 part. Điểm tiếp tục: người dùng commit + push thư mục công khai, dispatch `p4d_smoke` 1/1, agent `fetch_run --verify` (REPORT_P4D §2.5).**

**Cập nhật (2026-11-23, D181–D183): vành đệm đổi thành 177 pixel (lề 7 px, lề lớn nhất cho ≥ 150), thêm đặc trưng `ring_coverage`, đặc trưng cụt tính trên phần trong miền; ước lượng lại 5 935 104 dòng/khung, Gold ≈ 1,42 GB, RAM ≈ 5,7 GB, ≈ 2 300 phút runner → 13 part (≈ 248 phút/part). R2 dự phóng ≈ 5,85 GB (sát 6, gate `preflight` kiểm). Test dev + công khai passed, sync 36 unchanged, STAGED_SAME. ID mới: `p4d` `84679b7ec0cf` / gold `a4a6329bcf13`; `p4d_smoke` `793004743201` / gold `68c63e533e62`. Điểm tiếp tục: REPORT_P4D §2.4 (lệnh git, smoke 1/1, rồi `p4d` 1/13…13/13). Các ID và số part trong đoạn dưới đã cũ.**

**Trạng thái (2026-11-22, D169–D180): P4D.3 → P4D.8 ĐÃ CÀI ĐẶT (PASS mã + test tổng hợp) — DỪNG trước mọi lượt chạy cloud.** REPORT_P4D §1. Hub sau P4D.0: bỏ 2022, không nguồn thay thế, không M1-alt / M1c; luật thay thế (a)+(b) đăng ký trước (D169). Gold `table_v2` = 47 pixel thành phố + 33 pixel vành (lề ≥ 10 px để mọi đặc trưng nằm trong miền; NEEDS_REVIEW so với 150–300 của TASK cũ, D171). Ước lượng: 2 119 680 dòng/khung, ≈ 0,51 GB Gold, RAM đỉnh ≈ 2,9 GB, không lấy mẫu con; R2 kiểm bằng gate `preflight` (≤ 6 GB). Job `p4d` (251 đơn vị, 216 fit) và `p4d_smoke`; test: `test_p4d_job` 22, `test_p4d_gold_synthetic` 4, `test_p4d_fit_synthetic` 1 passed; test cũ bị ảnh hưởng passed. Publish: sync 6 thêm / 6 đổi → 36 unchanged; test công khai passed. STAGED_SAME.

Điểm tiếp tục: người dùng chạy 3 lệnh `git -C` (REPORT_P4D §1.9), dispatch `p4d_smoke` 1/1 (run `cd317e638365`, gold `daf4deb2b58e`), báo agent → agent `fetch_run --job p4d_smoke --run-id cd317e638365 --verify` → nếu PASS, người dùng dispatch `p4d` 1/5…5/5 (run `fc90d9b3362e`, gold `24df8ebdbbde`) → agent fetch + viết phần kết quả REPORT_P4D, dừng ở P4D.7 (người dùng chọn Model 1 hay Model 2).

(Trạng thái trước, P4D.0:)

**Trạng thái (2026-11-21, D163–D168): P4D.0 XONG — DỪNG tại điểm dừng P4D.0 (NEEDS_REVIEW), chờ hub.** REPORT_P4D §0. Thống kê 2023–2024: phần cắt Model 1 = 16,8 % số ngày, 7,2 % cửa sổ pixel ≥7,6, 8,2 % sự kiện ≥7,6. CMR: IMERG Final 2022 và Early 2022/2023/2024 đủ 48/ngày. PDIR-Now đủ 2022 + mùa 2023/24 (0,04°, theo giờ, trễ khoảng 6–16 phút, kho bị ghi lại; điều khoản chưa xác minh). CMORPH-2 chỉ từ 2023, 0,25°. JAXA EORC: 404 (chưa trở lại). 68 yêu cầu mạng, ≥10 s/host. STAGED_SAME (11).

Điểm tiếp tục: hub chọn nguồn thay thế (khuyến nghị: PDIR-Now chính, IMERG Early ứng viên thứ hai, CMORPH-2 chỉ kiểm tra phụ) và trả lời REPORT_P4D §0.7 (cửa sổ 2022 đến 10-15 hay 10-31; điều khoản PDIR; IMERG Early song song; cắt theo ngày UTC hay giờ Hà Nội). Sau đó mới làm P4D.1. U1 tạm dừng; U1-R2b đã chạy 2026-11-26 (xem mục U1 bên dưới).

---

# STATUS — Phase U1 Event catalog (`TASK_U1_EVENT_CATALOG.md`)

Nhánh: `feat/met-dataset`. Tiến độ: `U1_PROGRESS.md`. Báo cáo: `REPORT_U1.md`. Quyết định D102–D109, D112–D115 (follow-up), D116–D121 (follow-up 2), D122–D127 (U1.1b), D128–D130 (follow-up 3), D131–D134 (U1-D2), D135–D140 (U1-R).

**U1 DONE (2026-11-20) — REPORT_U1 §17 "Kết luận U1".** Quyết định U1-D1 (IMERG Final/Late 50/100/150) và U1-D2 (GSMaP NOW GC 110/220/270, provisional; GSMaP NOW thô không dùng cho icon) đã ghi vào `configs/flood_indicator.yaml`; `flood_indicator.product_thresholds()` + test; phiếu duyệt Silver A0 (46 bản ghi tập chính) trước. `pytest -q tests` → 242 passed. STAGED_SAME. Quyết định D131–D134. Việc mở (không chặn): duyệt 214 bản ghi Silver pending, bằng chứng cho 23 ngày, chế độ phục vụ P5.

**Trạng thái trước (2026-11-20): HOÀN TẤT — U1.0–U1.7 PASS; U1.1b NEEDS_REVIEW (không tải: chưa phê duyệt ghi `_inbox/evidence/agent/` + mạng cho U1); ngưỡng vệ tinh đề xuất của U1.7 NEEDS_REVIEW.** Bronze +22 artifact, Silver +99 bản ghi (`pending`), catalog 120 dòng (phân giải 111), đối chiếu mưa 58 bản ghi, 41 ngày sự kiện (28 chưa có bằng chứng). Test: `test_event_catalog.py` 22 passed, `test_flood_indicator.py` 12 passed. STAGED_SAME. Peak RSS mọi bước ≤ 0,364 GB.

**Follow-up U1 (2026-11-20): DONE — REPORT_U1 §13.** Mục 1, 2, 4, 5, 6, 7 PASS; mục 3 NEEDS_REVIEW (`location_text` nguyên văn 20/99; kỳ 24 h của 6 bản ghi VnExpress 07/10/2025 không được đoạn văn chứng minh). gpkg ranh giới `data/reference/hanoi_city_admin_osm_20261012.gpkg` ngoài danh sách ghi §7 → giữ nguyên, chờ phê duyệt (D115). Quét ngưỡng: không thiết lập nào đạt cả 3 tiêu chí. `pytest -q tests` → 214 passed. STAGED_SAME. Quyết định D112–D115.

**Follow-up 2 U1 (2026-11-20): DONE — REPORT_U1 §14.** Mục 1–7 PASS; đề xuất ngưỡng GSMaP NEEDS_REVIEW (không ứng viên nào đạt cả 3 tiêu chí). yaml: IMERG Final/Late dùng 50/100/150 (U1-D1), satellite_proposal REJECTED. Silver +1 bản ghi sửa `fer_297b4a659e6a8aee` (thay `fer_b101085e8c50fd10`, overrides). Catalog 121 dòng, cột vị trí nguyên văn, alias Văn Miếu. U1.4: 59 bản ghi, tập chính 27 / 2 đợt. `pytest -q tests` → 217 passed. STAGED_SAME. Lưu ý: dòng phê duyệt follow-up 2 không có trong CLAUDE.md §8 (D116). Quyết định D116–D121.

**U1.1b (2026-11-20): DONE — REPORT_U1 §15.** 20 tài liệu tải (robots cho phép ở cả 11 host), 2 already in inbox, 2 mismatch (không trích); Bronze +20, Silver +94 (215), catalog 215, U1.4 120 (tập chính 46 / 5 đợt), 22 ngày có bằng chứng. Với tập bằng chứng mở rộng, không ngưỡng A6h nào đạt tiêu chí "vàng ở mọi ngày ngập do mưa" (mưa đối lưu ngắn bị pixel 0,1° bỏ sót); mọi đề xuất NEEDS_REVIEW. `pytest -q tests` → 218 passed. STAGED_SAME. Dòng phê duyệt U1.1b trong CLAUDE.md §8 vẫn không có (D122). Quyết định D122–D127.

**Follow-up 3 U1 (2026-11-20): DONE — REPORT_U1 §16.** Mục 1–5 PASS; đề xuất GSMaP NEEDS_REVIEW. Tập tham chiếu 10 ngày; quét 2-D GSMaP (a 50–150, L 150–330); top 1: GSMaP NOW GC 110/220/270 bắt 9/10 ngày tham chiếu với 11,6 % ngày có icon, 4,9 % ngày đỏ (2024–2025); GSMaP thô tốt nhất 6/10. yaml: chỉ `followup3_top3` + 2 dòng chú thích (REJECTED U1-D1). `pytest -q tests` → 218 passed. STAGED_SAME. Quyết định D128–D130.

**U1-R (2026-11-20): PASS — REPORT_U1 §18.** Tiền duyệt tự động 214 bản ghi Silver: auto_pass 137 (`auto_checked`), needs_human 77 (`pending`); tập chính 40 / 6. Lượt trích xuất mù bằng subagent riêng (114 đoạn). Mẫu kiểm tra 40 (seed 20261120). Overlay `data/gold/event_catalog/review_overlay.parquet`, catalog có cột `review_effective`. Silver không sửa. `pytest -q tests` → 258 passed. Quyết định D135–D140. Sai lệch quy trình: 2 lệnh ngắn chạy khi RAM trống < 0,5 GB (§18.6).

**U1-R2 (2026-11-20): NEEDS_REVIEW → hoàn tất bởi U1-R2b (dưới) — D143–D151.** Quy tắc 1–6 đã viết trong `src/events/auto_review.py` (+ `apply_review.py` cho giá trị `duplicate`, D150) với 12 test mới; 5 duplicate_of đã thêm vào overrides. Chưa chạy test hay phân loại lại: RAM trống < 0,5 GB liên tục 5 phút (D151). `reports/u1/review/*`, overlay, catalog và phiếu duyệt vẫn là bản U1-R (137 / 77).

**U1-R2b (2026-11-26): PASS — REPORT_U1 §19, D201–D203.** Quyết định người dùng 2026-11-23: `duplicate` chỉ khi cùng trạm, cùng kỳ nêu trong văn bản, cùng giá trị (≤ 1 %) → giữ Tây Mỗ 169, bỏ 4 duplicate_of; khoá bỏ trùng U1.4 = trạm + period_basis + cửa sổ; C9 dòng bảng = `na` + cảnh báo. Đã chạy (mọi lệnh sau cổng RAM ≥ 0,5 GB): pytest từng tệp × 28 → 403 passed; rain_validation 120; follow-up rain (loại trùng 11→9, tập chính 46 / 5 không đổi); prepare (sha blind_input khớp); classify → auto_pass 173, needs_human 34, duplicate 7 (tập chính 44 / 2), mẫu 44; catalog 215; apply_review chạy thử → overlay_written false. Silver/Bronze không đổi, không mạng, không commit.

**U1-AI (2026-11-26): PASS — REPORT_U1 §20, D204–D207.** Duyệt AI độc lập (một subagent ngữ cảnh mới) cho 34 needs_human + 44 mẫu: accept 63, reject 4, uncertain 11; tỉ lệ lỗi AI trên mẫu 0/39 = 0,0. review_effective: auto_checked 134, ai_reviewed 63, duplicate 7, pending 6, ai_rejected 4 (+1 null bị thay thế). 4 reject đều ngoài tập chính (3 bản ghi mưa rỗng giá trị, 1 qualifier) → tập chính U1.4 không đổi, không chạy lại. `apply_review --ai-review` idempotent (sha overlay `0085007e…`, events `e1f9b19f…`); pytest từng tệp × 29 → 411 passed. Silver/Bronze/phiếu duyệt không đổi, không mạng, không commit.

**U1-AI2 (2026-11-26): PASS — REPORT_U1 §21, D208.** Hai bản ghi tập chính có giờ bắt đầu trong văn bản (SGGP 'Từ khoảng 17 giờ 30'; Nhân Dân 'từ 0 giờ 10 phút') → giữ `clock`, cảnh báo 'approximate start stated in text' trong `configs/event_catalog_overrides.yaml` (`period_basis_warnings`, chỉ tài liệu). Chạy lại rain_validation, follow-up rain, catalog, apply_review --ai-review: mọi đầu ra sha256 giống trước; tập chính 46 / 5 đợt và tỉ số không đổi; overlay counts không đổi. pytest 4 tệp sự kiện → 99 passed.

Điểm tiếp tục U1: không bắt buộc duyệt thủ công. Tùy chọn: người dùng xem 6 `pending` + 5 mẫu uncertain (REPORT_U1 §20.2) trong phiếu, rồi `python -m src.events.apply_review` (giá trị người thắng AI, dòng AI được giữ). Task hiện tại vẫn là P4E (dòng CLAUDE.md không đổi). P4B vẫn ở điểm dừng OOF (chờ người dùng).

---

# STATUS — Phase 4B Mô hình v1 (`TASK_P4B_MODEL_V1.md`)

Nhánh: `feat/met-dataset`. Tiến độ: `P4B_PROGRESS.md`. Báo cáo: `REPORT_P4B.md`.

**Trạng thái (2026-11-21, D160–D162): BƯỚC 6 (P4B.7) XONG — DỪNG, chờ người dùng chạy git và xem hình.** Fetch + verify: `p4b_post` `fe6059a77ff1` PASS (54/54). `p4b_smoke` `10161c20403f` **FAIL 1/101** (`A/lead60_thr2p5/meta.json` chỉ khác `seconds`; lượt 1/1 race_drill bị hủy ghi đè; chỉ smoke; NEEDS_REVIEW D162). REPORT_P4B §8.1 (bằng chứng race), §9 (reliability, ECE, replay; §7 không đổi), §10 (đóng gói). `models/v1/MODEL_CARD.md`. `predict.py` nạp v1 (B + dự phòng A theo `serving_rule`, v0 giữ nguyên), `test_predict_v1.py` 14 passed (dev), 12 passed + 2 skipped (công khai). Sync `publish_paths_p4b7.txt` (1 thêm, 1 đổi), chưa commit. STAGED_SAME (11). Điểm tiếp tục: người dùng chạy lệnh git in ở báo cáo bàn giao, xem các PNG, quyết các việc mở trong P4B_PROGRESS.

**Trạng thái trước (2026-11-21, D155–D159): BƯỚC 4 XONG — DỪNG trước publish, chờ người dùng xem.** Sửa race, step summary, `periods.json`, job `p4b_post` (REPORT_P4B §8); test tổng hợp từng tệp PASS (công khai 102 passed); thư mục công khai đã sync (3 thêm, 5 đổi), chưa commit. Điểm tiếp tục: người dùng chạy lệnh git và các form theo RUNBOOK "P4B sau lượt final" (smoke 1/2 + 2/2 → smoke race_drill → p4b_post), báo agent để `fetch_run --verify`; sau đó bước 6 (MODEL_CARD, predict.py).

**Trạng thái trước (2026-11-20, D152–D154): P4B.6 XONG — DỪNG trước bước 4 (thay đổi cloud sau-final).** Lượt final run #10 xong; fetch + kiểm tra PASS (25/25 sha output final, 263/263 toàn run, `done.json`, periods đúng, nhãn Final/Late theo `g2/partitions.csv`); REPORT_P4B §7 viết từ CSV. 2,5 mm/h BEATS_ALL ở F0/F30/F60; 7,6 TIES (test), LOSES (10/2025 Late); luật thăng hạng v1 > v0 đạt. Điểm tiếp tục: người dùng duyệt bước 4 của kế hoạch trong `P4B_PROGRESS.md`.

**Trạng thái trước (2026-11-20, D142): FINAL ĐÃ DUYỆT — chờ người dùng chạy `train` `p4b` / `1/1` / `final = true`.** `OOF_DONE.json` `final_approved = true`, `check_final_guard` → approved cho `c0df12477947`; run_id không đổi; public = dev. Kế hoạch P4B.6–P4B.7 trong `P4B_PROGRESS.md`. Điểm tiếp tục: người dùng báo lượt final xong → `fetch_run --job p4b --run-id c0df12477947`.

**Trạng thái trước (2026-11-20, sau hub-chat D141): VẪN ĐIỂM DỪNG OOF — chưa duyệt final.** Duyệt của người dùng có điều kiện (a) dự đoán cấp dòng cho mọi mô hình; `run_final` chỉ lưu cho v1/v1_A/v1_B (baseline và pilot v0 không) → FAIL, dừng, `final_approved = false` không đổi (REPORT_P4B §5.1). Điểm tiếp tục: người dùng chọn cách xử lý (a).

**Trạng thái trước (2026-11-20): ĐIỂM DỪNG OOF (sau P4B.5).** Run `p4b` `c0df12477947` 116/116 đơn vị OOF; part 3/3 lỗi `ObjectConflict` summary.json chỉ ở cuối (race gate `oof-report`, D110; kết quả không ảnh hưởng, lượt final 1/1 không bị ảnh hưởng). Kiểm tra R2 PASS (238/238 sha, gate nhất quán, 0 metric 2025 — D111). REPORT_P4B §3–§6 viết xong. `OOF_DONE.json` `final_approved = false`, guard từ chối `--final`. STAGED_SAME (11). Điểm tiếp tục: người dùng đọc REPORT_P4B §4–§5 và quyết ba mục §5; khi được phép → `cloud_train --job p4b --write-oof-done --approve-final`, người dùng chạy `train` `p4b` / `1/1` / `true`.

**Trạng thái trước (2026-11-20): CHUẨN BỊ CLOUD HOÀN TẤT — chờ người dùng push và chạy `p4b_smoke`.** Định nghĩa đánh giá D93; quy tắc RAM D94–D95; smoke tách biệt D96; thiết kế D97–D99. Test tổng hợp (từng tệp): 117 passed ở repo dev, 137 passed trong thư mục công khai. STAGED_SAME. Điểm tiếp tục: người dùng chạy lệnh git + `p4b_smoke` (REPORT_P4B §2) và báo "p4b_smoke finished" → agent `fetch_run --job p4b_smoke`, kiểm tra, rồi người dùng chạy `p4b` 1/3..3/3.

---

# STATUS — Phase 2B Phần 3 (imerg_late, sau "imerg_late finished" 2026-11-19)

Nhánh: `feat/met-dataset`. Mọi lệnh: `HFL_P2B_PART2=1`, `HFL_P2B_EXCLUDE_SOURCES=` (rỗng — gỡ chốt chặn D49). Bước theo REPORT_P2B §11.

**Trạng thái (2026-11-19): HOÀN TẤT.** Báo cáo: `REPORT_P2B.md` §13. Quyết định D89–D90. Chốt chặn imerg_late đã gỡ: từ nay KHÔNG cần đặt `HFL_P2B_EXCLUDE_SOURCES=imerg_late`.

| Bước | Trạng thái | Bằng chứng |
|---|---|---|
| Integrity (4 nguồn) | PASS | Late 552/552 ngày OK; 26.496 dòng manifest valid; 19 s |
| Silver Late | PASS | 552 built, dq_pass 100 %, 0 trùng/NaN |
| G1 | PASS | 3/3 mùa; Late 100 % mọi mùa (gồm 10/2025) |
| G3 | ACCEPTED_WITH_NOTES | Late vs Final ACCEPTABLE 3 mùa × 2 vùng (CSI0,5 h60 0,66–0,83; |rel bias| ≤ 0,13). Đóng theo quyết định người dùng 2026-11-17: không quantile mapping; giữ 2023, đánh giá theo mùa, ablation P4A.5b. Bất thường 2023 = giới hạn (REPORT_P2B §12, §13.8) |
| IMERG Final 10/2025 | không có | CMR V07: 0 granule, collection `time_end` 2025-09-30; mọi phiên bản: 0 → không backfill (§13.9, D92) |
| rain_events | PASS | Final giống hệt từng byte; Late test 2025-05..10: 191/169/123 sự kiện; 2025-10-06/07 là 2 ngày mưa nhất |
| r2_sync | PASS | +5.115 tệp / 360,9 MB, remaining 0; verify khớp mọi tệp dữ liệu; R2 ≈ 2,12 GB |
| Test / ràng buộc | PASS | 138 passed; STAGED_SAME; không commit/push |

Điểm tiếp tục: G3 đóng (ACCEPTED_WITH_NOTES), G4 đã khóa 2026-11-17 (2,5 / 7,6 mm/h). Nhãn 10/2025 = IMERG Late. Người dùng duyệt U0 → U1; chạy lại quy tắc Open-Meteo từ ~2026-11-30.

---

# STATUS — Phase U0 Evidence fetch (`TASK_U0_EVIDENCE_FETCH.md`)

Nhánh: `feat/met-dataset`. Tiến độ: `U0_PROGRESS.md` (một dòng/URL). **Trạng thái (2026-11-18): HOÀN TẤT — NEEDS_REVIEW (chờ người dùng duyệt).** 25/25 URL có trạng thái cuối: 22 SAVED (sha256 khớp nhật ký), 2 FAILED (Lao Động 177 byte; ReliefWeb HTTP 202), 1 SKIPPED (Hanoi Times robots.txt 401). 2 lượt chạy, 30 + 13 yêu cầu (D81). 22 dòng nối vào `inbox.csv` (322 byte gốc không đổi). Phiếu duyệt: `U0_REVIEW.md`. Quyết định D80–D86. Mã: `scripts/evidence/u0_fetch.py`, `u0_extract.py`, `u0_build_review.py`, `u0_append_inbox.py`. Điểm tiếp tục: người dùng duyệt `inbox.csv` theo `U0_REVIEW.md`, rồi `TASK_U1_EVENT_CATALOG.md`.

---

# STATUS — Phase 4C Cloud training (`TASK_P4C_CLOUD_TRAINING.md`)

Nhánh: `feat/met-dataset`. Tiến độ: `P4C_PROGRESS.md`. Mọi lệnh đặt `HFL_P2B_EXCLUDE_SOURCES=imerg_late`.

**Trạng thái (2026-11-18): P4C HOÀN TẤT — kết quả p4a6 (run `366c444a44ff`) và p4a7 (run `1132ff716152`) đã lấy về; REPORT_P4A P4A.6, P4A.7 PASS; replay Yagi ngoài mẫu (fold `LOSO_2024`) xong; MLflow +39 run; `pytest -q tests` → 137 passed.** Quyết định D87–D88. Báo cáo: `REPORT_P4A.md` (P4A.6/P4A.7/P4A.8 cập nhật P4C, mục P4C.4). Điểm tiếp tục: người dùng duyệt báo cáo, rồi `TASK_P4B_MODEL_V1.md` (job `p4b` hiện chỉ dành chỗ, D77). (2026-11-19: imerg_late đã xong, chốt chặn gỡ — xem Phase 2B Phần 3.)

---

# STATUS — Phase 4A Pilot model v0 (`TASK_P4A_PILOT_MODEL.md`)

Nhánh: `feat/met-dataset`. Tiến độ chi tiết: `P4A_PROGRESS.md`. imerg_late vẫn đang backfill: mọi lệnh đặt `HFL_P2B_EXCLUDE_SOURCES=imerg_late`; nhãn = IMERG Final.

**Trạng thái (2026-11-18): PHASE 4A KẾT THÚC phần chạy cục bộ — P4A.0–P4A.5b, P4A.8, P4A.9 PASS; P4A.6 và P4A.7 NEEDS_REVIEW (huấn luyện còn lại hoãn sang `TASK_P4C_CLOUD_TRAINING.md`).** Báo cáo: `REPORT_P4A.md`; model card: `models/pilot_v0/MODEL_CARD.md`. Quyết định D71–D75. Điểm tiếp tục: người dùng duyệt báo cáo, rồi P4C (7 mô hình B, A_no2023 0,5, compare_A_B, leave-one-season-out, replay Yagi từ fold bỏ-2024).

---

# STATUS — P3B hotfix Open-Meteo (`TASK_P3B_HOTFIX_OPENMETEO.md`)

Nhánh: `feat/met-dataset`. **Trạng thái (2026-11-17): HOÀN TẤT — PASS.** Báo cáo: `REPORT_P3A.md` §P3B hotfix. Quyết định D55–D57.

| Hạng mục | Trạng thái | Bằng chứng |
|---|---|---|
| Timeout/retry, cô lập model, rule_fallback, mã thoát | PASS | `pytest -q tests` → 83 passed (+7 test) |
| Chạy thật (store cục bộ) | PASS | exit 0, 2 run `metadata`, 5,6 s |
| Snapshot công khai | PASS | sync 5 tệp (D56), pytest trong snapshot → 49 passed; người dùng tự `git add/commit/push` |
| Rủi ro | NEEDS_REVIEW | ECMWF 00Z 2026-11-17 có mặt sau 543 phút > quy tắc 530 phút; chạy lại quy tắc ~2026-11-30 |

Điểm tiếp tục: người dùng chạy 3 lệnh git trong REPORT_P3A §P3B hotfix, rồi chạy tay `openmeteo-latest`. Ràng buộc imerg_late của Phần 2 vẫn giữ (không đọc/ghi thư mục imerg_late).

---

# STATUS — Phase 2B Phần 2 (chạy trên toàn lịch sử — 3 nguồn đã xong)

Nhánh: `feat/met-dataset`. Người dùng (2026-11-17): backfill xong cho gsmap_now, imerg_final, openmeteo. **imerg_late VẪN ĐANG CHẠY** (1 cửa sổ PowerShell): KHÔNG đọc/ghi `data/bronze_regional/imerg_late`, `data/silver/met/imerg_late`; loại khỏi `r2_sync`; mọi mục phụ thuộc Late = PENDING đến khi người dùng viết "imerg_late finished". Mọi lệnh của tôi đặt `HFL_P2B_PART2=1` và `HFL_P2B_EXCLUDE_SOURCES=imerg_late`.

**Trạng thái (2026-11-17): PHẦN 2 HOÀN TẤT cho 3 nguồn — mục phụ thuộc imerg_late PENDING.** Báo cáo: `REPORT_P2B.md`. Quyết định D49–D54.

| Task | Trạng thái | Bằng chứng / ghi chú |
|---|---|---|
| Chốt chặn imerg_late | PASS | D49; 2 test; dry-run R2 0 khóa imerg_late |
| P2B.1 Integrity | PASS | 0 dòng lỗi; gsmap 2023-10-24 thiếu 9 cửa sổ (nguồn JAXA, D53) |
| P2B.2 Silver | PASS (3 nguồn) / Late PENDING | 1.441 ngày-nguồn, dq_pass 100 % |
| P2B.3 G1 | PASS 3/3 mùa / Late PENDING | `reports/p2b/g1/` |
| P2B.4 G3 | NEEDS_REVIEW | Late PENDING; đề xuất quantile mapping; bất thường GSMaP 2023 |
| P2B.5 Ngưỡng | PASS (đề xuất 5,0 / 7,6) | `configs/targets.proposed.yaml` |
| P2B.5b Sự kiện | PASS | không ngưỡng nào LOW_CONFIDENCE |
| P2B.6 Open-Meteo | NEEDS_REVIEW | GFS 420 / ECMWF 530 phút; 1,0 ngày run < 14 |
| P2B.8 R2 | PASS (3 nguồn) | 9.604 tệp / 406,8 MB lên `lake/v1/`; verify khớp mọi tệp dữ liệu; `bronze/` 59 đối tượng / 898 MB, 0 trùng, khuyến nghị giữ |
| Test | PASS | 76 passed |

Điểm tiếp tục: người dùng viết "imerg_late finished" → REPORT_P2B §11. Chạy lại quy tắc Open-Meteo từ ~2026-11-30.

---

# (Lưu trữ) STATUS — Phase 2B Phần 1 (History quality: viết mã + thử trên ngày đã hoàn tất)

Nhánh: `feat/met-dataset`. Tệp task: `TASK_P2B_HISTORY_QUALITY.md`. Backfill đang chạy ở 3 cửa sổ PowerShell: chỉ ĐỌC đầu ra backfill; KHÔNG ghi `data/bronze_regional/`, `data/silver/met/`, `logs/backfill/`, `data/_scratch/`; không chạy `run_backfill.py`, `r2_sync.py`. Đầu ra thử → `data/_ci_test/p2b/`, `reports/p2b_dev/`.

**Trạng thái (2026-11-16): PHẦN 1 HOÀN TẤT — dừng theo task, chờ người dùng viết "backfill finished".** Báo cáo: `REPORT_P2B_PART1.md`. Quyết định D38–D48. Staged 11 tệp: `STAGED_SAME`.

| Task | Trạng thái | Bằng chứng / ghi chú |
|---|---|---|
| P2B.1 Integrity | PASS | `bronze_integrity.py`; 1 ngày ORPHAN_FILE: imerg_final 2023-05-16 (WinError 5, rất có thể do lần quét detect-secrets của tôi ở P3A, D39) |
| P2B.2 Silver | PASS | 15 ngày-nguồn → `data/_ci_test/p2b/silver/`, dq_pass 15/15, chạy lại → unchanged |
| P2B.3 G1 | PASS (mã); gate chờ Phần 2 | tạm thời 1/3 mùa đạt (backfill chưa xong) |
| P2B.4 G3 | PASS (mã); gate chờ Phần 2 | `reports/p2b_dev/g3/` |
| P2B.5 Ngưỡng | PASS (mã); đề xuất chờ Phần 2 | `reports/p2b_dev/thresholds/` |
| P2B.6 Open-Meteo availability | NEEDS_REVIEW | GFS 420 / ECMWF 520 phút từ 3 manifest; kiểm tra lại rò rỉ: 0 dòng đổi |
| P2B.7 sync_public | PASS | dry-run / sao chép / từ chối exit 2 |
| Test | PASS | `pytest -q tests` → 72 passed |

Điểm tiếp tục:
1. Người dùng: chạy lại imerg_final 2023-05-16; chỉ để một tiến trình ghi imerg_late (REPORT §0).
2. Sau "backfill finished": chạy Phần 2 theo REPORT_P2B_PART1 §4 với `HFL_P2B_PART2=1`.

---|---|---|
| P2B.1 Integrity | đang thử | `bronze_integrity.py` chạy chỉ-đọc 8,7 s; phát hiện imerg_final 2023-05-16 ORPHAN_FILE (WinError 5 khi thay manifest) |
| P2B.2 Silver | đang thử | 15 ngày-nguồn → `data/_ci_test/p2b/silver/`, dq_pass hết; chốt chặn ghi hoạt động |
| P2B.3 G1 | đang thử | `coverage_g1.py` chạy trên trạng thái tạm (FAIL tạm thời do backfill chưa xong) |
| P2B.4 G3 | chưa | |
| P2B.5 Ngưỡng | chưa | |
| P2B.6 Open-Meteo availability | đang thử | 3 manifest R2; quy tắc GFS 420 phút, ECMWF 520 phút (mẫu nhỏ) |
| P2B.7 sync_public | chưa | |

---

# (Lưu trữ) STATUS — Phase 3A (Continuous ingestion, GitHub Actions — chỉ dựng và thử cục bộ)

Nhánh: `feat/met-dataset`. Tệp task: `TASK_P3A_CONTINUOUS_INGESTION.md`. Backfill đang chạy ở 2 cửa sổ PowerShell: KHÔNG ghi `data/bronze_regional/`, `data/silver/met/`, `logs/backfill/`, `data/_scratch/`; đầu ra thử nghiệm → `data/_ci_test/`.

**Trạng thái (2026-11-16): P3A HOÀN TẤT — 4 PASS.** Báo cáo: `REPORT_P3A.md`. Runbook công bố: `RUNBOOK_P3_PUBLISH.md`. Quyết định D24–D37. Staged 11 tệp: giống hệt `staged_before.txt` (kiểm tra 2026-11-16).

| Task | Trạng thái | Bằng chứng / ghi chú |
|---|---|---|
| P3A.1 Entry points | PASS | `src/realtime/` (common + 5 entry point), `configs/realtime.yaml`; `pytest -q tests/test_realtime.py` → 19 passed |
| P3A.2 Workflows | PASS | 6 tệp `.github/workflows/`, `requirements-ci.txt`; Python 3.14, checkout@v7, setup-python@v7, ubuntu-24.04; tập test CI → 42 passed |
| P3A.3 E2E cục bộ | PASS | log `data/_ci_test/logs/`; GSMaP 3 tệp 12 s, lần 2 upload 0; IMERG Late 2026-11-14 48/48 109 s; Open-Meteo 1 request 2 run; compaction; freshness OK (exit 0) sau D27; R2 `lake/v1/realtime/` 12 đối tượng 293.603 B + status |
| P3A.4 Public readiness | PASS | 0 bí mật (giá trị chính xác + detect-secrets, 19 commit/61 blob + working tree); `.gitignore` thiếu `data/`, `_archive/`, `.env.*`; khuyến nghị lộ trình (b), `publish_paths_p3.txt` (38 đường dẫn, snapshot 42 passed) |
| Toàn bộ test | PASS | `pytest -q tests` → 56 passed |

Điểm tiếp tục (chờ người dùng):
1. Backfill (2 cửa sổ) tiếp tục theo `RUNBOOK_BACKFILL.md`; sau đó Silver + `r2_sync`.
2. Công bố theo `RUNBOOK_P3_PUBLISH.md` (lộ trình b), thêm 8 secret, chạy tay 5 workflow, đọc lần chạy đầu.
3. Nhắc xoay vòng token Earthdata ngày 2026-12-29 (hết hạn 2027-01-12).
4. Sau backfill: có thể thêm tham số `out_path` vào `regional_crop.write_day_file` để bỏ cơ chế chuyển hướng (D24).

---

# (Lưu trữ) STATUS — Phase 2A (Backfill preparation)

Nhánh: `feat/met-dataset`. Tệp task: `TASK_P2A_BACKFILL_PREP.md`. Danh sách staged chuẩn: `docs/agent_runs/staged_before.txt` (11 tệp) — kiểm tra lần cuối 2026-11-16: giống hệt.

**Trạng thái chung (2026-11-16): P2A HOÀN TẤT — 3 PASS.** Báo cáo: `REPORT_P2A.md`. CLAUDE.md đã cập nhật (task file + quyết định 7–9). Quyết định D14–D23.

| Task | Trạng thái | Bằng chứng / ghi chú |
|---|---|---|
| P2A.1 Quyết định 1–2 | PASS | ADD-003 (JAXA NOW doc §5.3: HHNN = start time), ADD-004; proposal → `_archive/configs/`; driver `--path opendap` (mặc định): imerg_final 2025-08-01 OK 394,7 s (xác minh 48/48 khớp chính xác), 2025-08-02 OK 122,0 s; imerg_late 2025-10-01 OK 393,5 s (48/48 khớp); manifest đủ trường ADD-004; readiness đặc trưng trễ: `reports/p1_readiness/lag_feature_*` |
| P2A.2 Open-Meteo prototype | PASS | `openmeteo_feasibility.md`; Previous Runs `previous_day1`, GFS issue = floor6h(V)−24h (24/24 giờ khớp), ECMWF cận trên −18h; 13 ngày test + 2 ngày driver, dq_pass; min(t − available) 630 phút; `reports/p2a_openmeteo/`; thêm vào backfill (chỉ 2024–2025) |
| P2A.3 Runbook | PASS | `RUNBOOK_BACKFILL.md` + `scripts/backfill/window1_gsmap_openmeteo.ps1`, `window2_imerg.ps1` (parse 0 lỗi); ước lượng song song ≈ 38 h, lưu ≈ 0,5 GB |
| Kiểm thử | PASS | `pytest -q tests` → 37 passed |

Điểm tiếp tục (chờ người dùng):
1. Chạy hai cửa sổ backfill theo `RUNBOOK_BACKFILL.md` §3 (≈ 38 h), rồi §7 (Silver) và §8 (R2 sync).
2. Sau backfill: chạy lại `readiness_probes`, `readiness_lag_features`, `readiness_openmeteo` trên toàn bộ mùa (gate G3).
3. Khóa ngưỡng trong `configs/targets.yaml` (G4).

---

# (Lưu trữ) STATUS Phase 1 — Data foundation

Nhánh: `feat/met-dataset`. Danh sách staged chuẩn: `docs/agent_runs/staged_before.txt` (11 tệp) — đã kiểm tra lần cuối: giống hệt.

**Trạng thái chung (2026-11-16): P1 HOÀN TẤT — 9 PASS, 1 NEEDS_REVIEW (P1.7: ngữ nghĩa nhãn thời gian GSMaP).** Báo cáo: `REPORT_P1.md`.

| Task | Trạng thái | Bằng chứng / ghi chú |
|---|---|---|
| P1.0 Housekeeping | PASS | nhánh feat/met-dataset; staged 11 tệp không đổi; archive 3 mục; pip OK (pyarrow 26.0.1, pytest 9.2.0, boto3 1.43.119); inventory_p1_before.md; D trống 187 GB |
| P1.1 Domain | PASS | geoBoundaries VNM-ADM1-63759600; diện tích 3214.7 km²; core9 trong 100%; H3 27,918 ô (D06); 840 pixel / 47 city / 5 core9; met_dataset.yaml; ADD-001, ADD-002 |
| P1.2 Bronze regional | PASS | `build_bronze_regional --all`: 13 ngày IMERG × 48 = 624 dòng manifest, GSMaP 2 tệp; `--verify 200` → 0 mismatch cho cả hai nguồn; ~3.6 s/ngày |
| P1.3 GSMaP archive | PASS | 15/15 ngày `--download --promote`: 48/48 cửa sổ rain mỗi ngày (ingested_share 1.0), 0 lỗi; ~4 phút/ngày; manifest 722 dòng; `--verify 200` 0 mismatch; Bronze GSMaP 3.1 GB. Độ trễ trung vị MDTM−window_end: 2024 ≈ −4.1…−4.3 phút, 2025 ≈ −0.03…−0.18 phút → quy tắc observed latency, available_time = max(MDTM, window_end) (D08) |
| P1.4 IMERG subset | PASS | OPeNDAP DAP4 netCDF-4: Final 2 granule 2025-09-30 khớp chính xác crop tệp gốc (all_equal); Late 2 granule 2025-09-28 + 2 granule 2025-10-06 khớp chính xác đường fallback. OPeNDAP ≈ 2.0–2.4 s, 52–54 KB/granule; fallback ≈ 5.4–5.7 s, 7.8–8.5 MB (scratch tự dọn). Khuyến nghị: OPeNDAP cho backfill. Sửa lỗi tên tệp `:` (D12) |
| P1.5 Silver | PASS | IMERG 13 ngày + GSMaP 16 ngày, mỗi ngày 840 pixel × 48 = 40,320 dòng, 0 trùng, NaN 0, dq_pass; GSMaP available_time ≥ window_end 100%; lệch tâm lưới gốc ≤ 1.5e-6°; `--regression` 2025-09-30: 71,088/71,088 khớp (max diff 4.7e-7). ERA5-Land hoãn |
| P1.6 Temporal tests | PASS | `pytest -q tests/test_temporal_contract.py` → 23 passed |
| P1.7 Readiness | NEEDS_REVIEW | bảng CSV + PNG + README trong `reports/p1_readiness/`; 13 ngày; corr lag0 city GC 0.53, buffer GC 0.51; **cực đại tương quan ở lag −60/−90 phút** → nghi nhãn tên tệp GSMaP là cuối cửa sổ (D11, `configs/gsmap_now.proposed.yaml`); G3 chưa đạt (cần toàn lịch sử) |
| P1.8 R2 sync | PASS | dry-run 117 đối tượng (tất cả dưới `lake/v1/`); chạy thật 117 tệp, 15,233,170 B, 51 s; `--verify`: remote 117 / 15,233,170 B, missing 0, size_mismatch 0; dry-run lại: skipped_identical 117 |
| P1.9 Backfill runbook | PASS | thử một ngày 2025-07-15: imerg_final OK 278.5 s, imerg_late OK 275.7 s, gsmap_now OK 205.1 s; mỗi nguồn 48 cửa sổ trong crop + 48 dòng manifest có sha256 gốc; scratch 0 tệp; chạy lại → SKIP; RUNBOOK §4 cập nhật số đo (D13) |

Điểm tiếp tục (chờ người dùng):
1. Quyết định `configs/gsmap_now.proposed.yaml` (nhãn GSMaP = cuối cửa sổ?). Nếu phê duyệt: dựng lại Silver GSMaP (`met_silver_builder --source gsmap_now --all`) và chạy lại `readiness_probes`.
2. Chọn đường IMERG cho backfill (fallback có sha256 gốc / OPeNDAP); chạy backfill theo `RUNBOOK_BACKFILL.md`; `r2_sync`.
3. Khóa ngưỡng trong `configs/targets.yaml` (G4).

## Metadata cards (Session 2)

- 2026-11-29 — Session 2 task 3: **PASS** (2 NEEDS_REVIEW: nguồn ranh giới ADM1 là geoBoundaries chứ không phải OSM; `gsmap_now.yaml` có sẵn lỗi thụt dòng `license`, không sửa). Báo cáo: `docs/agent_runs/REPORT_METADATA.md`.
- Đầu/cuối khối D222: HEAD `dfeffc4bbdabaa4d8b0fb1ed10175500456b2651`, index rỗng; phê duyệt CLAUDE.md dòng 102.
- 6 thẻ mới trong `docs/metadata/datasets/`: imerg_late, openmeteo, openmeteo_conv, nwp_conv, hanoi_city_reference, event_catalog. Khóa trùng mẫu 6/6, todo 24 (`reports/metadata/cards_check.json`); quét bí mật 0 lần trúng (`reports/metadata/publish_scan.json`).
- Sync công khai (`publish_paths_metadata.txt`): dry run 6 added → copy → dry run 6 unchanged. Run id trước/sau: p4fg_smoke aa19c5b5fe2f, p4fg b78c32e05627, p4fg_final d1c94335a7fd (không đổi).
- Chờ người dùng: lệnh git trong REPORT_METADATA §3 (chỉ chạy sau khi dispatch p4fg_final hoặc khi run id đã được xác nhận không đổi).
- METADATA CARDS: DONE 6/6, TODO fields: 24, RUN IDS UNCHANGED: YES
