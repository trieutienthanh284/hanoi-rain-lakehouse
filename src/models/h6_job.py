"""P4H H6 — cloud jobs h6_smoke, h6 and h6_publish (GitHub Actions) for the REPLAY package pkg=2026-12 (builder:
src/models/h6_replay.py; DECISIONS D261). Not a flood model; labels IMERG (satellite estimate), not rain gauges.

  python -m src.models.h6_job --job h6_smoke --part 1/1 --race-drill       # after push; NOT a result
  python -m src.models.h6_job --job h6 --part i/n                          # only after the hub reviews the smoke
  python -m src.models.h6_job --job h6 --part 1/n --plan                   # checks + estimate, nothing written
  python -m src.models.h6_job --job h6_publish                              # only after the user approves the package

Separate entry point (cloud_train.py, p4fg*.py, p4h_*.py NOT changed; their run ids stay as they are). Run id = first 12
hex of sha256(job + code sha of h6_replay.CODE_FILES) (the p4h_final_job pattern).

R2 writes (CLAUDE.md §8 "P4H H6 code"): h6_smoke ONLY lake/v1/runs/h6_smoke/, h6 ONLY lake/v1/runs/h6/ (put-if-absent;
only lake/v1/runs/<job>/latest.json is overwritable), h6_publish ONLY lake/v1/serving/replay/pkg=2026-12/ (put-if-absent,
nothing overwritable). pkg=2026-11 and pkg=2026-11b are read-only (pkg=2026-11b is read for the parity check).

Refusals (exit 2, before any write): h6_replay.check_static / check_sources / budget, estimate above the hard part limit,
another part count for the same run, --race-drill on h6 / h6_publish; h6 without SMOKE_OK.json of the h6_smoke run of the
SAME code (code_sha, verify ok, drill ok); h6_publish without runs/h6/<run>/PKG_READY.json AND
runs/h6/<run>/PKG_APPROVED.json (written by an agent only after the user approves the package in chat; it must name this
run, this package and the sha256 of PKG_READY.json), or when any staged file differs from the manifest sha256.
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

JOBS = ("h6_smoke", "h6", "h6_publish")
SMOKE_JOB, FULL_JOB, PUBLISH_JOB = JOBS
BUILD_JOBS = (SMOKE_JOB, FULL_JOB)
DRILL_GATE = "src"
SERVING_PREFIX = "lake/v1/serving/replay/pkg=2026-12/"          # = h6_replay.SERVING_PREFIX (literal: no heavy import)
TITLE = {"h6_smoke": "P4H H6 smoke (REPLAY pkg=2026-12 code path on 4 UTC days + 1 Yagi day; NOT a result)",
         "h6": "P4H H6 REPLAY package pkg=2026-12 (season 2025-05..10 + Yagi) -> runs/h6/<run>/files/reports/h6/staging/",
         "h6_publish": "P4H H6 publish of pkg=2026-12 (only with PKG_READY.json + PKG_APPROVED.json)"}


def run_id_for(job: str) -> str:
    from src.models import h6_replay as HR
    if job not in JOBS:
        raise ValueError(job)
    h = hashlib.sha256(job.encode())
    h.update(HR.code_sha().encode())
    return h.hexdigest()[:12]


def allowed_prefixes(job: str) -> tuple[str, ...]:
    if job not in JOBS:
        raise ValueError(job)
    if job == PUBLISH_JOB:
        return (SERVING_PREFIX,)
    return (f"{CT.RUNS}{job}/",)


def open_job_store(spec: str, job: str):
    """Writes exactly allowed_prefixes(job); reads anywhere. Only latest.json of h6_smoke / h6 is overwritable."""
    pre = allowed_prefixes(job)
    over = [] if job == PUBLISH_JOB else [CT.latest_key(job)]
    cfg = {"remote": {"realtime_prefix": pre[0], "status_prefix": pre[0], "overwritable_keys": over,
                      "bucket_env": "R2_BUCKET"}}
    st = C.open_store(spec, cfg)
    st.allowed = pre
    return st


def smoke_ok_key(code_run_id: str | None = None) -> str:
    return CT.run_prefix(SMOKE_JOB, code_run_id or run_id_for(SMOKE_JOB)) + "SMOKE_OK.json"


def smoke_ok(store) -> tuple[bool, dict]:
    from src.models import h6_replay as HR
    rid = run_id_for(SMOKE_JOB)
    k = smoke_ok_key(rid)
    if k not in store.list(k):
        return False, {"smoke_run_id": rid, "reason": f"{k} missing"}
    d = json.loads(store.get(k))
    need = {"verify_ok": True, "drill_ok": True, "invariants_ok": True, "code_sha": HR.code_sha()}
    bad = {kk: d.get(kk) for kk, v in need.items() if d.get(kk) != v}
    return not bad, {"smoke_run_id": rid, "mismatch": bad}


def pkg_ready_key(run_id: str) -> str:
    return CT.run_prefix(FULL_JOB, run_id) + "PKG_READY.json"


def pkg_approved_key(run_id: str) -> str:
    return CT.run_prefix(FULL_JOB, run_id) + "PKG_APPROVED.json"


def verify_store(store, job: str, run_id: str) -> dict:
    from src.models import p4h_job as PJ
    return PJ.verify_store(store, job, run_id)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True, choices=JOBS)
    ap.add_argument("--part", default="1/1")
    ap.add_argument("--store", default="r2", help="r2 (default) or local:<dir> (tests)")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--h6-run", default=None, help="h6_publish: the h6 run to publish (default: h6 run of this code)")
    ap.add_argument("--max-minutes", type=float, default=320.0)
    ap.add_argument("--wait-minutes", type=float, default=150.0)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--race-drill", action="store_true", help="h6_smoke only: single-writer drill on gate src")
    a = ap.parse_args(argv)
    if a.job == PUBLISH_JOB:
        return run_publish(a)
    return run(a, time.time())


def _merge(res: dict, r2: dict) -> None:
    for k, v in r2.items():
        if isinstance(v, list):
            res[k] += v
        else:
            res[k].update(v)


def run(a, t_start: float) -> int:
    from src.models import h6_replay as HR
    from src.models import p4h_model as PM
    job = a.job
    smoke = job == SMOKE_JOB
    if a.race_drill and not smoke:
        C.log("refused", job=job, reason="--race-drill applies to h6_smoke only")
        return 2
    cfg = PM.load_cfg(smoke=False)              # full configuration (hashes D214 / D189 / D244 / D253 checked)
    i, n = CT.parse_part(a.part)
    units = HR.units(smoke)
    mine = HR.part_units(units, i, n, smoke)
    gates = {u.id: u for u in units if u.kind == "gate"}
    run_id = a.run_id or run_id_for(job)
    store = open_job_store(a.store, job)
    done = CT.done_units(store, job, run_id)
    est = HR.plan_estimate(smoke, units, n)
    rec = HR.choose_parts(smoke, units)
    C.log("plan", job=job, run_id=run_id, part=f"{i}/{n}", units_total=len(units), units_in_part=len(mine),
          done=len(done), package=HR.PACKAGE, schema=HR.SCHEMA, code_sha=HR.code_sha()[:16],
          todo=[u.id for u in mine + list(gates.values()) if u.id not in done], note=HR.NOT_FLOOD)
    C.log("estimate", parts=n, part_minutes=est["part_minutes"], runner_minutes=est["runner_minutes"],
          max_part_minutes=est["max_part_minutes"], proposed_parts=rec["parts"],
          proposed_part_minutes=rec["part_minutes"], rule=est["rule"])
    if est["max_part_minutes"] > HR.PART_HARD_MIN:
        C.log("refused", job=job, reason=f"slowest part estimated at {est['max_part_minutes']} min > hard limit")
        return 2
    try:
        HR.check_static(cfg)
        HR.check_sources(store, cfg)
    except RuntimeError as e:
        C.log("refused", job=job, reason=str(e))
        return 2
    if not smoke:
        sok, swhy = smoke_ok(store)
        C.log("smoke_check", ok=sok, **swhy)
        if not sok:
            C.log("refused", job=job, reason="no passing h6_smoke run of the same code (SMOKE_OK.json)", detail=swhy)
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
    run_u = lambda u: HR.run_unit(u, ctx)              # noqa: E731
    phases = [([gates["src"]] + mine, False), ([gates["pkg"]], True)]
    res = {"won": [], "skipped": [], "lost": [], "yielded": [], "mismatch": [], "metrics": {}}
    for allowed, short in phases:
        a2 = copy.copy(a)
        if short:
            a2.wait_minutes = min(a.wait_minutes, float(rc["close_gate_wait_minutes"]))
        _merge(res, CT.drive(a2, t_start, store, job, run_id, allowed, run_u, mirror, commit=commit))
    pre = CT.run_prefix(job, run_id)
    if "pkg" in res["won"]:                            # single writer: only the winner of pkg
        m = res["metrics"].get("pkg") or {}
        ready = {"job": job, "run_id": run_id, "package": HR.PACKAGE, "schema": HR.SCHEMA,
                 "manifest_key": CT.file_key(job, run_id, f"{HR.STAGING}/_manifest.json"),
                 "manifest_sha256": m.get("manifest_sha256"), "rows": m.get("rows"), "partitions": m.get("partitions"),
                 "code_sha": HR.code_sha(), "smoke": smoke,
                 "next": "hub review; h6_publish needs PKG_APPROVED.json (user approval in chat) next to this file",
                 "note": HR.NOT_FLOOD}
        store.put_json(pre + "summary.json", {"job": job, "run_id": run_id, "stage": TITLE[job], "metrics": m,
                                              "note": HR.NOT_FLOOD})
        store.put_json(pre + "PKG_READY.json", ready)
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
        ok_obj = {"job": job, "run_id": run_id, "code_sha": HR.code_sha(), "verify_ok": v["ok"],
                  "verify": {k: (len(x) if isinstance(x, list) else x) for k, x in v.items()},
                  "drill_ok": True, "invariants_ok": "pkg" in done,
                  "note": "the h6 job of the same code requires this file"}
        res["verify"] = v
        if v["ok"]:
            try:
                store.put_json(pre + "SMOKE_OK.json", ok_obj)
            except C.ObjectConflict:
                C.log("smoke_ok_exists", key=pre + "SMOKE_OK.json")
        C.log("smoke_ok", written=v["ok"], verify_ok=v["ok"])
    lines = [f"part {i}/{n}; package {HR.PACKAGE} ({HR.SCHEMA}); estimate {est['part_minutes']} min", HR.NOT_FLOOD,
             *CT._race_lines(res)]
    md = CT.step_summary(job, run_id, res["won"], len(missing), res["metrics"] or None, lines)
    CT.write_step_summary(job, md.replace("cloud_train", "h6_job"))
    C.log("end", job=job, run_id=run_id, part=f"{i}/{n}", finished_now=len(res["won"]), missing=len(missing),
          pkg_ready="pkg" in done, yielded=len(res["yielded"]), lost=len(res["lost"]),
          output_mismatch=len(res["mismatch"]), race_drill=res.get("drill"), store=store.stats(),
          minutes=round((time.time() - t_start) / 60, 1))
    return CT._exit_code(res)


# ============================================================================ h6_publish
def check_publish(store, h6_run: str) -> tuple[dict, list[str], dict]:
    """Refuse unless PKG_READY.json AND PKG_APPROVED.json exist for the h6 run, the approval names that run, this
    package and the sha256 of PKG_READY.json, and every staged file has its manifest sha256. Reads only."""
    from src.models import h6_replay as HR
    rk, ak = pkg_ready_key(h6_run), pkg_approved_key(h6_run)
    for k in (rk, ak):
        if k not in store.list(k):
            raise RuntimeError(f"h6_publish refuses: {k} missing")
    rb = store.get(rk)
    ready, appr = json.loads(rb), json.loads(store.get(ak))
    want = {"run_id": h6_run, "package": HR.PACKAGE, "approved": True,
            "pkg_ready_sha256": hashlib.sha256(rb).hexdigest()}
    bad = {k: appr.get(k) for k, v in want.items() if appr.get(k) != v}
    if bad or ready.get("run_id") != h6_run or ready.get("package") != HR.PACKAGE or ready.get("smoke"):
        raise RuntimeError(f"h6_publish refuses: PKG_APPROVED.json / PKG_READY.json do not match ({bad})")
    stage = CT.file_key(FULL_JOB, h6_run, HR.STAGING) + "/"
    mk = stage + "_manifest.json"
    mb = store.get(mk)
    if hashlib.sha256(mb).hexdigest() != ready.get("manifest_sha256"):
        raise RuntimeError("h6_publish refuses: _manifest.json differs from PKG_READY.json")
    man = json.loads(mb)
    want_files = {**{k: v["sha256"] for k, v in man["files"].items()}, **man["side_files"]}
    ls = store.list(stage)
    probs = []
    for rel, sha in sorted(want_files.items()):
        k = stage + rel
        if k not in ls:
            probs.append(f"{k} missing")
        elif hashlib.sha256(store.get(k)).hexdigest() != sha:
            probs.append(f"{k} sha256 differs from the manifest")
    if probs:
        raise RuntimeError(f"h6_publish refuses ({len(probs)}): {probs[:5]}")
    return man, sorted(want_files) + ["_manifest.json"], {**want_files, "_manifest.json": ready["manifest_sha256"]}


def publish(store, h6_run: str) -> dict:
    """Copy the staged package to the serving prefix put-if-absent (identical bytes = ok, other bytes = error), then
    download every object back and compare sha256."""
    from src.models import h6_replay as HR
    man, rels, shas = check_publish(store, h6_run)
    stage = CT.file_key(FULL_JOB, h6_run, HR.STAGING) + "/"
    res = {"uploaded": [], "identical": [], "verified": [], "mismatch": []}
    for rel in rels:
        b = store.get(stage + rel)
        if hashlib.sha256(b).hexdigest() != shas[rel]:
            raise RuntimeError(f"{rel}: changed between check and copy (STOP)")
        st = store.put(SERVING_PREFIX + rel, b)
        res["uploaded" if st == "uploaded" else "identical"].append(rel)
    for rel in rels:
        ok = hashlib.sha256(store.get(SERVING_PREFIX + rel)).hexdigest() == shas[rel]
        (res["verified"] if ok else res["mismatch"]).append(rel)
    rec = {"package": HR.PACKAGE, "h6_run": h6_run, "files": len(rels), "uploaded": len(res["uploaded"]),
           "identical": len(res["identical"]), "verified": len(res["verified"]), "mismatch": res["mismatch"],
           "manifest_sha256": shas["_manifest.json"], "published_utc": C.iso(C.utcnow()), "note": HR.NOT_FLOOD}
    if not res["mismatch"]:
        try:
            store.put_json(SERVING_PREFIX + "_publish_check.json", rec)
        except C.ObjectConflict:
            C.log("publish_check_exists", key=SERVING_PREFIX + "_publish_check.json")
    return rec


def run_publish(a) -> int:
    if a.race_drill or a.part != "1/1":
        C.log("refused", job=PUBLISH_JOB, reason="h6_publish runs as part 1/1 without --race-drill")
        return 2
    h6_run = a.h6_run or run_id_for(FULL_JOB)
    store = open_job_store(a.store, PUBLISH_JOB)
    C.log("plan", job=PUBLISH_JOB, run_id=a.run_id or run_id_for(PUBLISH_JOB), h6_run=h6_run, target=SERVING_PREFIX)
    try:
        if a.plan:
            check_publish(store, h6_run)
            return 0
        rec = publish(store, h6_run)
    except RuntimeError as e:
        C.log("refused", job=PUBLISH_JOB, reason=str(e))
        return 2
    md = (f"### `h6_publish` -> `{SERVING_PREFIX}`\n\nh6 run `{h6_run}`: {rec['files']} files, uploaded "
          f"{rec['uploaded']}, identical {rec['identical']}, verified {rec['verified']}, mismatch "
          f"{len(rec['mismatch'])}\n")
    CT.write_step_summary(PUBLISH_JOB, md)
    C.log("end", job=PUBLISH_JOB, **{k: v for k, v in rec.items() if k != "note"}, store=store.stats())
    return 0 if not rec["mismatch"] else 3


if __name__ == "__main__":
    raise SystemExit(C.cli(main))
