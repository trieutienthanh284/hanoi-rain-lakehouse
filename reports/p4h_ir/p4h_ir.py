"""P4H-IR block IR-2 — shared-IR-source audit of the H4 result (REPORT ONLY).

Implements docs/agent_runs/TASK_P4H_IR.md v2 (sha256 0c56574e…, public cfab7e0) literally:
  --selftest   synthetic checks of stratification, fallback, merge and verdict logic (no real data)
  (default)    alignment -> parity -> positive counts + fallback -> stratified metrics -> verdicts
Labels are IMERG V07 (satellite estimate), never gauges; nothing here is a flood prediction.
No fit / refit; no network, no R2 (offline store raises on any put or unknown key); nothing under data/ is written.

Usage:  .venv/Scripts/python.exe reports/p4h_ir/p4h_ir.py --selftest
        .venv/Scripts/python.exe reports/p4h_ir/p4h_ir.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os

os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")   # memory hygiene: release Arrow buffers to the OS
import socket
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

OUTD = REPO / "reports" / "p4h_ir"
STAGE = OUTD / "cloud" / "stage"            # read-only staging copy of the mirror files (git-ignored reports/**/cloud/)
H4_MIRROR = REPO / "reports/p4h/cloud/p4h/c1858f5d8e56/files"
V1B_MIRROR = REPO / "reports/p4fg/cloud/b78c32e05627/files"
BRONZE = REPO / "data/bronze_regional/imerg_final"
PIXELS_JSON = REPO / "reports/p4h/h1_pixels.json"
TASK = REPO / "docs/agent_runs/TASK_P4H_IR.md"
TASK_SHA = "0c56574ef428759f4254008c9585df248473d5218a104356d6d05112ebaa75e8"
H4_PREFIX = "lake/v1/runs/p4h/c1858f5d8e56/files/"
V1B_PREFIX = "lake/v1/runs/p4fg/b78c32e05627/files/"
H4_ALLOWED = ("reports/p4h_model/base/", "reports/p4h_model/fit/", "reports/p4h_model/oof/",
              "reports/p4h_model/compare/")
V1B_ALLOWED = ("reports/p4fg/fit/fit-v1b-", "reports/p4fg/oof/fit-v1b-")
FILL = -9999
TOL_ALIGN, TOL_PARITY = 1e-3, 1e-9
MIN_POS = 100
LOG = OUTD / "run_log.txt"
GATE = None

# ---- TASK §2.3 fallback rule, quoted verbatim (lines 63-66)
FALLBACK_RULE_TEXT = (
    "Fallback (pre-set): if the IR stratum has fewer than 100 positives at 2.5 at ANY lead (pooled over both folds), "
    "the verdict uses IR' = (MWprecipSource == 0 and IRinfluence > 0) and MORPH' = (MWprecipSource == 0 and "
    "IRinfluence == 0) for ALL cells; both definitions are reported. The fallback is decided only from positive counts, "
    "before any skill metric of the strata is looked at (the script must compute and log the counts first).")

# ---- TASK §3 thesis sentences, verbatim
THESIS = {
    "MAINLY_REAL": "Trên các nửa giờ có quan sát vi sóng trực tiếp, mức cải thiện CSI của model_p4h so với Model 1-B "
                   "vẫn dương và ít nhất bằng một nửa mức ở tầng hồng ngoại chi phối; phần lớn cải thiện không do chung "
                   "nguồn IR.",
    "MIXED": "Cải thiện vẫn có ở tầng vi sóng nhưng nhỏ hơn một nửa tầng hồng ngoại; một phần đáng kể cải thiện đo "
             "trên nhãn IMERG có thể do chung nguồn IR.",
    "MAINLY_SHARED_SOURCE": "Ở tầng vi sóng không còn cải thiện có ý nghĩa; cải thiện đo trên nhãn IMERG chủ yếu có "
                            "thể do chung nguồn IR và không được coi là kỹ năng độc lập.",
    "INCONCLUSIVE": "Dữ liệu không đủ để tách phần chung nguồn IR; cải thiện chỉ được trình bày là đo trên nhãn IMERG.",
}
THESIS["MIXED_ACROSS_LEADS"] = THESIS["INCONCLUSIVE"]


# ============================================================================ logging / gate
def rss() -> float:
    from src.models.rss_gate import rss_gb
    return rss_gb()


def log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} rss={rss():.3f}GB peak={GATE.peak if GATE else 0:.3f}GB {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def check(where: str) -> None:
    GATE.check(where)


class Stop(Exception):
    pass


# ============================================================================ pure logic (selftested)
def stratum(mw: np.ndarray, ir: np.ndarray, fallback: bool = False) -> np.ndarray:
    """TASK §2.3. MISSING if either field is the fill value; MW if MWprecipSource != 0; IR if MWprecipSource == 0 and
    IRinfluence >= 50 (fallback IR': > 0); MORPH otherwise (fallback MORPH': == 0)."""
    mw = np.asarray(mw, "int64"); ir = np.asarray(ir, "int64")
    miss = (mw == FILL) | (ir == FILL)
    if not fallback:
        lab = np.where(mw != 0, "MW", np.where(ir >= 50, "IR", "MORPH"))
    else:
        lab = np.where(mw != 0, "MW", np.where(ir > 0, "IR'", "MORPH'"))
    return np.where(miss, "MISSING", lab).astype(object)


def fallback_decision(ir_pos_25_by_lead: dict) -> bool:
    """True if the IR stratum has fewer than 100 positives at 2.5 at ANY lead (pooled over folds)."""
    return any(int(v) < MIN_POS for v in ir_pos_25_by_lead.values())


def cell_verdict(d_mw: dict, d_ir: dict, pos_mw: int, pos_ir: int) -> tuple[str, float]:
    """TASK §3 rules 1-4. d_* = {csi_diff, csi_lo, csi_hi} (paired, model_p4h - Model 1-B)."""
    r = d_mw["csi_diff"] / d_ir["csi_diff"] if d_ir["csi_diff"] != 0 else float("nan")
    if pos_mw < MIN_POS or pos_ir < MIN_POS or not (d_ir["csi_lo"] > 0):
        return "INCONCLUSIVE", r
    if not np.isfinite(r):
        raise Stop("r = D_MW / D_IR not finite while CI_low(D_IR) > 0: rule not executable as written")
    if d_mw["csi_lo"] > 0:
        return ("MAINLY_REAL" if r >= 0.5 else "MIXED"), r
    return "MAINLY_SHARED_SOURCE", r


def headline(labels: list[str]) -> str:
    """Label occurring in >= 2 of the 3 leads, else MIXED_ACROSS_LEADS."""
    for lab in dict.fromkeys(labels):
        if labels.count(lab) >= 2:
            return lab
    return "MIXED_ACROSS_LEADS"


def attach_sources(rows: pd.DataFrame, lut: pd.DataFrame, L: int) -> pd.DataFrame:
    """Left-join the Bronze cell/window values on (pixel_id, frame_start = t0 + L); one-to-one, row count kept."""
    k = rows[["pixel_id", "t0"]].copy()
    k["frame_start"] = k["t0"] + pd.Timedelta(minutes=int(L))
    j = k.merge(lut, on=["pixel_id", "frame_start"], how="left", validate="one_to_one")
    if len(j) != len(rows):
        raise Stop("source merge changed the row count")
    return j


def selftest() -> bool:
    ok = []
    mw = np.array([0, 0, 0, 3, 0, 0, FILL, 7, 0])
    ir = np.array([0, 49, 50, 100, 100, 1, 30, FILL, FILL])
    s = list(stratum(mw, ir))
    exp = ["MORPH", "MORPH", "IR", "MW", "IR", "MORPH", "MISSING", "MISSING", "MISSING"]
    ok.append(("stratum primary", s == exp, s))
    s2 = list(stratum(mw, ir, fallback=True))
    exp2 = ["MORPH'", "IR'", "IR'", "MW", "IR'", "IR'", "MISSING", "MISSING", "MISSING"]
    ok.append(("stratum fallback", s2 == exp2, s2))
    ok.append(("fallback none <100", fallback_decision({0: 100, 30: 250, 60: 120}) is False, None))
    ok.append(("fallback one lead 99", fallback_decision({0: 500, 30: 99, 60: 500}) is True, None))
    # merge one-to-one
    t0 = pd.to_datetime(["2024-07-01T00:00Z", "2024-07-01T00:30Z"]).as_unit("ns")
    rows = pd.DataFrame({"pixel_id": [1, 2], "t0": t0})
    lut = pd.DataFrame({"pixel_id": [1, 2, 2], "frame_start": pd.to_datetime(
        ["2024-07-01T00:30Z", "2024-07-01T01:00Z", "2024-07-01T00:30Z"]).as_unit("ns"),
        "precip": [1.0, 2.0, 9.0], "mw": [0, 3, 0], "ir": [60, 0, 0]})
    j = attach_sources(rows, lut, 30)
    ok.append(("merge L=30", j["precip"].tolist() == [1.0, 2.0], j["precip"].tolist()))
    try:
        attach_sources(rows, pd.concat([lut, lut.iloc[:1]]), 30)
        ok.append(("merge duplicate raises", False, None))
    except Exception:
        ok.append(("merge duplicate raises", True, None))
    # verdicts
    D = lambda d, lo, hi: {"csi_diff": d, "csi_lo": lo, "csi_hi": hi}  # noqa: E731
    cases = [
        ("INCONCLUSIVE few MW", (D(.05, .02, .08), D(.06, .03, .09), 99, 500), "INCONCLUSIVE"),
        ("INCONCLUSIVE few IR", (D(.05, .02, .08), D(.06, .03, .09), 500, 50), "INCONCLUSIVE"),
        ("INCONCLUSIVE IR CI has 0", (D(.05, .02, .08), D(.03, -.01, .07), 500, 500), "INCONCLUSIVE"),
        ("INCONCLUSIVE IR CI below 0", (D(.05, .02, .08), D(-.03, -.05, -.01), 500, 500), "INCONCLUSIVE"),
        ("MAINLY_REAL r=1", (D(.06, .02, .09), D(.06, .03, .09), 500, 500), "MAINLY_REAL"),
        ("MAINLY_REAL r=0.5", (D(.03, .01, .05), D(.06, .03, .09), 500, 500), "MAINLY_REAL"),
        ("MIXED r=0.25", (D(.015, .005, .03), D(.06, .03, .09), 500, 500), "MIXED"),
        ("SHARED MW CI has 0", (D(.01, -.01, .03), D(.06, .03, .09), 500, 500), "MAINLY_SHARED_SOURCE"),
        ("SHARED MW CI below 0", (D(-.02, -.04, -.01), D(.06, .03, .09), 500, 500), "MAINLY_SHARED_SOURCE"),
    ]
    for name, args, e in cases:
        v, _ = cell_verdict(*args)
        ok.append((f"verdict {name}", v == e, v))
    hl = [(["MIXED", "MIXED", "MAINLY_REAL"], "MIXED"), (["MAINLY_REAL"] * 3, "MAINLY_REAL"),
          (["INCONCLUSIVE", "MIXED", "INCONCLUSIVE"], "INCONCLUSIVE"),
          (["MAINLY_REAL", "MIXED", "MAINLY_SHARED_SOURCE"], "MIXED_ACROSS_LEADS")]
    for labs, e in hl:
        ok.append((f"headline {labs}", headline(labs) == e, headline(labs)))
    # offline store must raise; network blocked
    block_network()
    st = OfflineStore()
    for nm, fn in (("put raises", lambda: st.put("lake/v1/x", b"")),
                   ("unknown key raises", lambda: st.list("lake/v1/runs/other/")),
                   ("network raises", lambda: socket.create_connection(("example.org", 80), timeout=1))):
        try:
            fn()
            ok.append((nm, False, None))
        except Exception as e:  # noqa: BLE001
            ok.append((nm, True, type(e).__name__))
    allok = True
    for name, good, val in ok:
        print(f"  {'PASS' if good else 'FAIL'}  {name}  {'' if val is None else val}")
        allok &= bool(good)
    return allok


# ============================================================================ offline store
class OfflineStore:
    """Serves only the two local mirrors (H4 run files, P4FG v1b fold files). put / any unknown key raise."""
    overwritable: set = set()

    def _path(self, key: str) -> Path:
        for pre, root, allowed in ((H4_PREFIX, H4_MIRROR, H4_ALLOWED), (V1B_PREFIX, V1B_MIRROR, V1B_ALLOWED)):
            if key.startswith(pre):
                rel = key[len(pre):]
                if any(rel.startswith(a) for a in allowed):
                    p = root / rel
                    if not p.is_file():
                        raise Stop(f"needed mirror file missing locally: {p} (no download)")
                    return p
        raise Stop(f"offline store: unknown key {key}")

    def list(self, prefix: str) -> dict:
        p = self._path(prefix)
        return {prefix: p.stat().st_size}

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def put(self, *a, **k):
        raise Stop("offline store: put is forbidden (REPORT ONLY)")

    def __getattr__(self, name):
        raise Stop(f"offline store: method {name} is forbidden")


def block_network() -> None:
    def _no(*a, **k):
        raise Stop("network access is forbidden in IR-2")
    socket.socket.connect = _no          # type: ignore[assignment]
    socket.create_connection = _no       # type: ignore[assignment]
    socket.getaddrinfo = _no             # type: ignore[assignment]


# ============================================================================ H4 context
def make_ctx():
    from src.models import p4b as PB
    from src.models import p4h_model as HM
    STAGE.mkdir(parents=True, exist_ok=True)
    PB.ROOT = STAGE                      # p4fg.root() -> staging workspace; mirrors are never written
    cfg = HM.load_cfg(smoke=False)
    ctx = HM.Ctx(cfg, OfflineStore(), "p4h", "c1858f5d8e56", STAGE, lambda *a, **k: None)
    assert ctx.run_files_prefix() == H4_PREFIX, ctx.run_files_prefix()
    assert ctx.source_prefix() == V1B_PREFIX, ctx.source_prefix()
    shas = HM.stage_v1b(ctx)             # as H4 gate_cmp: v1 (B) fold files of the P4FG source run, read-only copies
    log(f"stage_v1b: {len(shas)} files staged from the P4FG mirror")
    return ctx


def specs_for(ctx) -> tuple[dict, str]:
    from src.models import p4h_model as HM
    sp, final = HM.model_specs(ctx)
    return {"v1B": sp["v1B"], "Model1-B": sp["Model1-B"], "model_p4h": sp["P4H"], "H-b": sp["H-b"]}, final


KEEP = ["pixel_id", "t0", "day", "y", "p_raw", "p_cal", "p_clim", "yhat", "pers"]


def pooled(ctx, spec: dict, L: int, t: float) -> pd.DataFrame:
    from src.models import p4fg_gates as G
    from src.models import p4h_model as HM
    with HM.patched():
        j = G.pooled(ctx, spec, L, t)
    j = j[KEEP].copy()
    # day (local day, bootstrap block) as an order-preserving integer code: same groups, same sorted order as the
    # 'YYYY-MM-DD' strings, so day_stats / bootstrap are unchanged (verified by the parity gate)
    d = j["day"].astype(str).to_numpy()
    if not all(len(x) == 10 for x in d[:1000]):
        raise Stop("unexpected day format")
    j["day"] = (pd.to_datetime(pd.Series(d), format="%Y-%m-%d").dt.strftime("%Y%m%d").astype("int32")).to_numpy()
    del d
    clear_base(ctx)                      # memory hygiene only (base_rows cache re-reads the same parquet)
    check(f"pooled {spec} L{L} t{t}")
    return j


def clear_base(ctx) -> None:
    import gc
    ctx._base.clear()
    gc.collect()
    try:
        import pyarrow as pa
        pa.default_memory_pool().release_unused()
    except Exception:  # noqa: BLE001
        pass


# ============================================================================ Bronze
def city_pixels() -> np.ndarray:
    d = json.loads(PIXELS_JSON.read_text(encoding="utf-8"))
    px = np.array(sorted(int(x) for x in d["city_pixel_ids"]), "int64")
    if len(px) != 47:
        raise Stop(f"h1_pixels.json: {len(px)} city pixels != 47")
    return px


def bronze_day(day: str, px: np.ndarray) -> pd.DataFrame:
    """One Bronze day -> (pixel_id, frame_start, precip, mw, ir) for the 47 city pixels. Mapping as
    src/processing/met_silver_builder.py:129-138 (axis order time,lon,lat; pixel_id = lat_idx*3600 + lon_idx,
    src/lake/grid.py:33) and windows from window_start_unix (= Silver interval_start_utc, met_silver_builder.py:176)."""
    import h5py
    p = BRONZE / f"date={day}" / f"imerg_final_{day.replace('-', '')}.h5"
    if not p.is_file():
        return pd.DataFrame(columns=["pixel_id", "frame_start", "precip", "mw", "ir"])
    with h5py.File(p, "r") as h:
        _s = lambda v: v.decode() if isinstance(v, bytes) else str(v)  # noqa: E731
        assert _s(h.attrs["axis_order"]) == "time,lon,lat"
        for ds in ("Grid/precipitation", "Grid/Intermediate/MWprecipSource", "Grid/Intermediate/IRinfluence"):
            assert _s(h[ds].attrs["DimensionNames"]) == "time,lon,lat", ds
        li, lj = h["lat_idx"][:].astype("int64"), h["lon_idx"][:].astype("int64")
        lat_i, lon_j = px // 3600, px % 3600
        a_lat = np.searchsorted(li, lat_i); a_lon = np.searchsorted(lj, lon_j)
        if not (np.array_equal(li[a_lat], lat_i) and np.array_equal(lj[a_lon], lon_j)):
            raise Stop(f"{day}: city pixel outside crop index arrays")
        ws = pd.to_datetime(h["window_start_unix"][:], unit="s", utc=True).as_unit("ns")
        pr = h["Grid/precipitation"][:][:, a_lon, a_lat]          # (48, 47)
        mw = h["Grid/Intermediate/MWprecipSource"][:][:, a_lon, a_lat]
        ir = h["Grid/Intermediate/IRinfluence"][:][:, a_lon, a_lat]
    nT = len(ws)
    return pd.DataFrame({"pixel_id": np.tile(px, nT), "frame_start": np.repeat(ws, len(px)),
                         "precip": pr.reshape(-1).astype("float32"), "mw": mw.reshape(-1).astype("int16"),
                         "ir": ir.reshape(-1).astype("int16")})


def build_lut(days: list[str], px: np.ndarray) -> tuple[pd.DataFrame, list[str]]:
    parts, missing = [], []
    for d in days:
        f = bronze_day(d, px)
        if not len(f):
            missing.append(d)
        parts.append(f)
        check(f"bronze {d}")
    lut = pd.concat(parts, ignore_index=True)
    if lut.duplicated(["pixel_id", "frame_start"]).any():
        raise Stop("duplicate (pixel_id, frame_start) in Bronze LUT")
    return lut, missing


# ============================================================================ steps
def step_alignment(ctx, specs, lut) -> dict:
    res, allpass = {}, True
    for s in (2024, 2025):
        for L in (0, 30, 60):
            from src.models import p4fg_gates as G
            from src.models import p4h_model as HM
            with HM.patched():
                b = G.base_rows(ctx, s, L)
            b = b[b["role"] == "eval"][["pixel_id", "t0", "label_rate_mm_h", "label_source"]]
            srcs = sorted(b["label_source"].unique().tolist())
            j = attach_sources(b, lut, L)
            d = np.abs(j["precip"].to_numpy("float64") - b["label_rate_mm_h"].to_numpy("float64"))
            m = d <= TOL_ALIGN
            hi = b["label_rate_mm_h"].to_numpy() >= 2.5
            r_all, r_hi = float(m.mean()), float(m[hi].mean()) if hi.any() else float("nan")
            ok = bool(r_all >= 0.999 and (not hi.any() or r_hi == 1.0) and all(x.startswith("imerg_final") for x in srcs))
            bad = j.loc[~m, ["pixel_id", "frame_start"]].assign(label=b["label_rate_mm_h"].to_numpy()[~m],
                                                               bronze=j["precip"].to_numpy()[~m]).head(20)
            res[f"{s}_lead{L}"] = {"rows": int(len(b)), "match_rate": r_all, "rows_label_ge_2p5": int(hi.sum()),
                                   "match_rate_label_ge_2p5": r_hi, "mismatches": int((~m).sum()),
                                   "max_absdiff": float(np.nanmax(d)) if len(d) else None, "label_sources": srcs,
                                   "pass": ok, "first_mismatches": bad.astype(str).to_dict("records")}
            allpass &= ok
            log(f"alignment s{s} L{L}: rows={len(b)} rate={r_all:.6f} rate>=2.5={r_hi:.6f} pass={ok}")
            del b, j, d, m, hi, bad
            clear_base(ctx)
            check(f"align s{s} L{L}")
    return {"tolerance_mm_h": TOL_ALIGN, "rule": "match >= 99.9% of eval rows per (fold, lead) and 100% of rows "
            "with label_rate_mm_h >= 2.5 (TASK §2.2)", "cells": res, "pass": bool(allpass)}


def _num_eq(a, b) -> tuple[bool, float | None]:
    an, bn = pd.isna(a), pd.isna(b)
    if an or bn:
        return bool(an and bn), None
    if isinstance(a, (bool, np.bool_)) or isinstance(b, (bool, np.bool_)) or isinstance(a, str) or isinstance(b, str):
        return str(a).lower() == str(b).lower(), None
    d = abs(float(a) - float(b))
    return d <= TOL_PARITY, d


def all_row_metrics(ctx, specs, L, t, frames) -> list[dict]:
    """Exactly the gate_cmp calls (src/models/p4h_model.py:1028-1045) for v1B, Model1-B, H-b, persistence."""
    from src.models import metrics as M
    from src.models import p4e as PE
    from src.models import p4h_model as HM
    ref, m1b, hb = frames["v1B"], frames["Model1-B"], frames["model_p4h"]
    rows = []
    for n, j in (("v1B", ref), ("Model1-B", m1b), ("H-b", hb)):
        r = {"model": n, "spec": specs[n][2024], "is_model_p4h": specs[n] == specs["model_p4h"], "threshold": t,
             "lead_min": L, **{k: v for k, v in PE.metric_ci(ctx, j, t).items() if k in (
                 "logloss_cal", "bss_cal", "csi", "pod", "far", "bias", "ece_cal", "csi_lo", "csi_hi")}}
        for nm, other in (("v1B", ref), ("Model1-B", m1b)):
            if n != nm and not (n == "v1B"):
                d = PE.paired(ctx, j, other, t)
                r |= {f"dlogloss_vs_{nm}": d["logloss_cal_diff"], f"dlogloss_lo_vs_{nm}": d["logloss_lo"],
                      f"dlogloss_hi_vs_{nm}": d["logloss_hi"], f"dcsi_vs_{nm}": d["csi_diff"],
                      f"dcsi_lo_vs_{nm}": d["csi_lo"], f"dcsi_hi_vs_{nm}": d["csi_hi"]}
        r["display_name"] = HM.display(ctx.cfg, n)
        rows.append(r)
    yp = np.nan_to_num(ref["pers"].to_numpy("float64"), nan=-1.0) >= t
    sc = M.scores(**M.contingency(ref["y"].to_numpy(bool), yp))
    rows.append({"model": "persistence", "threshold": t, "lead_min": L, "csi": float(sc["csi"]),
                 "pod": float(sc["pod"]), "far": float(sc["far"]), "bias": float(sc["bias"]),
                 "display_name": HM.display(ctx.cfg, "persistence")})
    return rows


def frames_for(ctx, specs, L, t) -> dict:
    fr = {n: pooled(ctx, specs[n], L, t) for n in ("v1B", "Model1-B", "model_p4h")}
    k0 = fr["v1B"][["pixel_id", "t0"]]
    for n in ("Model1-B", "model_p4h"):
        if not (np.array_equal(fr[n]["pixel_id"].to_numpy(), k0["pixel_id"].to_numpy()) and
                np.array_equal(fr[n]["t0"].to_numpy(), k0["t0"].to_numpy())):
            raise Stop(f"pooled frames of v1B and {n} differ in (pixel_id, t0) rows at L{L} t{t}")
    return fr


def step_parity(ctx, specs) -> tuple[pd.DataFrame, bool, float]:
    ref = pd.read_csv(H4_MIRROR / "reports/p4h_model/compare/comparison_table.csv")
    out = []
    for L in (0, 30, 60):
        for t in (2.5, 7.6):
            fr = frames_for(ctx, specs, L, t)
            ours = all_row_metrics(ctx, specs, L, t, fr)
            del fr
            for r in ours:
                h = ref[(ref["model"] == r["model"]) & (np.isclose(ref["threshold"], t)) & (ref["lead_min"] == L)]
                if r["model"] == "H-b":
                    h = h[h["is_model_p4h"].astype(str) == "True"]
                if len(h) != 1:
                    raise Stop(f"parity: {len(h)} reference rows for {r['model']} L{L} t{t}")
                h = h.iloc[0]
                for c in ref.columns:
                    ok, d = _num_eq(r.get(c, np.nan), h[c])
                    out.append({"row": f"{r['model']}|thr{t}|lead{L}", "column": c, "ours": r.get(c, np.nan),
                                "h4": h[c], "absdiff": d, "ok": ok})
            log(f"parity L{L} t{t}: done")
            check(f"parity L{L} t{t}")
        clear_base(ctx)
    p = pd.DataFrame(out)
    mx = float(p["absdiff"].dropna().max()) if p["absdiff"].notna().any() else 0.0
    return p, bool(p["ok"].all()), mx


def strata_for(ctx, lut, L: int, fb: bool) -> dict:
    """{(fold) -> stratum array} aligned with the eval base rows (= pooled row order, both folds concatenated)."""
    from src.models import p4fg_gates as G
    from src.models import p4h_model as HM
    parts = []
    with HM.patched():
        for s in (2024, 2025):
            b = G.base_rows(ctx, s, L)
            parts.append(b[b["role"].isin(("eval",))][["pixel_id", "t0"]].copy())
            del b
            clear_base(ctx)
    b = pd.concat(parts, ignore_index=True)
    j = attach_sources(b, lut, L)
    return {"pixel_id": b["pixel_id"].to_numpy(), "t0": b["t0"].to_numpy(),
            "mw": j["mw"].to_numpy(), "ir": j["ir"].to_numpy(), "S": stratum(j["mw"], j["ir"], fb)}


def step_counts(ctx, lut) -> tuple[pd.DataFrame, dict]:
    from src.models import p4fg_gates as G
    from src.models import p4h_model as HM
    from src.models.p4fg import thr_col
    rows = []
    for L in (0, 30, 60):
        parts = []
        with HM.patched():
            for s in (2024, 2025):
                b = G.base_rows(ctx, s, L)
                parts.append(b[b["role"] == "eval"][["pixel_id", "t0", thr_col(2.5), thr_col(7.6)]].copy())
                del b
                clear_base(ctx)
        b = pd.concat(parts, ignore_index=True)
        j = attach_sources(b, lut, L)
        for defn, fb in (("primary", False), ("fallback", True)):
            S = stratum(j["mw"], j["ir"], fb)
            for t in (2.5, 7.6):
                y = b[thr_col(t)].to_numpy().astype(bool)
                for st in sorted(set(S)):
                    m = S == st
                    rows.append({"definition": defn, "lead_min": L, "threshold": t, "stratum": st,
                                 "n": int(m.sum()), "positives": int(y[m].sum())})
                rows.append({"definition": defn, "lead_min": L, "threshold": t, "stratum": "ALL",
                             "n": int(len(y)), "positives": int(y.sum())})
        log(f"counts L{L}: done")
        check(f"counts L{L}")
        clear_base(ctx)
    c = pd.DataFrame(rows)
    ir25 = {int(r.lead_min): int(r.positives) for r in c[(c["definition"] == "primary") & (c["stratum"] == "IR") &
                                                          (c["threshold"] == 2.5)].itertuples()}
    for L in (0, 30, 60):
        ir25.setdefault(L, 0)
    fb = fallback_decision(ir25)
    dec = {"rule_text_TASK_s2_3": FALLBACK_RULE_TEXT, "ir_positives_2p5_by_lead_pooled_folds": ir25,
           "min_positives": MIN_POS, "fallback_applies": fb,
           "verdict_strata": ["MW", "IR'"] if fb else ["MW", "IR"],
           "decided_before_any_stratified_skill_metric": True}
    log(f"fallback decision: IR positives@2.5 {ir25} -> fallback={fb}")
    return c, dec


def stratified(ctx, specs, lut, fb: bool) -> tuple[pd.DataFrame, pd.DataFrame]:
    import gc
    from src.models import metrics as M
    from src.models import p4e as PE
    defs = [("primary", False)] + ([("fallback", True)] if fb else [])
    mrows, drows = [], []
    for L in (0, 30, 60):
        S_by, keys = {}, None
        for defn, f in defs:
            st = strata_for(ctx, lut, L, f)
            keys = (st["pixel_id"], st["t0"])
            S_by[defn] = st["S"]
            del st
        for t in (2.5, 7.6):
            fr = frames_for(ctx, specs, L, t)
            if not (np.array_equal(keys[0], fr["v1B"]["pixel_id"].to_numpy()) and
                    np.array_equal(keys[1], fr["v1B"]["t0"].to_numpy())):
                raise Stop(f"stratum rows not aligned with pooled rows L{L} t{t}")
            for defn, f in defs:
                S = S_by[defn]
                for sname in ["ALL"] + sorted(set(S)):
                    if defn == "fallback" and sname in ("ALL", "MW", "MISSING"):
                        continue                       # identical to the primary definition
                    idx = np.arange(len(S)) if sname == "ALL" else np.flatnonzero(S == sname)
                    sub = lambda n: fr[n].iloc[idx].reset_index(drop=True)  # noqa: E731
                    yv = fr["v1B"]["y"].to_numpy()[idx]
                    base = {"definition": defn, "threshold": t, "lead_min": L, "stratum": sname,
                            "n": int(len(idx)), "positives": int(yv.sum())}
                    if len(idx) == 0:
                        mrows += [{**base, "model": n} for n in ("v1B", "Model1-B", "model_p4h", "persistence")]
                        continue
                    for n in ("v1B", "Model1-B", "model_p4h"):
                        j = sub(n)
                        mc = PE.metric_ci(ctx, j, t)
                        mrows.append({**base, "model": n, **{k: mc.get(k) for k in (
                            "base_rate", "csi", "pod", "far", "bias", "logloss_cal", "bss_cal", "ece_cal", "csi_lo",
                            "csi_hi")}})
                        if n == "v1B":
                            yp = np.nan_to_num(j["pers"].to_numpy("float64"), nan=-1.0) >= t
                            sc = M.scores(**M.contingency(j["y"].to_numpy(bool), yp))
                            mrows.append({**base, "model": "persistence", "base_rate": float(j["y"].mean()),
                                          **{k: float(sc[k]) for k in ("csi", "pod", "far", "bias")}})
                        del j
                    for comp, a, bname in (("model_p4h-Model1-B", "model_p4h", "Model1-B"),
                                           ("model_p4h-v1B", "model_p4h", "v1B")):
                        ja, jb = sub(a), sub(bname)
                        assert np.array_equal(ja["pixel_id"].to_numpy(), jb["pixel_id"].to_numpy())
                        assert np.array_equal(ja["t0"].to_numpy(), jb["t0"].to_numpy())
                        d = PE.paired(ctx, ja, jb, t)
                        drows.append({**base, "comparison": comp, "csi_diff": d["csi_diff"], "csi_lo": d["csi_lo"],
                                      "csi_hi": d["csi_hi"], "logloss_cal_diff": d["logloss_cal_diff"],
                                      "logloss_lo": d["logloss_lo"], "logloss_hi": d["logloss_hi"]})
                        del ja, jb
                    gc.collect()
                    check(f"strata L{L} t{t} {defn} {sname}")
            del fr
            clear_base(ctx)
            log(f"stratified L{L} t{t}: done")
    return pd.DataFrame(mrows), pd.DataFrame(drows)


def crosstab(ctx, lut) -> pd.DataFrame:
    from src.models import p4fg_gates as G
    from src.models import p4h_model as HM
    from src.models.p4fg import thr_col
    rows = []
    for L in (0, 30, 60):
        parts = []
        with HM.patched():
            for s in (2024, 2025):
                b = G.base_rows(ctx, s, L)
                parts.append(b[b["role"] == "eval"][["pixel_id", "t0", thr_col(2.5), thr_col(7.6)]].copy())
                del b
                clear_base(ctx)
        b = pd.concat(parts, ignore_index=True)
        j = attach_sources(b, lut, L)
        irb = pd.cut(j["ir"].astype("int64"), [-10000, -1, 0, 49, 100], labels=["fill", "0", "1-49", "50-100"])
        t = pd.DataFrame({"MWprecipSource": j["mw"].to_numpy(), "IRinfluence_bin": irb.astype(str),
                          "pos_2p5": b[thr_col(2.5)].to_numpy().astype(int),
                          "pos_7p6": b[thr_col(7.6)].to_numpy().astype(int)})
        g = t.groupby(["MWprecipSource", "IRinfluence_bin"]).agg(n=("pos_2p5", "size"), positives_2p5=("pos_2p5", "sum"),
                                                                 positives_7p6=("pos_7p6", "sum")).reset_index()
        g.insert(0, "lead_min", L)
        rows.append(g)
        clear_base(ctx)
    return pd.concat(rows, ignore_index=True)


def verdicts(diffs: pd.DataFrame, counts: pd.DataFrame, fb: bool) -> dict:
    ir_name, defn_ir = ("IR'", "fallback") if fb else ("IR", "primary")
    pm = diffs[diffs["comparison"] == "model_p4h-Model1-B"]
    cells, out = [], {}
    for t in (2.5, 7.6):
        labs = []
        for L in (0, 30, 60):
            def pick(sname, defn):
                r = pm[(pm["stratum"] == sname) & (pm["definition"] == defn) & np.isclose(pm["threshold"], t) &
                       (pm["lead_min"] == L)]
                if len(r) != 1:
                    raise Stop(f"verdict: {len(r)} rows for {sname}/{defn} L{L} t{t}")
                return r.iloc[0]
            mw, ir = pick("MW", "primary"), pick(ir_name, defn_ir)
            v, r = cell_verdict(mw, ir, int(mw["positives"]), int(ir["positives"]))
            cells.append({"threshold": t, "lead_min": L, "ir_stratum": ir_name,
                          "D_MW": float(mw["csi_diff"]), "D_MW_lo": float(mw["csi_lo"]), "D_MW_hi": float(mw["csi_hi"]),
                          "D_IR": float(ir["csi_diff"]), "D_IR_lo": float(ir["csi_lo"]), "D_IR_hi": float(ir["csi_hi"]),
                          "r": r, "positives_MW": int(mw["positives"]), "positives_IR": int(ir["positives"]),
                          "verdict": v})
            labs.append(v)
        out[str(t)] = headline(labs)
    return {"cells": cells, "headline_2p5": out["2.5"], "secondary_7p6": out["7.6"], "fallback_applies": fb,
            "ci_level": 0.90, "comparison": "model_p4h - Model 1-B (paired day-block bootstrap, p4e.paired)",
            "thesis_sentence_headline": THESIS[out["2.5"]], "rule": "TASK_P4H_IR.md v2 §3"}


# ============================================================================ main
def main() -> int:
    global GATE
    from src.models.rss_gate import RssGate
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    t_start = time.time()
    with RssGate(0.4) as gate:
        GATE = gate
        log(f"=== start {'selftest' if a.selftest else 'run'} ===")
        if a.selftest:
            ok = selftest()
            log(f"GATE 3.1 selftest {'PASS' if ok else 'FAIL'}")
            return 0 if ok else 2
        block_network()
        import psutil
        avail = psutil.virtual_memory().available / 2**30
        log(f"free RAM {avail:.3f} GB")
        if avail < 0.5:
            log("STOP free RAM < 0.5 GB")
            return 3
        sha = hashlib.sha256(TASK.read_bytes()).hexdigest()
        if sha != TASK_SHA:
            log(f"STOP TASK sha {sha}")
            return 3
        status = {"task_sha256": sha, "free_ram_gb_start": avail}
        try:
            ctx = make_ctx()
            specs, final = specs_for(ctx)
            log(f"specs: { {k: v for k, v in specs.items()} } model_p4h={final}")
            status["specs"] = {k: {str(s): v for s, v in d.items()} for k, d in specs.items()}
            status["model_p4h"] = final
            px = city_pixels()
            # days of every eval label window
            days = set()
            from src.models import p4fg_gates as G
            from src.models import p4h_model as HM
            for s in (2024, 2025):
                for L in (0, 30, 60):
                    with HM.patched():
                        b = G.base_rows(ctx, s, L)
                    fs = b.loc[b["role"] == "eval", "t0"] + pd.Timedelta(minutes=L)
                    days |= set(fs.dt.strftime("%Y-%m-%d").unique().tolist())
                    del b, fs
                    clear_base(ctx)
            days = sorted(days)
            log(f"bronze days needed: {len(days)} ({days[0]}..{days[-1]})")
            lut, miss = build_lut(days, px)
            log(f"bronze LUT rows={len(lut)} missing_days={miss}")
            status["bronze_days"] = len(days); status["bronze_missing_days"] = miss
            # 3.2 alignment
            al = step_alignment(ctx, specs, lut)
            al |= {"bronze_days": len(days), "bronze_missing_days": miss}
            (OUTD / "alignment.json").write_text(json.dumps(al, indent=1, default=str), encoding="utf-8")
            log(f"GATE 3.2 alignment {'PASS' if al['pass'] else 'FAIL'}")
            if not al["pass"]:
                raise Stop("alignment gate failed")
            # 3.3 parity
            par, ok, mx = step_parity(ctx, specs)
            par.to_csv(OUTD / "parity.csv", index=False)
            status["parity"] = {"cells": int(len(par)), "columns": int(par["column"].nunique()),
                                "rows": int(par["row"].nunique()), "max_absdiff": mx, "all_ok": ok,
                                "n_numeric_compared": int(par["absdiff"].notna().sum())}
            log(f"GATE 3.3 parity {'PASS' if ok else 'FAIL'} max_absdiff={mx:.3e} cells={len(par)}")
            if not ok:
                raise Stop("parity gate failed")
            # 3.4 counts + fallback
            cnt, dec = step_counts(ctx, lut)
            cnt.to_csv(OUTD / "strata_counts.csv", index=False)
            (OUTD / "fallback.json").write_text(json.dumps(dec, indent=1, ensure_ascii=False), encoding="utf-8")
            log("GATE 3.4 counts + fallback written")
            # 3.5 stratified metrics
            met, dif = stratified(ctx, specs, lut, dec["fallback_applies"])
            met.to_csv(OUTD / "strata_metrics.csv", index=False)
            dif.to_csv(OUTD / "paired_diffs.csv", index=False)
            crosstab(ctx, lut).to_csv(OUTD / "crosstab.csv", index=False)
            log("STEP 3.5 stratified metrics written")
            # 3.6 verdicts from paired_diffs.csv
            vd = verdicts(pd.read_csv(OUTD / "paired_diffs.csv"), cnt, dec["fallback_applies"])
            vd |= {"peak_rss_gb": gate.peak, "run_seconds": round(time.time() - t_start, 1)}
            (OUTD / "verdicts.json").write_text(json.dumps(vd, indent=1, ensure_ascii=False), encoding="utf-8")
            log(f"STEP 3.6 headline 2.5={vd['headline_2p5']} secondary 7.6={vd['secondary_7p6']}")
            status["result"] = "done"
        except Stop as e:
            status["result"] = f"STOP: {e}"
            log(f"STOP {e}")
        status |= {"peak_rss_gb": gate.peak, "run_seconds": round(time.time() - t_start, 1)}
        (OUTD / "run_status.json").write_text(json.dumps(status, indent=1, default=str), encoding="utf-8")
        log(f"=== end {status['result']} peak={gate.peak:.3f}GB {status['run_seconds']}s ===")
        return 0 if status["result"] == "done" else 2


if __name__ == "__main__":
    sys.exit(main())
