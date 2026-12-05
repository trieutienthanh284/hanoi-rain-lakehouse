"""P4H H5 jobs p4h_final_smoke / p4h_final (no real data, no network): refusals (missing / wrong SELECTION.json, STOP
file in the source run, wrong prereg / amendment sha, unresolved or reordered LOSO fits, no SMOKE_OK.json of the same
code, --race-drill on p4h_final), the pre-registered rounds rule (median of the 2 LOSO median_rounds, round half up), the
122 features in the pre-registered order, final months (never 2025-10, never 2026), R2 write prefixes exactly as approved,
fetch_run install path (models/v2_candidate/model_p4h/ only, never models/v1/ or model1b/), workflow, run-id
independence; and one end-to-end run on a SYNTHETIC lake (tiny LightGBM): p4h_final_smoke (race drill, SMOKE_OK.json)
then p4h_final in 2 parts with p4fg_replay.final_fit unchanged. Not a flood model; labels IMERG (satellite estimate)."""
import copy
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
from src.models import p4fg_replay as RP
from src.models import p4h as P4H
from src.models import p4h_amend as PA
from src.models import p4h_final as PF
from src.models import p4h_final_job as PFJ
from src.models import p4h_job as PJ
from src.models import p4h_model as PM
from src.realtime import common as C

ROOT = Path(__file__).resolve().parents[1]
FULL = PM.load_cfg(smoke=False)
SMOKE = PM.load_cfg(smoke=True)
PR = PM.prereg(FULL)
APPROVED = {"lake/v1/runs/p4h_final_smoke/", "lake/v1/runs/p4h_final/"}
SRC = "lake/v1/runs/p4h/c1858f5d8e56/"


def _open(root):
    st = C.open_store(f"local:{root}", {"remote": {"realtime_prefix": "lake/v1/", "status_prefix": "lake/v1/",
                                                   "bucket_env": "R2_BUCKET"}})
    st.allowed = ("lake/v1/",)
    return st


def _put(st, key, obj):
    st.put(key, json.dumps(obj).encode())


def _source_world(root, feats=None, sel_over=None, fit_over=None, stop=False, him_bad=None, him=True):
    """The selection run c1858f5d8e56 as R2 holds it (only the files p4h_final reads) + clean Himawari metas."""
    st = _open(root)
    feats = list(PF.expected_features(FULL) if feats is None else feats)
    sel = {"job": "p4h", "run_id": "c1858f5d8e56", "smoke": False, "model_p4h": "Model1-B+H-ab",
           "model_p4h_groups": "ab", "model_p4h_specs": {"2024": "sb", "2025": "sb"},
           "amendment_sha": PF.AMENDMENT_SHA, "prereg_sha_p4h": PF.PREREG_SHA_P4H, "gold_id": PF.GOLD_ID,
           "hid": PF.HID, "sid": PF.SID, "steps": {"h_a": "accepted", "h_b": "accepted", "h_c": "rejected"}}
    sel |= sel_over or {}
    _put(st, SRC + "SELECTION.json", sel)
    _put(st, SRC + "COMPARE_DONE.json", {"job": "p4h", "run_id": "c1858f5d8e56"})
    if stop:
        _put(st, SRC + "STOP_BASE-s2024-lead0.json", {"x": 1})
    rounds = iter(range(60, 200, 7))
    for L in PM.leads(PM.parity_cfg()):
        for t in PM.thresholds(PM.parity_cfg()):
            for s in (2024, 2025):
                fi = {"resolved_spec": "hab", "p4h_groups": "ab", "n_features": len(feats), "heldout_season": s,
                      "lead_min": L, "threshold": t, "features": feats, "median_rounds": next(rounds),
                      "platt": {"method": "platt", "a": 1.0, "b": 0.0}, "cut": {"cut": 0.3}}
                if fit_over and (s, L, t) == fit_over[0]:
                    fi |= fit_over[1]
                _put(st, PF.source_fit_key(s, L, t), fi)
    for m in (PF.FINAL_MONTHS + ["2025-10"]) if him else []:
        y, mo = map(int, m.split("-"))
        d = {"hid": PF.HID, "violations": 0, "g2_violations": 0, "rows": 10, "b0_rows": 10,
             "amendment_sha": PF.AMENDMENT_SHA, "sid": PF.SID}
        if him_bad == m:
            d["g2_violations"] = 3
        _put(st, HG.part_key(PF.HID, y, mo, "meta.json"), d)
    return st


def _plan(root, job, extra=()):
    return C.cli(PFJ.main, ["--job", job, "--store", f"local:{root}", "--run-id", "fx", "--plan"] + list(extra))


# ============================================================================ pure rules
def test_rounds_rule_half_up():
    assert PF.final_rounds([102, 91]) == 97                    # 96.5 -> 97 (half up)
    assert PF.final_rounds([388, 91]) == 240                   # 239.5 -> 240
    assert PF.final_rounds([142, 69]) == 106 and PF.final_rounds([74, 116]) == 95
    assert PF.final_rounds([122, 122]) == 122 and PF.final_rounds([0, 1]) == 1 and PF.final_rounds([0, 0]) == 1
    assert PF.final_rounds([2, 3]) == 3 and PF.final_rounds([3, 2]) == 3
    assert PF.final_rounds([5, 6]) == RP.final_rounds([{"median_rounds": 5}, {"median_rounds": 6}])
    assert PR["final_fit"]["rounds"] == FULL["pre_registered"]["final_fit"]["rounds"]


def test_feature_order_122():
    f = PF.expected_features(FULL)
    g = PR["features"]["groups"]
    b0 = list(PR["base_model"]["features"])
    assert len(f) == 122 == PF.N_FEATURES and f == b0 + g["h_a"] + g["h_b"]
    assert f[:99] == b0 and f[99:115] == g["h_a"] and f[115:] == g["h_b"]
    assert f == PM.feature_lists(b0, FULL)["B0+H-a"] + g["h_b"] == b0 + PM.him_cols(FULL, "ab")
    assert not set(g["h_c"]) & set(f) and not [c for c in f if c.startswith(("oracle_", "nwp_conv_"))]
    assert PM.spec_def(PF.RESOLVED_SPEC)["him"] == "ab"


def test_months_never_2025_10_or_2026(monkeypatch):
    ms = PF.months_of_ranges(PF.final_ranges(FULL))
    assert ms == PF.FINAL_MONTHS and len(ms) == 11
    assert "2025-10" not in ms and not [m for m in ms if m.startswith("2026")]
    assert PF.final_ranges(FULL) == [["2024-05-01", "2024-10-31"], ["2025-05-01", "2025-09-30"]]
    st = PF.check_static(FULL)                                  # the real configuration passes
    assert st["ids"] == {"gold_id": "a4a6329bcf13", "nwp_id": "e72f7fd94ad0", "hid": "e5bc12ea4f6b",
                         "sid": "9a3d4e3b1cb9"} and st["source_code_run_id"] == "c1858f5d8e56"
    assert PF.check_static(SMOKE)["final_months"] == ms
    bad = copy.deepcopy(FULL)
    bad["p4h"]["pre_registered"]["final_fit"]["data"] = [["2024-05-01", "2024-10-31"], ["2025-05-01", "2025-10-31"]]
    with pytest.raises(RuntimeError, match="2025-10"):
        PF.check_static(bad)
    bad2 = copy.deepcopy(FULL)
    bad2["p4h"]["pre_registered"]["final_fit"]["data"] = [["2024-05-01", "2024-10-31"], ["2026-05-01", "2026-09-30"]]
    with pytest.raises(RuntimeError, match="refuses"):
        PF.check_static(bad2)


def test_static_refusals(monkeypatch, tmp_path):
    monkeypatch.setattr(PF, "EVAL_2026_SHA", "0" * 64)
    with pytest.raises(RuntimeError, match="eval_2026_p4h_preregistered"):
        PF.check_static(FULL)
    monkeypatch.undo()
    monkeypatch.setattr(PF, "CODE_ROOT", tmp_path)              # eval file missing
    with pytest.raises(RuntimeError, match="missing"):
        PF.check_static(FULL)
    monkeypatch.undo()
    monkeypatch.setattr(PA, "AMENDMENT_SHA", "1" * 64)
    with pytest.raises(RuntimeError, match="amendment sha"):
        PF.check_static(FULL)
    monkeypatch.undo()
    monkeypatch.setattr(P4H, "PREREG_SHA_P4H", "2" * 64)
    with pytest.raises(RuntimeError, match="prereg sha"):
        PF.check_static(FULL)
    monkeypatch.undo()
    monkeypatch.setattr(PJ, "run_id_for", lambda job: "000000000000")      # P4H round code drifted
    with pytest.raises(RuntimeError, match="code differs"):
        PF.check_static(FULL)
    monkeypatch.undo()
    e = yaml.safe_load((ROOT / PF.EVAL_2026_PATH).read_text(encoding="utf-8"))
    assert PF.json_sha(e) == PF.EVAL_2026_SHA and e["version"] == "eval-2026-p4h-v1"
    assert e["references"]["model_p4h_prereg"]["sha256_json_sorted"] == PF.PREREG_SHA_P4H
    assert e["references"]["amendment_1"]["sha256_json_sorted"] == PF.AMENDMENT_SHA


# ============================================================================ refusals of the job
def test_refusals(tmp_path, capsys):
    assert _plan(tmp_path / "empty", "p4h_final_smoke") == 2                    # no SELECTION / COMPARE_DONE
    assert "SELECTION.json missing" in capsys.readouterr().out
    _source_world(tmp_path / "ok")
    assert _plan(tmp_path / "ok", "p4h_final_smoke") == 0
    assert _plan(tmp_path / "ok", "p4h_final", ["--race-drill"]) == 2
    capsys.readouterr()
    assert _plan(tmp_path / "ok", "p4h_final") == 2                            # no SMOKE_OK.json
    assert "SMOKE_OK" in capsys.readouterr().out
    st = _open(tmp_path / "ok")
    good = {"verify_ok": True, "drill_ok": True, "code_sha": PF.code_sha()}
    _put(st, PFJ.smoke_ok_key("000000000000"), good)                           # smoke of another code version
    assert _plan(tmp_path / "ok", "p4h_final") == 2
    _put(st, PFJ.smoke_ok_key(), dict(good, verify_ok=False))
    assert _plan(tmp_path / "ok", "p4h_final") == 2
    ok, why = PFJ.smoke_ok(st)
    assert not ok and why["mismatch"] == {"verify_ok": False} and why["smoke_run_id"] == PFJ.run_id_for("p4h_final_smoke")
    (tmp_path / "ok" / PFJ.smoke_ok_key()).write_text(json.dumps(good), encoding="utf-8")
    assert _plan(tmp_path / "ok", "p4h_final") == 0                            # passing smoke of the same code
    (tmp_path / "ok" / PFJ.smoke_ok_key()).write_text(json.dumps(dict(good, code_sha="x")), encoding="utf-8")
    assert _plan(tmp_path / "ok", "p4h_final") == 2


@pytest.mark.parametrize("kw,needle", [
    ({"stop": True}, "STOP files"),
    ({"sel_over": {"model_p4h": "Model1-B+H-a"}}, "model_p4h"),
    ({"sel_over": {"model_p4h_specs": {"2024": "sb", "2025": "ha"}}}, "model_p4h_specs"),
    ({"sel_over": {"amendment_sha": "0" * 64}}, "amendment_sha"),
    ({"sel_over": {"prereg_sha_p4h": "0" * 64}}, "prereg_sha_p4h"),
    ({"sel_over": {"smoke": True}}, "smoke"),
    ({"sel_over": {"hid": "bb56e469b579"}}, "hid"),
    ({"fit_over": ((2025, 30, 2.5), {"resolved_spec": "hb"})}, "resolved_spec"),
    ({"fit_over": ((2024, 60, 7.6), {"n_features": 126})}, "n_features"),
    ({"feats": None, "fit_over": ((2024, 0, 0.5), {"features": list(reversed(PF.expected_features(FULL)))})}, "order"),
    ({"him_bad": "2024-09"}, "not clean"),          # a smoke month (the smoke checks its own months)
])
def test_refusals_source_run(tmp_path, capsys, kw, needle):
    _source_world(tmp_path / "w", **kw)
    assert _plan(tmp_path / "w", "p4h_final_smoke") == 2
    assert needle in capsys.readouterr().out


def test_source_check_rounds_table(tmp_path):
    st = _source_world(tmp_path / "w")
    rec = PF.check_source(st, FULL)
    assert len(rec["rounds"]) == 9 and len(rec["source_fit_sha256"]) == 18 and rec["n_features"] == 122
    for v in rec["rounds"].values():
        assert v["final_rounds"] == PF.final_rounds(v["loso_median_rounds"]) and len(v["loso_median_rounds"]) == 2
    assert PF.check_source(st, SMOKE)["rounds"] == rec["rounds"]              # the smoke checks the full source grid
    assert set(PF.check_him_months(st, FULL)) == set(PF.FINAL_MONTHS)         # 2025-10 never checked / used
    assert set(PF.check_him_months(st, SMOKE)) == {"2024-09", "2024-10", "2025-07"}


# ============================================================================ prefixes, install path, plan, workflow
def test_r2_prefixes_exactly_approved(tmp_path):
    assert set().union(*(PFJ.allowed_prefixes(j) for j in PFJ.JOBS)) == APPROVED
    for job in PFJ.JOBS:
        st = PFJ.open_job_store(f"local:{tmp_path / job}", job)
        assert set(st.allowed) == {f"lake/v1/runs/{job}/"} and st.overwritable == {f"lake/v1/runs/{job}/latest.json"}
        other = [j for j in PFJ.JOBS if j != job][0]
        for bad in (f"lake/v1/runs/{other}/x.json", SRC + "x.json", "lake/v1/runs/p4h/latest.json",
                    "lake/v1/runs/p4fg_final/x", "lake/v1/gold/met_training/table_v4_him/hid=x/a",
                    "lake/v1/gold/met_training/table_v2/x", "lake/v1/serving/replay/pkg=2026-11b/x", "models/v1/x",
                    "lake/v1/models/v2_candidate/model_p4h/x", f"lake/v1/runs/{job}/../p4h/x",
                    f"lake/v1/runs/{job}_x/a"):
            with pytest.raises(C.KeyRefused):
                st.put(bad, b"x")
        k = f"lake/v1/runs/{job}/r/files/models/v2_candidate/model_p4h/lead0_thr2p5/model.txt"
        assert st.put(k, b"x") == "uploaded"
        with pytest.raises(C.KeyRefused):
            st.put(k, b"y", overwrite=True)
        with pytest.raises(C.ObjectConflict):
            st.put(k, b"y")


def test_fetch_run_install_path_never_models_v1(tmp_path):
    assert FR.JOB_INSTALL_PREFIXES["p4h_final"] == ("models/v2_candidate/model_p4h/",)
    assert "p4h_final_smoke" in FR.MIRROR_ONLY_JOBS and "p4h_final" not in FR.MIRROR_ONLY_JOBS
    assert set(FR.P4H_FINAL_JOBS) == set(PFJ.JOBS) and not set(PFJ.JOBS) & set(CT.JOBS)
    for j in PFJ.JOBS:
        assert FR.mirror_dir(Path("/r"), j, "abc") == Path("/r/reports/p4h/cloud") / j / "abc"
    store = tmp_path / "store"
    pre = "lake/v1/runs/p4h_final/fx/files/"
    files = {"models/v1/lead0_thr2p5/model.txt": b"v1", "models/v2_candidate/model1b/lead0_thr2p5/model.txt": b"m1b",
             "models/v2_candidate/model2/x.txt": b"m2", "models/v2_candidate/model_p4h/lead0_thr2p5/model.txt": b"p4h",
             "models/v2_candidate/model_p4h/MODEL_CARD_draft.md": b"card", "reports/p4h_final/final_summary.json": b"{}"}
    for r, b in files.items():
        p = store / (pre + r)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)
    dest = tmp_path / "dest"
    (dest / "models/v1/lead0_thr2p5").mkdir(parents=True)
    (dest / "models/v1/lead0_thr2p5/model.txt").write_bytes(b"official")
    st = FR.open_store_for(f"local:{store}", "p4h_final")
    log = FR.fetch(st, "p4h_final", "fx", dest)
    assert sorted(log["installed"]) == ["models/v2_candidate/model_p4h/MODEL_CARD_draft.md",
                                        "models/v2_candidate/model_p4h/lead0_thr2p5/model.txt"]
    assert (dest / "models/v1/lead0_thr2p5/model.txt").read_bytes() == b"official" and not log["archived"]
    assert not (dest / "models/v2_candidate/model1b").exists() and not (dest / "models/v2_candidate/model2").exists()
    assert (dest / "reports/p4h/cloud/p4h_final/fx/files/models/v1/lead0_thr2p5/model.txt").is_file()   # mirror only
    pre_s = "lake/v1/runs/p4h_final_smoke/fx/files/"
    p = store / (pre_s + "models/v2_candidate/model_p4h/x.txt")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"s")
    log = FR.fetch(FR.open_store_for(f"local:{store}", "p4h_final_smoke"), "p4h_final_smoke", "fx", dest)
    assert log["installed"] == [] and not (dest / "models/v2_candidate/model_p4h/x.txt").exists()


def test_units_and_plan_within_limits():
    us = PF.units(FULL)
    fin = [u for u in us if u.kind == "final"]
    assert len(fin) == 9 and {(u.params["lead"], u.params["thr"]) for u in fin} == {
        (L, t) for L in (0, 30, 60) for t in (0.5, 2.5, 7.6)}
    assert all(u.deps == ("src",) for u in fin) and set(us[-1].deps) == {u.id for u in fin}
    sm = [u for u in PF.units(SMOKE) if u.kind == "final"]
    assert [(u.params["lead"], u.params["thr"]) for u in sm] == [(30, 2.5), (30, 7.6)]       # one frame
    e = PF.choose_parts(FULL, us)
    assert e["parts"] == 1 and e["max_part_minutes"] <= 0.8 * 250 and e["fit_minutes"] == pytest.approx(87.6, abs=0.1)
    for n in (1, 2, 3):
        pe = PF.plan_estimate(FULL, us, n)
        assert pe["max_part_minutes"] <= PF.PART_HARD_MIN and len(pe["part_minutes"]) == n
        parts = [{u.id for u in PF.part_units(us, i, n, FULL)} for i in range(1, n + 1)]
        assert set().union(*parts) == {u.id for u in fin} and sum(map(len, parts)) == 9
    assert PF.choose_parts(SMOKE, PF.units(SMOKE))["parts"] == 1
    assert PF.model_dir_rel(FULL, 30, 7.6) == "models/v2_candidate/model_p4h/lead30_thr7p6"
    assert PF.model_dir_rel(SMOKE, 30, 2.5) == "reports/p4h_final/smoke_models/model_p4h/lead30_thr2p5"


def test_workflow_and_run_ids():
    wf = yaml.safe_load((ROOT / ".github/workflows/train.yml").read_text(encoding="utf-8"))
    txt = (ROOT / ".github/workflows/train.yml").read_text(encoding="utf-8")
    assert {"p4h_final_smoke", "p4h_final"} <= set(wf[True]["workflow_dispatch"]["inputs"]["job"]["options"])
    steps = {s.get("name"): s for s in wf["jobs"]["train"]["steps"]}
    f = steps["P4H final fit"]
    assert "python -m src.models.p4h_final_job" in f["run"] and "startsWith(inputs.job, 'p4h_final')" in f["if"]
    assert "!startsWith(inputs.job, 'p4h_final')" in steps["P4H model"]["if"]
    assert "!startsWith(inputs.job, 'p4h_final')" in steps["P4H step summary"]["if"]
    assert "!startsWith(inputs.job, 'p4h')" in steps["Train"]["if"]
    assert set(f["env"]) == {"PYTHONUNBUFFERED", "HFL_P2B_EXCLUDE_SOURCES", "JOB", "PART", "RACE_DRILL",
                             "R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"}
    assert "tests/test_p4h_final.py" in steps["Offline tests of the training entry point"]["run"]
    assert "OUTCOME: ${{ steps.p4hf.outcome }}" in txt
    assert set(PM.CODE_FILES) <= set(PF.CODE_FILES) and set(PF.FINAL_CODE) <= set(PF.CODE_FILES)
    for cf in (PM.CODE_FILES, FG.CODE_FILES, HJ.CODE_FILES):                  # P4H / P4FG / himawari ids unchanged
        assert not set(PF.FINAL_CODE + [PF.EVAL_2026_PATH]) & set(cf)
    assert PJ.run_id_for("p4h") == "c1858f5d8e56"
    rid = {j: PFJ.run_id_for(j) for j in PFJ.JOBS}
    assert len(set(rid.values())) == 2 and all(re.fullmatch(r"[0-9a-f]{12}", v) for v in rid.values())


# ============================================================================ synthetic end to end
@pytest.fixture
def world(tmp_path, monkeypatch):
    import test_p4fg_fit_synthetic as W
    import test_p4h_fit_synthetic as HW
    monkeypatch.setenv("HFL_P2B_EXCLUDE_SOURCES", "none")
    work, store = tmp_path / "ws", tmp_path / "store"
    monkeypatch.setattr(PB, "ROOT", work)
    monkeypatch.setattr(CT, "ROOT", work)
    monkeypatch.setattr(PD, "pixel_sets", lambda ctx: (W.CITY, W.RING, {"ring_pixels": len(W.RING)}))
    full, smoke = HW._cfg(False), HW._cfg(True)
    monkeypatch.setattr(PM, "load_cfg", lambda smoke=False: copy.deepcopy(world_cfg[1] if smoke else world_cfg[0]))
    world_cfg = (full, smoke)
    rng = np.random.default_rng(11)
    W._write_world(store, full, rng)
    HW._write_him(store, full, rng)
    # Himawari side table of every set-B month (the real one is built by p4h / p4h_smoke): amend-check + him units
    st = PJ.open_job_store(f"local:{store}", "p4h_smoke")
    ctx = PM.Ctx(full, st, "p4h_smoke", "gold", work / "m", C.log)
    u = PB.Unit("amend-check", "gate", 0)
    rels, met = PM.run_unit(u, ctx)
    CT.commit_unit_single(st, "p4h_smoke", "gold", u, rels, met, work / "m")
    for y, m in PM.him_months(full):
        PM.run_unit(PB.Unit(f"him-{y}-{m:02d}", "him", 1, (), {"y": y, "m": m}), ctx)
    with PM.patched():
        feats = PM.spec_features(ctx, "hab")
    hid, gid = PM.hid_for(full), FG.gold_id(full)
    monkeypatch.setattr(PF, "N_FEATURES", len(feats))
    monkeypatch.setattr(PF, "expected_features", lambda cfg: list(feats))
    monkeypatch.setattr(PF, "HID", hid)
    monkeypatch.setattr(PF, "GOLD_ID", gid)
    monkeypatch.setattr(PF, "check_static", lambda cfg: {"ids": {"gold_id": gid, "hid": hid, "sid": PM.SID},
                                                         "stub": "synthetic configuration"})
    monkeypatch.setattr(PF, "check_him_months", lambda store, cfg: {"stub": True})
    _source_world(store, feats=feats, him=False)        # Himawari metas: the real synthetic ones
    return full, smoke, store, feats


def _keys_outside(store):
    return sorted(p.relative_to(store).as_posix() for p in store.rglob("*") if p.is_file()
                  and not p.relative_to(store).as_posix().startswith(("lake/v1/runs/p4h_final_smoke/",
                                                                      "lake/v1/runs/p4h_final/")))


def test_smoke_then_final_synthetic(world, capsys, tmp_path):
    full, smoke, store, feats = world
    before = _keys_outside(store)
    srid = PFJ.run_id_for("p4h_final_smoke")
    base = ["--store", f"local:{store}", "--wait-minutes", "0"]
    assert C.cli(PFJ.main, ["--job", "p4h_final", "--run-id", "fx", "--plan"] + base) == 2   # before the smoke
    assert C.cli(PFJ.main, ["--job", "p4h_final_smoke", "--race-drill"] + base) == 0
    st = PFJ.open_job_store(f"local:{store}", "p4h_final_smoke")
    pre = f"lake/v1/runs/p4h_final_smoke/{srid}/"
    ok = json.loads(st.get(pre + "SMOKE_OK.json"))
    assert ok["verify_ok"] and ok["drill_ok"] and ok["code_sha"] == PF.code_sha()
    sm = sorted(k for k in st.list(pre + "files/") if k.endswith("meta.json") and "/lead" in k)
    assert len(sm) == 2 and all("/reports/p4h_final/smoke_models/model_p4h/lead30_" in k for k in sm)
    assert not st.list(pre + "files/models/")                                  # the smoke never writes models/
    # ---- full final fit in 2 parts (allowed now)
    pre2 = "lake/v1/runs/p4h_final/fx/"
    for k in range(6):
        assert C.cli(PFJ.main, ["--job", "p4h_final", "--run-id", "fx", "--part", f"{k % 2 + 1}/2"] + base) == 0
        st2 = PFJ.open_job_store(f"local:{store}", "p4h_final")
        if pre2 + "FINAL_DONE.json" in st2.list(pre2):
            break
    else:
        raise AssertionError("p4h_final did not finish")
    src = json.loads(st2.get(pre2 + "files/reports/p4h_final/selection_source.json"))
    metas = sorted(k for k in st2.list(pre2 + "files/models/v2_candidate/model_p4h/") if k.endswith("/meta.json"))
    grid = [(L, t) for L in full["frames"]["lead_min"] for t in (0.5, 2.5, 7.6)]
    assert len(metas) == len(grid)
    for L, t in grid:
        m = json.loads(st2.get(pre2 + f"files/models/v2_candidate/model_p4h/lead{L}_thr{PB.kstr(t)}/meta.json"))
        r = src["rounds"][f"lead{L}_thr{PB.kstr(t)}"]
        assert m["rounds"] == PF.final_rounds(r["loso_median_rounds"]) == r["final_rounds"]
        assert m["loso_rounds"] == sorted(r["loso_median_rounds"]) or m["loso_rounds"] == r["loso_median_rounds"]
        assert m["features"] == feats and m["prob_scale"] == "platt_final" and m["model"] == "model_p4h"
        assert m["amendment_sha"] == PF.AMENDMENT_SHA and m["prereg_sha_p4h"] == PF.PREREG_SHA_P4H
        assert m["training_months"] == PF.FINAL_MONTHS and "nested" in m["heavy_rule"]
        assert pd.Timestamp(m["data_range_utc"][1]) < pd.Timestamp("2025-10-01", tz="UTC")
        assert m["inputs"]["hid"] == PM.hid_for(full) and m["platt"]["method"] == "platt"
    man = json.loads(st2.get(pre2 + "files/models/v2_candidate/model_p4h/manifest.json"))
    assert len(man["fits"]) == len(grid) and man["model_name"] == "Model1-B+H-ab"
    card = st2.get(pre2 + "files/models/v2_candidate/model_p4h/MODEL_CARD_draft.md").decode("utf-8")
    assert "Không phải mô hình ngập lụt" in card and "IMERG" in card and "NaN" in card and "2025-10-11" in card
    assert _keys_outside(store) == before                                       # nothing written elsewhere
    assert FG.OUT == "reports/p4fg" and RP.spec_def is FG.spec_def and "model_p4h" not in RP.MODEL_DIRS
    dest = tmp_path / "dest"
    log = FR.fetch(FR.open_store_for(f"local:{store}", "p4h_final"), "p4h_final", "fx", dest)
    assert log["installed"] and all(r.startswith("models/v2_candidate/model_p4h/") for r in log["installed"])
    assert not (dest / "models" / "v1").exists()
