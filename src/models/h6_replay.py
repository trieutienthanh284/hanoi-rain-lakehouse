"""P4H H6 — full-season REPLAY package pkg=2026-12 (schema "replay-v2"), jobs h6_smoke / h6 / h6_publish (driver:
src/models/h6_job.py). TASK P4H H6 (CLAUDE.md §8 "Approved for P4H H6 code (user, 2026-12-05)", DECISIONS D261).

Not a flood model: short-range rain nowcasting for the web demo; labels / observed rain are IMERG (satellite estimate),
not rain gauges. v1 stays the official model. Icons are a "rain-accumulation indicator" (never "flood forecast" / "flood
probability"). REPLAY is a replay of past data, never live serving.

Package (superset of the pkg=2026-11b columns; pkg=2026-11 and pkg=2026-11b stay read-only forever):
  season/date=YYYY-MM-DD/replay.parquet   every half hour of the UTC day, 2025-05-01..2025-10-31, 137 pixels (47 city +
                                          90 display ring = ring_near_mask, Chebyshev <= 2), frames F0 / F30 / F60 as
                                          columns -> 48 x 137 = 6 576 rows per day
  events/yagi/replay.parquet              Yagi, local days 2024-09-06..08 (144 x 137 rows), as pkg=2026-11b
  events/index.json                       the 2025 events of pkg=2026-11b (wet0930, wettest3, matmo) -> season dates
  _manifest.json, column_dictionary.json, invariants.json

Model columns, keys v1 / m1b / p4h (+ m2 = alias of m1b, because P4FG Model 2 = Model 1-B and pkg=2026-11b called it
m2): p_<m>_<thr>_F<L> (evaluated scale), p_raw_<m>_<thr>_F<L> (raw LightGBM; v1: = p, its serving scale is raw),
alarm_<m>_<thr>_F<L> (own pre-fixed cut; 7.6 nested in the 2.5 alarm), rain_class_<m>_F<L>, reason_<m>_F<L> (empty iff
the frame has a value), source_<m>, prob_scale_<m>, oos_<m>. Sources (SOURCES): no value may come from a model that saw
the row's month in training (TRAIN check, asserted on every row).
  v1   2025-05..09 P4B test, 2025-10 P4B secondary (IMERG Late labels), Yagi P4B OOF cv-B24 (calendar-month blocks)
  m1b  2025-05..09 LOSO fold-2025 OOF of p4fg b78c32e05627 (platt_fold); 2025-10 final fit 0d1494a0c6bd (platt_final);
       Yagi fold-2024 OOF
  p4h  2025-05..09 LOSO fold-2025 OOF of p4h c1858f5d8e56 spec sb (= hab, platt_fold); 2025-10-01..11 final fit
       d06c50445fa9 (platt_final); 2025-10-12..31 EMPTY, reason "himawari_outage" (configs/model_p4h.yaml
       pre_registered.outage); Yagi fold-2024 OOF
Reused unchanged from src/models/p4fg_replay.py: model_preds, v1_preds, final_preds, slot_mm_gc, slot_mm_imerg,
icon_columns, nest_heavy, rain_class, alarm_col, heavy_nesting_violations, assert_heavy_nested, PROB_SCALES,
ICON_WINDOWS, fi_hash. p4fg_replay.py, p4fg*.py, p4h_*.py and cloud_train.py are NOT modified (earlier run ids unchanged).
build_replay itself is not reusable (local event days, one constant plan per event): base_frame / build_frame below
follow it line by line for the shared columns and are checked against pkg=2026-11b on every overlapping row (parity).

Units (stage): 0 src (read-only checks of every source on R2 -> reports/h6/sources.json); 1 one unit per month (h6) or
per day (h6_smoke) + yagi; 2 pkg (re-download every partition, sha256 + invariants again, manifest). The driver writes
PKG_READY.json only after pkg; h6_publish copies to the serving prefix only with PKG_READY.json AND PKG_APPROVED.json.
"""
from __future__ import annotations

import hashlib
import io
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.models import p4b as PB
from src.models import p4d as PD
from src.models import p4fg as FG
from src.models import p4fg_replay as RP
from src.models import p4h_final as PF
from src.models import p4h_model as PM

CODE_ROOT = Path(__file__).resolve().parents[2]
NOT_FLOOD = PM.NOT_FLOOD
LAKE = "lake/v1/"
OUT = "reports/h6"
STAGING = f"{OUT}/staging"
PACKAGE = "pkg=2026-12"
SCHEMA = "replay-v2"
SERVING_PREFIX = f"{LAKE}serving/replay/{PACKAGE}/"
PREV_PACKAGE = "pkg=2026-11b"
PREV_PREFIX = f"{LAKE}serving/replay/{PREV_PACKAGE}/"
READ_ONLY_PACKAGES = ("pkg=2026-11", "pkg=2026-11b")
H6_CODE = ["src/models/h6_replay.py", "src/models/h6_job.py", "configs/flood_indicator.yaml"]
CODE_FILES = list(dict.fromkeys(PF.CODE_FILES + H6_CODE))

# ---- fixed identities (inventory reports/p4h/h6_inventory.json, DECISIONS D261) -----------------------------------
RUNS = {"p4b": ("p4b", "c0df12477947"), "p4fg": ("p4fg", "b78c32e05627"), "p4fg_final": ("p4fg_final", "0d1494a0c6bd"),
        "p4h": ("p4h", "c1858f5d8e56"), "p4h_final": ("p4h_final", "d06c50445fa9")}
SEASON = ("2025-05-01", "2025-10-31")
FINAL_FROM = "2025-10-01"
OUTAGE = ("2025-10-12", "2025-10-31")                 # configs/model_p4h.yaml pre_registered.outage.period (UTC days)
YAGI_LOCAL = ("2024-09-06", "2024-09-08")             # configs/model_p4fg.yaml pre_registered.replay.yagi
SMOKE_DAYS_UTC = ("2025-07-15", "2025-09-30", "2025-10-08", "2025-10-20")
SMOKE_YAGI_LOCAL = ("2024-09-07",)
N_CITY, N_RING = 47, 90
MODELS = ("v1", "m1b", "p4h")
ALIAS = {"m2": "m1b"}
LOCAL_TZ = PD.LOCAL_TZ
FINAL_MODEL_SHA = {                                    # model.txt sha256 of the installed, fetch_run-verified final fits
    ("model1b", 0, "0p5"): "9979dab79b225f43232cea4a31b84a056542d30af66347cda2c98def0a035a0b",
    ("model1b", 0, "2p5"): "55508f4382cb8c14046198b9af796c7d4663048a1697b379de52a6cb1c6e4798",
    ("model1b", 0, "7p6"): "7a2e16df462225697a3ac1bda59fbc27689f7ee93dbdbdff60b2318bfa9609ee",
    ("model1b", 30, "0p5"): "28b487787097b83eaf146f867ed5cb0acd00cccf96a5fde8a8aaefd2af1a68e2",
    ("model1b", 30, "2p5"): "af1b16d8186ed208d3f53711f4ee0749541a4f2baa79d0590ab05f7d9ff5c00f",
    ("model1b", 30, "7p6"): "11f0cec25fc53d8e63cef0f74a8bb823bb75de56e94435c6023eb8af087cddd8",
    ("model1b", 60, "0p5"): "e5730e137565f4aee1ce02b04653b2188d54d73d95e86a17a0135e3038f99f75",
    ("model1b", 60, "2p5"): "ecbbe82c633bdb811e6de1bb897f168cd05b7bda263ff917b09b0905fd3adf83",
    ("model1b", 60, "7p6"): "c138848e367ef0b3b99205f5d22141b37d991990f15a1436e9d5e140f21a3199",
    ("model_p4h", 0, "0p5"): "77e1c1bf5a1da01e7c693ca9f314c7499f0e8b450da7bbc4a132383ede6e2405",
    ("model_p4h", 0, "2p5"): "c829524581e60ea8bf217d299a518295e79ebc82891eb92189db23bcad231890",
    ("model_p4h", 0, "7p6"): "bc0df2fee315c8831bf5e7ac2082922834ec77b53a2c979ef694ffe4f39b9577",
    ("model_p4h", 30, "0p5"): "f313c1703ee23c35f2d6278e6d9475ecb4a4ffc1c33376ac5f69d4ee90e00879",
    ("model_p4h", 30, "2p5"): "eb8bf2236e8e2d5ffb7d6a6fc1b03739bc2bfd17140fb0a0f829eef941080ecd",
    ("model_p4h", 30, "7p6"): "427135eb1328e7ef7f450b7f18145460cdf505d9c66c4f8c1ad2a23252b63c71",
    ("model_p4h", 60, "0p5"): "e9c2abc57aa2afb36aa9873af4e1434e3936bc3147b88fa9dd93d88db9945668",
    ("model_p4h", 60, "2p5"): "53121395b4a78b1ecdd56aa49d63a1ca1e521677479d101577ede1c88844d986",
    ("model_p4h", 60, "7p6"): "4ca3fbb84eeb50eb070b6d275da24a1b7344690f79de5256c4c739f0f4671aed",
}
# pkg=2026-11b column list (its _manifest.json column_dictionary, mirror reports/p4fg_final/cloud/0d1494a0c6bd)
PKG11B_COLUMNS = [
    "t0_utc", "t0_local", "pixel_id", "lat", "lon", "is_city", "gsmap_gc_mmh", "gsmap_age_min", "label_mmh",
    "label_product",
    *[c for L in (0, 30, 60) for c in (f"p_v1_0p5_F{L}", f"p_v1_2p5_F{L}", f"p_v1_7p6_F{L}", f"alarm_v1_0p5_F{L}",
                                       f"alarm_v1_2p5_F{L}", f"alarm_v1_7p6_F{L}", f"rain_class_v1_F{L}")],
    "oos_v1",
    *[c for L in (0, 30, 60) for c in (f"p_m2_0p5_F{L}", f"p_raw_m2_0p5_F{L}", f"p_m2_2p5_F{L}", f"p_raw_m2_2p5_F{L}",
                                       f"p_m2_7p6_F{L}", f"p_raw_m2_7p6_F{L}", f"alarm_m2_0p5_F{L}",
                                       f"alarm_m2_2p5_F{L}", f"alarm_m2_7p6_F{L}", f"rain_class_m2_F{L}",
                                       f"display_heavy_F{L}")],
    "oos_m2", "display_rule", "a6h_mm", "a24h_mm", "icon", "icon_product", "a6h_mm_hindsight", "a24h_mm_hindsight",
    "icon_hindsight", "icon_product_hindsight", "event"]
PREV_EVENTS = ("yagi", "wet0930", "wettest3", "matmo")
# documented gaps (inventory): a source may lack a frame at a few t0 at the edge of its data (fold OOF: <= 4 t0 per
# frame over the whole season; Gold 2025-10: 1-3 t0). A missing value with reason no_source_row is allowed for at most
# GAP_MAX_T0_PART t0 per partition and GAP_MAX_T0_SEASON t0 per model and frame over the package (x pixels); a source
# that is missing entirely therefore fails the invariants instead of passing as reasons.
GAP_MAX_T0_PART = 4
GAP_MAX_T0_SEASON = 8


def months(a: str, b: str) -> list[str]:
    return [p.strftime("%Y-%m") for p in pd.period_range(pd.Timestamp(a), pd.Timestamp(b), freq="M")]


V1_TRAIN = months("2023-05", "2023-10") + months("2024-05", "2024-10")   # MODEL_CARD v1 (superset: set A + set B)
FOLD2025_TRAIN = months("2024-05", "2024-10")                            # LOSO fold 2025 trains on season 2024
FOLD2024_TRAIN = months("2025-05", "2025-09")                            # LOSO fold 2024 trains on 2025 Final months
FINAL_MONTHS = list(PF.FINAL_MONTHS)                                     # 2024-05..10 + 2025-05..09 (never 2025-10)
SOURCES = {
    "v1:test": {"model": "v1", "run": "p4b", "kind": "test", "scale": "v1_serving_raw", "train": V1_TRAIN,
                "valid": months("2025-05", "2025-09"),
                "why": "P4B test 2025 (v1 trained on 2023-2024; set B 2024-05..10)"},
    "v1:secondary": {"model": "v1", "run": "p4b", "kind": "secondary", "scale": "v1_serving_raw", "train": V1_TRAIN,
                     "valid": ["2025-10"], "why": "P4B secondary check 2025-10 (IMERG Late labels; v1 trained on "
                                                  "2023-2024)"},
    "v1:oof2024": {"model": "v1", "run": "p4b", "kind": "oof2024", "scale": "v1_serving_raw",
                   "train": "v1_month_blocked", "valid": months("2024-05", "2024-10"),
                   "why": "P4B OOF cv-B24 (one fold per calendar month, 1-day buffer); not fully independent "
                          "(MODEL_CARD v1 §6.8)"},
    "m1b:fold2025": {"model": "m1b", "run": "p4fg", "fold": 2025, "spec": FG.B0, "scale": "platt_fold",
                     "train": FOLD2025_TRAIN, "valid": months("2025-05", "2025-10"),
                     "why": "LOSO fold 2025 OOF of p4fg b78c32e05627 (trained 2024-05..10)"},
    "m1b:fold2024": {"model": "m1b", "run": "p4fg", "fold": 2024, "spec": FG.B0, "scale": "platt_fold",
                     "train": FOLD2024_TRAIN, "valid": months("2024-05", "2024-10"),
                     "why": "LOSO fold 2024 OOF of p4fg b78c32e05627 (trained 2025-05..09)"},
    "m1b:final": {"model": "m1b", "run": "p4fg_final", "model_dir": "model1b", "scale": "platt_final",
                  "train": FINAL_MONTHS, "valid": ["2025-10"],
                  "why": "final fit p4fg_final 0d1494a0c6bd; 2025-10 is not one of its training months"},
    "p4h:fold2025": {"model": "p4h", "run": "p4h", "fold": 2025, "spec": "sb", "scale": "platt_fold",
                     "train": FOLD2025_TRAIN, "valid": months("2025-05", "2025-10"),
                     "why": "LOSO fold 2025 OOF of p4h c1858f5d8e56 spec sb (= hab, Model1-B+H-ab; trained 2024-05..10)"},
    "p4h:fold2024": {"model": "p4h", "run": "p4h", "fold": 2024, "spec": "sb", "scale": "platt_fold",
                     "train": FOLD2024_TRAIN, "valid": months("2024-05", "2024-10"),
                     "why": "LOSO fold 2024 OOF of p4h c1858f5d8e56 spec sb (= hab; trained 2025-05..09)"},
    "p4h:final": {"model": "p4h", "run": "p4h_final", "model_dir": "model_p4h", "scale": "platt_final",
                  "train": FINAL_MONTHS, "valid": ["2025-10"],
                  "why": "final fit p4h_final d06c50445fa9; 2025-10 is not one of its training months"},
}
REASONS = {
    "himawari_outage": "Himawari-9 missing from the NOAA bucket (2025-10-11 15:40 UTC .. 2025-11-25): P4H column empty "
                       "on the UTC days 2025-10-12..31 (configs/model_p4h.yaml pre_registered.outage)",
    "v1_city_only": "v1 predicted the 47 city pixels only (P4B); ring rows have no v1 value",
    "no_source_row": "the source run holds no prediction for this pixel / t0 / frame (e.g. the frame target falls "
                     "outside the source's data range)",
    "no_source": "no source assigned to this row",
}
WEB_TEXT = {"never": ["flood forecast", "flood probability", "dự báo ngập", "xác suất ngập"],
            "icons": "rain-accumulation indicator (chỉ báo tích luỹ mưa)",
            "probabilities": "rain-rate exceedance probability of a nowcast model (not a flood probability)"}


def train_months(src: str, row_month: str) -> set[str]:
    """Months the model behind `src` saw in training, for a row of `row_month` (v1 OOF cv-B24: one model per held-out
    calendar month, trained on the other months)."""
    t = SOURCES[src]["train"]
    if t == "v1_month_blocked":
        return set(V1_TRAIN) - {row_month}
    return set(t)


def in_sample_rows(src: np.ndarray, row_month: np.ndarray, present: np.ndarray) -> int:
    """Rows with a value whose month is a training month of its source, or a source used outside its valid months."""
    bad = 0
    for s in sorted(set(src[present].tolist()) - {""}):
        sel = present & (src == s)
        for mo in sorted(set(row_month[sel].tolist())):
            k = int((sel & (row_month == mo)).sum())
            if mo in train_months(s, mo) or mo not in SOURCES[s]["valid"]:
                bad += k
    return bad


def assert_no_in_sample() -> None:
    """Static check of the source map: every valid month of every source is outside its training months."""
    bad = [(s, m) for s, d in SOURCES.items() for m in d["valid"] if m in train_months(s, m)]
    if bad:
        raise RuntimeError(f"in-sample source months (STOP): {bad}")


def source_keys(model: str, dates: np.ndarray, event: str) -> np.ndarray:
    """Per-row source key from the UTC date of t0 ('' = no value by rule)."""
    d = np.asarray(dates).astype(str)
    if event == "yagi":
        return np.full(len(d), {"v1": "v1:oof2024", "m1b": "m1b:fold2024", "p4h": "p4h:fold2024"}[model], object)
    if ((d < SEASON[0]) | (d > SEASON[1])).any():
        raise ValueError("season rows outside 2025-05-01..2025-10-31")
    oct_ = d >= FINAL_FROM
    if model == "v1":
        return np.where(oct_, "v1:secondary", "v1:test").astype(object)
    if model == "m1b":
        return np.where(oct_, "m1b:final", "m1b:fold2025").astype(object)
    out = np.where(oct_, "p4h:final", "p4h:fold2025").astype(object)
    out[outage_mask(d)] = ""
    return out


def outage_mask(dates: np.ndarray) -> np.ndarray:
    d = np.asarray(dates).astype(str)
    return (d >= OUTAGE[0]) & (d <= OUTAGE[1])


def missing_reason(model: str, src: np.ndarray, is_city: np.ndarray, out_mask: np.ndarray) -> np.ndarray:
    r = np.full(len(src), "no_source_row", dtype=object)
    r[np.asarray(src).astype(str) == ""] = "no_source"
    if model == "v1":
        r[~np.asarray(is_city, bool)] = "v1_city_only"
    if model == "p4h":
        r[np.asarray(out_mask, bool)] = "himawari_outage"
    return r


def kstr(t: float) -> str:
    return FG.kstr(t)


def code_sha(files=None) -> str:
    h = hashlib.sha256()
    for f in files or CODE_FILES:
        h.update((CODE_ROOT / f).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def season_days() -> list[str]:
    return [str(d.date()) for d in pd.date_range(*SEASON, freq="D")]


def utc_day_t0(day: str) -> pd.DatetimeIndex:
    return pd.date_range(pd.Timestamp(day, tz="UTC"), periods=48, freq="30min")


def local_days_t0(days_local) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(np.concatenate([pd.date_range(pd.Timestamp(d, tz=LOCAL_TZ), periods=48, freq="30min")
                                            .tz_convert("UTC").values for d in sorted(days_local)]), tz="UTC")


def hindsight_product(day_utc: str) -> str:
    return "imerg_late" if day_utc >= FINAL_FROM else "imerg_final"


def day_rel(day: str) -> str:
    return f"{STAGING}/season/date={day}/replay.parquet"


def yagi_rel() -> str:
    return f"{STAGING}/events/yagi/replay.parquet"


# ============================================================================ model block (pure)
def model_block(base: pd.DataFrame, m: str, src: np.ndarray, get, leads, thrs, pt: float, hv: float,
                out_mask: np.ndarray) -> dict:
    """Columns of model `m`. base: pixel_id (int64), t0 (datetime64[ns, UTC]), is_city (bool); src: per-row source key;
    get(src, L, thr) -> DataFrame(pixel_id, t0, p, p_raw, alarm) or None. Alarms of missing values are False; the 7.6
    alarm is nested in the 2.5 alarm of the same model and row (RP.nest_heavy); rain_class = RP.rain_class."""
    n = len(base)
    key = base[["pixel_id", "t0"]].reset_index(drop=True)
    src = np.asarray(src, dtype=object)
    cols, anyp = {}, np.zeros(n, bool)
    why = missing_reason(m, src, base["is_city"].to_numpy(bool), out_mask)
    for L in leads:
        al, pres = {}, np.ones(n, bool)
        for t in thrs:
            p, pr, a = np.full(n, np.nan), np.full(n, np.nan), np.zeros(n, bool)
            for s in sorted(set(src.tolist()) - {""}):
                q = get(s, L, t)
                if q is None:
                    continue
                idx = np.flatnonzero(src == s)
                j = key.iloc[idx].merge(q[["pixel_id", "t0", "p", "p_raw", "alarm"]], on=["pixel_id", "t0"],
                                        how="left", validate="many_to_one")
                p[idx] = j["p"].to_numpy("float64")
                pr[idx] = j["p_raw"].to_numpy("float64")
                a[idx] = j["alarm"].astype("boolean").fillna(False).to_numpy(bool)
            a &= ~np.isnan(p)
            ok = ~np.isnan(p)
            pres &= ok
            anyp |= ok
            cols[f"p_{m}_{kstr(t)}_F{L}"] = p.astype("float32")
            cols[f"p_raw_{m}_{kstr(t)}_F{L}"] = pr.astype("float32")
            al[t] = a
        if pt in al and hv in al:
            al[hv] = RP.nest_heavy(al[hv], al[pt])
        for t, a in al.items():
            cols[RP.alarm_col(m, t, L)] = a
        cols[f"rain_class_{m}_F{L}"] = RP.rain_class(al.get(0.5), al[pt], al[hv])
        cols[f"reason_{m}_F{L}"] = np.where(pres, "", why).astype(object)
    eff = np.where(anyp, src, "").astype(object)
    cols[f"source_{m}"] = eff
    cols[f"prob_scale_{m}"] = np.array([SOURCES[s]["scale"] if s else "" for s in eff], dtype=object)
    cols[f"oos_{m}"] = eff != ""
    return cols


def alias_block(cols: dict, leads, thrs, union: bool, pv_by_lead: dict | None, hv: float) -> dict:
    """m2 = m1b under the pkg=2026-11b names (+ display_heavy_F<L>: model-only unless union was adopted, P4G.4)."""
    out = {}
    for L in leads:
        for t in thrs:
            out[f"p_m2_{kstr(t)}_F{L}"] = cols[f"p_m1b_{kstr(t)}_F{L}"]
            out[f"p_raw_m2_{kstr(t)}_F{L}"] = cols[f"p_raw_m1b_{kstr(t)}_F{L}"]
            out[RP.alarm_col("m2", t, L)] = cols[RP.alarm_col("m1b", t, L)]
        out[f"rain_class_m2_F{L}"] = cols[f"rain_class_m1b_F{L}"]
        heavy_al = cols[RP.alarm_col("m1b", hv, L)]
        if union and L in (30, 60):
            heavy_al = heavy_al | (np.nan_to_num(pv_by_lead[L], nan=-1.0) >= hv)
        out[f"display_heavy_F{L}"] = heavy_al
    out["oos_m2"] = cols["oos_m1b"]
    return out


# ============================================================================ loaders (cloud)
class Loaders:
    """Predictions per source key, frame and threshold, filtered to the unit window [lo, hi] and cached per unit.
    Source contexts are read-only views of the source runs (their files are fetched from lake/v1/runs/<job>/<run>/)."""

    def __init__(self, ctx, lo: pd.Timestamp, hi: pd.Timestamp):
        self.ctx, self.lo, self.hi, self.cache, self.nwp_done = ctx, lo, hi, {}, set()
        cfg, st, mi, lg = ctx.cfg, ctx.store, ctx.mirror, ctx.log
        self.cs = {"p4fg": FG.Ctx(cfg, st, *RUNS["p4fg"], mi, lg), "p4h": PM.Ctx(cfg, st, *RUNS["p4h"], mi, lg),
                   "p4fg_final": FG.Ctx(cfg, st, *RUNS["p4fg_final"], mi, lg),
                   "p4h_final": PM.Ctx(cfg, st, *RUNS["p4h_final"], mi, lg)}

    def _window(self, q: pd.DataFrame) -> pd.DataFrame:
        q = q.copy()
        q["t0"] = pd.to_datetime(q["t0"], utc=True).astype("datetime64[ns, UTC]")
        q["pixel_id"] = q["pixel_id"].astype("int64")
        return q[(q["t0"] >= self.lo) & (q["t0"] <= self.hi)].reset_index(drop=True)

    def ensure_final(self, run: str, model_dir: str, L: int, thr: float) -> None:
        """Fetch model.txt + meta.json of a final fit from its run and check the pinned sha256 (never a local copy of
        another origin)."""
        for t in sorted({thr, FG.primary(self.ctx.cfg)}):
            r = f"models/v2_candidate/{model_dir}/lead{int(L)}_thr{kstr(t)}"
            cf = self.cs[run]
            for n in ("model.txt", "meta.json"):
                if not (PB.ROOT / r / n).is_file():
                    cf.fetch_run_files(f"{r}/{n}")
            sha = hashlib.sha256((PB.ROOT / r / "model.txt").read_bytes()).hexdigest()
            if sha != FINAL_MODEL_SHA[(model_dir, int(L), kstr(t))]:
                raise RuntimeError(f"{r}/model.txt sha256 {sha[:12]} != pinned final fit (STOP)")

    def ensure_nwp(self, run: str) -> None:
        """The final-fit features include the set-B NWP columns (table_v2_nwp, read by p4e.load_frame from the local
        Gold); a fresh runner has none, so fetch them once per process from lake/v1/gold/ (read-only; size-checked
        skip of files already present). h6_smoke 91296ed38ecb failed at d-2025-10-08 without this (D262)."""
        if run not in self.nwp_done:
            self.cs[run].fetch_nwp()
            self.nwp_done.add(run)

    def get(self, src: str, L: int, thr: float) -> pd.DataFrame | None:
        k = (src, int(L), float(thr))
        if k in self.cache:
            return self.cache[k]
        d = SOURCES[src]
        if d["model"] == "v1":
            q = RP.v1_preds(self.ctx, d["kind"], L, thr)
            q["p_raw"] = q["p"]
        elif "fold" in d and d["run"] == "p4fg":
            q = RP.model_preds(self.cs["p4fg"], {d["fold"]: d["spec"]}, d["fold"], L, thr, True)
            q = None if q is None else q.rename(columns={"p_cal": "p"})
        elif "fold" in d:
            with PM.patched():
                q = RP.model_preds(self.cs["p4h"], {d["fold"]: d["spec"]}, d["fold"], L, thr, True)
            q = None if q is None else q.rename(columns={"p_cal": "p"})
        elif d["run"] == "p4fg_final":
            self.ensure_final("p4fg_final", "model1b", L, thr)
            self.ensure_nwp("p4fg_final")
            q = RP.final_preds(self.cs["p4fg_final"], "model1b", L, thr, [(2025, 10)]).rename(columns={"p_cal": "p"})
        else:
            self.ensure_final("p4h_final", "model_p4h", L, thr)
            self.ensure_nwp("p4h_final")
            with PM.patched(), PF.final_patch():
                q = RP.final_preds(self.cs["p4h_final"], "model_p4h", L, thr, [(2025, 10)])
            q = q.rename(columns={"p_cal": "p"})
        q = None if q is None else self._window(q[["pixel_id", "t0", "p", "p_raw", "alarm"]])
        self.cache[k] = q
        return q


# ============================================================================ frame builder (cloud)
def gold_month(ctx, y: int, m: int) -> pd.DataFrame:
    p = ctx.gold_local() / f"season={y}" / f"month={m:02d}" / "part.parquet"
    g = pd.read_parquet(p, columns=["pixel_id", "t0", "lead_min", "is_city", "label_rate_mm_h", "label_source"]
                        + [f"gc_k{k}" for k in range(7)], filters=[("lead_min", "==", 0)])
    g["t0"] = g["t0"].astype("datetime64[ns, UTC]")
    g["pixel_id"] = g["pixel_id"].astype("int64")
    return g


def pixel_set(g: pd.DataFrame, cfg: dict) -> tuple[np.ndarray, set]:
    """137 display pixels: 47 city + 90 ring pixels within Chebyshev 2 (FG.ring_near_mask, as build_replay)."""
    meta = g[["pixel_id", "is_city"]].drop_duplicates("pixel_id")
    near = FG.ring_near_mask(meta.assign(t0=pd.Timestamp("2000-01-01", tz="UTC")), cfg)
    city = set(meta.loc[meta["is_city"].to_numpy("float32") == 1, "pixel_id"].astype(int))
    ring = set(meta.loc[near, "pixel_id"].astype(int)) - city
    if len(city) != N_CITY or len(ring) != N_RING:
        raise RuntimeError(f"display pixels {len(city)} city + {len(ring)} ring != {N_CITY} + {N_RING} (STOP)")
    return np.array(sorted(city | ring), "int64"), city


def build_frame(ctx, t0s: pd.DatetimeIndex, hind: str, loaders, event: str, gcache: dict) -> pd.DataFrame:
    """One row per (t0, display pixel), t0-major as build_replay; shared columns computed as build_replay."""
    from src.gold import features as F
    from src.models import data as D
    cfg = ctx.cfg
    t0s = pd.DatetimeIndex(t0s).astype("datetime64[ns, UTC]")
    yms = sorted({(t.year, t.month) for t in t0s})
    with FG.env():
        ctx.fetch_gold()
    if any(ym not in gcache for ym in yms):
        keep = {ym: gcache[ym] for ym in yms if ym in gcache}
        gcache.clear()
        gcache.update(keep)
        for ym in yms:
            if ym not in gcache:
                gcache[ym] = gold_month(ctx, *ym)
    gall = pd.concat([gcache[ym] for ym in yms], ignore_index=True)
    pix, city = pixel_set(gall, cfg)
    g = gall[gall["t0"].isin(t0s) & gall["pixel_id"].isin(pix)]
    grid = pd.DataFrame({"t0": pd.DatetimeIndex(np.repeat(t0s.tz_convert(None).values, len(pix))).tz_localize("UTC"),
                         "pixel_id": np.tile(pix, len(t0s))})
    grid["t0"] = grid["t0"].astype("datetime64[ns, UTC]")
    j = grid.merge(g.drop(columns=["lead_min", "is_city"]), on=["t0", "pixel_id"], how="left", validate="one_to_one")
    lat, lon = F.Grid().latlon(j["pixel_id"].to_numpy("int64"))
    gcols = [f"gc_k{k}" for k in range(7)]
    arr = np.vstack([j[c].to_numpy("float64") for c in gcols])
    kfirst = np.argmax(~np.isnan(arr), axis=0).astype("float64")
    kfirst[~(~np.isnan(arr)).any(0)] = np.nan
    issue = int(cfg["frames"]["issue_offset_min"])
    is_city = j["pixel_id"].isin(city).to_numpy()
    lab = j["label_source"].astype(object).where(j["label_source"].notna(), "").astype(str).to_numpy()
    out = {"t0_utc": j["t0"].reset_index(drop=True),
           "t0_local": j["t0"].dt.tz_convert(LOCAL_TZ).dt.strftime("%Y-%m-%d %H:%M").to_numpy(),
           "pixel_id": j["pixel_id"].to_numpy("int64"), "lat": lat.astype("float32"), "lon": lon.astype("float32"),
           "is_city": is_city, "gsmap_gc_mmh": D.asof_latest(j).astype("float32"),
           "gsmap_age_min": (issue + 30.0 * kfirst).astype("float32"),
           "label_mmh": j["label_rate_mm_h"].to_numpy("float32"), "label_product": lab}
    base = pd.DataFrame({"pixel_id": out["pixel_id"], "t0": j["t0"].to_numpy(), "is_city": is_city})
    base["t0"] = pd.to_datetime(base["t0"], utc=True).astype("datetime64[ns, UTC]")
    dates = j["t0"].dt.strftime("%Y-%m-%d").to_numpy()
    om = outage_mask(dates) if event != "yagi" else np.zeros(len(j), bool)
    leads, thrs = FG.leads(cfg), FG.thresholds(cfg)
    pt, hv = FG.primary(cfg), FG.heavy(cfg)
    mc = {}
    for m in MODELS:
        mc[m] = model_block(base, m, source_keys(m, dates, event), loaders.get, leads, thrs, pt, hv, om)
    union = bool(loaders.ctx.h6_union)
    pv = {L: (D.asof_latest(j) if L in (0, 30) else D.max_avail_0_60(j)) for L in leads}
    al = alias_block(mc["m1b"], leads, thrs, union, pv, hv)
    fi = yaml.safe_load((FG.CODE_ROOT / RP.FI_CFG).read_text(encoding="utf-8"))
    days_utc = sorted({(t - pd.Timedelta(days=k)).date() for t in t0s for k in (0, 1, 2)})
    up = np.array(sorted(pix), "int64")
    gc_mm = RP.slot_mm_gc(ctx, days_utc, up)
    im_mm = RP.slot_mm_imerg(ctx, hind, days_utc, up)
    ic = RP.icon_columns(pd.Series(out["t0_utc"]).reset_index(drop=True), out["pixel_id"], gc_mm, im_mm,
                         out["gsmap_gc_mmh"], hind, fi)
    return assemble(out, mc, al, ic, event, union, leads, thrs)


def assemble(base_cols: dict, mc: dict, al: dict, icons: pd.DataFrame, event: str, union: bool, leads,
             thrs) -> pd.DataFrame:
    """Column order of a partition: the pkg=2026-11b columns in their order (v1 block, m2 alias + display_heavy, icons,
    event), then the replay-v2 additions (label_source, p_raw_v1 / reason / source / prob_scale of v1, m1b and p4h)."""
    out = dict(base_cols)
    v1 = mc["v1"]
    for L in leads:
        for t in thrs:
            out[f"p_v1_{kstr(t)}_F{L}"] = v1[f"p_v1_{kstr(t)}_F{L}"]
        for t in thrs:
            out[RP.alarm_col("v1", t, L)] = v1[RP.alarm_col("v1", t, L)]
        out[f"rain_class_v1_F{L}"] = v1[f"rain_class_v1_F{L}"]
    out["oos_v1"] = v1["oos_v1"]
    out.update(al)
    out["display_rule"] = "union(model, persistence) F30/F60 (P4G.4 adopted)" if union         else "model-only (P4G.4 not adopted)"
    df = pd.DataFrame(out).reset_index(drop=True)
    df = pd.concat([df, icons.reset_index(drop=True)], axis=1)
    df["event"] = event
    df["label_source"] = np.asarray(base_cols["label_product"], dtype=object)
    extra = {}
    for L in leads:
        for t in thrs:
            extra[f"p_raw_v1_{kstr(t)}_F{L}"] = v1[f"p_raw_v1_{kstr(t)}_F{L}"]
        extra[f"reason_v1_F{L}"] = v1[f"reason_v1_F{L}"]
    extra |= {k: v1[k] for k in ("source_v1", "prob_scale_v1")}
    for m in ("m1b", "p4h"):
        extra |= mc[m]
    df = pd.concat([df, pd.DataFrame(extra)], axis=1)
    df["t0_utc"] = pd.to_datetime(df["t0_utc"], utc=True).astype("datetime64[us, UTC]")
    return df[[c for c in PKG11B_COLUMNS] + [c for c in df.columns if c not in PKG11B_COLUMNS]]


# ============================================================================ invariants (pure)
def p_columns(df: pd.DataFrame, m: str | None = None) -> list[str]:
    ms = [m] if m else list(MODELS) + list(ALIAS)
    return [c for c in df.columns for mm in ms if c.startswith((f"p_{mm}_", f"p_raw_{mm}_"))]


def _cut_per_row(cuts: dict, src: np.ndarray, L: int, t: float) -> np.ndarray:
    m = {s: float(v.get(f"F{L}_{kstr(t)}", np.nan)) for s, v in cuts.items()}
    return pd.Series(src).map(m).to_numpy("float64")


def invariants(df: pd.DataFrame, cuts: dict, n_t0: int, leads, thrs, pt: float, hv: float,
               prev: pd.DataFrame | None = None) -> dict:
    """Every check of the task (H6 step 2) on one partition. `cuts`: {source: {"F<L>_<thr>": cut}} (sources.json).
    ok = every count 0. Alarm checks tolerate |p - cut| <= 1e-6 (p stored as float32; counted as `alarm_boundary`)."""
    res = {"rows": int(len(df)), "expected_rows": int(n_t0 * (N_CITY + N_RING))}
    bad = {}
    res["heavy_nesting_violations"] = RP.heavy_nesting_violations(df)
    keys = df[["t0_utc", "pixel_id"]]
    bad["rows_vs_expected"] = abs(len(df) - res["expected_rows"])
    bad["duplicate_keys"] = int(keys.duplicated().sum())
    pc = df.drop_duplicates("pixel_id")
    bad["city_pixels"] = abs(int(pc["is_city"].sum()) - N_CITY)
    bad["ring_pixels"] = abs(int((~pc["is_city"]).sum()) - N_RING)
    bad["missing_11b_columns"] = len(set(PKG11B_COLUMNS) - set(df.columns))
    rng = {}
    for c in p_columns(df):
        v = df[c].to_numpy("float64")
        n = int(((v < 0) | (v > 1)).sum())
        if n:
            rng[c] = n
    bad["p_outside_01"] = sum(rng.values())
    month = df["t0_utc"].dt.strftime("%Y-%m").to_numpy()
    dates = df["t0_utc"].dt.strftime("%Y-%m-%d").to_numpy()
    om = outage_mask(dates) & (df["event"].to_numpy().astype(str) != "yagi")
    al_bad, al_edge, partial, reason_bad, scale_bad, oos_bad, insample = {}, 0, 0, 0, 0, 0, 0
    gaps = {}
    for m in MODELS:
        src = df[f"source_{m}"].to_numpy().astype(str)
        anyp = np.zeros(len(df), bool)
        for L in leads:
            allp, somep = np.ones(len(df), bool), np.zeros(len(df), bool)
            for t in thrs:
                p = df[f"p_{m}_{kstr(t)}_F{L}"].to_numpy("float64")
                ok = ~np.isnan(p)
                allp &= ok
                somep |= ok
                cut = _cut_per_row(cuts, src, L, t)
                own = ok & (p >= cut)
                if t == hv:
                    own &= df[RP.alarm_col(m, pt, L)].to_numpy(bool)
                a = df[RP.alarm_col(m, t, L)].to_numpy(bool)
                mis = own != a
                edge = mis & ok & (np.abs(p - cut) <= 1e-6)
                if t == hv:                               # the 2.5 alarm itself may sit on its own boundary
                    p2 = df[f"p_{m}_{kstr(pt)}_F{L}"].to_numpy("float64")
                    c2 = _cut_per_row(cuts, src, L, pt)
                    edge |= mis & (np.abs(p2 - c2) <= 1e-6)
                al_edge += int(edge.sum())
                if int((mis & ~edge).sum()):
                    al_bad[RP.alarm_col(m, t, L)] = int((mis & ~edge).sum())
            anyp |= somep
            partial += int((somep & ~allp).sum())
            r = df[f"reason_{m}_F{L}"].to_numpy().astype(str)
            reason_bad += int(((r == "") != allp).sum())
            gaps[f"{m}_F{L}"] = int(np.isin(r, ["no_source_row", "no_source"]).sum())
        scale = df[f"prob_scale_{m}"].to_numpy().astype(str)
        want = np.array([SOURCES[s]["scale"] if s else "" for s in src])
        scale_bad += int((anyp & ((scale != want) | (scale == ""))).sum()) + int((~anyp & (scale != "")).sum())
        oos_bad += int((df[f"oos_{m}"].to_numpy(bool) != (src != "")).sum()) + int((anyp & (src == "")).sum())
        insample += in_sample_rows(src, month, anyp)
        if m == "p4h":
            res["p4h_outage_rows"] = int(om.sum())
            res["p4h_outage_rows_with_value"] = int((om & anyp).sum())
            rs = np.stack([df[f"reason_p4h_F{L}"].to_numpy().astype(str) for L in leads])
            res["p4h_outage_reason_bad"] = int((om & (rs != "himawari_outage").any(0)).sum())
            res["p4h_reason_outage_outside"] = int((~om & (rs == "himawari_outage").any(0)).sum())
            res["p4h_missing_outside_outage"] = int((~om & ~anyp).sum())
            bad["p4h_outage"] = res["p4h_outage_rows_with_value"] + res["p4h_outage_reason_bad"] + \
                res["p4h_reason_outage_outside"]
        res[f"value_rows_{m}"] = int(anyp.sum())
    for a_, b_ in [(f"p_m2_{kstr(t)}_F{L}", f"p_m1b_{kstr(t)}_F{L}") for L in leads for t in thrs]:
        x, y = df[a_].to_numpy("float64"), df[b_].to_numpy("float64")
        bad[f"alias {a_}"] = int((~((x == y) | (np.isnan(x) & np.isnan(y)))).sum())
    bad = {k: v for k, v in bad.items() if v}
    bad |= {"alarm_vs_cut": sum(al_bad.values()), "partial_frames": partial, "reason_vs_value": reason_bad,
            "prob_scale": scale_bad, "oos": oos_bad, "in_sample_values": insample,
            "heavy_nesting": sum(v if v > 0 else 1 for v in res["heavy_nesting_violations"].values())}
    res["gaps_no_source_row"] = gaps
    bad["gaps_over_budget"] = sum(v for v in gaps.values() if v > GAP_MAX_T0_PART * (N_CITY + N_RING))
    res["alarm_mismatch_by_column"] = al_bad
    res["alarm_boundary"] = al_edge
    res["p_outside_01_by_column"] = rng
    if prev is not None and len(prev):
        res["parity_11b"] = parity(df, prev)
        bad["parity_11b"] = sum(res["parity_11b"]["mismatch"].values())
    res["counts"] = {k: int(v) for k, v in bad.items()}
    res["ok"] = all(int(v) == 0 for v in bad.values())
    return res


# replay-v2 defines oos_<model> per row (True only where the row carries a value of that model); pkg=2026-11b wrote one
# constant per event, also on rows without a value (v1 is city-only -> its 90 ring pixels). Parity of these flags is
# therefore checked only on rows where this package has a value of the model (D262; h6_smoke 91296ed38ecb, 2025-09-30:
# oos_v1 differed on exactly 34 t0 x 90 ring pixels and on nothing else).
OOS_SOURCE = {"oos_v1": "source_v1", "oos_m2": "source_m1b"}


def parity(df: pd.DataFrame, prev: pd.DataFrame) -> dict:
    """pkg=2026-11b rows with the same (t0_utc, pixel_id): every shared column except `event` must be identical
    (floats: equal or both NaN); oos_v1 / oos_m2 only on rows where this package has a value of the model."""
    cols = [c for c in PKG11B_COLUMNS if c not in ("t0_utc", "pixel_id", "event") and c in prev.columns]
    srcs = [s for c, s in OOS_SOURCE.items() if c in cols and s in df.columns]
    a = df[["t0_utc", "pixel_id"] + cols + srcs].copy()
    b = prev[["t0_utc", "pixel_id"] + cols].copy()
    for x in (a, b):
        x["t0_utc"] = pd.to_datetime(x["t0_utc"], utc=True).astype("datetime64[ns, UTC]").astype("int64")
        x["pixel_id"] = x["pixel_id"].astype("int64")
    j = a.merge(b, on=["t0_utc", "pixel_id"], how="inner", suffixes=("", "__prev"))
    mis, skipped = {}, {}
    for c in cols:
        x, y = j[c], j[c + "__prev"]
        if pd.api.types.is_float_dtype(x) or pd.api.types.is_float_dtype(y):
            xv, yv = x.to_numpy("float64"), y.to_numpy("float64")
            diff = ~((xv == yv) | (np.isnan(xv) & np.isnan(yv)))
        else:
            diff = x.astype(str).to_numpy() != y.astype(str).to_numpy()
        if c in OOS_SOURCE and OOS_SOURCE[c] in j.columns:
            has = j[OOS_SOURCE[c]].astype(str).to_numpy() != ""
            skipped[c] = int((diff & ~has).sum())
            diff = diff & has
        n = int(diff.sum())
        if n:
            mis[c] = n
    return {"rows_compared": int(len(j)), "columns_compared": len(cols), "mismatch": mis,
            "oos_rows_without_value_skipped": skipped}


# ============================================================================ sources (R2, read-only)
def run_key(run: str, rel: str) -> str:
    job, rid = RUNS[run]
    return f"{LAKE}runs/{job}/{rid}/{rel}"


def check_static(cfg: dict) -> dict:
    """No R2: identities and rules. RuntimeError on any failure."""
    bad = []
    assert_no_in_sample()
    if cfg.get("smoke"):
        bad.append("h6 uses the full P4FG / P4H configuration (smoke = fewer days, never the P4FG smoke block)")
    p4b = cfg["sources"]["p4b_run"]
    if (p4b["job"], p4b["run_id"]) != RUNS["p4b"]:
        bad.append(f"p4b source {p4b} != {RUNS['p4b']}")
    per = [str(x) for x in PM.prereg(cfg)["outage"]["period"]]
    if tuple(per) != OUTAGE:
        bad.append(f"outage {per} != {OUTAGE}")
    rp = cfg["pre_registered"]["replay"]
    if tuple(map(str, rp["yagi"])) != YAGI_LOCAL or int(rp["ring_chebyshev_max"]) != 2:
        bad.append("replay block (yagi days / ring_chebyshev_max) differs")
    if FG.leads(cfg) != [0, 30, 60] or FG.thresholds(cfg) != [0.5, 2.5, 7.6]:
        bad.append("frames / thresholds differ from 0/30/60 x 0.5/2.5/7.6")
    try:
        st = PF.check_static(cfg)
    except RuntimeError as e:
        bad.append(str(e))
        st = {}
    if bad:
        raise RuntimeError("h6 refuses: " + "; ".join(bad))
    return {"p4h_final_static": st.get("ids"), "outage": OUTAGE, "yagi_local": YAGI_LOCAL}


def _fold_fits(store, run: str, spec: str, out: str, cfg: dict, bad: list) -> dict:
    """18 LOSO fits of `spec` in a source run: cut per frame / threshold, inner training months, OOF + ring OOF keys."""
    rec = {}
    for s, train in ((2025, FOLD2025_TRAIN), (2024, FOLD2024_TRAIN)):
        for L in FG.leads(cfg):
            for t in FG.thresholds(cfg):
                uid = FG.fit_id(spec, s, L, t)
                k = run_key(run, f"files/{out}/fit/{uid}.json")
                if k not in store.list(k):
                    bad.append(f"{k} missing")
                    continue
                fi = json.loads(store.get(k))
                if fi.get("alias"):
                    uid = fi["alias"]
                    fi = json.loads(store.get(run_key(run, f"files/{out}/fit/{uid}.json")))
                im = sorted({f"{str(x['month'])[:4]}-{str(x['month'])[4:]}" for x in fi.get("inner_folds", [])})
                if im != train:
                    bad.append(f"{uid}: inner training months {im} != {train}")
                for kind in ("oof", "oof_ring"):
                    ok = run_key(run, f"files/{out}/{kind}/{uid}.parquet")
                    if ok not in store.list(ok):
                        bad.append(f"{ok} missing")
                if not fi.get("platt") or "cut" not in (fi.get("cut") or {}):
                    bad.append(f"{uid}: Platt / cut missing")
                    continue
                rec[(s, L, t)] = {"unit": uid, "cut": float(fi["cut"]["cut"]), "platt": fi["platt"],
                                  "resolved_spec": fi.get("resolved_spec"), "train_months": im}
    return rec


def check_sources(store, cfg: dict) -> dict:
    """Every input of the package on R2 (read-only). RuntimeError (exit 2, before any write) on any failure."""
    bad = []
    sel_fg = run_key("p4fg", "SELECTION.json")
    sel = json.loads(store.get(sel_fg)) if sel_fg in store.list(sel_fg) else {}
    if sel.get("model2") != "Model1-B" or (sel.get("dt_check") or {}).get("verdict") != "ok":
        bad.append(f"{sel_fg}: model2 {sel.get('model2')!r} / dt verdict not ok")
    union = bool(sel.get("union_adopted_for_model2"))
    p4h_src = {}
    try:
        p4h_src = PF.check_source(store, cfg)
    except RuntimeError as e:
        bad.append(str(e))
    fits = {"m1b": _fold_fits(store, "p4fg", FG.B0, "reports/p4fg", cfg, bad),
            "p4h": _fold_fits(store, "p4h", "sb", PM.OUT, cfg, bad)}
    for (s, L, t), r in fits["p4h"].items():
        if r["resolved_spec"] != PF.RESOLVED_SPEC:
            bad.append(f"{r['unit']}: resolved {r['resolved_spec']} != hab")
    finals = {}
    for run, mdir in (("p4fg_final", "model1b"), ("p4h_final", "model_p4h")):
        for L in FG.leads(cfg):
            for t in FG.thresholds(cfg):
                base_ = f"files/models/v2_candidate/{mdir}/lead{L}_thr{kstr(t)}/"
                km, kj = run_key(run, base_ + "model.txt"), run_key(run, base_ + "meta.json")
                if km not in store.list(km) or kj not in store.list(kj):
                    bad.append(f"{km} / meta.json missing")
                    continue
                if hashlib.sha256(store.get(km)).hexdigest() != FINAL_MODEL_SHA[(mdir, L, kstr(t))]:
                    bad.append(f"{km}: sha256 differs from the pinned final fit")
                mt = json.loads(store.get(kj))
                hi = pd.Timestamp(mt["data_range_utc"][1])
                if hi >= pd.Timestamp(FINAL_FROM, tz="UTC") or mt.get("run_id") != RUNS[run][1]:
                    bad.append(f"{kj}: training range ends {hi} (must be < 2025-10-01) / run {mt.get('run_id')}")
                if mdir == "model_p4h" and mt.get("training_months") != FINAL_MONTHS:
                    bad.append(f"{kj}: training_months {mt.get('training_months')} != {FINAL_MONTHS}")
                finals[(mdir, L, t)] = {"cut": float(mt["cut"]["cut"]), "platt": mt["platt"],
                                        "data_range_utc": mt["data_range_utc"]}
    p4b_pre = run_key("p4b", "files/reports/p4b/")
    ki = p4b_pre + "oof/v1_models_oof.csv"
    v1cut = {}
    if ki not in store.list(ki):
        bad.append(f"{ki} missing")
    else:
        idx = pd.read_csv(io.BytesIO(store.get(ki))).set_index("model")
        for L in FG.leads(cfg):
            for t in FG.thresholds(cfg):
                v1cut[f"F{L}_{kstr(t)}"] = float(idx.loc[f"B-lead{L}-thr{kstr(t)}", "cut"])
                for kind in ("test", "secondary"):
                    k = p4b_pre + f"final/preds/{kind}_lead{L}_thr{kstr(t)}.parquet"
                    if k not in store.list(k):
                        bad.append(f"{k} missing")
                k = p4b_pre + f"oof/{idx.loc[f'B-lead{L}-thr{kstr(t)}', 'cv_unit']}.parquet"
                if k not in store.list(k):
                    bad.append(f"{k} missing")
    km = PREV_PREFIX + "_manifest.json"
    prev = {}
    if km not in store.list(km):
        bad.append(f"{km} missing (pkg=2026-11b, read-only reference)")
    else:
        man = json.loads(store.get(km))
        if list(man.get("column_dictionary", {})) != PKG11B_COLUMNS:
            bad.append("pkg=2026-11b column list differs from PKG11B_COLUMNS")
        prev = {e: {"days_local": v["days_local"], "rows": v["rows"], "label_product": v["label_product"]}
                for e, v in man.get("events", {}).items()}
        if set(prev) != set(PREV_EVENTS):
            bad.append(f"pkg=2026-11b events {sorted(prev)} != {PREV_EVENTS}")
    if bad:
        raise RuntimeError("h6 refuses: " + "; ".join(bad[:12]))
    cuts = {"v1:test": v1cut, "v1:secondary": v1cut, "v1:oof2024": v1cut}
    for m in ("m1b", "p4h"):
        for fold in (2025, 2024):
            cuts[f"{m}:fold{fold}"] = {f"F{L}_{kstr(t)}": r["cut"] for (s, L, t), r in fits[m].items() if s == fold}
    for m, mdir in (("m1b", "model1b"), ("p4h", "model_p4h")):
        cuts[f"{m}:final"] = {f"F{L}_{kstr(t)}": r["cut"] for (d, L, t), r in finals.items() if d == mdir}
    return {"union_adopted_for_model2": union, "cuts": cuts, "prev_events": prev,
            "fold_fits": {m: {f"s{s}_F{L}_{kstr(t)}": r for (s, L, t), r in f.items()} for m, f in fits.items()},
            "final_fits": {f"{d}_F{L}_{kstr(t)}": r for (d, L, t), r in finals.items()},
            "p4h_selection": p4h_src.get("selection"), "sources": SOURCES, "runs": RUNS}


def budget_check(store, projected_gb: float) -> dict:
    tot = PD.bucket_total_bytes(store) / 1e9
    rec = {"r2_total_gb": round(tot, 4), "projected_gb": projected_gb, "max_gb": PM.R2_MAX_TOTAL_GB,
           "projected_total_gb": round(tot + projected_gb, 4)}
    if tot + projected_gb > PM.R2_MAX_TOTAL_GB:
        raise RuntimeError(f"h6 refuses: R2 {tot:.2f} GB + projected {projected_gb} GB > {PM.R2_MAX_TOTAL_GB} GB")
    return rec


# ============================================================================ units and plan
DAY_MIN = 1.0              # minutes per UTC day (Gold slice, 3 Silver days, 3 models x 9 merges, icons, invariants,
#                            parity, parquet); provisional: the smoke records seconds per day (metrics) -> refine
GROUP_LOAD_MIN = 3.0       # per unit: Gold table download + OOF / P4B files of the sources
FINAL_LOAD_MIN = 8.0       # October: Gold + NWP (+ Himawari side table) features of 2025-10 for 2 final models, 18 predicts
GATE_MIN = {"src": 3.0, "pkg": 10.0}
SMOKE_GATE_MIN = {"src": 3.0, "pkg": 2.0}
PART_OVERHEAD_MIN = PM.PART_OVERHEAD_MIN
PART_TARGET_MIN, PART_HARD_MIN = PM.PART_TARGET_MIN, PM.PART_HARD_MIN
PLAN_MARGIN = 0.8
MB_PER_DAY = 2.5           # projected parquet MB per season day (pkg=2026-11b: 0.96 MB for ~75 columns; v2 ~2x columns)
R2_PROJECTED_GB = {"h6_smoke": 0.02, "h6": round((184 + 3) * MB_PER_DAY / 1000 + 0.01, 3)}


def groups(smoke: bool) -> list[tuple[str, dict]]:
    if smoke:
        return [(f"d-{d}", {"days": [d]}) for d in SMOKE_DAYS_UTC] + [("yagi", {"event": "yagi",
                                                                                 "days_local": list(SMOKE_YAGI_LOCAL)})]
    days = season_days()
    out = []
    for mo in months(SEASON[0], SEASON[1]):
        out.append((f"m-{mo}", {"days": [d for d in days if d.startswith(mo)]}))
    ya = [str(d.date()) for d in pd.date_range(*YAGI_LOCAL, freq="D")]
    return out + [("yagi", {"event": "yagi", "days_local": ya})]


def units(smoke: bool) -> list:
    U = PB.Unit
    gs = [U(i, "group", 1, ("src",), p) for i, p in groups(smoke)]
    return [U("src", "gate", 0)] + gs + [U("pkg", "gate", 2, tuple(u.id for u in gs))]


def unit_minutes(smoke: bool, us: list) -> dict:
    gm = SMOKE_GATE_MIN if smoke else GATE_MIN
    out = {}
    for u in us:
        if u.kind == "gate":
            out[u.id] = gm[u.id]
            continue
        days = u.params.get("days") or u.params.get("days_local")
        m = GROUP_LOAD_MIN + DAY_MIN * len(days)
        if any(d >= FINAL_FROM for d in u.params.get("days", [])):
            m += FINAL_LOAD_MIN
        out[u.id] = round(m, 2)
    return out


def part_units(us: list, i: int, n: int, smoke: bool) -> list:
    from src.models import p4e as PE
    um = unit_minutes(smoke, us)
    work = [u for u in us if u.kind == "group"]
    a, _ = PE.lpt_assign([(u.id, um[u.id]) for u in work], n)
    return sorted([u for u in work if a[u.id] == i - 1], key=lambda u: u.id)


def plan_estimate(smoke: bool, us: list, n: int) -> dict:
    from src.models import p4e as PE
    um = unit_minutes(smoke, us)
    work = [u for u in us if u.kind == "group"]
    _, ld = PE.lpt_assign([(u.id, um[u.id]) for u in work], n)
    walls = [PART_OVERHEAD_MIN + um["src"] + x for x in ld]
    k = int(np.argmax(walls))
    walls[k] += um["pkg"]
    walls = [round(x, 1) for x in walls]
    return {"parts": n, "part_minutes": walls, "max_part_minutes": max(walls), "runner_minutes": round(sum(walls), 1),
            "work_minutes": round(sum(um[u.id] for u in work), 1), "units": len(work),
            "within_target": max(walls) <= PART_TARGET_MIN * PLAN_MARGIN, "within_hard": max(walls) <= PART_HARD_MIN,
            "rule": f"{DAY_MIN} min per UTC day + {GROUP_LOAD_MIN} min per unit + {FINAL_LOAD_MIN} min for the 2025-10 "
                    f"final-fit features / predictions; overhead {PART_OVERHEAD_MIN} min per part; slowest part <= "
                    f"{PLAN_MARGIN} x {PART_TARGET_MIN} min (provisional until the smoke measures seconds per day)"}


def choose_parts(smoke: bool, us: list) -> dict:
    for n in range(1, len([u for u in us if u.kind == "group"]) + 1):
        e = plan_estimate(smoke, us, n)
        if e["max_part_minutes"] <= PART_TARGET_MIN * PLAN_MARGIN:
            return e
    raise ValueError("no part count meets the part target")


# ============================================================================ unit functions (cloud)
def gate_src(ctx) -> tuple[list[str], dict]:
    st = check_static(ctx.cfg)
    src = check_sources(ctx.store, ctx.cfg)
    bud = budget_check(ctx.store, R2_PROJECTED_GB[ctx.job])
    rec = {**src, "static": st, "budget": bud, "job": ctx.job, "run_id": ctx.run_id, "package": PACKAGE,
           "schema": SCHEMA, "code_sha": code_sha(), "note": NOT_FLOOD}
    p = PB.ROOT / OUT / "sources.json"
    FG.write_json(p, rec)
    return [FG.rel(p)], {"union": src["union_adopted_for_model2"], "r2_total_gb": bud["r2_total_gb"],
                         "projected_total_gb": bud["projected_total_gb"]}


def _prev_event(ctx, cache: dict, ev: str) -> pd.DataFrame:
    if ev not in cache:
        k = f"{PREV_PREFIX}{ev}/replay.parquet"
        cache[ev] = pd.read_parquet(io.BytesIO(ctx.store.get(k))) if k in ctx.store.list(k) else pd.DataFrame()
    return cache[ev]


def prev_rows(ctx, cache: dict, prev_events: dict, t0s: pd.DatetimeIndex, yagi: bool) -> pd.DataFrame:
    """pkg=2026-11b rows whose t0 falls in `t0s` (events whose local days overlap)."""
    parts = []
    lo, hi = t0s.min(), t0s.max()
    for ev, e in prev_events.items():
        if (ev == "yagi") != yagi:
            continue
        et = local_days_t0(e["days_local"])
        if ((et >= lo) & (et <= hi)).any():
            q = _prev_event(ctx, cache, ev)
            if len(q):
                t = pd.to_datetime(q["t0_utc"], utc=True)
                parts.append(q[(t >= lo) & (t <= hi)])
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def write_partition(df: pd.DataFrame, rel_: str) -> dict:
    p = PB.ROOT / rel_
    p.parent.mkdir(parents=True, exist_ok=True)
    PB.write_parquet(df, p)
    b = p.read_bytes()
    return {"file": rel_, "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "rows": int(len(df))}


def run_group(unit, ctx) -> tuple[list[str], dict]:
    cfg = ctx.cfg
    src = ctx.read_json(f"{OUT}/sources.json")
    ctx.h6_union = bool(src["union_adopted_for_model2"])
    leads, thrs, pt, hv = FG.leads(cfg), FG.thresholds(cfg), FG.primary(cfg), FG.heavy(cfg)
    yagi = unit.params.get("event") == "yagi"
    plan = [("yagi", local_days_t0(unit.params["days_local"]), "imerg_final", yagi_rel())] if yagi else \
        [(d, utc_day_t0(d), hindsight_product(d), day_rel(d)) for d in unit.params["days"]]
    lo = min(t[1].min() for t in plan)
    hi = max(t[1].max() for t in plan)
    loaders, gcache, pcache = Loaders(ctx, lo, hi), {}, {}
    rels, recs = [], []
    for name, t0s, hind, rel_ in plan:
        t1 = time.time()
        df = build_frame(ctx, t0s, hind, loaders, "yagi" if yagi else "season", gcache)
        prev = prev_rows(ctx, pcache, src["prev_events"], t0s, yagi)
        inv = invariants(df, src["cuts"], len(t0s), leads, thrs, pt, hv, prev)
        w = write_partition(df, rel_)
        rec = {**w, "name": name, "event": "yagi" if yagi else "season", "t0_from_utc": str(t0s.min()),
               "t0_to_utc": str(t0s.max()), "hindsight_product": hind,
               "label_products": sorted(set(df["label_product"].astype(str))), "invariants": inv,
               "columns": list(df.columns), "seconds": round(time.time() - t1, 1)}
        rp = PB.ROOT / OUT / "records" / f"{name}.json"
        FG.write_json(rp, rec)
        rels += [rel_, FG.rel(rp)]
        recs.append(rec)
        ctx.log("h6_partition", name=name, rows=w["rows"], ok=inv["ok"], seconds=rec["seconds"],
                counts={k: v for k, v in inv["counts"].items() if v})
    return rels, {"rows": sum(r["rows"] for r in recs), "partitions": len(recs),
                  "ok": all(r["invariants"]["ok"] for r in recs),
                  "seconds_per_partition": [r["seconds"] for r in recs]}


def column_dictionary_v2(columns: list[str], dtypes: dict) -> dict:
    out = {}
    for c in columns:
        e = {"dtype": dtypes.get(c, ""), "new_in_v2": c not in PKG11B_COLUMNS}
        for m in list(MODELS) + list(ALIAS):
            if f"_{m}_" in c or c.endswith(f"_{m}"):
                e["model"] = m
                if m in ALIAS:
                    e["alias_of"] = ALIAS[m]
        if c.startswith("p_raw_"):
            e["prob_scale"] = RP.PROB_SCALES["raw"] if not c.startswith("p_raw_v1_") else \
                RP.PROB_SCALES["v1_serving_raw"]
        elif c.startswith("p_"):
            e["prob_scale"] = "per row: column prob_scale_<model> (" + ", ".join(RP.PROB_SCALES) + ")"
        if c.startswith("reason_"):
            e["values"] = {"": "value present", **REASONS}
        if c.startswith("source_"):
            e["values"] = {k: v["why"] for k, v in SOURCES.items()}
        if c.startswith(("a6h", "a24h", "icon")):
            e["product"] = "imerg (hindsight; Final, Late on 2025-10 days)" if "hindsight" in c else \
                "gsmap_now_gc (operational, available at t0)"
            e["meaning"] = WEB_TEXT["icons"]
        if c.startswith("label"):
            e["product"] = "IMERG Final V07 (2025-10: IMERG Late V07), satellite estimate, not rain gauges"
        if c.startswith("gsmap"):
            e["product"] = "gsmap_now_gc (available at t0 + 10 min, ADD-005)"
        out[c] = e
    return out


def gate_pkg(ctx) -> tuple[list[str], dict]:
    """Every partition again: download (fetch_run_files), sha256 == record, row count, heavy nesting, identical column
    list; aggregate checks (days, p4h outage days, rows); manifest + column dictionary + invariants + events index."""
    cfg, smoke = ctx.cfg, ctx.job.endswith("_smoke")
    src = ctx.read_json(f"{OUT}/sources.json")
    files, cols0, dtypes, agg, problems = {}, None, {}, {"rows": 0, "partitions": 0}, []
    p4h_empty_days, p4h_value_days, gaps = [], [], {}
    for gid, p in groups(smoke):
        names = ["yagi"] if p.get("event") == "yagi" else p["days"]
        for name in names:
            rec = ctx.read_json(f"{OUT}/records/{name}.json")
            rel_ = rec["file"]
            if not (PB.ROOT / rel_).is_file():
                ctx.fetch_run_files(rel_)
            b = (PB.ROOT / rel_).read_bytes()
            if hashlib.sha256(b).hexdigest() != rec["sha256"]:
                problems.append(f"{rel_}: sha256 differs from its record")
            df = pd.read_parquet(io.BytesIO(b))
            if len(df) != rec["rows"] or len(df) != rec["invariants"]["expected_rows"]:
                problems.append(f"{rel_}: rows {len(df)}")
            if RP.heavy_nesting_violations(df):
                problems.append(f"{rel_}: heavy nesting")
            if cols0 is None:
                cols0, dtypes = list(df.columns), {c: str(df[c].dtype) for c in df.columns}
            elif list(df.columns) != cols0:
                problems.append(f"{rel_}: column list differs")
            if not rec["invariants"]["ok"]:
                problems.append(f"{rel_}: invariants {rec['invariants']['counts']}")
            for k, v in rec["invariants"]["gaps_no_source_row"].items():
                gaps[k] = gaps.get(k, 0) + int(v)
            if name != "yagi":
                inv = rec["invariants"]
                (p4h_empty_days if inv["value_rows_p4h"] == 0 else p4h_value_days).append(name)
            files[rel_[len(STAGING) + 1:]] = {"sha256": rec["sha256"], "bytes": rec["bytes"], "rows": rec["rows"]}
            agg["rows"] += rec["rows"]
            agg["partitions"] += 1
            del df, b
    exp_out = [d for d in (season_days() if not smoke else list(SMOKE_DAYS_UTC)) if OUTAGE[0] <= d <= OUTAGE[1]]
    if sorted(p4h_empty_days) != sorted(exp_out):
        problems.append(f"p4h empty days {sorted(p4h_empty_days)} != outage days {exp_out}")
    n_days = len(season_days()) if not smoke else len(SMOKE_DAYS_UTC)
    n_yagi = 3 if not smoke else len(SMOKE_YAGI_LOCAL)
    want_rows = (n_days + n_yagi) * 48 * (N_CITY + N_RING)
    if agg["rows"] != want_rows:
        problems.append(f"rows {agg['rows']} != {want_rows}")
    over = {k: v for k, v in gaps.items() if v > GAP_MAX_T0_SEASON * (N_CITY + N_RING)}
    if over:
        problems.append(f"no_source_row gaps over the season budget ({GAP_MAX_T0_SEASON} t0 x 137): {over}")
    if problems:
        key = f"{LAKE}runs/{ctx.job}/{ctx.run_id}/STOP_INVARIANTS.json"
        PM.stop_file(ctx, "STOP_INVARIANTS.json", {"problems": problems[:200], "note": NOT_FLOOD})
        raise RuntimeError(f"h6 pkg refuses ({len(problems)} problems, {key}): {problems[:5]}")
    cd = column_dictionary_v2(cols0, dtypes)
    added = [c for c in cols0 if c not in PKG11B_COLUMNS]
    index = {"package": PACKAGE, "schema": SCHEMA, "events": {
        "yagi": {"file": "events/yagi/replay.parquet", "days_local": [str(d.date()) for d in pd.date_range(
            *YAGI_LOCAL, freq="D")] if not smoke else list(SMOKE_YAGI_LOCAL), "label_product": "imerg_final",
            "sources": {"v1": "v1:oof2024", "m1b": "m1b:fold2024", "p4h": "p4h:fold2024"}}}}
    for ev in ("wet0930", "wettest3", "matmo"):
        e = src["prev_events"][ev]
        t = local_days_t0(e["days_local"])
        parts = sorted({f"season/date={x}/replay.parquet" for x in t.strftime("%Y-%m-%d")})
        index["events"][ev] = {"days_local": e["days_local"], "t0_utc_from": str(t.min()), "t0_utc_to": str(t.max()),
                               "partitions": parts, "filter": "t0_local starts with one of days_local",
                               "label_product": e["label_product"], "as_in": PREV_PACKAGE,
                               "in_this_package": all(p_ in files for p_ in parts)}
    index["wettest_definition"] = cfg["pre_registered"]["replay"]["wettest_test_days"]
    invs = {"partitions": agg["partitions"], "rows": agg["rows"], "expected_rows": want_rows,
            "p4h_empty_days": sorted(p4h_empty_days), "outage_days": exp_out, "problems": [],
            "gaps_no_source_row": gaps, "gap_budget_t0": {"partition": GAP_MAX_T0_PART, "season": GAP_MAX_T0_SEASON},
            "checks": ["heavy nesting (RP.heavy_nesting_violations) = 0", "p in [0, 1]",
                       "alarm == (p >= own cut), 7.6 nested in 2.5 (|p - cut| <= 1e-6 tolerated, counted)",
                       "every value has prob_scale_<m> = scale of its source", "reason_<m>_F<L> empty iff value",
                       "p4h empty exactly on 2025-10-12..31 (reason himawari_outage) and nowhere else with that reason",
                       "no in-sample value (row month not in the training months of its source, source used only in "
                       "its valid months)", "rows = days x 48 x 137, unique (t0, pixel), 47 city + 90 ring",
                       "columns include every pkg=2026-11b column; m2 == m1b",
                       "parity with pkg=2026-11b on overlapping rows (every shared column except event)"],
            "per_partition": {k: v["rows"] for k, v in files.items()}}
    d = PB.ROOT / STAGING
    FG.write_json(d / "column_dictionary.json", cd)
    FG.write_json(d / "invariants.json", invs)
    FG.write_json(d / "events" / "index.json", index)
    side = {n: hashlib.sha256((d / n).read_bytes()).hexdigest() for n in
            ("column_dictionary.json", "invariants.json", "events/index.json")}
    man = {"package": PACKAGE, "schema": SCHEMA, "superset_of": PREV_PACKAGE, "read_only_packages": READ_ONLY_PACKAGES,
           "added_columns": added, "files": files, "side_files": side, "rows": agg["rows"],
           "season_utc_days": list(SEASON) if not smoke else list(SMOKE_DAYS_UTC), "pixels": {"city": N_CITY,
                                                                                               "ring": N_RING},
           "frames": FG.leads(cfg), "thresholds": FG.thresholds(cfg), "sources": SOURCES, "runs": RUNS,
           "training_month_rule": "no value comes from a model that saw the row's month (t0, UTC) in training",
           "outage": {"days_utc": list(OUTAGE), "column": "p4h", "reason": "himawari_outage",
                      "note": "rows of 2025-10-11 after 15:40 UTC keep a P4H value computed with the Himawari "
                              "features missing (NaN), as the final fit does"},
           "reasons": REASONS, "prob_scales": RP.PROB_SCALES, "icon_windows": {**RP.ICON_WINDOWS, "hindsight": {
               **RP.ICON_WINDOWS["hindsight"], "product": "imerg_final (imerg_late on the 2025-10 UTC days)"}},
           "display_rule": "union(model, persistence) F30/F60" if src["union_adopted_for_model2"] else
           "model-only (P4G.4 not adopted), as pkg=2026-11b",
           "heavy_rule": "nested: rain_class heavy, alarm_<model>_7p6_F<L> and display_heavy need the 2.5 alarm of "
                         "the same model and row (S5)",
           "flood_indicator_sha256": RP.fi_hash(), "web_text": WEB_TEXT, "job": ctx.job, "run_id": ctx.run_id,
           "code_sha": code_sha(), "smoke": smoke,
           "notes": ["v1 stays the official model; m1b (= m2) and p4h are candidates (demo only)",
                     "labels / observed rain: IMERG (satellite estimate), not rain gauges", NOT_FLOOD]}
    FG.write_json(d / "_manifest.json", man)
    rels = [FG.rel(d / n) for n in ("_manifest.json", "column_dictionary.json", "invariants.json", "events/index.json")]
    return rels, {"rows": agg["rows"], "partitions": agg["partitions"], "added_columns": len(added),
                  "manifest_sha256": hashlib.sha256((d / "_manifest.json").read_bytes()).hexdigest()}


GATES = {"src": gate_src, "pkg": gate_pkg}


def run_unit(unit, ctx) -> tuple[list[str], dict]:
    t1 = time.time()
    if unit.kind == "gate":
        rels, met = GATES[unit.id](ctx)
    elif unit.kind == "group":
        rels, met = run_group(unit, ctx)
    else:
        raise ValueError(unit.kind)
    return rels, {**met, "seconds": round(time.time() - t1, 1)}
