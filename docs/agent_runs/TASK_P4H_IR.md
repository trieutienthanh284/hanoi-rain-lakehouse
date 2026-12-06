# TASK P4H-IR — shared-IR-source audit of the H4 result (REPORT ONLY)

Version 2, written 2026-12-07 (Session 5) BEFORE any stratified metric was computed. Decisions by the user on
2026-12-07: run locally under the RSS gate (Q1 = A); this file is hashed and published before the run (Q2 = A);
three strata MW / IR / MORPH with a pre-set fallback (Q3 = A).
Version 1 (sha256 a91510551c6e…, never published) was corrected after the read-only feasibility check of block IR-1
(reports/p4h_ir/ir1/feasibility.md): D1 mirror paths, D2 RSS-gate API, D3 the metric functions H4 actually used.
No metric had been computed when v1 was replaced; the strata, thresholds and interpretation rule are unchanged.

## 0. Why, and what this task is NOT
- H4 (run `p4h` c1858f5d8e56) selected `model_p4h = Model 1-B + H-ab` by the pre-registered rule
  (configs/model_p4h.yaml, sha256 c991d867…, public 2d70f940; amendment 1 c19a0d40…, public daf186a7).
- The labels are IMERG V07 (Final for the eval role). IMERG fills half hours without a passive-microwave (PMW)
  overpass with morphed PMW and geostationary-IR information; model_p4h uses geostationary IR (Himawari-9).
  Part of the H4 gain may therefore come from a shared IR source rather than independent skill.
- This task QUANTIFIES that by stratifying the existing H4 out-of-fold (OOF) predictions by the IMERG source fields
  of each label. It is REPORT ONLY: no fit, no refit, no change of model, cut, calibration, feature, selection rule,
  REPLAY package or official model. It does not open a new model round (guardrail of 2026-11-29 respected).
- Never describe the result as flood prediction; the truth is IMERG (satellite estimate), not gauges.

## 1. Inputs (all read-only, all local; no network)
- H4 local mirror (verified in IR-1): reports/p4h/cloud/p4h/c1858f5d8e56/files/reports/p4h_model/ with
  base/s{2024,2025}_lead{0,30,60}.parquet, oof/fit-*.parquet, fit/fit-*.json (specs b15x500 and sb, 2 folds x
  3 leads x thresholds 0.5/2.5/7.6), compare/comparison_table.csv, compare/selection.json,
  compare/selection_chain.json (model_p4h_specs = {"2024": "sb", "2025": "sb"}).
- v1 (B) fold predictions (verified in IR-1): reports/p4fg/cloud/b78c32e05627/files/reports/p4fg/{fit,oof}/
  fit-v1b-s<fold>-lead<L>-thr<t>.{json,parquet} (18 + 18 files; H4 code `p4h_model.stage_v1b` stages them from the
  P4FG source run). If any needed file is missing locally: STOP (no download).
- IMERG regional Bronze: data/bronze_regional/imerg_final/ daily HDF5 (48 half hours, arrays (48, 28, 30),
  DimensionNames 'time,lon,lat'), datasets `Grid/precipitation`, `Grid/Intermediate/MWprecipSource`,
  `Grid/Intermediate/IRinfluence` (names verified by the probe of 2026-12-07, reports/p4h_ir/probe/fields.txt).
- 47 city pixels: reports/p4h/h1_pixels.json (same set as is_city_pixel, D05).

## 2. Definitions (fixed before the run)
### 2.1 Rows
- Exactly the rows H4 used for its comparison table: `src.models.p4fg_gates.pooled(ctx, specs, L, thr)` called
  INSIDE `src.models.p4h_model.patched()` (otherwise p4fg_gates.OUT = reports/p4fg and the B0 files of the P4FG run
  would be read instead of the H4 ones), with the default roles=("eval",) for folds 2024 and 2025, leads 0/30/60, thresholds 2.5 (primary) and 7.6 (heavy, nested
  in the same model's 2.5 alarm as in H4). Model specs: v1B = "v1b"; Model 1-B = B0 "b15x500"; model_p4h = the
  per-fold specs in compare/selection_chain.json `model_p4h_specs` (cite them); persistence = column `pers` of the
  v1B pooled frame, alarm `pers >= thr` (exactly as `p4h_model.gate_cmp`).
- y, p_cal, yhat (fold Platt + fold cut), day (local day used as bootstrap block) are taken from `pooled` unchanged.
  No cut is re-optimised per stratum.
- Role "secondary" (IMERG Late labels, 2025-10) is excluded from every verdict; it may be reported descriptively.

### 2.2 Label half hour and source fields
- For each (pixel_id, t0, lead) the label is the IMERG half hour that produced `label_rate_mm_h` in base. Derive
  that window from the code that built base (cite file:line), map pixel_id to the (lon, lat) index of the Bronze
  crop from the repo's crop/Silver code (cite file:line).
- Alignment check (mandatory, before any metric): Grid/precipitation of the mapped Bronze cell and window must equal
  label_rate_mm_h within 1e-3 mm/h on >= 99.9 % of eval rows of every (fold, lead) and on 100 % of rows with
  label_rate_mm_h >= 2.5. Otherwise STOP and report the mismatches (no tuning of the mapping beyond fixing a
  documented index/offset error, which must then be re-checked).
- Source fields are read from the SAME product as the label (imerg_final for eval rows) at the mapped cell/window.

### 2.3 Strata (per row, from the label half hour)
- MW: MWprecipSource != 0 (a PMW observation in that half hour; code 0 = "no observation", IMERG V07 Technical
  Documentation).
- IR: MWprecipSource == 0 and IRinfluence >= 50 (IRinfluence = aggregate influence of IR precipitation on the
  multi-satellite estimate, percent).
- MORPH: all other rows (MWprecipSource == 0 and IRinfluence < 50).
- Fill values (-9999) in either field: row goes to stratum MISSING, reported, excluded from verdicts.
- Fallback (pre-set): if the IR stratum has fewer than 100 positives at 2.5 at ANY lead (pooled over both folds),
  the verdict uses IR' = (MWprecipSource == 0 and IRinfluence > 0) and MORPH' = (MWprecipSource == 0 and
  IRinfluence == 0) for ALL cells; both definitions are reported. The fallback is decided only from positive counts,
  before any skill metric of the strata is looked at (the script must compute and log the counts first).

### 2.4 Metrics (same code as H4 `p4h_model.gate_cmp`)
- H4 evaluation settings (verified in IR-1 from the mirror): bootstrap block local_day, resamples 1000,
  ci_level 0.90, seed 42; reliability_bins 10.
- Per stratum S in {ALL, MW, IR, MORPH, MISSING} (and IR', MORPH' if used), threshold, lead:
  - models v1B, Model 1-B, model_p4h: `src.models.p4e.metric_ci(ctx, j_S, thr)` on the subset rows j_S (CSI, POD,
    FAR, bias, logloss_cal, bss_cal, ece_cal, csi_lo, csi_hi, n, base_rate), plus positives = j_S["y"].sum();
  - persistence: `metrics.scores(**metrics.contingency(y, pers >= thr))` on the v1B subset, as in gate_cmp.
- Paired difference D = CSI(model_p4h) − CSI(Model 1-B) per stratum with its CI from
  `src.models.p4e.paired(ctx, j_S(model_p4h), j_S(Model 1-B), thr)` (keys csi_diff, csi_lo, csi_hi; day-block
  paired bootstrap at ci_level 0.90). The two subsets contain the same (pixel_id, t0) rows (assert). Also report
  (not for verdicts) model_p4h − v1B and the paired log-loss difference.
- Parity first (mandatory): on ALL (no stratification), using exactly the gate_cmp calls (p4e.metric_ci,
  p4e.paired, persistence scores), the script must reproduce every column of compare/comparison_table.csv for the
  rows v1B, Model1-B, the model_p4h row (is_model_p4h == True, = H-b / sb) and persistence, for both thresholds and
  all leads, |diff| <= 1e-9 (strings/booleans equal). Any mismatch: STOP, no stratified output.

## 3. Interpretation rule (fixed before the run)
For each cell (threshold, lead), with D_MW, D_IR the paired CSI differences (model_p4h − Model 1-B) in strata MW
and IR (or IR' if the fallback applies), CI = the paired-bootstrap CI at the H4 ci_level, r = D_MW / D_IR:
1. INCONCLUSIVE if the MW or the IR stratum has < 100 positives at that threshold and lead, or if the CI of D_IR
   contains 0 (or lies below 0).
2. otherwise MAINLY_REAL if CI_low(D_MW) > 0 and r >= 0.5;
3. otherwise MIXED if CI_low(D_MW) > 0 and r < 0.5;
4. otherwise MAINLY_SHARED_SOURCE (CI of D_MW contains 0 or lies below 0, while CI_low(D_IR) > 0).
- Headline verdict for the thesis: the label that occurs in >= 2 of the 3 leads at threshold 2.5; if no label occurs
  twice, the headline is MIXED_ACROSS_LEADS. Threshold 7.6 gives a secondary verdict by the same rule.
- Report-only (never part of a verdict): MORPH stratum, MISSING, v1B and persistence per stratum, POD/FAR/bias,
  base rates, the secondary role, a crosstab MWprecipSource x IRinfluence bins.
- Pre-written thesis sentence per headline (to be used verbatim, numbers filled in):
  - MAINLY_REAL: "Trên các nửa giờ có quan sát vi sóng trực tiếp, mức cải thiện CSI của model_p4h so với Model 1-B
    vẫn dương và ít nhất bằng một nửa mức ở tầng hồng ngoại chi phối; phần lớn cải thiện không do chung nguồn IR."
  - MIXED: "Cải thiện vẫn có ở tầng vi sóng nhưng nhỏ hơn một nửa tầng hồng ngoại; một phần đáng kể cải thiện đo
    trên nhãn IMERG có thể do chung nguồn IR."
  - MAINLY_SHARED_SOURCE: "Ở tầng vi sóng không còn cải thiện có ý nghĩa; cải thiện đo trên nhãn IMERG chủ yếu có
    thể do chung nguồn IR và không được coi là kỹ năng độc lập."
  - INCONCLUSIVE / MIXED_ACROSS_LEADS: "Dữ liệu không đủ để tách phần chung nguồn IR; cải thiện chỉ được trình bày
    là đo trên nhãn IMERG."
- Whatever the verdict: no model, rule or package changes; v1 stays official until the 2026 evaluation
  (configs/eval_2026_p4h_preregistered.yaml, D215 unchanged).

## 4. Execution
- Local, one agent, RSS gate 0.4 GB via src/models/rss_gate.py (`RssGate(0.4)` context and `check(where)` after
  each frame), one (threshold, lead) pooled frame at a time; Bronze read one day at a time and reduced to (pixel_id, window) -> (precip, MWprecipSource,
  IRinfluence) for the 47 city pixels.
- Code: a script under reports/p4h_ir/ (no change to src/, tests/, configs/), importing the H4 functions above.
  An offline store serves the keys pooled/base_rows/fold_pred read from the two local mirrors (H4 and P4FG v1b);
  any put, network or R2 call, or unknown key must raise -> STOP if hit.
- Synthetic self-test of the stratification/merge logic before real data (script --selftest).
- Order: selftest -> alignment check -> parity -> positive counts and fallback decision (logged) -> stratified
  metrics -> verdicts. Each gate failing = STOP with a report.
- Outputs: reports/p4h_ir/{alignment.json, parity.csv, strata_counts.csv, fallback.json, strata_metrics.csv,
  paired_diffs.csv, verdicts.json, crosstab.csv, REPORT_P4H_IR.md}; run log with peak RSS.

## 5. Stop point
Hub + user review REPORT_P4H_IR.md. The result decides only how P4H is written in the thesis and the lecturer
document.
