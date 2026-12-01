# TASK P4H — Himawari-9 infrared round + season REPLAY (v2, 2026-11-30, Phiên 3)

Status: READY FOR H0. Written by the session chat. The user saves this file as `docs/agent_runs/TASK_P4H_HIMAWARI.md` in the dev repo; the agent points `CLAUDE.md` "Current task file" to it at the start of H0. Work step by step; stop at every STOP and report. Every step needs its own approval line in `CLAUDE.md` §8 (the session prompt gives it); stop if missing.

Changes vs draft v1 (2026-11-29): user decisions 2026-11-29/30 already recorded as D229/D230 (do not re-record); STOP "backfill > 600 runner minutes" removed (D230); baseline D233; mandatory lessons section added; H0 request budget and download limits made explicit.

## User decisions (already in DECISIONS: D229, D230, D233)
1. Three guardrails for EVERY model round from P4H on (D229): (a) only NEW information (no return to tuning, resampling, month cutting, weighting, GFS convective variables); (b) selection rule pre-registered against the current best model (Model 1-B), hash-locked and published before results; (c) model work time-boxed to 2026-12-20, moved only with a concrete written reason.
2. P4H scope: seasons 2024–2025, set B, LOSO 2024/2025 exactly as Model 1-B (b15x500, source run b78c32e05627). Bands Himawari-9 AHI B13 (10.4 µm) and B08 (6.2 µm). No visible band. No real-time Himawari ingestion.
3. Demo for the supervisor = REPLAY of the whole 2025 rainy season, package `pkg=2026-12` (H6), mandatory even if no P4H step is accepted. Must be done before 2026-12-20.
4. Himawari backfill (D230): NO cap on total runner minutes (public repo, cost 0); keep: smoke first (2 days), per-part/job technical limits, resume by markers, the agent reports estimated and actual minutes so the user can monitor.

## Fixed context (do not change)
- v1 stays the official model until the pre-registered 2026 evaluation (D215). Current best challenger = Model 1-B = Model 2.
- Labels IMERG Final (2025-10 IMERG Late, side check only). Evaluation on the 47 city pixels; ring 177 px training only.
- Time contract: a feature may use only data with `available_time ≤ prediction_time`; G2 = 0 violations.
- Safety (HANDOFF §1 / CLAUDE.md): no secrets; the agent never runs git write commands; R2 writes only under approved `lake/v1/` prefixes, put-if-absent; free and permitted data only, no circumvention; local RAM ~0.7 GB (no real-data processing locally beyond small probes; tests one file at a time when free RAM ≥ 0.5 GB; RSS gate 0.4 GB); one agent at a time; heavy work on GitHub Actions.
- Check-baseline (D233): HEAD = the latest user checkpoint commit (currently fc10d9bdeea7d09ff99b97e552ab415b86d7cbc1) + empty index, at the start and end of every block. If the user commits a new checkpoint, the session prompt gives the new sha.

## Mandatory lessons (from Phiên 1–3)
- Never write an expected count of objects/rows/sources into a report as fact before checking; count yourself.
- Runner-minute estimates must include inner CV for any final fit; report predicted vs actual.
- Every model task has a PARITY CHECK of the base model against its source run before any full run.
- Every REPLAY/serving publish runs the invariant checks on the real data before upload (nested alarms; no heavy without the 2.5 alarm).
- Dependent jobs are dispatched only after the previous job is green; RUNBOOK rows say "dispatch #N only after #M is green".
- The hub reviews the agent summary before the user pushes or dispatches.

## H0 — Probe (local, light; STOP after)
Goal: decide the data path with facts before any design is frozen.
- Source: NOAA Open Data on AWS, bucket `noaa-himawari9` (anonymous HTTPS listing / GET; registry page registry.opendata.aws/noaa-himawari). Budget given by the H0 approval line (≤ 30 sequential requests, ≥ 2 s apart, ≤ 4 object downloads). Plan the requests first and print the plan; count them.
- Report:
  1. bucket layout (top-level product prefixes) and which products contain B13 and B08 at ~2 km: L1b full-disk HSD segments (`AHI-L1b-FLDK`) and any lighter product; file naming, format, compression, size per file; which segment(s) cover the project domain (read the 840-pixel domain bounds from configs/met_dataset.yaml or the domain reference; cite file:line).
  2. cadence (expected 10 min) and observed gaps for 2024-05..10 and 2025-05..10 (sample one hour per month for B13 of the covering segment; more if budget allows); the Himawari-9 outage from 2025-10-11 (whether objects exist after that date in this bucket).
  3. availability latency: scan start/end time (from key/name) vs S3 LastModified, separately for recent and archived objects; propose a conservative fixed latency (e.g. p95 + margin) for history; say if archived LastModified looks like a later re-upload (then it is not usable as latency evidence).
  4. calibration: how counts convert to brightness temperature in the chosen format (calibration block of HSD); which library (satpy `ahi_hsd` reader or a minimal own parser); do NOT install packages locally; if satpy is already installed, you may test on one downloaded segment under the RSS gate, else describe and defer to the H2 smoke on the cloud.
  5. terms and attribution as written on the registry / NOAA / JMA pages (quote ≤ 15 words, otherwise paraphrase); if a page is not reachable within the approved hosts, say so.
  6. backfill estimate: objects, GB downloaded, GB stored after crop, runner minutes for both seasons, both bands, cropped on the fly; proposed parts and per-part limits.
- Output: `reports/p4h/h0_probe.json`, `docs/agent_runs/REPORT_P4H.md` §H0, recommendation of ONE product + latency rule. STOP for user + hub review.

## H1 — Pre-registration (before any training code runs on real data; design discussed with the user first)
Write `configs/model_p4h.yaml` with a `pre_registered` block, sha256 (json sort_keys) recorded in DECISIONS, published to the public repo before results exist:
- Himawari features per 0.1° pixel from the ~2 km field, scans with `available_time ≤ prediction_time` (latency from H0):
  - H-a (cloud top): B13 min, mean, p10; fraction of area < 235 K and < 220 K; same on 3×3 and 5×5 neighbourhoods;
  - H-b (growth): change of B13 min and mean over 10, 20, 30 min (cooling rate); change of cold fraction;
  - H-c (water vapour / deep convection): B08 mean; B08 − B13 (≥ ~0 indicates overshooting tops) min/max.
  Total ≤ 35 features; NaN policy and gap handling stated.
- Base model B0 = Model 1-B exactly (parity with b78c32e05627, 35 items as in P4FG S2d).
- Selection chain H-a → H-b → H-c, each step on top of the current model, accept_all identical to P4G.5 (pooled 2.5 log-loss CI90 upper < 0; every frame CI upper ≤ +0.0005 and CSI CI lower ≥ −0.005; 7.6 every frame ΔPOD ≥ −0.02 and ΔCSI ≥ −0.01). Report 7.6 CSI/POD/FSS and the oracle gap for every step. Never used for selection: event tables, Matmo, 2026 data, P4B.6 results, REPLAY.
- P4E shadow gate of the winner vs v1 (B), reported.
- If a step is accepted: write `configs/eval_2026_p4h_preregistered.yaml` (hash-locked, published) for the new challenger BEFORE any 2026 data is read. D215 stays unchanged.

## H2 — Backfill (cloud job `himawari_backfill`)
- Download per scan, crop to the domain immediately, convert to brightness temperature, write:
  - Bronze `lake/v1/bronze/himawari9/` — cropped 2 km B13/B08 per scan (compact format, sha256 manifest);
  - Silver `lake/v1/silver/himawari/` — per-scan 0.1° statistics needed by H1, with `scan_time`, `available_time`.
- Months 2024-05..10 and 2025-05..10; put-if-absent; resumable markers; `--part i/n`; polite request pacing; stop file on repeated HTTP errors; dq per day (scans present, NaN share).
- Smoke first (2 days), then full; RUNBOOK form with "dispatch #2 only after #1 is green". No total-minute cap (D230); report estimate vs actual.

## H3 — Gold + smoke + parity
- Gold `table_v4_him*` = Model 1-B rows + Himawari columns; G2 on every partition (0 violations); oracle isolation as in P4FG.
- Smoke job `p4h_smoke` (P4D smoke dates, one fold, F30, both thresholds, race drill) + PARITY CHECK of B0 vs P4E/P4FG Model 1-B. STOP with READY YES/NO.

## H4 — Full run `p4h` + review (S3-style)
- Verify, comparison table (v1 (B), Model 1-B, H-a, H-b, H-c, persistence, oracle), selection chain verdicts, shadow gate, cost predicted vs actual. STOP for hub review.

## H5 — Final fit (only if a step is accepted; otherwise Model 1-B stays the challenger). Runner estimate includes inner CV.

## H6 — Season REPLAY package (always; final deliverable for the demo)
- Prefix `lake/v1/serving/replay/pkg=2026-12/` (new approval line; `pkg=2026-11` and `pkg=2026-11b` read-only).
- Season 2025-05-01 .. 2025-10-31, every half-hour t0, 47 city pixels + 90 ring display pixels, plus the four event packages (Yagi 2024-09-06..08 from fold-2024 OOF, 2025-09-30, the three wettest test-2025 days, Matmo).
- Columns: observed rain (IMERG Final; Late for October, flagged), GSMaP GC; probabilities v1 (serving, raw), Model 1-B (Platt fold OOF fold 2025; October rows: final fit, flagged), winner of P4H if any (same rule), each with `prob_scale` and `oos` flag + reason; nested alarms and `rain_class` with the invariant check (no heavy without the 2.5 alarm) enforced on the real data before publish; icons GC operational 110/220/270 (D217-5 windows) and IMERG hindsight 50/100/150; A6h/A24h per product.
- Partition by day; manifest with sha256, row counts, column dictionary (per-event `oos`/`why`); reload check.
- Narrative rule for the demo: "at each t0 the system uses only data available before t0; the models never saw season 2025 during training (LOSO OOF), except v1 whose 2025 test was read once in P4B.6 and the October final-fit rows".

## Report and stop conditions
- `docs/agent_runs/REPORT_P4H.md` (Vietnamese), `P4H_PROGRESS.md`, DECISIONS, STATUS; BẢN TỔNG HỢP at the end (mẫu A).
- STOP on: missing approval line; baseline mismatch; any G2 violation; any pre-registered number needing change after results; oracle leakage; Himawari data that cannot be used under its terms; parity mismatch; invariant violation before publish; local RSS > 0.4 GB twice.

## Addendum 2026-11-30 — decisions after H0/H0b and pre-registration

Recorded by the agent in step H1 (approval CLAUDE.md §8 "P4H H1 pre-registration", line 122). User decisions: DECISIONS **D243**; agent decisions and hash: **D244** (earlier: D241 user answers to §H0.10, D242 H0b agent decisions).

1. Product = NOAA ISatSS tiles (`AHI-L2-FLDK-ISatSS`, `Sectorized_CMI`, brightness temperature) C13 + C08, 2 km, tiles T016, T017, T026, T027 (offsets of T017/T026 verified from headers in the H2 smoke); `AHI-L1b-FLDK` = fallback only.
2. Bronze option B: manifest only (original key, size, ETag, sha256) + cropped 2 km images kept only for the smoke days and the 4 REPLAY events; precedent ADD-004.
3. H2 smoke cross-check ISatSS vs FLDK (own HSD parser from H0) on ~6 scans, shifts 0/±1 px; pass iff at the best shift p99 |ΔBT| ≤ 0.5 K and the best shift is the same for every scan, else STOP; the smoke reads the header of all 4 tiles. Replaces D241-7.
4. Invalid values: int16 == −32768, or BT after scale_factor/add_offset outside [150, 350] K → NaN; daily NaN counts in dq; scale_factor/add_offset recorded from the file attributes.
5. The Gold Himawari side table is stored (joined at load, like table_v3_conv).
6. H1 design as pre-registered: chain H-a → H-b → H-c; `him_age_min` included (part of H-a, H-a = 16); H-all reported, never selected.
7. R2 expected ≈ 8.4 GB (high 9.1) after P4H under option B (H1 recomputation for 224 pixels / 19 Silver statistics / 27 Gold columns: 8.55, 7.98–9.30, estimate); if > 10 GB the user accepts a small paid overage within the 5 USD/month ceiling; no second Cloudflare account.

Pre-registration: `configs/model_p4h.yaml`, block `pre_registered`, sha256 = `c991d8673b8977d00da9da4205edb1557facf8fce56a4ab7a61b100cc9bfa134` (method of `src/models/p4fg.py:90-91`: `sha256(json.dumps(yaml.safe_load(file)["pre_registered"], sort_keys=True).encode())`). Silver pixel set = 224 (47 city + 177 training ring; the 90 display-ring pixels lie inside the 177). The H2+ code must refuse to run if this hash changes.

## Addendum 2026-12-02 — protocol amendment 1 (step H3b)

Recorded by the agent in step H3b (approval CLAUDE.md §8 "P4H H3b amendment", line 132). User decision 2026-12-02: option B (DECISIONS **D252**); amendment and agent decisions: **D253**.

1. Trigger (facts, D251): backfill `himawari_backfill` `3029cbd7c290` (sid `9a3d4e3b1cb9`) wrote `STOP_LATENCY.json`; the pre-registered latency rule fired on its second clause only (393 376 used objects; share > 20 min 0.872 %; 1 715 objects > 30 min in 236 scans, 201 of them late on all 8 objects; max 376.57 min; 30 days, top 10 days = 74.8 %). Decided before any model fit, on data quality only; no model result was read.
2. Rule: a scan is UNUSABLE if any of its 8 objects has latency = LastModified − key_time > 30 min (30.0 exactly is usable). Unusable scans are treated as non-existent everywhere (scan at pt, H-b earlier scan, completeness). All other pre-registered rules unchanged.
3. Acceptance: the pre-registered latency rule recomputed on the objects of usable scans only must give 0 objects > 30 min and share > 20 min ≤ 1 %, else STOP (no Gold). Real data (H3b B2): 391 488 objects, share > 20 min 0.3998 %, 0 > 30 min → PASS.
4. Scope: Silver sid `9a3d4e3b1cb9` of run `3029cbd7c290` and any later sid; Silver/Bronze are not rewritten (filter applied when building Gold).
5. H-b reading: pre-registered text "scan with key_time in [t_scan - D - 5 min, t_scan - D + 5 min] (closest to t_scan - D; tie -> earlier key_time) AND available_time <= pt; else NaN" → candidates = usable complete scans in the window; nearest to t_scan − D (tie → earlier); if its available_time > pt → NaN, no substitution (same reading as D250 c). On the real data every window holds at most one scan, so both readings give identical features.

Amendment: `configs/p4h_amendment_1.yaml`, block `amendment`, sha256 = `c19a0d40fd5d944bd19f54215c6ffe7266b732c06e0432529f99600a413644fe` (same method as `src/models/p4fg.py:90-91`, applied to `amendment`). `pre_registered` of `configs/model_p4h.yaml` is unchanged (`c991d867…`). The P4H jobs refuse to run if the amendment hash changes.
