"""P4H H5 — cloud jobs `p4h_final_smoke` and `p4h_final` (GitHub Actions; TASK_P4H_HIMAWARI.md H5). Units, checks and
fits: src/models/p4h_final.py (final fit of model_p4h = "Model1-B+H-ab" with p4fg_replay.final_fit, unchanged).

  python -m src.models.p4h_final_job --job p4h_final_smoke --part 1/1 --race-drill   # after push; NOT a result
  python -m src.models.p4h_final_job --job p4h_final --part 1/1                      # only after the smoke is reviewed
  python -m src.models.p4h_final_job --job p4h_final --part 1/1 --plan               # checks + estimate, nothing written

Separate entry point (like p4h_job.py): src/models/cloud_train.py is NOT changed (P4FG run ids unchanged); its helpers
are imported: drive (stage loop with bounded waits), commit_unit_single (one writer per unit, claims), parts_lock,
race_drill_single, write_step_summary. Run id = first 12 hex of sha256(job + code sha of p4h_final.CODE_FILES) (the
p4h_job pattern).

R2 writes (CLAUDE.md §8 "P4H H5-prep"): ONLY lake/v1/runs/p4h_final_smoke/ and lake/v1/runs/p4h_final/ (put-if-absent;
only lake/v1/runs/<job>/latest.json is overwritable). Reads (never written): the selection run
lake/v1/runs/p4h/c1858f5d8e56/, Gold table_v2 (a4a6329bcf13), set-B NWP (e72f7fd94ad0), Himawari side table
(e5bc12ea4f6b), IMERG Silver (pixel sets). fetch_run installs p4h_final outputs ONLY under models/v2_candidate/model_p4h/.

Refusals (exit 2) before any write: every check of p4h_final.check_static / check_source / check_him_months (hashes,
source run markers / SELECTION / STOP files / 18 LOSO fits, ids, eval_2026_p4h hash, data ranges), estimate above the
hard part limit, a different part count for the same run, --race-drill on p4h_final, and for p4h_final: no SMOKE_OK.json
of the p4h_final_smoke run of the SAME code (code_sha, verify ok, drill ok).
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

JOBS = ("p4h_final_smoke", "p4h_final")
SMOKE_JOB, FULL_JOB = JOBS
DRILL_GATE = "src"
TITLE = {"p4h_final_smoke": "P4H H5 smoke (final-fit code path on the P4FG smoke block, F30; NOT a result)",
         "p4h_final": "P4H H5 final fit of model_p4h = Model1-B+H-ab (9 fits -> models/v2_candidate/model_p4h/)"}


def run_id_for(job: str) -> str:
    from src.models import p4h_final as PF
    if job not in JOBS:
        raise ValueError(job)
    h = hashlib.sha256(job.encode())
    h.update(PF.code_sha().encode())
    return h.hexdigest()[:12]


def allowed_prefixes(job: str) -> tuple[str, ...]:
    if job not in JOBS:
        raise ValueError(job)
    return (f"{CT.RUNS}{job}/",)


def open_job_store(spec: str, job: str):
    """Writes exactly allowed_prefixes(job); reads anywhere."""
    pre = allowed_prefixes(job)
    cfg = {"remote": {"realtime_prefix": pre[0], "status_prefix": pre[0],
                      "overwritable_keys": [CT.latest_key(job)], "bucket_env": "R2_BUCKET"}}
    st = C.open_store(spec, cfg)
    st.allowed = pre
    return st


def smoke_ok_key(code_run_id: str | None = None) -> str:
    return CT.run_prefix(SMOKE_JOB, code_run_id or run_id_for(SMOKE_JOB)) + "SMOKE_OK.json"


def smoke_ok(store) -> tuple[bool, dict]:
    """p4h_final needs the p4h_final_smoke run of the same code (run id from the same code files) to have written
    SMOKE_OK.json with verify ok, drill ok and the same code sha."""
    from src.models import p4h_final as PF
    rid = run_id_for(SMOKE_JOB)
    k = smoke_ok_key(rid)
    if k not in store.list(k):
        return False, {"smoke_run_id": rid, "reason": f"{k} missing"}
    d = json.loads(store.get(k))
    need = {"verify_ok": True, "drill_ok": True, "code_sha": PF.code_sha()}
    bad = {kk: d.get(kk) for kk, v in need.items() if d.get(kk) != v}
    return not bad, {"smoke_run_id": rid, "mismatch": bad}


def verify_store(store, job: str, run_id: str) -> dict:
    from src.models import p4h_job as PJ
    return PJ.verify_store(store, job, run_id)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True, choices=JOBS)
    ap.add_argument("--part", default="1/1")
    ap.add_argument("--store", default="r2", help="r2 (default) or local:<dir> (tests)")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--max-minutes", type=float, default=320.0)
    ap.add_argument("--wait-minutes", type=float, default=150.0)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--race-drill", action="store_true", help="p4h_final_smoke only: single-writer drill on gate src")
    a = ap.parse_args(argv)
    return run(a, time.time())


def _merge(res: dict, r2: dict) -> None:
    for k, v in r2.items():
        if isinstance(v, list):
            res[k] += v
        else:
            res[k].update(v)


def run(a, t_start: float) -> int:
    from src.models import p4h_final as PF
    from src.models import p4h_model as PM
    job = a.job
    smoke = job == SMOKE_JOB
    if a.race_drill and not smoke:
        C.log("refused", job=job, reason="--race-drill applies to p4h_final_smoke only")
        return 2
    cfg = PM.load_cfg(smoke=smoke)                  # P4H D244 + P4FG D214 + P4E D189 + amendment D253 hash checks
    i, n = CT.parse_part(a.part)
    units = PF.units(cfg)
    mine = PF.part_units(units, i, n, cfg)
    gates = {u.id: u for u in units if u.kind == "gate"}
    run_id = a.run_id or run_id_for(job)
    store = open_job_store(a.store, job)
    done = CT.done_units(store, job, run_id)
    est = PF.plan_estimate(cfg, units, n)
    rec = PF.choose_parts(cfg, units)
    C.log("plan", job=job, run_id=run_id, part=f"{i}/{n}", units_total=len(units), units_in_part=len(mine),
          done=len(done), smoke=smoke, source_run=PF.SOURCE_RUN, model_p4h=PF.MODEL_NAME,
          code_sha=PF.code_sha()[:16], todo=[u.id for u in mine + list(gates.values()) if u.id not in done],
          note=PF.NOT_FLOOD)
    C.log("estimate", parts=n, part_minutes=est["part_minutes"], runner_minutes=est["runner_minutes"],
          max_part_minutes=est["max_part_minutes"], fit_minutes=est["fit_minutes"], proposed_parts=rec["parts"],
          proposed_part_minutes=rec["part_minutes"], rule=est["rule"])
    if est["max_part_minutes"] > PF.PART_HARD_MIN:
        C.log("refused", job=job, reason=f"slowest part estimated at {est['max_part_minutes']} min > hard limit")
        return 2
    try:
        st = PF.check_static(cfg)
        src = PF.check_source(store, cfg)
        him = PF.check_him_months(store, cfg)
    except RuntimeError as e:
        C.log("refused", job=job, reason=str(e))
        return 2
    C.log("source_check", ok=True, ids=st["ids"], rounds={k: v["final_rounds"] for k, v in src["rounds"].items()},
          him_months=len(him))
    if not smoke:
        sok, swhy = smoke_ok(store)
        C.log("smoke_check", ok=sok, **swhy)
        if not sok:
            C.log("refused", job=job, reason="no passing p4h_final_smoke run of the same code (SMOKE_OK.json)",
                  detail=swhy)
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
    run_u = lambda u: PF.run_unit(u, ctx)              # noqa: E731
    phases = [([gates["src"]] + mine, False), ([gates["final-done"]], True)]
    res = {"won": [], "skipped": [], "lost": [], "yielded": [], "mismatch": [], "metrics": {}}
    for allowed, short in phases:
        a2 = copy.copy(a)
        if short:
            a2.wait_minutes = min(a.wait_minutes, float(rc["close_gate_wait_minutes"]))
        _merge(res, CT.drive(a2, t_start, store, job, run_id, allowed, run_u, mirror, commit=commit))
    pre = CT.run_prefix(job, run_id)
    if "final-done" in res["won"]:                     # single writer: only the winner of final-done
        store.put_json(pre + "summary.json", {"job": job, "run_id": run_id, "stage": TITLE[job],
                                              "model_p4h": PF.MODEL_NAME, "source_run": PF.SOURCE_RUN,
                                              "metrics": res["metrics"].get("final-done"), "note": PF.NOT_FLOOD})
        store.put_json(pre + "FINAL_DONE.json", {"job": job, "run_id": run_id, "model_p4h": PF.MODEL_NAME,
                                                 "model_root": PF.model_root_rel(cfg), "smoke": smoke,
                                                 "note": "stop point H5: hub review before any further step"})
    if a.race_drill:
        g = gates[DRILL_GATE]
        if g.id in CT.done_units(store, job, run_id):
            res["drill"] = CT.race_drill_single(store, job, run_id, g, run_u, mirror)
        else:
            res["drill"] = {"ok": False, "reason": f"{g.id} not done yet in this run"}
    done = CT.done_units(store, job, run_id)
    missing = [u.id for u in units if u.id not in done]
    if smoke and not missing and res.get("drill", {}).get("ok"):
        v = verify_store(store, job, run_id)
        ok_obj = {"job": job, "run_id": run_id, "code_sha": PF.code_sha(), "verify_ok": v["ok"],
                  "verify": {k: (len(x) if isinstance(x, list) else x) for k, x in v.items()},
                  "drill_ok": True, "note": "the p4h_final job of the same code requires this file"}
        res["verify"] = v
        if v["ok"]:
            try:
                store.put_json(pre + "SMOKE_OK.json", ok_obj)
            except C.ObjectConflict:
                C.log("smoke_ok_exists", key=pre + "SMOKE_OK.json")
        C.log("smoke_ok", written=v["ok"], verify_ok=v["ok"])
    lines = [f"part {i}/{n}; source p4h {PF.SOURCE_RUN['run_id']}; model_p4h {PF.MODEL_NAME}; estimate "
             f"{est['part_minutes']} min", PF.NOT_FLOOD, *CT._race_lines(res)]
    md = CT.step_summary(job, run_id, res["won"], len(missing), res["metrics"] or None, lines)
    CT.write_step_summary(job, md.replace("cloud_train", "p4h_final_job"))
    C.log("end", job=job, run_id=run_id, part=f"{i}/{n}", finished_now=len(res["won"]), missing=len(missing),
          final_complete="final-done" in done, yielded=len(res["yielded"]), lost=len(res["lost"]),
          output_mismatch=len(res["mismatch"]), race_drill=res.get("drill"), store=store.stats(),
          minutes=round((time.time() - t_start) / 60, 1))
    return CT._exit_code(res)


if __name__ == "__main__":
    raise SystemExit(C.cli(main))
