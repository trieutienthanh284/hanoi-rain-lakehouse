"""P4H H6 REPLAY pkg=2026-12 (no real data, no network): source map + training-month assertion (no in-sample value),
outage blanking (p4h empty on 2025-10-12..31, reason himawari_outage), oos / reason / prob_scale, nested heavy rule,
row counts, invariants catch every injected defect, parity with pkg=2026-11b, refusal of h6 without SMOKE_OK.json of
the same code, refusal of h6_publish without PKG_READY.json / PKG_APPROVED.json (or with a tampered file), R2 write
prefixes per job, predict.load_v2_candidate("model_p4h"), workflow, fetch_run mirror only, earlier run ids unchanged;
one end-to-end run on a SYNTHETIC store: h6_smoke (race drill, SMOKE_OK.json) -> h6 in 2 parts (PKG_READY.json, serving
untouched) -> h6_publish after PKG_APPROVED.json. Not a flood model; labels IMERG (satellite estimate)."""
import hashlib
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import pytest
import yaml

from src.models import cloud_train as CT
from src.models import fetch_run as FR
from src.models import h6_job as HJ
from src.models import h6_replay as HR
from src.models import p4b as PB
from src.models import predict as P
from src.realtime import common as C

ROOT = Path(__file__).resolve().parents[1]
LEADS, THRS, PT, HV = [0, 30, 60], [0.5, 2.5, 7.6], 2.5, 7.6
PIX = np.arange(1000, 1137, dtype="int64")            # 137 synthetic display pixels, the first 47 are city
CITY = set(PIX[:47].tolist())
CUTS = {s: {f"F{L}_{HR.kstr(t)}": round(0.2 + 0.05 * i, 3) for i, (L, t) in enumerate((L, t) for L in LEADS
                                                                                      for t in THRS)}
        for s in HR.SOURCES}


# ---------------------------------------------------------------------------- synthetic partitions
def _getter(t0s, drop_t0=(), missing=()):
    """Synthetic predictions of one partition per source: v1 city pixels only; alarm = p >= cut (model_block nests 7.6)."""
    cache = {}
    t0s = pd.DatetimeIndex(t0s).astype("datetime64[ns, UTC]")
    keep = t0s[~t0s.isin(pd.DatetimeIndex(list(drop_t0)))] if len(drop_t0) else t0s

    def get(src, L, t):
        if src in missing:
            return None
        k = (src, L, t)
        if k not in cache:
            rng = np.random.default_rng(int(hashlib.sha256(repr(k).encode()).hexdigest()[:8], 16))
            px = PIX[:47] if src.startswith("v1") else PIX
            q = pd.DataFrame({"t0": np.repeat(keep.tz_convert(None).values, len(px)), "pixel_id": np.tile(px, len(keep))})
            q["t0"] = q["t0"].dt.tz_localize("UTC").astype("datetime64[ns, UTC]")
            q["p"] = rng.random(len(q))
            q["p_raw"] = q["p"] if src.startswith("v1") else rng.random(len(q))
            q["alarm"] = q["p"] >= CUTS[src][f"F{L}_{HR.kstr(t)}"]
            cache[k] = q
        return cache[k]
    return get


def synth_frame(t0s, event, get=None):
    t0s = pd.DatetimeIndex(t0s).astype("datetime64[ns, UTC]")
    t0 = pd.DatetimeIndex(np.repeat(t0s.tz_convert(None).values, len(PIX))).tz_localize("UTC")
    pix = np.tile(PIX, len(t0s))
    is_city = np.isin(pix, list(CITY))
    base = pd.DataFrame({"pixel_id": pix, "t0": t0, "is_city": is_city})
    base["t0"] = base["t0"].astype("datetime64[ns, UTC]")
    dates = t0.strftime("%Y-%m-%d").to_numpy()
    om = HR.outage_mask(dates) if event != "yagi" else np.zeros(len(t0), bool)
    get = get or _getter(t0s)
    mc = {m: HR.model_block(base, m, HR.source_keys(m, dates, event), get, LEADS, THRS, PT, HV, om)
          for m in HR.MODELS}
    al = HR.alias_block(mc["m1b"], LEADS, THRS, False, None, HV)
    n = len(t0)
    lab = np.where(dates >= "2025-10-01", "imerg_late", "imerg_final").astype(object)
    out = {"t0_utc": pd.Series(t0), "t0_local": t0.tz_convert("Asia/Ho_Chi_Minh").strftime("%Y-%m-%d %H:%M").to_numpy(),
           "pixel_id": pix, "lat": np.full(n, 21.0, "float32"), "lon": np.full(n, 105.8, "float32"),
           "is_city": is_city, "gsmap_gc_mmh": np.zeros(n, "float32"), "gsmap_age_min": np.full(n, 70, "float32"),
           "label_mmh": np.zeros(n, "float32"), "label_product": lab}
    ic = pd.DataFrame({"a6h_mm": np.zeros(n, "float32"), "a24h_mm": np.zeros(n, "float32"), "icon": "none",
                       "icon_product": "gsmap_now_gc", "a6h_mm_hindsight": np.zeros(n, "float32"),
                       "a24h_mm_hindsight": np.zeros(n, "float32"), "icon_hindsight": "none",
                       "icon_product_hindsight": "imerg_final"})
    return HR.assemble(out, mc, al, ic, event, False, LEADS, THRS)


def _inv(df, n_t0=48, prev=None):
    return HR.invariants(df, CUTS, n_t0, LEADS, THRS, PT, HV, prev)


# ---------------------------------------------------------------------------- source map
def test_source_map_has_no_in_sample_month():
    HR.assert_no_in_sample()
    assert HR.FINAL_MONTHS == HR.months("2024-05", "2024-10") + HR.months("2025-05", "2025-09")
    for s, d in HR.SOURCES.items():
        for mo in d["valid"]:
            assert mo not in HR.train_months(s, mo), (s, mo)
    assert "2024-09" not in HR.train_months("v1:oof2024", "2024-09")         # month-blocked CV fold
    assert "2024-08" in HR.train_months("v1:oof2024", "2024-09")
    assert "2025-10" not in HR.SOURCES["m1b:final"]["train"] and "2025-10" not in HR.SOURCES["p4h:final"]["train"]


def test_assert_no_in_sample_catches_a_bad_map(monkeypatch):
    bad = {**HR.SOURCES, "m1b:final": {**HR.SOURCES["m1b:final"], "valid": ["2025-09", "2025-10"]}}
    monkeypatch.setattr(HR, "SOURCES", bad)
    with pytest.raises(RuntimeError, match="in-sample"):
        HR.assert_no_in_sample()


def test_in_sample_rows_counts_wrong_sources():
    src = np.array(["m1b:final", "m1b:final", "m1b:fold2025", "v1:oof2024", "p4h:fold2024", ""], object)
    mon = np.array(["2025-10", "2025-09", "2024-09", "2024-09", "2025-07", "2025-10"], object)
    pres = np.array([True, True, True, True, True, False])
    # final on 2025-09 (training month), fold2025 on 2024 (its training season), fold2024 on 2025-07 (training month)
    assert HR.in_sample_rows(src, mon, pres) == 3


def test_source_keys_and_outage():
    d = np.array(["2025-05-01", "2025-09-30", "2025-10-01", "2025-10-11", "2025-10-12", "2025-10-31"])
    assert list(HR.source_keys("v1", d, "season")) == ["v1:test"] * 2 + ["v1:secondary"] * 4
    assert list(HR.source_keys("m1b", d, "season")) == ["m1b:fold2025"] * 2 + ["m1b:final"] * 4
    assert list(HR.source_keys("p4h", d, "season")) == ["p4h:fold2025"] * 2 + ["p4h:final"] * 2 + [""] * 2
    assert list(HR.outage_mask(d)) == [False] * 4 + [True] * 2
    y = np.array(["2024-09-06"])
    assert [HR.source_keys(m, y, "yagi")[0] for m in HR.MODELS] == ["v1:oof2024", "m1b:fold2024", "p4h:fold2024"]
    with pytest.raises(ValueError):
        HR.source_keys("v1", np.array(["2025-11-01"]), "season")
    assert HR.OUTAGE == ("2025-10-12", "2025-10-31")
    cfg = yaml.safe_load((ROOT / "configs/model_p4h.yaml").read_text(encoding="utf-8"))
    assert tuple(map(str, cfg["pre_registered"]["outage"]["period"])) == HR.OUTAGE


# ---------------------------------------------------------------------------- model block / partitions
def test_model_block_reasons_oos_and_nesting():
    df = synth_frame(HR.utc_day_t0("2025-10-20"), "season")              # outage day
    assert df[[c for c in df.columns if c.startswith("p_p4h_")]].isna().all().all()
    assert set(df["reason_p4h_F0"]) == {"himawari_outage"} and not df["oos_p4h"].any()
    assert set(df["prob_scale_p4h"]) == {""} and set(df["source_p4h"]) == {""}
    assert set(df["source_m1b"]) == {"m1b:final"} and set(df["prob_scale_m1b"]) == {"platt_final"}
    ring = ~df["is_city"]
    assert set(df.loc[ring, "reason_v1_F30"]) == {"v1_city_only"} and not df.loc[ring, "oos_v1"].any()
    assert set(df.loc[~ring, "reason_v1_F30"]) == {""} and df.loc[~ring, "oos_v1"].all()
    assert (df["p_raw_v1_2p5_F0"].fillna(-1) == df["p_v1_2p5_F0"].fillna(-1)).all()
    for m in ("v1", "m1b", "m2"):
        for L in LEADS:
            a25, a76 = df[f"alarm_{m}_2p5_F{L}"], df[f"alarm_{m}_7p6_F{L}"]
            assert not (a76 & ~a25).any()
            assert ((df[f"rain_class_{m}_F{L}"] == "heavy") == a76).all()
    d2 = synth_frame(HR.utc_day_t0("2025-10-08"), "season")              # final fit, before the outage
    assert set(d2["source_p4h"]) == {"p4h:final"} and d2["oos_p4h"].all()
    d3 = synth_frame(HR.utc_day_t0("2025-07-15"), "season")
    assert set(d3["prob_scale_p4h"]) == {"platt_fold"} and set(d3["source_v1"]) == {"v1:test", ""}


def test_invariants_pass_on_clean_partitions():
    for day in ("2025-07-15", "2025-09-30", "2025-10-08", "2025-10-20"):
        df = synth_frame(HR.utc_day_t0(day), "season")
        r = _inv(df)
        assert r["ok"], (day, r["counts"])
        assert r["rows"] == 48 * 137 and set(HR.PKG11B_COLUMNS) <= set(df.columns)
    y = synth_frame(HR.local_days_t0(["2024-09-07"]), "yagi")
    assert _inv(y)["ok"] and len(y) == 48 * 137
    assert _inv(synth_frame(HR.utc_day_t0("2025-10-20"), "season"))["p4h_outage_rows"] == 48 * 137


@pytest.mark.parametrize("defect,count_key", [
    ("heavy", "heavy_nesting"), ("p_range", "p_outside_01"), ("reason", "reason_vs_value"),
    ("scale", "prob_scale"), ("outage", "p4h_outage"), ("in_sample", "in_sample_values"),
    ("rows", "rows_vs_expected"), ("column", "missing_11b_columns"), ("alias", "alias p_m2_2p5_F0"),
    ("alarm", "alarm_vs_cut"), ("oos", "oos"), ("dup", "duplicate_keys")])
def test_invariants_catch_injected_defects(defect, count_key):
    df = synth_frame(HR.utc_day_t0("2025-10-20" if defect == "outage" else "2025-07-15"), "season")
    if defect == "heavy":
        i = df.index[~df["alarm_m1b_2p5_F0"]][0]
        df.loc[i, ["alarm_m1b_7p6_F0", "alarm_m2_7p6_F0"]] = True
        df.loc[i, ["rain_class_m1b_F0", "rain_class_m2_F0"]] = "heavy"
    elif defect == "p_range":
        df.loc[0, "p_p4h_0p5_F0"] = 1.5
    elif defect == "reason":
        df.loc[0, "reason_m1b_F0"] = "no_source_row"
    elif defect == "scale":
        df.loc[0, "prob_scale_p4h"] = "platt_final"
    elif defect == "outage":
        df.loc[0, "p_p4h_0p5_F0"] = 0.1
    elif defect == "in_sample":
        df["source_m1b"] = "m1b:final"                                        # final fit on a training month
        df["prob_scale_m1b"] = "platt_final"
    elif defect == "rows":
        df = df.iloc[:-137]
    elif defect == "column":
        df = df.drop(columns=["display_heavy_F30"])
    elif defect == "alias":
        df.loc[0, "p_m2_2p5_F0"] = 0.123456
    elif defect == "alarm":
        i = df.index[df["p_v1_0p5_F0"] < CUTS["v1:test"]["F0_0p5"] - 0.01][0]
        df.loc[i, "alarm_v1_0p5_F0"] = True
    elif defect == "oos":
        df.loc[0, "oos_m1b"] = False
    elif defect == "dup":
        df = pd.concat([df.iloc[:-1], df.iloc[:1]], ignore_index=True)
    r = _inv(df)
    assert not r["ok"] and r["counts"].get(count_key, 0) > 0, r["counts"]


def test_missing_source_fails_gap_budget_documented_gaps_pass():
    day = HR.utc_day_t0("2025-07-15")
    gone = synth_frame(day, "season", _getter(day, missing=("m1b:fold2025",)))
    r = _inv(gone)
    assert not r["ok"] and r["counts"]["gaps_over_budget"] > 0
    assert set(gone["reason_m1b_F0"]) == {"no_source_row"}
    edge = synth_frame(day, "season", _getter(day, drop_t0=list(day[-2:])))       # 2 t0 without a frame value
    r = _inv(edge)
    assert r["ok"], r["counts"]
    assert r["gaps_no_source_row"]["m1b_F60"] == 2 * 137 and r["gaps_no_source_row"]["v1_F0"] == 2 * 47


def test_parity_with_previous_package():
    df = synth_frame(HR.utc_day_t0("2025-09-30"), "season")
    prev = df[HR.PKG11B_COLUMNS].iloc[:500].copy()
    prev["event"] = "wet0930"
    r = _inv(df, prev=prev)
    assert r["ok"] and r["parity_11b"]["rows_compared"] == 500 and not r["parity_11b"]["mismatch"]
    prev.loc[3, "p_m2_2p5_F30"] = 0.999
    prev.loc[4, "icon"] = "high"
    r = _inv(df, prev=prev)
    assert not r["ok"] and r["parity_11b"]["mismatch"] == {"p_m2_2p5_F30": 1, "icon": 1}


def test_parity_oos_flag_only_where_the_model_has_a_value():
    """h6_smoke 91296ed38ecb, 2025-09-30: pkg=2026-11b wrote oos_v1 = True on every row of an event, also on the ring
    pixels where v1 (city-only) has no value; replay-v2 writes False there. Not a parity failure (D262); a differing
    flag on a row WITH a v1 value still is."""
    df = synth_frame(HR.utc_day_t0("2025-09-30"), "season")
    prev = df[HR.PKG11B_COLUMNS].copy()
    prev["event"] = "wet0930"
    ring = (df["source_v1"].astype(str) == "").to_numpy()
    assert ring.any() and not df.loc[ring, "oos_v1"].any()
    prev.loc[ring, "oos_v1"] = True                                  # the pkg=2026-11b constant
    r = _inv(df, prev=prev)
    assert r["ok"], r["counts"]
    assert r["parity_11b"]["oos_rows_without_value_skipped"]["oos_v1"] == int(ring.sum())
    i = int(np.flatnonzero(~ring)[0])
    prev.loc[i, "oos_v1"] = False                                    # a row that carries a v1 value
    r = _inv(df, prev=prev)
    assert not r["ok"] and r["parity_11b"]["mismatch"] == {"oos_v1": 1}


def test_final_fit_sources_fetch_the_nwp_gold_once(monkeypatch):
    """h6_smoke 91296ed38ecb failed at d-2025-10-08: the final-fit features read table_v2_nwp from the local Gold,
    which a fresh runner does not have. The 2025-10 sources fetch it (once per loader) before predicting."""
    calls = []

    class Src:
        def __init__(self, name):
            self.name = name

        def fetch_nwp(self):
            calls.append(self.name)
            return 0

    ld = HR.Loaders.__new__(HR.Loaders)
    ld.ctx, ld.cache, ld.nwp_done = None, {}, set()
    ld.lo, ld.hi = pd.Timestamp("2025-10-01", tz="UTC"), pd.Timestamp("2025-10-02", tz="UTC")
    ld.cs = {"p4fg_final": Src("p4fg_final"), "p4h_final": Src("p4h_final")}
    monkeypatch.setattr(HR.Loaders, "ensure_final", lambda self, *a: None)
    t0 = pd.date_range("2025-10-01", periods=2, freq="30min", tz="UTC")
    fake = pd.DataFrame({"pixel_id": [1, 1], "t0": t0, "p_cal": [0.1, 0.2], "p_raw": [0.1, 0.2], "alarm": [False, True]})

    def fp(ctx, model, L, thr, months):
        assert calls and calls[-1] == ctx.name, "final_preds called before the NWP Gold was fetched"
        return fake.copy()
    monkeypatch.setattr(HR.RP, "final_preds", fp)
    for L in (0, 30):
        for t in (0.5, 2.5):
            q = ld.get("m1b:final", L, t)
            assert len(q) == 2 and list(q["p"]) == [0.1, 0.2]
    assert calls == ["p4fg_final"]


def test_row_counts_days_and_units():
    assert len(HR.season_days()) == 184 and HR.season_days()[0] == "2025-05-01" and HR.season_days()[-1] == "2025-10-31"
    assert len(HR.utc_day_t0("2025-07-15")) == 48
    y = HR.local_days_t0(["2024-09-06", "2024-09-07", "2024-09-08"])
    assert len(y) == 144 and str(y[0]) == "2024-09-05 17:00:00+00:00"
    full = HR.units(False)
    assert [u.id for u in full] == ["src", "m-2025-05", "m-2025-06", "m-2025-07", "m-2025-08", "m-2025-09",
                                    "m-2025-10", "yagi", "pkg"]
    assert sum(len(u.params.get("days", [])) for u in full) == 184
    assert next(u for u in full if u.id == "yagi").params["days_local"] == ["2024-09-06", "2024-09-07", "2024-09-08"]
    sm = HR.units(True)
    assert [u.id for u in sm] == ["src", "d-2025-07-15", "d-2025-09-30", "d-2025-10-08", "d-2025-10-20", "yagi", "pkg"]
    for smoke in (True, False):
        e = HR.choose_parts(smoke, HR.units(smoke))
        assert e["max_part_minutes"] <= 0.8 * 250 and e["within_hard"]
    assert HR.choose_parts(False, full)["parts"] == 2


# ---------------------------------------------------------------------------- jobs, stores, prefixes
def _store(root):
    st = C.open_store(f"local:{root}", {"remote": {"realtime_prefix": "lake/v1/", "status_prefix": "lake/v1/",
                                                   "bucket_env": "R2_BUCKET"}})
    st.allowed = ("lake/v1/",)
    return st


def test_r2_prefixes_per_job(tmp_path):
    want = {"h6_smoke": ("lake/v1/runs/h6_smoke/",), "h6": ("lake/v1/runs/h6/",),
            "h6_publish": ("lake/v1/serving/replay/pkg=2026-12/",)}
    for job, pre in want.items():
        assert HJ.allowed_prefixes(job) == pre
        st = HJ.open_job_store(f"local:{tmp_path / job}", job)
        assert st.put(pre[0] + "x.json", b"{}") == "uploaded"
        for bad in ("lake/v1/serving/replay/pkg=2026-11b/x.json", "lake/v1/serving/replay/pkg=2026-11/x.json",
                    "lake/v1/runs/p4h/x.json", "lake/v1/gold/x.json"):
            with pytest.raises(C.KeyRefused):
                st.put(bad, b"{}")
    with pytest.raises(C.KeyRefused):
        HJ.open_job_store(f"local:{tmp_path / 'a'}", "h6").put("lake/v1/serving/replay/pkg=2026-12/x", b"1")
    with pytest.raises(C.KeyRefused):
        HJ.open_job_store(f"local:{tmp_path / 'b'}", "h6_smoke").put("lake/v1/runs/h6/x", b"1")
    assert HJ.SERVING_PREFIX == HR.SERVING_PREFIX and HR.PACKAGE == "pkg=2026-12"
    assert HR.READ_ONLY_PACKAGES == ("pkg=2026-11", "pkg=2026-11b")


def _no_src(monkeypatch):
    monkeypatch.setattr(HR, "check_static", lambda cfg: {})
    monkeypatch.setattr(HR, "check_sources", lambda store, cfg: SRC)


SRC = {"union_adopted_for_model2": False, "cuts": CUTS,
       "prev_events": {"yagi": {"days_local": ["2024-09-06", "2024-09-07", "2024-09-08"], "rows": 19728,
                                "label_product": "imerg_final"},
                       "wet0930": {"days_local": ["2025-09-30"], "rows": 6576, "label_product": "imerg_final"},
                       "wettest3": {"days_local": ["2025-08-26", "2025-09-29", "2025-06-21"], "rows": 19728,
                                    "label_product": "imerg_final"},
                       "matmo": {"days_local": ["2025-10-06", "2025-10-07"], "rows": 13152,
                                 "label_product": "imerg_late"}}}


def test_h6_refuses_without_smoke_ok_of_the_same_code(tmp_path, monkeypatch, capsys):
    _no_src(monkeypatch)
    store = tmp_path / "store"
    args = ["--job", "h6", "--part", "1/2", "--store", f"local:{store}", "--plan"]
    assert C.cli(HJ.main, args) == 2 and "SMOKE_OK" in capsys.readouterr().out
    good = {"verify_ok": True, "drill_ok": True, "invariants_ok": True, "code_sha": HR.code_sha()}
    k = store / HJ.smoke_ok_key()
    k.parent.mkdir(parents=True)
    for bad in ({**good, "code_sha": "x"}, {**good, "invariants_ok": False}, {**good, "drill_ok": False}):
        k.write_text(json.dumps(bad), encoding="utf-8")
        assert C.cli(HJ.main, args) == 2
    k.write_text(json.dumps(good), encoding="utf-8")
    assert C.cli(HJ.main, args) == 0
    assert C.cli(HJ.main, ["--job", "h6", "--store", f"local:{store}", "--race-drill", "--plan"]) == 2
    assert C.cli(HJ.main, ["--job", "h6_publish", "--store", f"local:{store}", "--race-drill"]) == 2
    assert not any(p for p in store.rglob("*") if "serving" in p.as_posix())


def test_static_check_refuses_smoke_config_and_wrong_outage(monkeypatch):
    from src.models import p4h_final as PF
    from src.models import p4h_model as PM
    monkeypatch.setattr(PF, "check_static", lambda cfg: {"ids": {}})
    cfg = PM.load_cfg(smoke=False)
    assert HR.check_static(cfg)["outage"] == HR.OUTAGE
    with pytest.raises(RuntimeError, match="smoke"):
        HR.check_static({**cfg, "smoke": True})
    monkeypatch.setattr(HR, "OUTAGE", ("2025-10-11", "2025-10-31"))
    with pytest.raises(RuntimeError, match="outage"):
        HR.check_static(cfg)


def _stage(st, rid, files):
    """A staged h6 package (as gate pkg writes it) + PKG_READY.json; returns PKG_READY bytes."""
    stage = CT.file_key("h6", rid, HR.STAGING) + "/"
    man = {"package": HR.PACKAGE, "files": {}, "side_files": {}}
    for rel, b in files.items():
        st.put(stage + rel, b)
        (man["files"] if rel.endswith(".parquet") else man["side_files"])[rel] = (
            {"sha256": hashlib.sha256(b).hexdigest(), "rows": 1, "bytes": len(b)} if rel.endswith(".parquet")
            else hashlib.sha256(b).hexdigest())
    mb = json.dumps(man).encode()
    st.put(stage + "_manifest.json", mb)
    ready = {"job": "h6", "run_id": rid, "package": HR.PACKAGE, "manifest_sha256": hashlib.sha256(mb).hexdigest(),
             "smoke": False}
    rb = json.dumps(ready).encode()
    st.put(HJ.pkg_ready_key(rid), rb)
    return rb


def test_h6_publish_refusals_and_copy(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(CT, "ROOT", tmp_path / "work")       # step summary goes to tmp, never the repo's cloud_out/
    root = tmp_path / "store"
    st = _store(root)
    rid = "r6"
    pub = ["--job", "h6_publish", "--store", f"local:{root}", "--h6-run", rid]
    assert C.cli(HJ.main, pub) == 2 and "PKG_READY.json missing" in capsys.readouterr().out
    files = {"season/date=2025-07-15/replay.parquet": b"P1", "events/yagi/replay.parquet": b"P2",
             "column_dictionary.json": b"{}", "invariants.json": b"{}", "events/index.json": b"{}"}
    rb = _stage(st, rid, files)
    assert C.cli(HJ.main, pub) == 2 and "PKG_APPROVED.json missing" in capsys.readouterr().out
    ak = HJ.pkg_approved_key(rid)
    good = {"run_id": rid, "package": HR.PACKAGE, "approved": True, "pkg_ready_sha256": hashlib.sha256(rb).hexdigest()}
    (root / ak).write_text(json.dumps({**good, "pkg_ready_sha256": "0" * 64}), encoding="utf-8")
    assert C.cli(HJ.main, pub) == 2                                             # approval of another PKG_READY
    (root / ak).write_text(json.dumps({**good, "approved": False}), encoding="utf-8")
    assert C.cli(HJ.main, pub) == 2
    (root / ak).write_text(json.dumps(good), encoding="utf-8")
    tam = root / (CT.file_key("h6", rid, HR.STAGING) + "/events/yagi/replay.parquet")
    tam.write_bytes(b"XX")                                                      # tampered staged file
    assert C.cli(HJ.main, pub) == 2 and "sha256 differs" in capsys.readouterr().out
    assert not (root / HR.SERVING_PREFIX).exists()
    tam.write_bytes(b"P2")
    assert C.cli(HJ.main, pub + ["--plan"]) == 0 and not (root / HR.SERVING_PREFIX).exists()
    assert C.cli(HJ.main, pub) == 0
    for rel, b in files.items():
        assert (root / (HR.SERVING_PREFIX + rel)).read_bytes() == b
    chk = json.loads((root / (HR.SERVING_PREFIX + "_publish_check.json")).read_text(encoding="utf-8"))
    assert chk["verified"] == len(files) + 1 and not chk["mismatch"]
    assert C.cli(HJ.main, pub) == 0                                             # identical bytes: no overwrite
    written = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    assert not any(k.startswith("lake/v1/runs/h6_publish/") for k in written)


def test_end_to_end_smoke_then_h6_then_publish(tmp_path, monkeypatch, capsys):
    """Synthetic partitions (assemble = production code) through the real driver, claims, markers and gates."""
    work, root = tmp_path / "ws", tmp_path / "store"
    monkeypatch.setattr(PB, "ROOT", work)
    monkeypatch.setattr(CT, "ROOT", work)
    _no_src(monkeypatch)
    monkeypatch.setattr(HR, "budget_check", lambda store, gb: {"r2_total_gb": 0.0, "projected_total_gb": gb})
    monkeypatch.setattr(HR, "Loaders", lambda ctx, lo, hi: None)
    monkeypatch.setattr(HR, "build_frame", lambda ctx, t0s, hind, loaders, event, gcache: synth_frame(t0s, event))
    seen = []

    def prev_rows(ctx, cache, prev_events, t0s, yagi):
        seen.append(yagi)
        df = synth_frame(t0s, "yagi" if yagi else "season")[HR.PKG11B_COLUMNS]
        return df.iloc[: len(df) // 3].assign(event="prev")
    monkeypatch.setattr(HR, "prev_rows", prev_rows)
    s = f"local:{root}"
    assert C.cli(HJ.main, ["--job", "h6", "--store", s, "--plan"]) == 2          # no smoke yet
    assert C.cli(HJ.main, ["--job", "h6_smoke", "--store", s, "--race-drill"]) == 0
    srid = HJ.run_id_for("h6_smoke")
    sp = root / CT.run_prefix("h6_smoke", srid)
    ok = json.loads((sp / "SMOKE_OK.json").read_text(encoding="utf-8"))
    assert ok["verify_ok"] and ok["drill_ok"] and ok["invariants_ok"] and ok["code_sha"] == HR.code_sha()
    assert (sp / "PKG_READY.json").is_file() and True in seen and False in seen
    man = json.loads((sp / "files" / HR.STAGING / "_manifest.json").read_text(encoding="utf-8"))
    assert man["rows"] == 5 * 48 * 137 and len(man["files"]) == 5 and man["smoke"]
    assert "p_m1b_2p5_F0" in man["added_columns"] and "p_p4h_7p6_F60" in man["added_columns"]
    inv = json.loads((sp / "files" / HR.STAGING / "invariants.json").read_text(encoding="utf-8"))
    assert inv["p4h_empty_days"] == ["2025-10-20"] == inv["outage_days"]
    rid = HJ.run_id_for("h6")
    a1 = ["--job", "h6", "--store", s, "--part", "1/2", "--wait-minutes", "0"]
    a2 = ["--job", "h6", "--store", s, "--part", "2/2", "--wait-minutes", "0"]
    assert C.cli(HJ.main, a1) == 0 and C.cli(HJ.main, a2) == 0
    assert C.cli(HJ.main, ["--job", "h6", "--store", s, "--part", "1/1"]) == 2   # other part count, same run
    fp = root / CT.run_prefix("h6", rid)
    ready_b = (fp / "PKG_READY.json").read_bytes()
    ready = json.loads(ready_b)
    assert ready["rows"] == 187 * 48 * 137 and ready["partitions"] == 185 and not ready["smoke"]
    idx = json.loads((fp / "files" / HR.STAGING / "events" / "index.json").read_text(encoding="utf-8"))
    assert idx["events"]["matmo"]["partitions"] == ["season/date=2025-10-05/replay.parquet",
                                                    "season/date=2025-10-06/replay.parquet",
                                                    "season/date=2025-10-07/replay.parquet"]
    assert all(idx["events"][e]["in_this_package"] for e in ("wet0930", "wettest3", "matmo"))
    assert not (root / HR.SERVING_PREFIX).exists()                              # h6 never writes serving/
    pub = ["--job", "h6_publish", "--store", s]
    assert C.cli(HJ.main, pub) == 2                                             # not approved yet
    (fp / "PKG_APPROVED.json").write_text(json.dumps({"run_id": rid, "package": HR.PACKAGE, "approved": True,
                                                      "pkg_ready_sha256": hashlib.sha256(ready_b).hexdigest()}),
                                          encoding="utf-8")
    assert C.cli(HJ.main, pub) == 0
    served = sorted(p.relative_to(root / HR.SERVING_PREFIX).as_posix() for p in (root / HR.SERVING_PREFIX).rglob("*")
                    if p.is_file())
    assert len([x for x in served if x.endswith(".parquet")]) == 185 and "_manifest.json" in served
    d = pd.read_parquet(root / HR.SERVING_PREFIX / "season/date=2025-10-15/replay.parquet")
    assert d["p_p4h_2p5_F0"].isna().all() and set(d["reason_p4h_F0"]) == {"himawari_outage"}
    assert d["p_m1b_2p5_F0"].notna().all() and set(d["prob_scale_m1b"]) == {"platt_final"}


def test_stop_file_when_an_invariant_fails(tmp_path, monkeypatch):
    work, root = tmp_path / "ws", tmp_path / "store"
    monkeypatch.setattr(PB, "ROOT", work)
    monkeypatch.setattr(CT, "ROOT", work)
    _no_src(monkeypatch)
    monkeypatch.setattr(HR, "budget_check", lambda store, gb: {"r2_total_gb": 0.0, "projected_total_gb": gb})
    monkeypatch.setattr(HR, "Loaders", lambda ctx, lo, hi: None)
    monkeypatch.setattr(HR, "prev_rows", lambda *a: pd.DataFrame())

    def bad_frame(ctx, t0s, hind, loaders, event, gcache):
        df = synth_frame(t0s, event)
        df.loc[0, "p_p4h_0p5_F0"] = 0.5 if str(t0s[0].date()) == "2025-10-20" else df.loc[0, "p_p4h_0p5_F0"]
        return df
    monkeypatch.setattr(HR, "build_frame", bad_frame)
    assert C.cli(HJ.main, ["--job", "h6_smoke", "--store", f"local:{root}", "--wait-minutes", "0"]) == 1
    sp = root / CT.run_prefix("h6_smoke", HJ.run_id_for("h6_smoke"))
    assert (sp / "STOP_INVARIANTS.json").is_file()
    assert not (sp / "PKG_READY.json").exists() and not (sp / "SMOKE_OK.json").exists()


# ---------------------------------------------------------------------------- predict, fetch_run, workflow, run ids
def _pack(root, model, run, feats=("gc_k0", "him_b13_min")):
    rng = np.random.default_rng(0)
    X = rng.random((300, len(feats))).astype("float32")
    for L in (0, 30, 60):
        for t in (0.5, 2.5, 7.6):
            b = lgb.train({"objective": "binary", "verbose": -1, "num_threads": 1, "min_data_in_leaf": 10},
                          lgb.Dataset(X, (X[:, 0] * 10 >= t).astype(int)), num_boost_round=3)
            d = root / model / f"lead{L}_thr{P.kstr(t)}"
            d.mkdir(parents=True)
            (d / "model.txt").write_text(b.model_to_string(), encoding="utf-8")
            (d / "meta.json").write_text(json.dumps({"model": model, "lead_min": L, "threshold": t, "run_id": run,
                                                     "features": list(feats), "platt": {"method": "platt", "a": 1.0,
                                                                                         "b": 0.0},
                                                     "cut": {"cut": 0.5}}), encoding="utf-8")


def test_predict_loads_model_p4h_default_stays_model1b(tmp_path):
    assert P.V2_MODELS == ("model2", "model1b", "model_p4h")
    _pack(tmp_path, "model_p4h", "d06c50445fa9")
    _pack(tmp_path, "model1b", "0d1494a0c6bd", feats=("gc_k0",))
    mv = P.load_v2_candidate("model_p4h", root=tmp_path)
    assert mv.model == "model_p4h" and mv.run_id == "d06c50445fa9" and mv.leads == [0, 30, 60]
    rows = pd.DataFrame({"pixel_id": [1, 2], "t0": pd.Timestamp("2025-07-01", tz="UTC"), "lead_min": 0,
                         "gc_k0": [0.1, 0.9], "him_b13_min": [np.nan, 230.0]})
    out = P.predict_v2_candidate(rows, mv, leads=[0])
    assert len(out) == 2 and out["p_2p5"].between(0, 1).all()
    (tmp_path / "selection_source.json").write_text(json.dumps({"model2": "Model1-B"}), encoding="utf-8")
    assert P.load_v2_candidate(root=tmp_path).model == "model1b"
    with pytest.raises(ValueError):
        P.load_v2_candidate("model3", root=tmp_path)


def test_fetch_run_mirrors_h6_and_installs_nothing(tmp_path):
    assert set(FR.H6_JOBS) <= set(FR.MIRROR_ONLY_JOBS) and "h6_publish" not in FR.H6_JOBS
    assert FR.mirror_dir(tmp_path, "h6", "r1") == tmp_path / "reports" / "p4h" / "cloud" / "h6" / "r1"
    root = tmp_path / "store"
    st = _store(root)
    rid = "r1"
    st.put(CT.file_key("h6", rid, "models/v2_candidate/model_p4h/lead0_thr0p5/model.txt"), b"m")
    st.put(CT.file_key("h6", rid, f"{HR.STAGING}/_manifest.json"), b"{}")
    dest = tmp_path / "dest"
    assert C.cli(FR.main, ["--job", "h6", "--run-id", rid, "--store", f"local:{root}", "--dest-root", str(dest)]) == 0
    assert not (dest / "models").exists()
    assert (dest / "reports/p4h/cloud/h6/r1/files" / HR.STAGING / "_manifest.json").is_file()


def test_workflow_three_jobs_and_guards():
    wf = yaml.safe_load((ROOT / ".github/workflows/train.yml").read_text(encoding="utf-8"))
    txt = (ROOT / ".github/workflows/train.yml").read_text(encoding="utf-8")
    assert {"h6_smoke", "h6", "h6_publish"} <= set(wf[True]["workflow_dispatch"]["inputs"]["job"]["options"])
    steps = {s.get("name"): s for s in wf["jobs"]["train"]["steps"]}
    assert "python -m src.models.h6_job" in steps["H6 REPLAY"]["run"]
    assert steps["H6 REPLAY"]["if"] == "${{ startsWith(inputs.job, 'h6') }}"
    for n in ("Train", "Step summary"):
        assert "!startsWith(inputs.job, 'h6')" in steps[n]["if"]
    for n in ("Himawari backfill", "P4H model", "P4H final fit"):
        assert "'h6'" not in steps[n]["if"] and not "h6".startswith(("himawari", "p4h"))
    assert "tests/test_h6_replay.py tests/test_p4b_race.py" in txt
    assert "OUTCOME: ${{ steps.h6.outcome }}" in txt


def test_earlier_run_ids_unchanged_and_h6_ids_distinct():
    from src.models import p4h_final_job as PFJ
    from src.models import p4h_job as PJ
    assert CT.run_id_for("p4fg_final") == "0d1494a0c6bd" and CT.run_id_for("p4fg") == "62d8a811ac58"
    assert PJ.run_id_for("p4h") == "c1858f5d8e56" and PFJ.run_id_for("p4h_final") == "d06c50445fa9"
    ids = {j: HJ.run_id_for(j) for j in HJ.JOBS}
    assert len(set(ids.values())) == 3 and all(re_hex(v) for v in ids.values())
    assert {"src/models/p4fg_replay.py", "src/models/h6_replay.py", "src/models/h6_job.py",
            "configs/flood_indicator.yaml"} <= set(HR.CODE_FILES)


def re_hex(v: str) -> bool:
    return len(v) == 12 and all(c in "0123456789abcdef" for c in v)
