"""P4H H3 — cloud jobs `p4h_smoke` and `p4h` (GitHub Actions; TASK_P4H_HIMAWARI.md H3/H4). Units, fits and gates:
src/models/p4h_model.py; Gold Himawari side table: src/gold/p4h_him.py.

  python -m src.models.p4h_job --job p4h_smoke --part 1/1 --race-drill    # after the backfill final done.json + review
  python -m src.models.p4h_job --job p4h --part 2/3                       # only after the smoke is reviewed
  python -m src.models.p4h_job --job p4h --part 1/3 --plan                # units + estimate, nothing written

Separate entry point (like himawari_job.py): src/models/cloud_train.py is NOT changed (P4FG run ids unchanged); the
P4FG helpers are imported from it: drive (stage loop with bounded waits), commit_unit_single (one writer per unit,
claims), parts_lock, race_drill_single, write_step_summary.

R2 writes (CLAUDE.md §8 "P4H H3 code"): lake/v1/runs/<job>/ and lake/v1/gold/met_training/table_v4_him/, put-if-absent
(only lake/v1/runs/<job>/latest.json is overwritable). Reads: Silver himawari (sid), the backfill run prefix, Gold
table_v2 / table_v2_nwp, the P4FG source run b78c32e05627, IMERG Silver (pixel sets).

Refusals (exit 2) before any write: pre-registration hashes changed (P4H D244 / P4FG D214 / P4E D189) or amendment 1
hash changed (D253) (RuntimeError), Himawari backfill gate (done.json latency_pass + sid, no STOP_*; OR, amendment 1,
STOP_LATENCY.json as the only STOP file + configs/p4h_amendment_1.yaml with AMENDMENT_SHA — the amend-check result is
then required by every Gold unit and preflight; dq.json of every active day), a STOP_AMEND*.json of this run, inner-CV plan check,
estimate above the hard part limit, a different part count for the same run, --race-drill on p4h, and for p4h: no
SMOKE_OK.json of the p4h_smoke run of the SAME code (run id from the same code files) with parity 35/35, drill ok
and the R2 self-verify ok.
Waits: every part waits up to --wait-minutes (workflow: 150) for the opening gates, for each selection gate (sel-a,
sel-b, sel-c) and then at most 5 min for the closing gates; the whole part stops starting units after --max-minutes
(workflow: 320). A part that stops waiting exits 0 and is re-dispatched (it resumes from the markers).
"""
from __future__ import annotations

import argparse
import copy
import functools
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.models import cloud_train as CT  # noqa: E402
from src.realtime import common as C  # noqa: E402

JOBS = ("p4h_smoke", "p4h")
GOLD_PREFIX = "lake/v1/gold/met_training/table_v4_him/"
TITLE = {"p4h_smoke": "P4H smoke (parity + every code path; P4FG smoke days, fold 2025, F30; NOT a result)",
         "p4h": "P4H Himawari round (H-a -> H-b -> H-c, LOSO OOF; stops at COMPARE_DONE + SELECTION)"}


def run_id_for(job: str) -> str:
    from src.models import p4h_model as PM
    if job not in JOBS:
        raise ValueError(job)
    h = hashlib.sha256(job.encode())
    h.update(PM.code_sha().encode())
    return h.hexdigest()[:12]


def gold_him_id() -> str:
    from src.models import p4h_model as PM
    return PM.hid_for(PM.load_cfg(smoke=False))


def allowed_prefixes(job: str) -> tuple[str, ...]:
    if job not in JOBS:
        raise ValueError(job)
    return (f"{CT.RUNS}{job}/", GOLD_PREFIX)


def open_job_store(spec: str, job: str):
    """Writes exactly allowed_prefixes(job); reads anywhere."""
    pre = allowed_prefixes(job)
    cfg = {"remote": {"realtime_prefix": pre[0], "status_prefix": pre[-1],
                      "overwritable_keys": [CT.latest_key(job)], "bucket_env": "R2_BUCKET"}}
    st = C.open_store(spec, cfg)
    st.allowed = pre
    return st


def smoke_ok_key(code_run_id: str | None = None) -> str:
    return CT.run_prefix("p4h_smoke", code_run_id or run_id_for("p4h_smoke")) + "SMOKE_OK.json"


def smoke_ok(store) -> tuple[bool, dict]:
    """p4h needs the p4h_smoke run of the same code (its run id is derived from the same code files) to have written
    SMOKE_OK.json with parity 35/35, drill ok and self-verify ok."""
    from src.models import p4h_model as PM
    rid = run_id_for("p4h_smoke")
    k = smoke_ok_key(rid)
    if k not in store.list(k):
        return False, {"smoke_run_id": rid, "reason": f"{k} missing"}
    d = json.loads(store.get(k))
    need = {"parity": "35/35", "verify_ok": True, "drill_ok": True, "code_sha": PM.code_sha()}
    bad = {kk: d.get(kk) for kk, v in need.items() if d.get(kk) != v}
    return not bad, {"smoke_run_id": rid, "mismatch": bad}


def verify_store(store, job: str, run_id: str) -> dict:
    """fetch_run.verify on R2 itself: every marker output exists with its sha256; no unlisted key under files/."""
    pre = CT.run_prefix(job, run_id)
    fpre = pre + "files/"
    keys = store.list(pre)
    listed, bad, missing = {}, [], []
    markers = sorted(k for k in keys if k.startswith(pre + "markers/") and k.endswith(".done.json"))
    for mk in markers:
        for key, sha in json.loads(store.get(mk)).get("outputs", {}).items():
            listed[key] = sha
            if key not in keys:
                missing.append(key)
            elif C.sha256_bytes(store.get(key)) != sha:
                bad.append(key)
    unlisted = sorted(k for k in keys if k.startswith(fpre) and k not in listed)
    stops = sorted(k[len(pre):] for k in keys if k[len(pre):].startswith("STOP"))
    out = {"markers": len(markers), "outputs": len(listed), "sha_mismatch": bad, "missing": missing,
           "unlisted": unlisted, "stop_files": stops}
    out["ok"] = not (bad or missing or unlisted or stops)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True, choices=JOBS)
    ap.add_argument("--part", default="1/1")
    ap.add_argument("--store", default="r2", help="r2 (default) or local:<dir> (tests)")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--max-minutes", type=float, default=320.0)
    ap.add_argument("--wait-minutes", type=float, default=150.0)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--race-drill", action="store_true", help="p4h_smoke only: single-writer drill on gate sel-a")
    a = ap.parse_args(argv)
    return run(a, time.time())


def _merge(res: dict, r2: dict) -> None:
    for k, v in r2.items():
        if isinstance(v, list):
            res[k] += v
        else:
            res[k].update(v)


def run(a, t_start: float) -> int:
    from src.gold import p4h_him as HG
    from src.models import p4fg as FG
    from src.models import p4h_model as PM
    job = a.job
    smoke = job == "p4h_smoke"
    if a.race_drill and not smoke:
        C.log("refused", job=job, reason="--race-drill applies to p4h_smoke only")
        return 2
    cfg = PM.load_cfg(smoke=smoke)                  # P4H D244 + P4FG D214 + P4E D189 hash checks
    i, n = CT.parse_part(a.part)
    units = PM.units(cfg)
    mine = PM.part_units(units, i, n, cfg)
    gates = [u for u in units if u.kind == "gate"]
    run_id = a.run_id or run_id_for(job)
    store = open_job_store(a.store, job)
    done = CT.done_units(store, job, run_id)
    est = PM.plan_estimate(cfg, units, n)
    rec = PM.choose_parts(cfg, units)
    C.log("plan", job=job, run_id=run_id, part=f"{i}/{n}", units_total=len(units), units_in_part=len(mine),
          done=len(done), smoke=smoke, gold_id=FG.gold_id(cfg), hid=PM.hid_for(cfg), sid=PM.SID,
          prereg_sha_p4h=PM.P4H.PREREG_SHA_P4H, amendment_sha=PM.PA.AMENDMENT_SHA[:12], code_sha=PM.code_sha()[:16],
          todo=[u.id for u in mine + gates if u.id not in done][:40], note=PM.NOT_FLOOD)
    C.log("estimate", parts=n, part_minutes=est["part_minutes"], runner_minutes=est["runner_minutes"],
          max_part_minutes=est["max_part_minutes"], by_kind=est["by_kind"], proposed_parts=rec["parts"],
          proposed_part_minutes=rec["part_minutes"], rule=est["rule"])
    icv = FG.inner_cv_plan_check(cfg)
    bad = [r for r in icv if not r["ok"]]
    if bad:
        C.log("refused", job=job, reason="inner CV would have < 2 usable blocks", failing=bad[:6])
        return 2
    if est["max_part_minutes"] > PM.PART_HARD_MIN:
        C.log("refused", job=job, reason=f"slowest part estimated at {est['max_part_minutes']} min > hard limit")
        return 2
    # pre-run check: on the STOP_LATENCY path the amend-check unit of this run has not run yet (require it later)
    ok, why = HG.backfill_gate(store, PM.backfill_prefix(), PM.SILVER_PREFIX, PM.SID, cfg["p4h"],
                               amend_check=PM.amend_result(store, job, run_id), require_amend_check=False)
    C.log("backfill_gate", ok=ok, reason=why.get("reason"), path=why.get("path"), missing_dq_n=why.get("missing_dq_n"),
          stop_files=why.get("stop_files"), amendment_sha=why.get("amendment_sha_file"))
    if not ok:
        C.log("refused", job=job, reason=f"Himawari backfill gate: {why.get('reason')}")
        return 2
    own = CT.run_prefix(job, run_id)
    stop_amend = sorted(k[len(own):] for k in store.list(own) if k[len(own):].startswith("STOP_AMEND"))
    if stop_amend:
        C.log("refused", job=job, reason=f"amendment 1 check failed in this run: {stop_amend}")
        return 2
    if not smoke:
        sok, swhy = smoke_ok(store)
        C.log("smoke_check", ok=sok, **swhy)
        if not sok:
            C.log("refused", job=job, reason="no passing p4h_smoke run of the same code (SMOKE_OK.json)", detail=swhy)
            return 2
    if a.plan:
        return 0
    same, n0 = CT.parts_lock(store, job, run_id, n)
    if not same:
        C.log("refused", job=job, run_id=run_id, reason=f"this run is split into {n0} parts; got --part {i}/{n}")
        return 2
    mirror = CT.ROOT / "cloud_out" / job / run_id
    lk = CT.latest_key(job)
    body = {"job": job, "run_id": run_id}
    if lk not in store.list(lk) or json.loads(store.get(lk)) != body:
        store.put_json(lk, body, overwrite=True)
    ctx = PM.Ctx(cfg, store, job, run_id, mirror, C.log)
    rc = cfg["race"]
    commit = functools.partial(CT.commit_unit_single, stale_minutes=float(rc["claim_stale_minutes"]),
                               poll_seconds=float(rc["claim_poll_seconds"]),
                               scratch_kinds=tuple(rc["loser_scratch_kinds"]))
    run_u = lambda u: PM.run_unit(u, ctx)              # noqa: E731
    by = {u.id: u for u in gates}
    opening = [u for u in gates if u.stage <= PM.LAST_OPENING_STAGE]
    closing = [by[g] for g in PM.CLOSING]
    phases = [([u for u in mine if u.stage <= 3] + opening, False),
              ([by["sel-a"]] + [u for u in mine if u.stage == PM.STAGE["sb"]], False),
              ([by["sel-b"]] + [u for u in mine if u.stage == PM.STAGE["sc"]], False),
              ([by["sel-c"]], False), (closing, True)]
    res = {"won": [], "skipped": [], "lost": [], "yielded": [], "mismatch": [], "metrics": {}}
    for allowed, short in phases:
        a2 = copy.copy(a)
        if short:
            a2.wait_minutes = min(a.wait_minutes, float(rc["close_gate_wait_minutes"]))
        _merge(res, CT.drive(a2, t_start, store, job, run_id, allowed, run_u, mirror, commit=commit))
    pre = CT.run_prefix(job, run_id)
    if "compare-done" in res["won"]:                   # single writer: only the winner of compare-done
        sel = ctx.read_json(f"{PM.OUT}/compare/selection.json")
        chain = sel["selection_chain"]
        mk = json.loads(store.get(CT.marker_key(job, run_id, "compare-done")))
        selection = {"job": job, "run_id": run_id, "smoke": smoke, "prereg_sha_p4h": PM.P4H.PREREG_SHA_P4H,
                     "amendment_sha": PM.PA.AMENDMENT_SHA,
                     "prereg_sha_p4fg": FG.PREREG_SHA, "gold_id": FG.gold_id(cfg), "hid": ctx.hid, "sid": PM.SID,
                     "model_p4h": chain["model_p4h"], "model_p4h_groups": chain["model_p4h_groups"],
                     "model_p4h_specs": chain["model_p4h_specs"], "steps": chain["steps"],
                     "source_run": PM.prereg(cfg)["source"]["base_run"],
                     "never_used_for_selection": PM.prereg(cfg)["never_used_for_selection"],
                     "compare_marker": CT.marker_key(job, run_id, "compare-done"), "note": PM.NOT_FLOOD}
        store.put_json(pre + "summary.json", {"job": job, "run_id": run_id, "stage": TITLE[job],
                                              "metrics": mk.get("metrics"), "note": PM.NOT_FLOOD})
        store.put_json(pre + "SELECTION.json", selection)
        store.put_json(pre + "COMPARE_DONE.json", {"job": job, "run_id": run_id,
                                                   "compare_marker": selection["compare_marker"],
                                                   "note": "stop point H4: hub review before any further step"})
    if a.race_drill:
        g = by[PM.DRILL_GATE]
        if g.id in CT.done_units(store, job, run_id):
            res["drill"] = CT.race_drill_single(store, job, run_id, g, run_u, mirror)
        else:
            res["drill"] = {"ok": False, "reason": f"{g.id} not done yet in this run"}
    done = CT.done_units(store, job, run_id)
    missing = [u.id for u in units if u.id not in done]
    if smoke and not missing and res.get("drill", {}).get("ok"):
        v = verify_store(store, job, run_id)
        par = json.loads(store.get(CT.marker_key(job, run_id, "parity")))["metrics"]["parity"]
        ok_obj = {"job": job, "run_id": run_id, "code_sha": PM.code_sha(), "parity": par, "verify_ok": v["ok"],
                  "verify": {k: (len(x) if isinstance(x, list) else x) for k, x in v.items()},
                  "drill_ok": True, "note": "the full p4h job of the same code requires this file"}
        res["verify"] = v
        if v["ok"] and par == "35/35":
            try:
                store.put_json(pre + "SMOKE_OK.json", ok_obj)
            except C.ObjectConflict:
                C.log("smoke_ok_exists", key=pre + "SMOKE_OK.json")
        C.log("smoke_ok", written=v["ok"] and par == "35/35", **{k: ok_obj[k] for k in ("parity", "verify_ok")})
    lines = [f"part {i}/{n}; gold {FG.gold_id(cfg)}; hid {ctx.hid}; sid {PM.SID}; estimate {est['part_minutes']} min",
             PM.NOT_FLOOD, *CT._race_lines(res)]
    md = CT.step_summary(job, run_id, res["won"], len(missing), res["metrics"] or None, lines)
    CT.write_step_summary(job, md.replace("cloud_train", "p4h_job"))
    C.log("end", job=job, run_id=run_id, part=f"{i}/{n}", finished_now=len(res["won"]), missing=len(missing),
          compare_complete="compare-done" in done, yielded=len(res["yielded"]), lost=len(res["lost"]),
          output_mismatch=len(res["mismatch"]), race_drill=res.get("drill"), store=store.stats(),
          minutes=round((time.time() - t_start) / 60, 1))
    return CT._exit_code(res)


if __name__ == "__main__":
    raise SystemExit(C.cli(main))
