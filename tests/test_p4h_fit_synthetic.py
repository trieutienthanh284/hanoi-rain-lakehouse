"""P4H end to end on a SYNTHETIC lake (no real data; tiny LightGBM, 2 threads), driven by p4h_job.main as on the
runner: p4h_smoke (Himawari side table for the touched months, B0 / H-a / H-all / chain fits, sel-a/b/c, report gates,
race drill on sel-a, R2 self-verify -> SMOKE_OK.json), then p4h (2 parts; refuses without that SMOKE_OK.json) ->
SELECTION.json. The P4FG synthetic world (tests/test_p4fg_fit_synthetic.py) provides Gold, NWP and IMERG Silver; this
file adds the Himawari Silver + day manifests of the backfill sid, the backfill run in its real state after
3029cbd7c290 (STOP_LATENCY.json, no done.json; protocol amendment 1, one scan with an object 45 min late that must
never be used) and the P4FG source-run files (v1 (B) fold
predictions, Oracle B). The parity gate itself is tested in tests/test_p4h_job.py (35 items on the real configuration);
here it is stubbed because the synthetic configuration is deliberately not the pre-registered one."""
import copy
import io
import json

import numpy as np
import pandas as pd
import pytest

from src.gold import p4h_him as HG
from src.ingestion.himawari_isatss import STAT_COLUMNS
from src.models import cloud_train as CT
from src.models import p4b as PB
from src.models import p4d as PD
from src.models import p4fg as FG
from src.models import p4h as P4H
from src.models import p4h_amend as PA
from src.models import p4h_job as PJ
from src.models import p4h_model as PM
from src.realtime import common as C

import test_p4fg_fit_synthetic as W            # the P4FG synthetic world (same folder)

SRC = "lake/v1/runs/p4fg/b78c32e05627/files/reports/p4fg/"


def _cfg(smoke: bool) -> dict:
    c = W._cfg(smoke)
    c["p4h"] = P4H.load_cfg()
    return c


LATE = []                                                                        # key of the 45-min-late scan


def _write_him(store, c, rng):
    days = sorted({d + pd.Timedelta(days=k) for d in pd.to_datetime([str(x) for x in W._days(c)]) for k in (-1, 0)})
    pix = np.r_[W.CITY, W.RING]
    LATE.clear()
    for d in days:
        if d.year < 2024:
            continue
        keys = pd.date_range(d.tz_localize("UTC"), periods=144, freq="10min")
        keys = keys[rng.random(len(keys)) > 0.05]                                # a few missing scans
        lat = pd.Series(19.0, index=keys)
        if not LATE and d.date() in set(W._days(c)):                             # one scan: an object 45 min late
            LATE.append(keys[60])
            lat.iloc[60] = 45.0
        man = pd.DataFrame({"scan_key_time": np.repeat(keys, 8), "used": True})
        man["last_modified"] = man["scan_key_time"] + pd.to_timedelta(np.repeat(np.where(
            lat.to_numpy() > 30, 45.0, 19.0), 8) * np.tile([0.5] * 7 + [1.0], len(keys)), unit="min")
        W._put(store, f"{PM.MANIFEST_PREFIX}date={d.date().isoformat()}/manifest.parquet", man)
        n = len(pix)
        f = pd.DataFrame({"pixel_id": np.tile(pix, len(keys)), "scan_key_time": np.repeat(keys, n)})
        f["lastmod_max"] = f["scan_key_time"] + pd.to_timedelta(np.repeat(lat.to_numpy(), n), unit="min")
        f["available_time"] = np.maximum(f["lastmod_max"], f["scan_key_time"] + pd.Timedelta(minutes=20))
        f["n_objects"] = np.int16(8)
        for col in STAT_COLUMNS:
            f[col] = (rng.normal(260, 15, len(f)) if "frac" not in col else rng.random(len(f))).astype("float32")
        for col in ("scan_key_time", "available_time", "lastmod_max"):
            f[col] = f[col].astype("datetime64[us, UTC]")
        W._put(store, f"{PM.SILVER_PREFIX}date={d.date().isoformat()}/part.parquet", f)
    for d in HG.active_days(c["p4h"]):
        p = store / f"{PM.SILVER_PREFIX}date={d}/dq.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}", encoding="utf-8")
    p = store / "lake/v1/runs/himawari_backfill/3029cbd7c290/STOP_LATENCY.json"      # the real state (D251)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"pass": False, "n_gt30": 8}), encoding="utf-8")


def _write_source(store, c, rng):
    """P4FG source run files: v1 (B) fit JSON + fold predictions (all city rows of the fold season), Oracle B."""
    for s in (2024, 2025):
        ds = [d for d in W._days(c) if d.year == s]
        t0 = pd.DatetimeIndex(np.concatenate([pd.date_range(pd.Timestamp(d, tz="UTC"), periods=48, freq="30min").values
                                              for d in ds]), tz="UTC")
        for L in c["frames"]["lead_min"]:
            for t in (0.5, 2.5, 7.6):
                uid = PD.fit_id("v1b", s, L, t)
                o = pd.DataFrame({"pixel_id": np.tile(W.CITY, len(t0)), "t0": np.repeat(t0, len(W.CITY))})
                o["t0"] = o["t0"].astype("datetime64[us, UTC]")
                o["p_raw"] = rng.random(len(o)).astype("float32")
                W._put(store, SRC + f"oof/{uid}.parquet", o)
                p = store / (SRC + f"fit/{uid}.json")
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps({"unit": uid, "spec": "v1b", "platt": {"method": "platt", "a": 1.0, "b": 0.0},
                                         "cut": {"cut": 0.6}}), encoding="utf-8")
    ob = pd.DataFrame([{"oracle": True, "kind": "B", "threshold": t, "lead_min": L, "csi_oracle_b": 0.5,
                        "pod_oracle_b": 0.6} for t in (2.5, 7.6) for L in c["frames"]["lead_min"]])
    p = store / (SRC + "oracle/oracle_b.csv")
    p.parent.mkdir(parents=True, exist_ok=True)
    ob.to_csv(p, index=False)


def _parity_stub(ctx):
    p = FG.out_dir() / "parity_check.json"
    FG.write_json(p, {"result": "35/35", "pass": True, "stub": "synthetic configuration (see test_p4h_job.py)"})
    return [FG.rel(p)], {"parity": "35/35", "pass": True}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("HFL_P2B_EXCLUDE_SOURCES", "none")
    work, store = tmp_path / "ws", tmp_path / "store"
    monkeypatch.setattr(PB, "ROOT", work)
    monkeypatch.setattr(CT, "ROOT", work)
    monkeypatch.setattr(PD, "gate_g2", lambda ctx: ([], {"synthetic": True}))
    monkeypatch.setattr(PD, "pixel_sets", lambda ctx: (W.CITY, W.RING, {"ring_pixels": len(W.RING)}))
    monkeypatch.setitem(PM.GATES, "parity", _parity_stub)
    full, smoke = _cfg(False), _cfg(True)
    rng = np.random.default_rng(7)
    W._write_world(store, full, rng)
    _write_him(store, full, rng)
    _write_source(store, full, rng)
    orig = PM.Ctx.source_get

    def source_get(self, rel, dst=None):          # base rows of the "source run" = the same code's rows (equality)
        if rel.startswith("reports/p4fg/base/"):
            p = FG.root() / PM.OUT / "base" / rel.rsplit("/", 1)[1]
            return p, "same"
        return orig(self, rel, dst)
    monkeypatch.setattr(PM.Ctx, "source_get", source_get)
    return full, smoke, store, monkeypatch


def _drive(job, store, run_id, parts, rounds, extra=()):
    for k in range(rounds):
        rc = C.cli(PJ.main, ["--job", job, "--store", f"local:{store}", "--run-id", run_id, "--wait-minutes", "0",
                             "--part", f"{k % parts + 1}/{parts}"] + list(extra))
        assert rc == 0
        st = PJ.open_job_store(f"local:{store}", job)
        if "compare-done" in CT.done_units(st, job, run_id):
            return st
    raise AssertionError(f"{job} did not finish")


def test_smoke_then_full(world, capsys):
    full, smoke, store, mp = world
    mp.setattr(PM, "load_cfg", lambda smoke=False: copy.deepcopy(world[1] if smoke else world[0]))
    srid = PJ.run_id_for("p4h_smoke")
    # the full job refuses before the smoke
    assert C.cli(PJ.main, ["--job", "p4h", "--store", f"local:{store}", "--run-id", "fx", "--plan"]) == 2
    st = _drive("p4h_smoke", store, srid, 1, 3, ["--race-drill"])
    pre = f"lake/v1/runs/p4h_smoke/{srid}/"
    ok = json.loads(st.get(pre + "SMOKE_OK.json"))
    assert ok["parity"] == "35/35" and ok["verify_ok"] and ok["drill_ok"] and ok["code_sha"] == PM.code_sha()
    sel = json.loads(st.get(pre + "SELECTION.json"))
    assert sel["smoke"] and set(sel["steps"]) == {"h_a", "h_b", "h_c"} and sel["hid"] == PM.hid_for(full)
    assert sel["amendment_sha"] == PA.AMENDMENT_SHA
    am = json.loads(st.get(pre + f"files/{PM.AMEND_REL}"))
    late = pd.Timestamp(LATE[0]).isoformat()
    assert am["pass"] and am["unusable_scan_key_times"] == [late] and am["sid"] == PM.SID
    # Gold side table: touched months only, G2 = 0, rows = B0 rows, audit columns, put-if-absent prefix
    gk = sorted(k for k in st.list(HG.GOLD_PREFIX) if k.endswith("part.parquet"))
    assert len(gk) == len(PM.him_months(smoke)) and all(f"hid={PM.hid_for(full)}/" in k for k in gk)
    m = json.loads(st.get(gk[0].replace("part.parquet", "meta.json")))
    assert m["g2_violations"] == 0 and m["violations"] == 0 and m["rows"] == m["b0_rows"] and m["sid"] == PM.SID
    metas = [json.loads(st.get(k.replace("part.parquet", "meta.json"))) for k in gk]
    assert all(x["amendment_sha"] == PA.AMENDMENT_SHA and x["backfill_gate_path"] == "amendment_1" for x in metas)
    assert sum(x["n_unusable_scans"] for x in metas) >= 1 and any(late in x["unusable_scan_key_times"] for x in metas)
    for k in gk:                                                              # the late scan is never used
        gg = pd.read_parquet(io.BytesIO(st.get(k)), columns=["him_scan_key_time"])
        assert not (gg["him_scan_key_time"] == pd.Timestamp(LATE[0])).any()
    g = pd.read_parquet(io.BytesIO(st.get(gk[0])))
    assert list(g.columns) == HG.KEYS + HG.feature_names(full["p4h"]) + HG.AUDIT
    pt = g["t0"] + pd.Timedelta(minutes=10)
    assert not (g["him_scan_avail"] > pt).any() and not (g["him_prev_avail_max"] > pt).any()
    assert g["him_b13_min"].notna().mean() > 0.5
    fi = json.loads(st.get(pre + f"files/{PM.OUT}/fit/{PM.fit_id('habc', 2025, 30, 2.5)}.json"))
    assert fi["n_features"] == len(fi["features"]) and fi["features"][-27:] == HG.feature_names(full["p4h"])
    assert not [f for f in fi["features"] if f.startswith("oracle_")]
    capsys.readouterr()
    # ---- full run (2 parts): allowed now (SMOKE_OK of the same code)
    st2 = _drive("p4h", store, "fx", 2, 8)
    pre2 = "lake/v1/runs/p4h/fx/"
    sel2 = json.loads(st2.get(pre2 + "SELECTION.json"))
    assert not sel2["smoke"] and set(sel2["model_p4h_specs"]) == {"2024", "2025"}
    chain = [json.loads(st2.get(pre2 + f"files/{PM.OUT}/compare/sel_{x}.json")) for x in "abc"]
    for a, b in zip(chain, chain[1:]):
        assert b["current_before"] == a["current_after"]                      # current replaced only on accept
        assert (a["current_after"] != a["current_before"]) == a["accept"]
    tab = pd.read_csv(io.BytesIO(st2.get(pre2 + f"files/{PM.OUT}/compare/comparison_table_full.csv")))
    assert {"v1B", "Model1-B", "H-a", "H-b", "H-c", "H-all", "persistence"} <= set(tab["model"])
    assert {"fss_3x3", "fss_5x5", "dlogloss_vs_Model1-B"} <= set(tab.columns)
    gap = pd.read_csv(io.BytesIO(st2.get(pre2 + f"files/{PM.OUT}/compare/oracle_gap.csv")))
    assert gap["oracle"].all() and {"oracle_gap_csi", "gap_closed_vs_model1b"} <= set(gap.columns)
    cs = json.loads(st2.get(pre2 + f"files/{PM.OUT}/compare/selection.json"))
    assert {"pass", "complete"} <= set(cs["shadow_gate_model_p4h_vs_v1B"])
    b = json.loads(st2.get(pre2 + f"markers/{PD.base_id(2024, 0)}.done.json"))
    assert b["metrics"]["source_equal"] is True
    figs = {k.rsplit("/", 1)[1] for k in st2.list(pre2 + f"files/{PM.OUT}/figs/")}
    assert figs == {"csi_models.png", "selection_steps.png"}
    # the full run reused the smoke's Gold months (same hid): nothing rewritten, no other prefix written
    assert len([k for k in st2.list(HG.GOLD_PREFIX) if k.endswith("part.parquet")]) == len(PM.him_months(full))
    assert not st2.list("lake/v1/gold/met_training/table_v3_conv/") and not st2.list("lake/v1/serving/")
    for k in [k for k in st2.list(HG.GOLD_PREFIX) if k.endswith("part.parquet")]:   # amendment 1 in the full run
        gg = pd.read_parquet(io.BytesIO(st2.get(k)), columns=["him_scan_key_time"])
        assert not (gg["him_scan_key_time"] == pd.Timestamp(LATE[0])).any()
    assert FG.OUT == "reports/p4fg"                                           # module state restored
