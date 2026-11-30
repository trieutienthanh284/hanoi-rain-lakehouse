"""P4H H2 — cloud jobs `himawari_smoke` and `himawari_backfill` (GitHub Actions; TASK_P4H_HIMAWARI.md H2).

  python -m src.models.himawari_job --job himawari_smoke                       # 2 days + preflight, part 1/1 only
  python -m src.models.himawari_job --job himawari_backfill --part 3/8         # after the smoke is green AND reviewed
  python -m src.models.himawari_job --job himawari_backfill --plan             # units of this part, nothing written

Separate entry point (DECISIONS D246-a): src/models/cloud_train.py is not changed, so the run ids of the closed
P4FG jobs stay as they are; the helpers (markers, claims, commit, parts lock, step summary) are imported from it.

Units (keyed by the Silver id sid, H2b / D247, so a new sid never meets an old marker or claim): one per UTC day
(`day-YYYY-MM-DD-sid<sid>`), the smoke also `preflight-sid<sid>` (header layout + ISatSS vs FLDK cross-check) before
its days, and `final-sid<sid>` (latency rule over ALL used objects, timing summary, dq overview) once every day has its
marker. Per day: a claim (cloud_train.take_claim) -> process_day (src/ingestion/himawari_backfill.py) -> run file
reports/p4h_cloud/<job>/days/<day>.json -> marker. Re-running resumes: days with a marker are skipped, a day whose lake
dq.json exists (same sid) is adopted without downloads.

R2 writes (CLAUDE.md §8 "P4H H2 code"; hub decision H2b, D247):
  himawari_smoke     ONLY lake/v1/runs/himawari_smoke/ (its Silver / Bronze copies live below
                     lake/v1/runs/himawari_smoke/<run_id>/lake/...; never the official prefixes)
  himawari_backfill  lake/v1/runs/himawari_backfill/ + lake/v1/silver/himawari/sid=<sid>/ + lake/v1/bronze/himawari9/sid=<sid>/
put-if-absent (only lake/v1/runs/<job>/latest.json is overwritable). Source: anonymous HTTPS GET / list on
noaa-himawari9.s3.amazonaws.com only.
Stops (exit codes): 2 refused, 4 STOP_HTTP (5 consecutive HTTP errors), 5 STOP_LATENCY, 6 STOP_LAYOUT /
STOP_CROSSCHECK, 7 STOP_DAYCONFLICT.
"""
from __future__ import annotations

import argparse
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

JOBS = ("himawari_smoke", "himawari_backfill")
PREFIXES = ("lake/v1/bronze/himawari9/", "lake/v1/silver/himawari/")     # himawari_backfill only (D247)
CODE_FILES = ["src/models/himawari_job.py", "src/models/p4h.py", "src/ingestion/himawari_backfill.py",
              "src/ingestion/himawari_isatss.py", "src/ingestion/himawari_s3.py", "src/ingestion/himawari_hsd.py",
              "configs/model_p4h.yaml"]
OUT_REL = "reports/p4h_cloud"
TITLE = {"himawari_smoke": "Himawari smoke (preflight + 2 days; TASK P4H H2)",
         "himawari_backfill": "Himawari backfill (2024-05..10, 2025-05..10; TASK P4H H2)"}
EXIT = {"refused": 2, "http": 4, "latency": 5, "layout": 6, "crosscheck": 6, "dayconflict": 7}


def sid() -> str:
    from src.ingestion import himawari_backfill as HB
    return HB.silver_id()


def unit_id(name: str, s: str) -> str:
    return f"{name}-sid{s}"


def run_id_for(job: str) -> str:
    h = hashlib.sha256(job.encode())
    h.update(sid().encode())
    for f in CODE_FILES:
        h.update((ROOT / f).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def allowed_prefixes(job: str) -> tuple[str, ...]:
    """himawari_smoke: its run prefix only; himawari_backfill: its run prefix + the official Silver / Bronze."""
    if job not in JOBS:
        raise ValueError(job)
    return (f"{CT.RUNS}{job}/",) + (PREFIXES if job == "himawari_backfill" else ())


def open_job_store(spec: str, job: str):
    """Writes exactly allowed_prefixes(job); reads anywhere."""
    pre = allowed_prefixes(job)
    cfg = {"remote": {"realtime_prefix": pre[0], "status_prefix": pre[-1],
                      "overwritable_keys": [CT.latest_key(job)], "bucket_env": "R2_BUCKET"}}
    st = C.open_store(spec, cfg)
    st.allowed = pre
    return st


def layout_for(job: str, run_id: str, s: str) -> dict:
    from src.ingestion import himawari_backfill as HB
    if job == "himawari_backfill":
        return HB.official_layout(s)
    return HB.smoke_layout(CT.run_prefix(job, run_id), s)


def days_of(job: str) -> list[str]:
    from src.ingestion import himawari_backfill as HB
    return list(HB.SMOKE_DAYS) if job == "himawari_smoke" else HB.backfill_days()


def part_days(days: list[str], i: int, n: int) -> list[str]:
    lo, hi = (len(days) * (i - 1)) // n, (len(days) * i) // n
    return days[lo:hi]


def _write(rel: str, obj) -> str:
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=1, default=str, sort_keys=True), encoding="utf-8")
    return rel


def stop_file(store, job: str, run_id: str, name: str, obj: dict) -> str:
    """STOP files are deterministic (no wall-clock), so a re-run that hits the same stop finds identical bytes."""
    key = CT.run_prefix(job, run_id) + name
    try:
        store.put(key, json.dumps(obj, indent=1, sort_keys=True, default=str).encode())
    except C.ObjectConflict:
        C.log("stop_file_exists_other_bytes", key=key)
    return key


def smoke_ok(store) -> tuple[bool, dict]:
    """The backfill starts only after a smoke run of the same sid passed (layout, cross-check, latency)."""
    lk = CT.latest_key("himawari_smoke")
    if lk not in store.list(lk):
        return False, {"reason": "no himawari_smoke run (latest.json missing)"}
    rid = json.loads(store.get(lk))["run_id"]
    dk = CT.run_prefix("himawari_smoke", rid) + "done.json"
    if dk not in store.list(dk):
        return False, {"reason": f"smoke run {rid} has no done.json"}
    d = json.loads(store.get(dk))
    need = {"layout_pass": True, "crosscheck_pass": True, "latency_pass": True,
            "sid": sid()}
    bad = {k: d.get(k) for k, v in need.items() if d.get(k) != v}
    return not bad, {"smoke_run_id": rid, "mismatch": bad}


def day_metrics(rec: dict) -> dict:
    dq = rec["dq"]
    lat = dq["latency_min_used_objects"]
    return {"status": dq["status"], "scans_usable": dq["scans_usable"], "rows": dq["rows"], "adopted": rec["adopted"],
            "lat_n": lat["n"], "lat_max": lat["max"], "lat_n_gt20": lat["n_gt20"], "seconds": rec["seconds"],
            "requests": rec["timing"]["requests"], "http_errors": len(rec["timing"]["errors"])}


def run_final(store, job: str, run_id: str, days: list[str], extra: dict) -> tuple[list[str], dict, bool]:
    from src.ingestion import himawari_backfill as HB
    recs = []
    for d in days:
        key = CT.file_key(job, run_id, f"{OUT_REL}/{job}/days/{d}.json")
        recs.append(json.loads(store.get(key)))
    lat = [x for r in recs for x in r["latencies"]]
    lv = HB.latency_verdict(lat)
    active = sum(not HB.is_outage_day(d) for d in HB.backfill_days())
    tim = HB.timing_summary(recs, active)
    overview = [{"day": r["day"], **{k: r["dq"].get(k) for k in ("status", "scans_listed", "scans_usable",
                                                                  "missing_hhmm", "rows", "nan_count_b13",
                                                                  "nan_count_b08")},
                 "adopted": r["adopted"], "seconds": r["seconds"]} for r in recs]
    so = {}
    for r in recs:
        for ch, v in (r["dq"].get("scale_offset_seen") or {}).items():
            so.setdefault(ch, set()).update(map(tuple, v))
    summ = {"job": job, "run_id": run_id, "days": len(days), "latency": lv, "timing": tim,
            "scale_offset_seen": {k: sorted(map(list, v)) for k, v in so.items()},
            "scans_usable_total": sum(r["dq"]["scans_usable"] for r in recs),
            "outage_days": sum(r["dq"]["status"] == "himawari_outage" for r in recs), **extra}
    rels = [_write(f"{OUT_REL}/{job}/final/latency.json", lv), _write(f"{OUT_REL}/{job}/final/timing.json", tim),
            _write(f"{OUT_REL}/{job}/final/dq_overview.json", overview),
            _write(f"{OUT_REL}/{job}/final/summary.json", summ)]
    return rels, summ, lv["pass"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True, choices=JOBS)
    ap.add_argument("--part", default="1/1")
    ap.add_argument("--store", default="r2", help="r2 (default) or local:<dir> (tests)")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--max-minutes", type=float, default=300.0, help="stop starting new days after this time")
    ap.add_argument("--plan", action="store_true")
    a = ap.parse_args(argv)
    return run(a)


def run(a, client=None) -> int:
    from src.ingestion import himawari_backfill as HB
    from src.ingestion import himawari_isatss as I
    from src.ingestion import himawari_s3 as S
    from src.models import p4h as P4H
    t_start = time.time()
    cfg = P4H.load_cfg()                                        # pre-registration guard (D244): RuntimeError if changed
    jc = cfg.get("himawari_job") or {}
    job = a.job
    i, n = CT.parse_part(a.part)
    if job == "himawari_smoke" and (i, n) != (1, 1):
        C.log("refused", job=job, reason="himawari_smoke runs as part 1/1")
        return EXIT["refused"]
    run_id = a.run_id or run_id_for(job)
    s = sid()
    store = open_job_store(a.store, job)
    layout = layout_for(job, run_id, s)
    U = {"preflight": unit_id("preflight", s), "final": unit_id("final", s)}
    if job == "himawari_backfill":
        ok, why = smoke_ok(store)
        if not ok:
            C.log("refused", job=job, reason="no passed himawari_smoke run of the current Silver code", detail=why)
            return EXIT["refused"]
    days = days_of(job)
    mine = part_days(days, i, n)
    done = CT.done_units(store, job, run_id)
    todo = [d for d in mine if unit_id(f"day-{d}", s) not in done]
    C.log("plan", job=job, run_id=run_id, part=f"{i}/{n}", days_in_part=len(mine), todo=len(todo),
          first=mine[0] if mine else None, last=mine[-1] if mine else None, final_done=U["final"] in done,
          sid=s, silver=layout["silver"], bronze=layout["bronze"], keep_days=len(HB.KEEP_DAYS))
    if a.plan:
        return 0
    same_n, n0 = CT.parts_lock(store, job, run_id, n)
    if not same_n:
        C.log("refused", job=job, reason=f"run {run_id} was started with {n0} parts; use --part i/{n0}")
        return EXIT["refused"]
    store.put_json(CT.latest_key(job), {"job": job, "run_id": run_id, "updated_utc": C.iso(C.utcnow()),
                                        "context": C.run_context()}, overwrite=True)
    mirror = ROOT / "cloud_out" / job / run_id
    me = CT.attempt_id(f"p{i}of{n}")
    client = client or S.Client(min_interval_s=float(jc.get("min_interval_s", 0.05)))
    pixels, prec = HB.silver_pixels(store)
    C.log("pixels", **prec)
    stale = float(jc.get("claim_stale_minutes", 120))
    state: dict = {}
    finished: list[str] = []
    extra: dict = {"pixels": prec, "silver_code_sha": I.silver_code_sha(), "sid": s, "layout": layout}

    def summary(lines: list[str]) -> None:
        CT.write_step_summary(job, CT.step_summary(job, run_id, finished, 0, None, lines).replace(
            "cloud_train", "himawari_job"))

    if job == "himawari_smoke" and U["preflight"] not in done:
        g = CT.take_claim(store, job, run_id, U["preflight"], me, stale)
        if g is not None:
            try:
                pf = HB.preflight(client, pixels)
            except S.HttpStop as e:
                stop_file(store, job, run_id, f"STOP_HTTP-{me}.json", {"unit": "preflight", "detail": str(e)})
                summary(["STOP_HTTP during preflight"])
                return EXIT["http"]
            rel = _write(f"{OUT_REL}/{job}/preflight.json", pf)
            if not pf["layout_pass"]:
                stop_file(store, job, run_id, "STOP_LAYOUT.json", {k: pf[k] for k in ("scans", "layout_expected")})
                summary(["STOP_LAYOUT: tile header offsets differ from the H0b layout"])
                return EXIT["layout"]
            if not pf["crosscheck_pass"]:
                stop_file(store, job, run_id, "STOP_CROSSCHECK.json", pf["crosscheck"])
                summary([f"STOP_CROSSCHECK: {json.dumps(pf['crosscheck'])}"])
                return EXIT["crosscheck"]
            CT.commit_unit(store, job, run_id, CT.Unit(U["preflight"], "preflight"), [rel],
                           {"crosscheck": pf["crosscheck"], "layout_pass": True}, mirror)
            finished.append("preflight")
    for d in todo:
        if (time.time() - t_start) / 60 > a.max_minutes:
            C.log("time_budget_reached", remaining=len(todo) - len(finished), hint="dispatch the same part again")
            break
        uid = unit_id(f"day-{d}", s)
        if CT.take_claim(store, job, run_id, uid, me, stale) is None:
            C.log("claimed_elsewhere", unit=uid)
            continue
        try:
            rec = HB.process_day(d, client, store, pixels, state, layout)
        except S.HttpStop as e:
            stop_file(store, job, run_id, f"STOP_HTTP-{me}.json", {"unit": uid, "detail": str(e)})
            summary([f"STOP_HTTP on {d}: 5 consecutive HTTP errors"])
            return EXIT["http"]
        except I.LayoutError as e:
            stop_file(store, job, run_id, "STOP_LAYOUT.json", {"unit": uid, "detail": str(e)})
            summary([f"STOP_LAYOUT on {d}: {e}"])
            return EXIT["layout"]
        except S.HttpError as e:                                  # day folder listing failed after its retry
            C.log("day_http_error", unit=uid, detail=str(e)[:200], hint="no marker: a later dispatch redoes the day")
            continue
        except HB.DayConflict as e:
            stop_file(store, job, run_id, f"STOP_DAYCONFLICT-{d}.json", {"unit": uid, "detail": str(e)})
            summary([f"STOP_DAYCONFLICT on {d}"])
            return EXIT["dayconflict"]
        rel = _write(f"{OUT_REL}/{job}/days/{d}.json", rec)
        c = CT.commit_unit(store, job, run_id, CT.Unit(uid, "day"), [rel], day_metrics(rec), mirror)
        finished.append(uid)
        C.log("day_done", unit=uid, state=c["state"], **day_metrics(rec))
    if state.get("offsets_first_scan"):
        extra["offsets_first_scan"] = state["offsets_first_scan"]
    done = CT.done_units(store, job, run_id)
    need = [unit_id(f"day-{d}", s) for d in days] + ([U["preflight"]] if job == "himawari_smoke" else [])
    missing = [u for u in need if u not in done]
    lines = [f"part {i}/{n}: {len(finished)} units finished now; {len(missing)} units of the run still missing"]
    code = 0
    if not missing and U["final"] not in done and CT.take_claim(store, job, run_id, U["final"], me, stale) is not None:
        if job == "himawari_smoke":
            pk = CT.marker_key(job, run_id, U["preflight"])
            extra["preflight"] = json.loads(store.get(pk))["metrics"]
        rels, summ, lat_ok = run_final(store, job, run_id, days, extra)
        CT.commit_unit(store, job, run_id, CT.Unit(U["final"], "final"), rels,
                       {"latency_pass": lat_ok, "latency": summ["latency"]}, mirror)
        pre = CT.run_prefix(job, run_id)
        store.put_json(pre + "summary.json", summ | {"finished_utc": C.iso(C.utcnow())})
        if lat_ok:
            dn = {"job": job, "run_id": run_id, "latency_pass": True, "sid": s, "silver_code_sha": I.silver_code_sha(),
                  "finished_utc": C.iso(C.utcnow())}
            if job == "himawari_smoke":
                dn |= {"layout_pass": True, "crosscheck_pass": bool(extra["preflight"]["crosscheck"]["pass"]),
                       "best_shift_dr_dc": extra["preflight"]["crosscheck"]["best_shift_dr_dc"]}
            store.put_json(pre + "done.json", dn)
        else:
            stop_file(store, job, run_id, "STOP_LATENCY.json", summ["latency"])
        lines += [f"latency: {json.dumps(summ['latency'])}", f"timing: {json.dumps(summ['timing'])}"]
        finished.append("final")
    stop_lat = CT.run_prefix(job, run_id) + "STOP_LATENCY.json"
    if stop_lat in store.list(stop_lat):
        lines.append("STOP_LATENCY.json present: Gold must not be built (stop and ask)")
        code = EXIT["latency"]
    summary(lines)
    C.log("end", job=job, run_id=run_id, finished_now=len(finished), missing=len(missing), store=store.stats(),
          http_requests=client.log.get("requests") if hasattr(client, "log") else None,
          minutes=round((time.time() - t_start) / 60, 1), exit=code)
    return code


if __name__ == "__main__":
    raise SystemExit(C.cli(main))
