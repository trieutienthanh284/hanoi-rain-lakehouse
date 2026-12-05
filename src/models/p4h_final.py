"""P4H H5 — final fit of model_p4h = "Model1-B+H-ab" (jobs p4h_final_smoke / p4h_final; driver:
src/models/p4h_final_job.py). TASK_P4H_HIMAWARI.md H5; configs/model_p4h.yaml pre_registered.final_fit (sha256 c991d867…,
D244), protocol amendment 1 (sha256 c19a0d40…, D253), selection of the full run p4h c1858f5d8e56 (D256), 2026 evaluation
pre-registered BEFORE this fit in configs/eval_2026_p4h_preregistered.yaml (D257). Not a flood model: short-range rain
nowcasting; labels are IMERG (satellite estimate), not rain gauges. v1 stays the official model; nothing here goes to live
serving.

No new modelling logic: every final fit is src/models/p4fg_replay.final_fit (the P4F.1 function that produced
models/v2_candidate/model1b) called unchanged inside p4h_model.patched() (feature list + loader of the P4H round:
B0 columns from Gold table_v2 + set-B NWP, Himawari side table LEFT-joined on (pixel_id, t0)); only two module
attributes of p4fg_replay are swapped while it runs (spec_def -> the P4H one that knows "hab", MODEL_DIRS + model_p4h)
and restored on exit. src/models/p4fg*.py, p4h_model.py, p4h_job.py, p4h_him.py, p4h_amend.py and cloud_train.py are NOT
modified, so every P4FG / P4H run id stays as it is.

Refusals (RuntimeError -> exit 2 in the driver, before any write):
  * the source run lake/v1/runs/p4h/c1858f5d8e56/ lacks COMPARE_DONE.json or SELECTION.json, holds any STOP_* file, or
    its SELECTION.json does not say model_p4h == "Model1-B+H-ab", specs {2024: sb, 2025: sb}, amendment_sha c19a0d40…,
    prereg_sha_p4h c991d867…, gold / hid / sid of this table;
  * any of the 18 LOSO fits fit-sb-* of that run is not resolved to "hab" with the 122 pre-registered features in the
    pre-registered order (B0 order + h_a + h_b);
  * the code of the P4H round differs from the code that produced c1858f5d8e56 (p4h_job.run_id_for("p4h"));
  * configs/eval_2026_p4h_preregistered.yaml is missing or its hash differs from D257;
  * the final-fit data ranges of the P4FG function differ from the P4H pre-registered ones, or touch 2025-10 / 2026;
  * Gold / NWP / Himawari ids differ from a4a6329bcf13 / e72f7fd94ad0 / e5bc12ea4f6b, or a Himawari partition meta of a
    final month is not clean (violations, G2, rows, amendment sha).

Units (stage):
  0 src                        gate: the checks above on R2 (read-only) -> reports/p4h_final/selection_source.json
                               (rounds per frame / threshold from the LOSO fits, round half up)
  1 final-lead<L>-thr<t>       final fit (p4fg_replay.final_fit): rounds = median of the 2 LOSO median_rounds (half up),
                               Platt + cut from the inner CV (calendar_month, buffer 1 day) on the final data at the final
                               rounds, 7.6 nested in the 2.5 alarm at prediction time; -> models/v2_candidate/model_p4h/
                               lead<L>_thr<t>/{model.txt, importance.csv, meta.json} (smoke: reports/p4h_final/smoke_models/)
  2 final-done                 gate: manifest.json + MODEL_CARD_draft.md next to the models, final_summary.json
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.models import p4b as PB
from src.models import p4e as PE
from src.models import p4fg as FG
from src.models import p4fg_replay as RP
from src.models import p4h as P4H
from src.models import p4h_amend as PA
from src.models import p4h_model as PM

CODE_ROOT = Path(__file__).resolve().parents[2]
NOT_FLOOD = PM.NOT_FLOOD
OUT = "reports/p4h_final"
LAKE = "lake/v1/"
MODEL_KEY = "model_p4h"                         # folder under models/v2_candidate/ (never models/v1/, never model1b/)
INSTALL_ROOT = "models/v2_candidate"
INSTALL_PREFIX = f"{INSTALL_ROOT}/{MODEL_KEY}/"
SMOKE_ROOT = f"{OUT}/smoke_models"
FINAL_CODE = ["src/models/p4h_final.py", "src/models/p4h_final_job.py"]
CODE_FILES = list(dict.fromkeys(PM.CODE_FILES + FINAL_CODE))

# ---- fixed identities (D244, D253, D256, D257) ----------------------------------------------------------------------
SOURCE_RUN = {"job": "p4h", "run_id": "c1858f5d8e56"}
MODEL_NAME = "Model1-B+H-ab"
N_FEATURES = 122                                  # 99 B0 + 16 h_a + 7 h_b (pre-registered order)
STEP_SPEC, RESOLVED_SPEC, GROUPS = "sb", "hab", "ab"
SOURCE_FOLDS = (2024, 2025)
PREREG_SHA_P4H = "c991d8673b8977d00da9da4205edb1557facf8fce56a4ab7a61b100cc9bfa134"
AMENDMENT_SHA = "c19a0d40fd5d944bd19f54215c6ffe7266b732c06e0432529f99600a413644fe"
GOLD_ID, NWP_ID, HID, SID = "a4a6329bcf13", "e72f7fd94ad0", "e5bc12ea4f6b", "9a3d4e3b1cb9"
EVAL_2026_PATH = "configs/eval_2026_p4h_preregistered.yaml"
EVAL_2026_SHA = "8eeceb6a45cae936a29cc99d8281eab39b6ee19d0ffd2352ad44c227f4661fb1"
FINAL_MONTHS = ["2024-05", "2024-06", "2024-07", "2024-08", "2024-09", "2024-10",
                "2025-05", "2025-06", "2025-07", "2025-08", "2025-09"]

# ---- planning (H5-prep step 4, REPORT_P4H §H5-prep; non-binding) ----------------------------------------------------
# Minutes per final fit incl. inner CV, scaled from the measured LOSO fit seconds of the 18 sb (= hab) units of
# c1858f5d8e56: sec_final = mean_f(sec_LOSO_f / W_LOSO_f) x W_final, W = sum over inner blocks of (train rows x rounds
# run) + train rows x median rounds; W_final = 11 calendar-month blocks x (R_f x 10/11) x mean LOSO inner rounds run
# + R_f x final rounds, R_f = 3 622 976 Gold rows per frame (city + ring) of 2024-05..10 + 2025-05..09.
FINAL_FIT_MIN = {(0, 0.5): 9.84, (0, 2.5): 11.01, (0, 7.6): 8.96, (30, 0.5): 8.93, (30, 2.5): 9.59, (30, 7.6): 11.56,
                 (60, 0.5): 8.96, (60, 2.5): 9.25, (60, 7.6): 9.50}
GATE_MIN = {"src": 2.0, "final-done": 2.0}
PART_OVERHEAD_MIN = PM.PART_OVERHEAD_MIN
PART_TARGET_MIN, PART_HARD_MIN = PM.PART_TARGET_MIN, PM.PART_HARD_MIN
PLAN_MARGIN = 0.8


def code_sha(files=None) -> str:
    h = hashlib.sha256()
    for f in files or CODE_FILES:
        h.update((CODE_ROOT / f).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def kstr(t: float) -> str:
    return FG.kstr(t)


def json_sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


# ============================================================================ pure rules
def final_rounds(loso_rounds: list[int]) -> int:
    """Pre-registered rule (pre_registered.final_fit.rounds): median of the LOSO fits' median_rounds, round half up.
    Same function as P4F.1 (p4fg_replay.final_rounds)."""
    return RP.final_rounds([{"median_rounds": int(r)} for r in loso_rounds])


def expected_features(cfg: dict) -> list[str]:
    """The 122 pre-registered columns in the pre-registered order: B0 (99) + h_a (16) + h_b (7)."""
    pr = PM.prereg(cfg)
    g = pr["features"]["groups"]
    return list(pr["base_model"]["features"]) + list(g["h_a"]) + list(g["h_b"])


def final_ranges(cfg: dict) -> list[list[str]]:
    return [list(map(str, r)) for r in PM.prereg(cfg)["final_fit"]["data"]]


def months_of_ranges(ranges: list[list[str]]) -> list[str]:
    out = []
    for a, b in ranges:
        out += [p.strftime("%Y-%m") for p in pd.period_range(pd.Timestamp(a), pd.Timestamp(b), freq="M")]
    return out


def unit_id(L: int, thr: float) -> str:
    return f"final-lead{int(L)}-thr{kstr(thr)}"


def model_dir_rel(cfg: dict, L: int, thr: float) -> str:
    root_ = SMOKE_ROOT if cfg.get("smoke") else INSTALL_ROOT
    return f"{root_}/{MODEL_KEY}/lead{int(L)}_thr{kstr(thr)}"


def model_root_rel(cfg: dict) -> str:
    return f"{SMOKE_ROOT if cfg.get('smoke') else INSTALL_ROOT}/{MODEL_KEY}"


# ============================================================================ static checks (no R2)
def check_static(cfg: dict) -> dict:
    """Checks that need no R2: hashes, data ranges, ids, code identity with the source run. RuntimeError on failure."""
    from src.models import p4h_job as PJ
    bad = []
    if P4H.PREREG_SHA_P4H != PREREG_SHA_P4H:
        bad.append(f"P4H prereg sha {P4H.PREREG_SHA_P4H} != {PREREG_SHA_P4H}")
    if PA.AMENDMENT_SHA != AMENDMENT_SHA:
        bad.append(f"amendment sha {PA.AMENDMENT_SHA} != {AMENDMENT_SHA}")
    ep = CODE_ROOT / EVAL_2026_PATH
    if not ep.is_file():
        bad.append(f"{EVAL_2026_PATH} missing (the 2026 evaluation must be pre-registered before the final fit)")
    elif json_sha(yaml.safe_load(ep.read_text(encoding="utf-8"))) != EVAL_2026_SHA:
        bad.append(f"{EVAL_2026_PATH} hash differs from D257 ({EVAL_2026_SHA[:12]}…): stop and ask")
    rng = final_ranges(cfg)
    rng_fg = [list(map(str, r)) for r in cfg["pre_registered"]["final_fit"]["data"]]
    if rng != rng_fg:
        bad.append(f"final-fit data of p4fg_replay.final_fit {rng_fg} != P4H pre-registered {rng}")
    ms = months_of_ranges(rng)
    if ms != FINAL_MONTHS or any(m >= "2025-10" for m in ms):
        bad.append(f"final months {ms} != {FINAL_MONTHS} (never 2025-10, never 2026)")
    if PM.prereg(cfg)["final_fit"]["rounds"] != cfg["pre_registered"]["final_fit"]["rounds"]:
        bad.append("rounds rule text of P4H and P4FG differ")
    ids = {"gold_id": FG.gold_id(cfg), "nwp_id": PE.nwp_id(cfg), "hid": PM.hid_for(cfg), "sid": PM.SID}
    want = {"gold_id": GOLD_ID, "nwp_id": NWP_ID, "hid": HID, "sid": SID}
    bad += [f"{k} {ids[k]} != {want[k]}" for k in want if ids[k] != want[k]]
    if not cfg.get("smoke"):
        if cfg["set_b"]["inner_cv_block"] != "calendar_month" or int(cfg["inner_cv"]["buffer_days"]) != 1:
            bad.append(f"inner CV {cfg['set_b']['inner_cv_block']} / buffer {cfg['inner_cv']['buffer_days']} != "
                       "calendar_month / 1")
    rid = PJ.run_id_for(SOURCE_RUN["job"])
    if rid != SOURCE_RUN["run_id"]:
        bad.append(f"P4H round code differs from the source run: p4h_job.run_id_for('p4h') = {rid} != "
                   f"{SOURCE_RUN['run_id']} (fit functions must be those of the selection run)")
    if bad:
        raise RuntimeError("p4h_final refuses: " + "; ".join(bad))
    return {"ids": ids, "final_ranges": rng, "final_months": ms, "eval_2026_sha": EVAL_2026_SHA,
            "prereg_sha_p4h": PREREG_SHA_P4H, "amendment_sha": AMENDMENT_SHA, "source_code_run_id": rid}


# ============================================================================ source run (R2, read-only)
def source_prefix() -> str:
    return f"{LAKE}runs/{SOURCE_RUN['job']}/{SOURCE_RUN['run_id']}/"


def source_fit_key(s: int, L: int, thr: float) -> str:
    return f"{source_prefix()}files/{PM.OUT}/fit/{PM.fit_id(STEP_SPEC, s, L, thr)}.json"


def full_grid(cfg: dict) -> list[tuple[int, float]]:
    """(frame, threshold) of the final fits: the pre-registered frames x thresholds (smoke: the smoke frame and
    thresholds of the P4FG smoke block)."""
    return [(L, t) for L in PM.leads(cfg) for t in PM.thresholds(cfg)]


def check_source(store, cfg: dict) -> dict:
    """The selection run c1858f5d8e56 (read-only): markers, SELECTION.json, STOP files, the 18 LOSO fits of spec sb
    (always the full grid: 2 folds x 3 frames x 3 thresholds) -> rounds table. RuntimeError on any failure."""
    pre = source_prefix()
    keys = store.list(pre)
    bad = []
    stops = sorted(k[len(pre):] for k in keys if k[len(pre):].startswith("STOP"))
    if stops:
        bad.append(f"STOP files in the source run: {stops}")
    for name in ("COMPARE_DONE.json", "SELECTION.json"):
        if pre + name not in keys:
            bad.append(f"{pre}{name} missing")
    if bad:
        raise RuntimeError("p4h_final refuses: " + "; ".join(bad))
    sel = json.loads(store.get(pre + "SELECTION.json"))
    want = {"job": SOURCE_RUN["job"], "run_id": SOURCE_RUN["run_id"], "smoke": False, "model_p4h": MODEL_NAME,
            "model_p4h_groups": GROUPS, "model_p4h_specs": {str(s): STEP_SPEC for s in SOURCE_FOLDS},
            "amendment_sha": AMENDMENT_SHA, "prereg_sha_p4h": PREREG_SHA_P4H, "gold_id": GOLD_ID, "hid": HID,
            "sid": SID}
    bad += [f"SELECTION.json {k} = {sel.get(k)!r} != {v!r}" for k, v in want.items() if sel.get(k) != v]
    feats = expected_features(cfg)
    if len(feats) != N_FEATURES:
        bad.append(f"pre-registered hab list has {len(feats)} columns != {N_FEATURES}")
    rounds, shas, fits = {}, {}, {}
    full = PM.parity_cfg()                                     # the source run is the FULL run (all 18 fits checked)
    for L in PM.leads(full):
        for t in PM.thresholds(full):
            lr = []
            for s in SOURCE_FOLDS:
                k = source_fit_key(s, L, t)
                if k not in store.list(k):
                    bad.append(f"{k} missing")
                    continue
                b = store.get(k)
                fi = json.loads(b)
                shas[k] = hashlib.sha256(b).hexdigest()
                for kk, v in (("resolved_spec", RESOLVED_SPEC), ("p4h_groups", GROUPS), ("n_features", N_FEATURES),
                              ("heldout_season", s), ("lead_min", L)):
                    if fi.get(kk) != v:
                        bad.append(f"{k}: {kk} = {fi.get(kk)!r} != {v!r}")
                if fi.get("features") != feats:
                    bad.append(f"{k}: features differ from B0 + h_a + h_b (pre-registered order)")
                lr.append(int(fi["median_rounds"]))
                fits[k] = {"median_rounds": int(fi["median_rounds"]), "platt": fi.get("platt"),
                           "cut": (fi.get("cut") or {}).get("cut")}
            if len(lr) == len(SOURCE_FOLDS):
                rounds[f"lead{L}_thr{kstr(t)}"] = {"lead_min": L, "threshold": t, "loso_median_rounds": lr,
                                                   "final_rounds": final_rounds(lr)}
    if bad:
        raise RuntimeError("p4h_final refuses: " + "; ".join(bad[:12]))
    return {"source_run": SOURCE_RUN, "selection": {k: sel.get(k) for k in want}, "steps": sel.get("steps"),
            "rounds": rounds, "source_fit_sha256": shas, "n_features": len(feats), "features": feats,
            "rounds_rule": PM.prereg(cfg)["final_fit"]["rounds"]}


def check_him_months(store, cfg: dict) -> dict:
    """Himawari side-table partitions (hid) of the final months (smoke: the months of the smoke rows): meta clean."""
    out, bad = {}, []
    ms = [tuple(map(int, m.split("-"))) for m in FINAL_MONTHS]
    if cfg.get("smoke"):
        ms = [m for m in PM.him_months(cfg) if f"{m[0]}-{m[1]:02d}" in FINAL_MONTHS]
    from src.gold import p4h_him as HG
    for y, m in ms:
        k = HG.part_key(HID, y, m, "meta.json")
        if k not in store.list(k):
            bad.append(f"{k} missing")
            continue
        d = json.loads(store.get(k))
        ok = (d.get("hid") == HID and int(d.get("violations", 1)) == 0 and int(d.get("g2_violations", 1)) == 0 and
              int(d.get("rows", -1)) == int(d.get("b0_rows", -2)) and d.get("amendment_sha") == AMENDMENT_SHA and
              d.get("sid") == SID)
        out[f"{y}-{m:02d}"] = {"rows": d.get("rows"), "ok": ok}
        if not ok:
            bad.append(f"{k}: not clean")
    if bad:
        raise RuntimeError("p4h_final refuses: " + "; ".join(bad[:12]))
    return out


# ============================================================================ units and plan
def units(cfg: dict) -> list:
    U = PB.Unit
    fin = [U(unit_id(L, t), "final", 1, ("src",), {"lead": L, "thr": t}) for L, t in full_grid(cfg)]
    return [U("src", "gate", 0)] + fin + [U("final-done", "gate", 2, tuple(u.id for u in fin))]


def unit_minutes(cfg: dict, us: list) -> dict:
    smoke = bool(cfg.get("smoke"))
    out = {}
    for u in us:
        if u.kind == "final":
            m = FINAL_FIT_MIN[(int(u.params["lead"]), float(u.params["thr"]))]
            out[u.id] = 0.5 + 0.15 * m if smoke else m           # P4FG smoke rule (p4fg.unit_minutes)
        else:
            out[u.id] = GATE_MIN.get(u.id, 1.0)
    return out


def part_units(us: list, i: int, n: int, cfg: dict) -> list:
    um = unit_minutes(cfg, us)
    work = [u for u in us if u.kind == "final"]
    a, _ = PE.lpt_assign([(u.id, um[u.id]) for u in work], n)
    return sorted([u for u in work if a[u.id] == i - 1], key=lambda u: u.id)


def plan_estimate(cfg: dict, us: list, n: int) -> dict:
    """Wall minutes per part: overhead + src gate (every part waits for it) + its LPT share of the final fits; the
    final-done gate on the slowest part."""
    um = unit_minutes(cfg, us)
    work = [u for u in us if u.kind == "final"]
    _, ld = PE.lpt_assign([(u.id, um[u.id]) for u in work], n)
    walls = [PART_OVERHEAD_MIN + um["src"] + x for x in ld]
    k = int(np.argmax(walls))
    walls[k] += um["final-done"]
    walls = [round(x, 1) for x in walls]
    return {"parts": n, "part_minutes": walls, "max_part_minutes": max(walls), "runner_minutes": round(sum(walls), 1),
            "fit_minutes": round(sum(um[u.id] for u in work), 1), "fit_units": len(work),
            "within_target": max(walls) <= PART_TARGET_MIN * PLAN_MARGIN, "within_hard": max(walls) <= PART_HARD_MIN,
            "rule": "final fit minutes from the measured sb (= hab) LOSO fits of c1858f5d8e56 scaled by inner-CV work "
                    f"(REPORT_P4H §H5-prep); overhead {PART_OVERHEAD_MIN} min per part; slowest part <= "
                    f"{PLAN_MARGIN} x {PART_TARGET_MIN} min"}


def choose_parts(cfg: dict, us: list) -> dict:
    """Smallest n whose slowest part is <= 0.8 x 250 min (the P4FG / P4H rule)."""
    for n in range(1, len([u for u in us if u.kind == "final"]) + 1):
        e = plan_estimate(cfg, us, n)
        if e["max_part_minutes"] <= PART_TARGET_MIN * PLAN_MARGIN:
            return e
    raise ValueError("no part count meets the part target")


# ============================================================================ unit functions
@contextlib.contextmanager
def final_patch():
    """p4fg_replay.final_fit with the P4H spec definitions and the model_p4h folder (restored on exit); used inside
    p4h_model.patched() so that FG.spec_features / FG.load are the P4H ones."""
    old = RP.spec_def, RP.MODEL_DIRS
    RP.spec_def = PM.spec_def
    RP.MODEL_DIRS = {**old[1], MODEL_KEY: MODEL_KEY}
    try:
        yield
    finally:
        RP.spec_def, RP.MODEL_DIRS = old


def gate_src(ctx) -> tuple[list[str], dict]:
    st = check_static(ctx.cfg)
    src = check_source(ctx.store, ctx.cfg)
    him = check_him_months(ctx.store, ctx.cfg)
    rec = {**st, **src, "him_partitions": him, "job": ctx.job, "run_id": ctx.run_id, "smoke": bool(ctx.cfg.get("smoke")),
           "grid": [{"lead_min": L, "threshold": t} for L, t in full_grid(ctx.cfg)], "note": NOT_FLOOD}
    p = PB.ROOT / OUT / "selection_source.json"
    FG.write_json(p, rec)
    return [FG.rel(p)], {"model_p4h": MODEL_NAME, "rounds": {k: v["final_rounds"] for k, v in src["rounds"].items()}}


def run_final(unit, ctx) -> tuple[list[str], dict]:
    cfg = ctx.cfg
    L, t = int(unit.params["lead"]), float(unit.params["thr"])
    src = ctx.read_json(f"{OUT}/selection_source.json")
    r = src["rounds"][f"lead{L}_thr{kstr(t)}"]
    infos = [{"median_rounds": int(x)} for x in r["loso_median_rounds"]]
    if RP.final_rounds(infos) != int(r["final_rounds"]):
        raise RuntimeError(f"{unit.id}: rounds {RP.final_rounds(infos)} != {r['final_rounds']}")
    root_ = SMOKE_ROOT if cfg.get("smoke") else INSTALL_ROOT
    with final_patch():
        rels, met = RP.final_fit(ctx, MODEL_KEY, RESOLVED_SPEC, L, t, infos, root_)
    d = PB.ROOT / model_dir_rel(cfg, L, t)
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    if meta["features"] != src["features"] or len(meta["features"]) != N_FEATURES:
        raise RuntimeError(f"{unit.id}: feature list differs from the source LOSO fits (STOP)")
    lo, hi = pd.Timestamp(meta["data_range_utc"][0]), pd.Timestamp(meta["data_range_utc"][1])
    a, b = pd.Timestamp(final_ranges(cfg)[0][0], tz="UTC"), pd.Timestamp("2025-10-01", tz="UTC")
    if lo < a or hi >= b:
        raise RuntimeError(f"{unit.id}: training rows {lo}..{hi} outside {a}..{b} (never 2025-10 / 2026; STOP)")
    meta |= {"model": MODEL_KEY, "model_name": MODEL_NAME, "spec": RESOLVED_SPEC, "n_features": len(meta["features"]),
             "himawari_groups": GROUPS, "prob_scale": "platt_final",
             "rounds_rule": PM.prereg(cfg)["final_fit"]["rounds"], "training_months": FINAL_MONTHS,
             "training_ranges_utc": final_ranges(cfg),
             "inner_cv": {"block": cfg["set_b"]["inner_cv_block"], "buffer_days": int(cfg["inner_cv"]["buffer_days"])},
             "inputs": {"gold_id": ctx.gid, "nwp_id": PE.nwp_id(cfg), "hid": ctx.hid, "sid": PM.SID,
                        "source_run": SOURCE_RUN, "source_fit_sha256": {k: v for k, v in src["source_fit_sha256"].items()
                                                                        if f"-lead{L}-thr{kstr(t)}." in k}},
             "prereg_sha_p4h": PREREG_SHA_P4H, "prereg_sha_p4fg": FG.PREREG_SHA, "amendment_sha": AMENDMENT_SHA,
             "amendment_id": PA.AMENDMENT_ID, "eval_2026_preregistered": {"file": EVAL_2026_PATH, "sha256": EVAL_2026_SHA},
             "code_sha256_p4h_final": code_sha(),
             "himawari": {"source": "NOAA NODD noaa-himawari9 AHI-L2-FLDK-ISatSS Sectorized_CMI C13 + C08",
                          "latency_min": "13-20 (object LastModified - scan start; scans with an object > 30 min late "
                                         "are unusable, amendment 1)",
                          "outage_behaviour": "missing or unusable scans -> Himawari features NaN (LightGBM missing), "
                                              "never another product"},
             "labels": "IMERG Final V07 (satellite estimate), not rain gauges",
             "note": "v2 candidate model_p4h, NOT the official model (v1 stays official until the pre-registered 2026 "
                     "evaluation, configs/eval_2026_p4h_preregistered.yaml); " + NOT_FLOOD}
    FG.write_json(d / "meta.json", meta)
    return rels, met | {"features": len(meta["features"]), "cut": meta["cut"]["cut"]}


CARD = """# MODEL CARD (bản nháp) — model_p4h = Model1-B+H-ab

> Bản nháp do job `{job}` (run `{run_id}`) sinh ra; hub hoàn thiện sau khi duyệt. **Không phải mô hình ngập lụt.** Đây là
> mô hình dự báo tức thời mưa ngắn hạn (khung 0 / 30 / 60 phút); nhãn là IMERG (ước lượng vệ tinh), không phải trạm đo
> mưa. Không bao giờ diễn giải như xác suất ngập. **v1 vẫn là mô hình chính thức** cho đến khi đánh giá 2026 đăng ký trước
> (`configs/eval_2026_p4h_preregistered.yaml`, sha `{eval_sha}`) cho kết quả khác.

## 1. Danh tính
- Tên: model_p4h = Model 1-B + Himawari H-a (đỉnh mây) + H-b (tốc độ lạnh đi); spec `hab`, {nf} đặc trưng
  (99 B0 + 16 H-a + 7 H-b, đúng thứ tự đăng ký trước).
- Nguồn chọn: run `p4h` `{src_run}` (verdict nguyên văn "model_p4h = Model1-B+H-ab"; H-a và H-b được chấp nhận 13/13,
  H-c bị loại 11/13).
- Đăng ký trước: `configs/model_p4h.yaml` pre_registered sha `{prereg}`; sửa đổi 1 `configs/p4h_amendment_1.yaml`
  sha `{amend}`.
- Dữ liệu: Gold table_v2 `{gid}`, NWP set B `{nid}`, bảng phụ Himawari `{hid}` (Silver sid `{sid}`).

## 2. Huấn luyện (final fit, H5)
- Dữ liệu: {ranges} (IMERG Final V07; 2025-10 bị loại, không có dữ liệu 2026); pixel huấn luyện city 47 + vành 177.
- Số vòng = trung vị của 2 median_rounds LOSO (làm tròn nửa lên); Platt + ngưỡng cắt từ CV trong (block
  {block}, đệm {buffer} ngày) trên chính dữ liệu final, dự đoán tại số vòng final; 7,6 mm/h lồng trong cảnh báo 2,5
  của cùng mô hình; 14 khoá LightGBM giống B0; không trọng số, không lấy mẫu.

| Khung | Ngưỡng (mm/h) | Vòng (LOSO → final) | Platt a / b | Cut | Hàng huấn luyện |
|---|---|---|---|---|---|
{rows}

## 3. Phụ thuộc Himawari
- Nguồn: NOAA NODD `noaa-himawari9`, AHI-L2-FLDK-ISatSS Sectorized_CMI, kênh C13 (10,4 µm) + C08 (6,2 µm), tile
  T016/T017/T026/T027. Ghi nguồn: "derived from JMA Himawari-9 via NOAA NODD".
- Độ trễ: object có mặt khoảng 13–20 phút sau giờ bắt đầu quét; lần quét có object trễ > 30 phút bị coi là không dùng
  được (sửa đổi 1).
- Khi mất dữ liệu: đặc trưng Himawari = NaN (LightGBM coi là thiếu), không bao giờ thay bằng sản phẩm khác; mô hình vẫn
  dự báo bằng các đặc trưng B0.
- Sự cố đã biết: Himawari-9 không có trong bucket từ 2025-10-11 15:40 UTC đến 2025-11-25 (12–31/10/2025 = NaN).
- Lưu ý: hồng ngoại vệ tinh và nhãn IMERG có chung một phần nguồn IR (IMERG dùng IR địa tĩnh khi thiếu vi ba), nên một
  phần cải thiện có thể phản ánh nguồn chung chứ không chỉ kỹ năng dự báo mưa thực.

## 4. Giới hạn
- Nhãn IMERG là ước lượng vệ tinh 0,1°, không phải đo mặt đất; kết quả không kiểm chứng bằng trạm.
- Chưa được đánh giá trên 2026; luật thay thế R1/R2/R3 đã khoá trong `configs/eval_2026_p4h_preregistered.yaml`.
- Không dùng cho phục vụ trực tiếp; demo chỉ dùng REPLAY.
"""


def gate_final_done(ctx) -> tuple[list[str], dict]:
    cfg = ctx.cfg
    src = ctx.read_json(f"{OUT}/selection_source.json")
    rows, man = [], {}
    for L, t in full_grid(cfg):
        r = model_dir_rel(cfg, L, t)
        for n in ("model.txt", "meta.json"):
            if not (PB.ROOT / r / n).is_file():
                ctx.fetch_run_files(f"{r}/{n}")                 # written by a final unit of another part
        m = json.loads((PB.ROOT / r / "meta.json").read_text(encoding="utf-8"))
        man[f"lead{L}_thr{kstr(t)}"] = {"dir": r, "rounds": m["rounds"], "loso_rounds": m["loso_rounds"],
                                        "platt": m["platt"], "cut": m["cut"]["cut"], "cut_rule": m["cut_rule"],
                                        "train_rows": m["train_rows"], "n_features": len(m["features"]),
                                        "model_txt_sha256": hashlib.sha256((PB.ROOT / r / "model.txt").read_bytes())
                                        .hexdigest(), "prob_scale": m["prob_scale"]}
        rows.append(f"| F{L} | {t:g} | {m['loso_rounds']} → {m['rounds']} | {m['platt']['a']:.4f} / "
                    f"{m['platt']['b']:.4f} | {m['cut']['cut']:.4f} ({m['cut_rule']}) | {m['train_rows']:,} |")
    mr = PB.ROOT / model_root_rel(cfg)
    mr.mkdir(parents=True, exist_ok=True)
    manifest = {"model": MODEL_KEY, "model_name": MODEL_NAME, "spec": RESOLVED_SPEC, "n_features": src["n_features"],
                "features": src["features"], "fits": man, "heavy_rule": "nested: 7.6 alarm = own 7.6 cut AND the 2.5 "
                "alarm of the same model and row", "prob_scale": "platt_final", "job": ctx.job, "run_id": ctx.run_id,
                "source_run": SOURCE_RUN, "prereg_sha_p4h": PREREG_SHA_P4H, "amendment_sha": AMENDMENT_SHA,
                "eval_2026_preregistered": {"file": EVAL_2026_PATH, "sha256": EVAL_2026_SHA},
                "ids": src["ids"], "training_months": FINAL_MONTHS, "smoke": bool(cfg.get("smoke")),
                "code_sha256_p4h_final": code_sha(), "note": NOT_FLOOD}
    FG.write_json(mr / "manifest.json", manifest)
    card = CARD.format(job=ctx.job, run_id=ctx.run_id, eval_sha=EVAL_2026_SHA[:12], nf=src["n_features"],
                       src_run=SOURCE_RUN["run_id"], prereg=PREREG_SHA_P4H[:12], amend=AMENDMENT_SHA[:12],
                       gid=GOLD_ID, nid=NWP_ID, hid=HID, sid=SID,
                       ranges=" và ".join(f"{a}..{b}" for a, b in final_ranges(cfg)),
                       block=cfg["set_b"]["inner_cv_block"], buffer=int(cfg["inner_cv"]["buffer_days"]),
                       rows="\n".join(rows))
    (mr / "MODEL_CARD_draft.md").write_text(card, encoding="utf-8")
    p = PB.ROOT / OUT / "final_summary.json"
    FG.write_json(p, {"job": ctx.job, "run_id": ctx.run_id, "model_p4h": MODEL_NAME, "fits": len(man),
                      "model_root": model_root_rel(cfg), "smoke": bool(cfg.get("smoke")),
                      "stage": "P4H H5 final fit complete (stop point: hub review)", "note": NOT_FLOOD})
    return [FG.rel(mr / "manifest.json"), FG.rel(mr / "MODEL_CARD_draft.md"), FG.rel(p)], {
        "final_complete": True, "fits": len(man)}


GATES = {"src": gate_src, "final-done": gate_final_done}


def run_unit(unit, ctx) -> tuple[list[str], dict]:
    t1 = time.time()
    with PM.patched():
        if unit.kind == "gate":
            rels, met = GATES[unit.id](ctx)
        elif unit.kind == "final":
            rels, met = run_final(unit, ctx)
        else:
            raise ValueError(unit.kind)
    return rels, {**met, "seconds": round(time.time() - t1, 1)}
