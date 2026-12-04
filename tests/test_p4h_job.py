"""P4H H3 job structure (no data, no network): pre-registration guard, feature lists, unit graph and stages, selection
chain (pure, boundaries of accept_all), loader join, parity on the 35 pre-registered items (MATCH on the real
configuration; mutated config -> STOP), R2 write prefixes exactly as approved, refusals of p4h without a passing smoke,
planning limits, workflow and fetch_run, run-id independence of the running Himawari backfill; amendment 1 (D253):
amend-check unit (pass -> amend_latency.json, fail -> STOP_AMEND.json), pre-run gate on the STOP_LATENCY path, Silver vs
manifest cross-check (mismatch -> STOP), amendment hash guard of load_cfg."""
import copy
import io
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from src.gold import p4h_him as HG
from src.models import cloud_train as CT
from src.models import fetch_run as FR
from src.models import himawari_job as HJ
from src.models import p4b as PB
from src.models import p4d as PD
from src.models import p4fg as FG
from src.models import p4fg_gates as G
from src.models import p4h as P4H
from src.models import p4h_amend as PA
from src.models import p4h_job as PJ
from src.models import p4h_model as PM
from src.realtime import common as C

ROOT = Path(__file__).resolve().parents[1]
FULL = PM.load_cfg(smoke=False)
SMOKE = PM.load_cfg(smoke=True)
PR = PM.prereg(FULL)
B0F = list(PR["base_model"]["features"])
APPROVED = {"lake/v1/runs/p4h_smoke/", "lake/v1/runs/p4h/", "lake/v1/gold/met_training/table_v4_him/"}


def test_prereg_guard_and_configs(tmp_path, monkeypatch):
    assert FULL["p4h"]["pre_registered"] == SMOKE["p4h"]["pre_registered"]
    raw = yaml.safe_load(P4H.CFG_PATH.read_text(encoding="utf-8"))
    raw["pre_registered"]["selection"]["accept_all"]["every_frame_pod_7p6_diff_min"] = -0.05
    p = tmp_path / "m.yaml"
    p.write_text(yaml.safe_dump(raw), encoding="utf-8")
    monkeypatch.setattr(P4H, "CFG_PATH", p)
    with pytest.raises(RuntimeError, match="stop and ask"):
        PM.load_cfg()
    # the smoke is the P4FG smoke definition (configs/model_p4fg.yaml smoke block)
    assert PM.folds(SMOKE) == [2025] and PM.leads(SMOKE) == [30] and PM.thresholds(SMOKE) == [2.5, 7.6]
    assert FG.smoke_days(SMOKE) and PM.him_months(SMOKE) == [(2024, 9), (2024, 10), (2025, 7), (2025, 10)]
    assert PM.folds(FULL) == [2024, 2025] and PM.leads(FULL) == [0, 30, 60] and len(PM.him_months(FULL)) == 12
    assert FG.gold_id(FULL) == PR["source"]["gold_id"] and FG.gold_id(SMOKE) == FG.gold_id(FULL)
    assert PM.hid_for(SMOKE) == PM.hid_for(FULL)


def test_feature_lists_exact_names_and_order():
    fl = PM.feature_lists(B0F, FULL)
    g = PR["features"]["groups"]
    assert len(fl["B0"]) == 99 and fl["B0"] == B0F
    assert fl["B0+H-a"] == B0F + g["h_a"] and fl["B0+H-b"] == B0F + g["h_b"] and fl["B0+H-c"] == B0F + g["h_c"]
    assert fl["H-all"] == B0F + g["h_a"] + g["h_b"] + g["h_c"] and len(fl["H-all"]) == 126
    assert PM.him_cols(FULL, "ca") == g["h_a"] + g["h_c"]                       # canonical order a, b, c
    assert PM.spec_def("hab")["him"] == "ab" and PM.spec_def("b15x500") == FG.spec_def("b15x500")
    assert not [c for c in B0F if c.startswith(("him_", "oracle_", "nwp_conv_"))]
    for sp in ("ha", "hab", "habc", "hc"):                                     # oracle isolation as P4FG
        FG.assert_no_oracle(B0F + PM.him_cols(FULL, PM.spec_groups(sp)), sp)


def test_unit_graph_full_and_smoke():
    us = {u.id: u for u in PM.units(FULL)}
    fits = [u for u in us.values() if u.kind == "fit"]
    assert len(fits) == 90 and all(d in us for u in us.values() for d in u.deps)
    by = {}
    for f in fits:
        by.setdefault((f.params["spec"], f.stage), 0)
        by[(f.params["spec"], f.stage)] += 1
    assert by == {("b15x500", 3): 18, ("ha", 3): 18, ("habc", 3): 18, ("sb", 5): 18, ("sc", 7): 18}
    assert len([u for u in us.values() if u.kind == "him"]) == 12
    assert all("sel-a" in u.deps for u in fits if u.stage == 5)
    assert all(u.deps[0] == "sel-b" and u.deps[1].startswith("fit-habc-") for u in fits if u.stage == 7)
    sa = us["sel-a"].deps
    assert len([d for d in sa if d.startswith("fit-")]) == 2 * 2 * 3 * 2 and not [d for d in sa if "thr0p5" in d]
    assert [us[g].stage for g in ("preflight", "parity", "g2", "sel-a", "sel-b", "sel-c", "cmp", "compare-done")] == \
        [0, 0, 2, 4, 6, 8, 9, 11]
    assert "parity" in us["g2"].deps and all("parity" in u.deps for u in us.values() if u.kind == "him")
    # amendment 1: amend-check first (no deps), preflight after it, every Gold unit after parity -> preflight
    assert us["amend-check"].stage == 0 and us["amend-check"].deps == () and us["amend-check"].kind == "gate"
    assert us["preflight"].deps == ("amend-check",) and us["parity"].deps == ("preflight",)
    assert "amend-check" in PM.GATES and PM.unit_minutes(FULL, [us["amend-check"]])["amend-check"] == 4.0
    sm = PM.units(SMOKE)
    sf = [u for u in sm if u.kind == "fit"]
    assert {u.params["season"] for u in sf} == {2025} and {u.params["lead"] for u in sf} == {30}
    assert {u.params["thr"] for u in sf} == {2.5, 7.6} and len(sf) == 10
    assert {u.params["spec"] for u in sf} >= {"b15x500", "ha", "habc"}


def test_selection_chain_pure():
    s0 = PM.initial_state()
    assert s0 == {"groups": "", "spec": "b15x500", "name": "Model1-B"}
    s1 = PM.chain_next(s0, "a", False)
    assert s1 == s0                                                            # rejected: current unchanged
    assert PM.resolve_step(s1, "b") == ("hb", None)
    s2 = PM.chain_next(s1, "b", True)
    assert s2 == {"groups": "b", "spec": "sb", "name": "Model1-B+H-b"}
    assert PM.resolve_step(s2, "c") == ("hbc", None)
    sa = PM.chain_next(s0, "a", True)
    sab = PM.chain_next(sa, "b", True)
    assert PM.resolve_step(sab, "c") == ("habc", "habc")                       # H-c candidate = the H-all fit
    assert PM.chain_next(sab, "c", True)["name"] == "Model1-B+H-abc"
    rule = PR["selection"]
    assert rule["accept_all"] == FG.load_cfg()["pre_registered"]["selection"]["accept_all"]   # = P4G.5

    def v(pooled_hi, ll_hi=0.0, csi_lo=0.0, pod=0.0, csi7=0.0):
        p25 = [{"lead_min": L, "logloss_hi": ll_hi, "csi_lo": csi_lo} for L in (0, 30, 60)]
        p76 = [{"lead_min": L, "pod_diff": pod, "csi_diff": csi7} for L in (0, 30, 60)]
        return G.accept_step(p25, {"diff": -1, "lo": -2, "hi": pooled_hi}, p76, rule)["accept"]
    assert v(-1e-9) and not v(0.0)                                            # pooled upper < 0 (strict)
    assert v(-1, ll_hi=0.0005) and not v(-1, ll_hi=0.00051)
    assert v(-1, csi_lo=-0.005) and not v(-1, csi_lo=-0.0051)
    assert v(-1, pod=-0.02) and not v(-1, pod=-0.0201)
    assert v(-1, csi7=-0.01) and not v(-1, csi7=-0.0101)


def test_loader_join_keeps_rows_and_order():
    t0 = pd.date_range("2024-07-15", periods=4, freq="30min", tz="UTC")
    meta = pd.DataFrame({"pixel_id": np.array([2, 1, 2, 1], "int64"), "t0": t0[[1, 0, 0, 1]]})
    side = pd.DataFrame({"pixel_id": [1, 1, 2, 2], "t0": t0[[0, 1, 0, 1]].astype("datetime64[us, UTC]"),
                         "him_b13_min": [10.0, 11.0, 20.0, 21.0]})
    a = PM.join_him(meta, side, ["him_b13_min"])
    assert a.shape == (4, 1) and a[:, 0].tolist() == [21.0, 10.0, 20.0, 11.0]
    with pytest.raises(RuntimeError, match="without a Himawari"):
        PM.join_him(meta, side.iloc[:3], ["him_b13_min"])
    with pytest.raises(Exception):
        PM.join_him(meta, pd.concat([side, side.iloc[:1]]), ["him_b13_min"])     # duplicate key: never 1:many


def _eff_and_fits(monkeypatch):
    prec = {"rule": "largest_margin_min_pixels", "city_pixels": 47, "ring_pixels": 177, "min_margin_px": 7,
            "ring_pixels_truncated": 144}
    monkeypatch.setitem(PM._ORIG, "spec_features", lambda ctx, sp: list(B0F))
    monkeypatch.setattr(PD, "pixel_sets", lambda ctx: (np.arange(47), np.arange(177), dict(prec)))
    eff = PM.effective_b0(None, PM.load_cfg(smoke=False))
    lg = dict(PR["base_model"]["lightgbm"])
    fits = []
    for uid in eff["b0_fit_plan"]:
        m = re.fullmatch(r"fit-b15x500-s(\d+)-lead(\d+)-thr(\d)p(\d)", uid)
        thr = float(f"{m.group(3)}.{m.group(4)}")
        best = [69, 20, 65, 145, 88, 261]
        fits.append({"unit": uid, "features": list(B0F), "n_features": 99, "lgb_params": dict(lg),
                     "inner_cv": {"max_rounds": 1500, "early_stopping_rounds": 75, "buffer_days": 1,
                                  "block": "calendar_month"},
                     "inner_folds": [{"best_iteration": b, "used": True} for b in best],
                     "median_rounds": max(int(np.median(best)), 1), "platt": {"method": "platt", "a": 1, "b": 0},
                     "cut": {"rule": PR["base_model"]["cut_rules"][f"{thr:g}"]},
                     "labels": "training: IMERG Final V07 rows only; held-out: IMERG Final (Late for 2025-10, secondary)",
                     "heldout_season": int(m.group(1)), "lead_min": int(m.group(2)), "threshold": thr,
                     "held_rows": 415010})
    return eff, fits, prec


def test_parity_35_on_the_real_configuration_and_mutations(monkeypatch):
    eff, fits, prec = _eff_and_fits(monkeypatch)
    rows = PM.parity_rows(eff, fits, prec, PR)
    assert [r["item"] for r in rows] == PR["source"]["parity"]["items"] and len(rows) == 35
    assert [r["item"] for r in rows if r["verdict"] != "MATCH"] == []
    assert eff["median_rule_code"] and eff["calibration"] == "platt" and eff["weights"] == "none"
    assert eff["held_rule"] == "season == s & city" and eff["heavy_rule"] == "nested"
    bad = copy.deepcopy(fits)
    bad[3]["lgb_params"]["num_leaves"] = 31
    r2 = {r["item"]: r["verdict"] for r in PM.parity_rows(eff, bad, prec, PR)}
    assert r2["lgb_num_leaves"] == "MISMATCH" and r2["lgb_params_full_dict"] == "MISMATCH"
    e2 = copy.deepcopy(eff)
    e2["features"] = e2["features"][1:] + e2["features"][:1]                 # same set, other order
    r3 = {r["item"]: r["verdict"] for r in PM.parity_rows(e2, fits, prec, PR)}
    assert r3["features_names_and_order"] == "MISMATCH" and r3["features_count"] == "MATCH"
    e3 = copy.deepcopy(eff)
    e3["inner_cv_block"] = "utc_day"                                          # the smoke block must never leak
    assert {r["item"]: r["verdict"] for r in PM.parity_rows(e3, fits, prec, PR)}["inner_cv_block_full_run"] == "MISMATCH"


def _store(tmp_path, job):
    return PJ.open_job_store(f"local:{tmp_path}", job)


def test_gate_parity_mutated_source_writes_stop(tmp_path, monkeypatch):
    eff, fits, prec = _eff_and_fits(monkeypatch)
    monkeypatch.setattr(PB, "ROOT", tmp_path / "ws")
    st = _store(tmp_path / "store", "p4h_smoke")
    src = "lake/v1/runs/p4fg/b78c32e05627/files/reports/p4fg/"          # source run files written directly
    for f in fits:
        f2 = dict(f, lgb_params=dict(f["lgb_params"], num_leaves=31)) if f["unit"].endswith("lead30-thr2p5") else f
        p = Path(tmp_path / "store" / (src + f"fit/{f['unit']}.json"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(f2), encoding="utf-8")
    pp = Path(tmp_path / "store" / (src + "g2/pixels.json"))
    pp.parent.mkdir(parents=True, exist_ok=True)
    pp.write_text(json.dumps(prec), encoding="utf-8")
    ctx = PM.Ctx(SMOKE, st, "p4h_smoke", "fx", tmp_path / "m", C.log)
    with PM.patched():
        with pytest.raises(RuntimeError, match=r"PARITY MISMATCH [0-9]+/35"):
            PM.gate_parity(ctx)
    stop = json.loads(st.get("lake/v1/runs/p4h_smoke/fx/STOP_PARITY.json"))
    assert {r["item"] for r in stop["mismatch"]} >= {"lgb_num_leaves", "lgb_params_full_dict"}
    res = json.loads((tmp_path / "ws" / PM.OUT / "parity_check.json").read_text(encoding="utf-8"))
    assert not res["pass"] and res["items"] == 35
    assert FG.OUT == "reports/p4fg" and G.OUT == "reports/p4fg" and FG.load is PM._ORIG["load"]   # restored


def test_r2_prefixes_exactly_approved(tmp_path):
    assert set().union(*(PJ.allowed_prefixes(j) for j in PJ.JOBS)) == APPROVED
    for job in PJ.JOBS:
        st = _store(tmp_path / job, job)
        assert set(st.allowed) == set(PJ.allowed_prefixes(job))
        assert st.overwritable == {f"lake/v1/runs/{job}/latest.json"}
        other = [j for j in PJ.JOBS if j != job][0]
        for bad in (f"lake/v1/runs/{other}/x.json", "lake/v1/runs/p4fg/x.json", "lake/v1/gold/met_training/table_v2/x",
                    "lake/v1/gold/met_training/table_v3_conv/x", "lake/v1/silver/himawari/sid=x/d/part.parquet",
                    "lake/v1/bronze/himawari9/x", "lake/v1/runs/himawari_backfill/3029cbd7c290/done.json",
                    "lake/v1/serving/replay/pkg=2026-12/x", "lake/v1/gold/met_training/table_v4_him_x/a",
                    "lake/v1/gold/met_training/table_v4_him/../table_v2/x"):
            with pytest.raises(C.KeyRefused):
                st.put(bad, b"x")
        k = f"{HG.GOLD_PREFIX}hid=x/month=2024-07/part.parquet"
        assert st.put(k, b"x") == "uploaded"
        with pytest.raises(C.KeyRefused):
            st.put(k, b"y", overwrite=True)
        with pytest.raises(C.ObjectConflict):
            st.put(k, b"y")


def _backfill_world(root, ok=True):
    st = C.open_store(f"local:{root}", {"remote": {"realtime_prefix": "lake/v1/", "status_prefix": "lake/v1/",
                                                   "bucket_env": "R2_BUCKET"}})
    st.allowed = ("lake/v1/",)
    st.put("lake/v1/runs/himawari_backfill/3029cbd7c290/done.json",
           json.dumps({"latency_pass": ok, "sid": PM.SID}).encode())
    for d in HG.active_days(FULL["p4h"]):
        st.put(f"{PM.SILVER_PREFIX}date={d}/dq.json", b"{}")
    return st


def test_refusals(tmp_path, capsys):
    root = tmp_path / "store"
    base = ["--store", f"local:{root}", "--run-id", "fx", "--plan"]
    assert C.cli(PJ.main, ["--job", "p4h_smoke"] + base) == 2                 # no backfill done.json
    assert "backfill gate" in capsys.readouterr().out
    _backfill_world(root, ok=False)
    assert C.cli(PJ.main, ["--job", "p4h_smoke"] + base) == 2                 # latency_pass false
    _backfill_world(tmp_path / "s2")
    b2 = ["--store", f"local:{tmp_path / 's2'}", "--run-id", "fx", "--plan"]
    assert C.cli(PJ.main, ["--job", "p4h_smoke"] + b2) == 0
    assert C.cli(PJ.main, ["--job", "p4h", "--race-drill"] + b2) == 2
    capsys.readouterr()
    assert C.cli(PJ.main, ["--job", "p4h"] + b2) == 2                         # no SMOKE_OK.json
    assert "SMOKE_OK" in capsys.readouterr().out
    st = C.open_store(f"local:{tmp_path / 's2'}", {"remote": {"realtime_prefix": "lake/v1/runs/",
                                                              "status_prefix": "lake/v1/runs/", "bucket_env": "R2_BUCKET"}})
    st.allowed = ("lake/v1/runs/",)
    good = {"parity": "35/35", "verify_ok": True, "drill_ok": True, "code_sha": PM.code_sha()}
    other = PJ.smoke_ok_key("000000000000")                                   # another code version's smoke
    st.put(other, json.dumps(good).encode())
    assert C.cli(PJ.main, ["--job", "p4h"] + b2) == 2
    st.put(PJ.smoke_ok_key(), json.dumps(dict(good, parity="34/35")).encode())
    assert C.cli(PJ.main, ["--job", "p4h"] + b2) == 2
    ok, why = PJ.smoke_ok(st)
    assert not ok and why["mismatch"] == {"parity": "34/35"} and why["smoke_run_id"] == PJ.run_id_for("p4h_smoke")
    (tmp_path / "s2" / PJ.smoke_ok_key()).write_text(json.dumps(good), encoding="utf-8")
    assert C.cli(PJ.main, ["--job", "p4h"] + b2) == 0                         # passing smoke of the same code


def test_planning_parts_within_limits():
    e = PM.choose_parts(FULL, PM.units(FULL))
    assert e["max_part_minutes"] <= 0.8 * PM.PART_TARGET_MIN and e["parts"] >= 1 and e["fit_units"] == 90
    s = PM.plan_estimate(SMOKE, PM.units(SMOKE), 1)
    assert s["max_part_minutes"] <= PM.PART_TARGET_MIN
    um = PM.unit_minutes(FULL, PM.units(FULL))
    assert um["fit-b15x500-s2024-lead0-thr2p5"] == pytest.approx(1.86)
    assert um["fit-habc-s2024-lead0-thr2p5"] == pytest.approx(1.86 * 126 / 99)
    assert sorted(set().union(*[{u.id for u in PM.part_units(PM.units(FULL), i, 3, FULL)} for i in (1, 2, 3)])) == \
        sorted(u.id for u in PM.units(FULL) if u.kind != "gate")


def test_run_ids_code_files_and_backfill_independence():
    assert set(PM.P4H_CODE) <= set(PM.CODE_FILES) and set(FG.CODE_FILES) <= set(PM.CODE_FILES)
    new = {"src/models/p4h_model.py", "src/models/p4h_job.py", "src/gold/p4h_him.py", "src/models/fetch_run.py",
           ".github/workflows/train.yml", "src/models/p4h_amend.py", "configs/p4h_amendment_1.yaml"}
    assert {"src/models/p4h_amend.py", "configs/p4h_amendment_1.yaml"} <= set(PM.CODE_FILES)
    assert not new & set(HJ.CODE_FILES) and not new & set(FG.CODE_FILES)
    from src.ingestion import himawari_backfill as HB
    assert not new & set(HB.SID_CODE)
    rid = {j: PJ.run_id_for(j) for j in PJ.JOBS}
    assert len(set(rid.values())) == 2 and all(re.fullmatch(r"[0-9a-f]{12}", v) for v in rid.values())


def test_workflow_and_fetch_run():
    wf = (ROOT / ".github/workflows/train.yml").read_text(encoding="utf-8")
    assert "p4h_smoke, p4h]" in wf and "python -m src.models.p4h_job" in wf
    assert "tests/test_p4h_gold.py tests/test_p4h_job.py tests/test_p4h_fit_synthetic.py" in wf
    assert "OUTCOME: ${{ steps.train.outcome }}" in wf and "OUTCOME: ${{ steps.p4h.outcome }}" in wf
    assert "!startsWith(inputs.job, 'p4h')" in wf
    for j in PJ.JOBS:
        assert j in FR.MIRROR_ONLY_JOBS and j in FR.P4H_JOBS
        assert FR.mirror_dir(Path("/r"), j, "abc") == Path("/r/reports/p4h/cloud") / j / "abc"
    assert set(FR.P4H_JOBS) == set(PJ.JOBS)
    assert CT.JOBS == tuple(CT.JOBS) and not set(PJ.JOBS) & set(CT.JOBS)


# ============================================================================ amendment 1 (D253)
def test_load_cfg_amendment_guard(tmp_path, monkeypatch):
    assert FULL["p4h_amend"]["id"] == 1 and FULL["p4h_amend"]["pre_registered_sha"] == P4H.PREREG_SHA_P4H
    p = tmp_path / "a.yaml"
    p.write_text(PA.AMEND_PATH.read_text(encoding="utf-8").replace("max_latency_min: 376.57", "max_latency_min: 377"),
                 encoding="utf-8")
    monkeypatch.setattr(PA, "AMEND_PATH", p)
    with pytest.raises(RuntimeError, match="stop and ask"):
        PM.load_cfg()
    h = PM.hid_for(FULL)
    assert h == HG.gold_him_id(PM.SID, P4H.PREREG_SHA_P4H, FG.gold_id(FULL), PA.AMENDMENT_SHA)
    assert h != HG.gold_him_id(PM.SID, P4H.PREREG_SHA_P4H, FG.gold_id(FULL), "0" * 64)


def _man(keys, late=()):
    rows = []
    for k in keys:
        for j in range(8):
            x = 31.0 if (k, j) in late else 19.0
            rows.append({"scan_key_time": k, "last_modified": k + pd.Timedelta(minutes=x), "used": True})
    return pd.DataFrame(rows)


def _lat_world(root, day_late=None, share20=False):
    """Backfill run with STOP_LATENCY.json only, dq.json of every active day, 2 day manifests (+ Silver)."""
    st = C.open_store(f"local:{root}", {"remote": {"realtime_prefix": "lake/v1/", "status_prefix": "lake/v1/",
                                                   "bucket_env": "R2_BUCKET"}})
    st.allowed = ("lake/v1/",)
    st.put(PM.backfill_prefix() + "STOP_LATENCY.json", b"{}")
    for d in HG.active_days(FULL["p4h"]):
        st.put(f"{PM.SILVER_PREFIX}date={d}/dq.json", b"{}")
    for d in ("2024-07-15", "2024-07-16"):
        keys = list(pd.date_range(d, periods=144, freq="10min", tz="UTC"))
        late = {(keys[5], 7)} if d == day_late else set()
        m = _man(keys, late)
        if share20:                                     # 2 % of the objects 25 min late -> acceptance fails
            m.loc[m.index[::50], "last_modified"] = m.loc[m.index[::50], "scan_key_time"] + pd.Timedelta(minutes=25)
        buf = io.BytesIO()
        m.to_parquet(buf, index=False)
        st.put(f"{PM.MANIFEST_PREFIX}date={d}/manifest.parquet", buf.getvalue())
    return st


class _Ctx:
    def __init__(self, store, job="p4h_smoke", run_id="fx"):
        self.store, self.job, self.run_id = store, job, run_id


def test_amend_check_unit_pass_and_fail(tmp_path, monkeypatch):
    monkeypatch.setattr(PB, "ROOT", tmp_path / "ws")
    st = _lat_world(tmp_path / "s1", day_late="2024-07-16")
    rels, met = PM.gate_amend_check(_Ctx(st))
    rec = json.loads((tmp_path / "ws" / rels[0]).read_text(encoding="utf-8"))
    assert met["pass"] and rec["n_unusable_scans"] == 1 and rec["n_manifest_days"] == 2
    assert rec["unusable_scan_key_times"] == ["2024-07-16T00:50:00+00:00"] and rec["amendment_sha"] == PA.AMENDMENT_SHA
    assert rec["prereg_rule_all_used_objects"]["n_gt30"] == 1 and not rec["prereg_rule_all_used_objects"]["pass"]
    assert rec["acceptance_usable_scans"]["n_over_30"] == 0 and rec["acceptance_usable_scans"]["n_objects_excluded"] == 8
    st2 = _lat_world(tmp_path / "s2", share20=True)
    with pytest.raises(RuntimeError, match="acceptance FAILED"):
        PM.gate_amend_check(_Ctx(st2))
    assert "lake/v1/runs/p4h_smoke/fx/STOP_AMEND.json" in st2.list("lake/v1/runs/p4h_smoke/fx/")


def test_amend_result_and_cross_check(tmp_path, monkeypatch):
    monkeypatch.setattr(PB, "ROOT", tmp_path / "ws")
    st = _lat_world(tmp_path / "s", day_late="2024-07-15")
    ctx = _Ctx(st)
    assert PM.amend_result(st, "p4h_smoke", "fx") is None
    rels, _ = PM.gate_amend_check(ctx)
    k = CT.run_prefix("p4h_smoke", "fx") + "files/" + rels[0]
    st.put(k, (tmp_path / "ws" / rels[0]).read_bytes())
    st.put(CT.marker_key("p4h_smoke", "fx", "amend-check"),
           json.dumps({"outputs": {k: C.sha256_bytes(st.get(k))}}).encode())
    a = PM.amend_result(st, "p4h_smoke", "fx")
    assert a["pass"] and a["n_unusable_scans"] == 1
    keys = pd.date_range("2024-07-15", periods=144, freq="10min", tz="UTC")
    sil = pd.DataFrame({"pixel_id": 1, "scan_key_time": keys, "lastmod_max": keys + pd.Timedelta(minutes=19)})
    sil.loc[5, "lastmod_max"] = keys[5] + pd.Timedelta(minutes=31)
    assert PM.amend_cross_check(ctx, sil, 2024, 7) == ["2024-07-15T00:50:00+00:00"]
    sil.loc[6, "lastmod_max"] = keys[6] + pd.Timedelta(minutes=40)        # Silver says late, manifests do not
    with pytest.raises(RuntimeError, match="differ"):
        PM.amend_cross_check(ctx, sil, 2024, 7)
    assert "lake/v1/runs/p4h_smoke/fx/STOP_AMEND_MISMATCH-2024-07.json" in st.list("lake/v1/runs/p4h_smoke/fx/")
    # the full gate on the STOP_LATENCY path needs this passing amend-check
    ok, why = PM.backfill_ok(type("X", (), {"store": st, "job": "p4h_smoke", "run_id": "fx", "cfg": FULL})())
    assert ok and why["path"] == "amendment_1"
    ok2, why2 = PM.backfill_ok(type("X", (), {"store": st, "job": "p4h_smoke", "run_id": "other", "cfg": FULL})())
    assert not ok2 and "amend-check of this run missing" in why2["reason"]


def test_refusals_amendment_path(tmp_path, capsys, monkeypatch):
    root = tmp_path / "store"
    _lat_world(root)
    base = ["--store", f"local:{root}", "--run-id", "fx", "--plan"]
    assert C.cli(PJ.main, ["--job", "p4h_smoke"] + base) == 0                 # STOP_LATENCY + amendment: pre-run ok
    assert "amendment_1_pending_check" in capsys.readouterr().out
    (root / "lake/v1/runs/p4h_smoke/fx").mkdir(parents=True, exist_ok=True)
    (root / "lake/v1/runs/p4h_smoke/fx/STOP_AMEND.json").write_text("{}", encoding="utf-8")
    assert C.cli(PJ.main, ["--job", "p4h_smoke"] + base) == 2                 # failed amend-check of this run
    assert "amendment 1 check failed" in capsys.readouterr().out
    assert C.cli(PJ.main, ["--job", "p4h_smoke", "--store", f"local:{root}", "--run-id", "fy", "--plan"]) == 0
    monkeypatch.setattr(PA, "AMEND_PATH", tmp_path / "missing.yaml")
    monkeypatch.setattr(PM, "load_cfg", lambda smoke=False: copy.deepcopy(SMOKE if smoke else FULL))
    capsys.readouterr()
    assert C.cli(PJ.main, ["--job", "p4h_smoke", "--store", f"local:{root}", "--run-id", "fy", "--plan"]) == 2
    assert "no amendment file" in capsys.readouterr().out


def test_b0_reproduction_fetches_oof_of_other_part(tmp_path, monkeypatch):
    """Regression (train #73/#74, run 13716a08e31b): sel-a of the full run calls b0_reproduction for every B0 fit;
    with n = 2 parts half of those fits ran in the other part, so their OOF exists only on R2 and must be fetched
    (like p4fg_gates.fold_pred) instead of being read from the local disk."""
    monkeypatch.setattr(FG, "root", lambda: tmp_path)
    monkeypatch.setattr(PM, "folds", lambda cfg: [2024])
    monkeypatch.setattr(PM, "leads", lambda cfg: [0])
    monkeypatch.setattr(PM, "thresholds", lambda cfg: [2.5])
    uid = PM.fit_id(PM.B0, 2024, 0, 2.5)
    oof = pd.DataFrame({"pixel_id": [1, 2], "t0": pd.to_datetime(["2024-07-01", "2024-07-01"], utc=True),
                        "p_raw": [0.1, 0.2]})
    info = {"median_rounds": 100, "platt": [1.0, 0.0], "cut": {"cut": 0.3}}
    src = tmp_path / "src"
    src.mkdir()
    (src / "fit.json").write_text(json.dumps(info), encoding="utf-8")
    oof.to_parquet(src / "oof.parquet")
    remote = {f"{PM.OUT}/oof/{uid}.parquet": oof}          # only on R2 (written by the other part)
    fetched = []

    class Ctx:
        cfg = FULL

        def read_json(self, rel):
            return info

        def source_get(self, rel, dst=None):
            return (src / ("fit.json" if rel.endswith(".json") else "oof.parquet")), "sha"

        def fetch_run_files(self, rel):
            fetched.append(rel)
            p = tmp_path / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            remote[rel].to_parquet(p)
            return 1

    assert not (tmp_path / PM.OUT / "oof" / f"{uid}.parquet").exists()
    res = PM.b0_reproduction(Ctx())
    assert fetched == [f"{PM.OUT}/oof/{uid}.parquet"]
    assert res["identical"] is True and res["fits"][0]["max_abs_p_raw_diff"] == 0.0
