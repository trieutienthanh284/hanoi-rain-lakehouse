"""P4H H2 — Himawari-9 ISatSS backfill, one UTC day at a time (used by src/models/himawari_job.py).

Versioned layout (H2b, DECISIONS D247): every official path carries the Silver id `sid` (see silver_id()):
  lake/v1/bronze/himawari9/sid=<sid>/crops/date=D/crops.npz          only for KEEP_DAYS (raw int16 crops, both bands)
  lake/v1/bronze/himawari9/sid=<sid>/manifest/date=D/manifest.parquet every listed object: key, size, ETag, LastModified,
                                                                       sha256
  lake/v1/silver/himawari/sid=<sid>/date=D/part.parquet               per usable scan x 224 pixels: 19 statistics + counts
  lake/v1/silver/himawari/sid=<sid>/date=D/dq.json                    written LAST (the lake commit of the day)
Only the job himawari_backfill writes these official prefixes (official_layout). The job himawari_smoke writes the same
objects ONLY below its own run prefix, lake/v1/runs/himawari_smoke/<run_id>/lake/{silver,bronze}/... (smoke_layout); the
backfill recomputes the smoke days like any other day. All R2 writes are put-if-absent (identical bytes accepted, other
bytes = ObjectConflict, never overwritten). A day whose dq.json exists under the same sid is adopted (no download); a dq
of other Silver code under the same sid (cannot happen unless the sid rule is bypassed) -> DayConflict.
Outage (configs/model_p4h.yaml pre_registered.outage, D241-2): UTC days >= 2025-10-12 -> dq status himawari_outage
(one listing of the day folder, no download, no Silver); on 2025-10-11 scans from 15:30 UTC on count as outage.
"""
from __future__ import annotations

import io
import json
import time
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd

from src.ingestion import himawari_isatss as I
from src.ingestion import himawari_s3 as S

SILVER_PREFIX = "lake/v1/silver/himawari/"
BRONZE_PREFIX = "lake/v1/bronze/himawari9/"
SILVER_SCHEMA_VERSION = "him-silver-v1"      # bump when the Silver / manifest / crops layout or columns change
# ingestion code that determines the bytes of the official objects (sorted; the HSD module is used by the smoke
# cross-check only and does not enter the sid)
SID_CODE = sorted(["src/ingestion/himawari_backfill.py", "src/ingestion/himawari_isatss.py",
                   "src/ingestion/himawari_s3.py"])
SCANS_EXPECTED = 142                        # 144 ten-minute slots minus the daily 0240 / 1440 house-keeping gaps (H0b)
HHMM_GRID = [f"{h:02d}{m:02d}" for h in range(24) for m in range(0, 60, 10)]
OUTAGE_FIRST_DAY = date(2025, 10, 12)       # pre_registered.outage.period[0]
OUTAGE_START = datetime(2025, 10, 11, 15, 30, tzinfo=timezone.utc)   # last scan before the outage: 15:20 (H0/H0b)
MONTHS = [(2024, m) for m in range(5, 11)] + [(2025, m) for m in range(5, 11)]   # pre_registered.data.months
SMOKE_DAYS = ("2024-07-15", "2025-09-30")   # user 2026-11-30 (DECISIONS D245)
# REPLAY event days (local days, Asia/Ho_Chi_Minh): configs/model_p4fg.yaml:111-113 (yagi, wet_test_day, matmo) and the
# wettest3 days computed by src/models/p4fg_replay.py:174 wettest_days, recorded in
# reports/p4fg_final/cloud/d1c94335a7fd/files/reports/p4fg_final/replay/wettest3/event.json (REPORT_P4FG S6:
# 2025-08-26, 2025-09-29, 2025-06-21). A local day starts at 17:00 UTC of the previous UTC day, so the UTC day before
# each event's first day is kept as well (DECISIONS D245-c).
EVENT_DAYS = ("2024-09-06", "2024-09-07", "2024-09-08", "2025-06-21", "2025-08-26", "2025-09-29", "2025-09-30",
              "2025-10-06", "2025-10-07")
EVENT_PREV_UTC_DAYS = ("2024-09-05", "2025-06-20", "2025-08-25", "2025-09-28", "2025-10-05")
KEEP_DAYS = tuple(sorted(set(SMOKE_DAYS) | set(EVENT_DAYS) | set(EVENT_PREV_UTC_DAYS)))
PIXELS_DAY = "2024-05-01"
PIXELS_KEY = f"lake/v1/data/silver/met/imerg_final/date={PIXELS_DAY}/part.parquet"
# H1 sets (reports/p4h/h1_pixels.json): sha256(",".join(sorted ids))[:16]
H1_SHA = {"city": "61afa2079379324d", "ring": "245272b74a3bcb8d", "union": "efb7fe3b5dfefcf8"}
RING_MARGIN_PX = 7                          # largest_margin_for(city, 150) = 7 (H1, configs/model_v2.yaml pixels.ring)


class DayConflict(RuntimeError):
    pass


def backfill_days() -> list[str]:
    out = []
    for y, m in MONTHS:
        d = date(y, m, 1)
        while d.month == m:
            out.append(d.isoformat())
            d += timedelta(days=1)
    return out


def silver_id() -> str:
    """sid = first 12 hex of sha256 over {pre-registration hash, Silver schema version} (json, sort_keys) followed by the
    sorted ingestion code files (CRLF -> LF). Same pattern as gold_id / nwp_id / conv_id (src/models/p4d.py:121-127,
    src/models/p4e.py:199-205, src/models/p4fg.py:156-162): a code change gives a new sid, so new objects never
    collide with objects of an older sid (put-if-absent per sid)."""
    import hashlib
    from src.models import p4h as P4H
    h = hashlib.sha256(json.dumps({"prereg": P4H.PREREG_SHA_P4H, "schema": SILVER_SCHEMA_VERSION},
                                  sort_keys=True).encode())
    for f in SID_CODE:
        h.update((P4H.ROOT / f).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def official_layout(sid: str) -> dict:
    """The official prefixes (job himawari_backfill only)."""
    return {"silver": f"{SILVER_PREFIX}sid={sid}/", "bronze": f"{BRONZE_PREFIX}sid={sid}/", "sid": sid}


def smoke_layout(run_prefix: str, sid: str) -> dict:
    """The smoke writes the same objects below its own run prefix (never the official prefixes)."""
    return {"silver": f"{run_prefix}lake/silver/himawari/sid={sid}/",
            "bronze": f"{run_prefix}lake/bronze/himawari9/sid={sid}/", "sid": sid}


def keys(day: str, layout: dict) -> dict:
    s, b = layout["silver"], layout["bronze"]
    return {"crops": f"{b}crops/date={day}/crops.npz", "manifest": f"{b}manifest/date={day}/manifest.parquet",
            "silver": f"{s}date={day}/part.parquet", "dq": f"{s}date={day}/dq.json"}


def ids_sha(a) -> str:
    import hashlib
    return hashlib.sha256(",".join(map(str, sorted(int(x) for x in a))).encode()).hexdigest()[:16]


def silver_pixels(store) -> tuple[np.ndarray, dict]:
    """224 = 47 city + 177 training ring. City = is_city_pixel of the IMERG Final Silver (D05; same rule as
    src/models/p4d.py:298-309 pixel_sets); ring = src/gold/build_table_v2.py:87-89 ring_candidates(city, 7) (the H1
    code path, reports/p4h/h1_pixels.py). Checked against the H1 sets by hash."""
    from src.gold import build_table_v2 as BT2
    if PIXELS_KEY not in store.list(PIXELS_KEY):
        raise RuntimeError(f"{PIXELS_KEY} missing: cannot read the city pixels")
    t = pd.read_parquet(io.BytesIO(store.get(PIXELS_KEY)), columns=["pixel_id", "is_city_pixel"])
    t = t.drop_duplicates("pixel_id")
    city = np.sort(t.loc[t["is_city_pixel"].astype(bool), "pixel_id"].to_numpy("int64"))
    ring = np.sort(np.asarray(BT2.ring_candidates(city, RING_MARGIN_PX), "int64"))
    union = np.union1d(city, ring)
    rec = {"city": len(city), "ring": len(ring), "union": len(union), "from": PIXELS_KEY,
           "sha": {"city": ids_sha(city), "ring": ids_sha(ring), "union": ids_sha(union)}}
    if rec["sha"] != H1_SHA or (len(city), len(ring), len(union)) != (47, 177, 224):
        raise RuntimeError(f"Silver pixel sets differ from H1 (reports/p4h/h1_pixels.json): {rec}")
    return union, rec


def _put(store, key: str, data: bytes) -> str:
    return store.put(key, data)


def adopt_day(store, day: str, layout: dict) -> dict | None:
    k = keys(day, layout)
    if k["dq"] not in store.list(k["dq"]):
        return None
    dq = json.loads(store.get(k["dq"]))
    if dq.get("silver_code_sha") != I.silver_code_sha():
        raise DayConflict(f"{k['dq']} was written by silver code {dq.get('silver_code_sha')} != "
                          f"{I.silver_code_sha()}: never overwritten; stop and ask")
    lat: list[float] = []
    if k["manifest"] in store.list(k["manifest"]):
        m = pd.read_parquet(io.BytesIO(store.get(k["manifest"])), columns=["latency_min", "used"])
        lat = m.loc[m["used"], "latency_min"].astype(float).tolist()
    return {"dq": dq, "latencies": lat}


def is_outage_day(day: str) -> bool:
    return date.fromisoformat(day) >= OUTAGE_FIRST_DAY


def process_day(day: str, client: S.Client, store, pixels: np.ndarray, state: dict, layout: dict,
                keep_days=KEEP_DAYS) -> dict:
    """One UTC day -> lake objects; returns the day record (dq + latencies + timing) for the run files."""
    t0 = time.time()
    client.log = {"get": [], "list": [], "errors": [], "retries": 0, "requests": 0}
    k = keys(day, layout)
    ad = adopt_day(store, day, layout)
    if ad is not None:
        return {"day": day, "adopted": True, "dq": ad["dq"], "latencies": ad["latencies"], "timing": client.log,
                "seconds": round(time.time() - t0, 2), "writes": {}}
    if is_outage_day(day):
        folders = S.scan_folders(client, day)
        dq = I.dq_record(day, SCANS_EXPECTED, folders, [], list(HHMM_GRID), pd.DataFrame(), [], {}, {},
                         {"status": "himawari_outage", "outage_rule": "pre_registered.outage (D241-2)",
                          "folders_present_on_10min_grid": len(folders)})
        w = {"dq": _put(store, k["dq"], I.dq_bytes(dq))}
        return {"day": day, "adopted": False, "dq": dq, "latencies": [], "timing": client.log,
                "seconds": round(time.time() - t0, 2), "writes": w}
    folders = set(S.scan_folders(client, day))
    usable, missing, rows, objs, lat, crops = [], [], [], [], [], []
    so: dict[str, set] = {"C13": set(), "C08": set()}
    inv = {"b13": 0, "b08": 0, "domain_px": None}
    notes: dict = {"scan_notes": {}, "unusable": {}, "outage_slots": []}
    keep = day in keep_days
    for hhmm in HHMM_GRID:
        kt = datetime.fromisoformat(f"{day}T{hhmm[:2]}:{hhmm[2:]}:00+00:00")
        if kt >= OUTAGE_START:
            notes["outage_slots"].append(hhmm)
            missing.append(hhmm)
            continue
        if hhmm not in folders:
            missing.append(hhmm)
            continue
        try:
            sel, sn = S.list_scan(client, day, hhmm, kt)
        except S.HttpError as e:                                   # after its retry: the scan counts as missing
            notes["unusable"][hhmm] = f"listing failed: {e}"[:200]
            missing.append(hhmm)
            continue
        if sn:
            notes["scan_notes"][hhmm] = sn[:5]
        if len(sel) != 8:
            notes["unusable"][hhmm] = f"incomplete {len(sel)}/8"
            missing.append(hhmm)
            for o in sel.values():
                objs.append(_obj_row(kt, o, None, None, False, "scan incomplete"))
            continue
        tiles, bad = {}, None
        for (ch, t), o in sorted(sel.items()):
            try:
                body, sha = client.get(o["key"])
                if len(body) != o["size"]:
                    raise I.TileError(f"size {len(body)} != listed {o['size']}")
                tiles[(ch, t)] = I.read_tile(body, ch, t)
                o["sha256"] = sha
            except (S.HttpError, I.TileError) as e:
                bad = f"{ch}-{t}: {e}"[:200]
                o["sha256"] = o.get("sha256")
                break
        if bad:
            notes["unusable"][hhmm] = bad
            missing.append(hhmm)
            for (ch, t), o in sorted(sel.items()):
                tl = tiles.get((ch, t))
                objs.append(_obj_row(kt, o, tl, o.get("sha256"), False, "scan unusable"))
            continue
        offs = I.check_offsets(tiles)                                # LayoutError -> stop the job
        state.setdefault("offsets_first_scan", {"day": day, "hhmm": hhmm, "offsets": offs})
        geom = next(iter(tiles.values())).geom
        dm = state.get(("dm", geom))
        if dm is None:
            dm = state[("dm", geom)] = I.build_domain_map(geom, pixels)
            state["window"] = {"rows": list(dm.rows), "cols": list(dm.cols), "shape": list(dm.shape)}
        bt13, bt08 = I.assemble(tiles, "C13", dm), I.assemble(tiles, "C08", dm)
        a, b, n = I.domain_invalid_counts(bt13, bt08, dm)
        inv["b13"] += a
        inv["b08"] += b
        inv["domain_px"] = n
        lms = [o["lm"] for o in sel.values()]
        for (ch, t), o in sorted(sel.items()):
            tl = tiles[(ch, t)]
            so[ch].add((tl.scale_factor, tl.add_offset))
            objs.append(_obj_row(kt, o, tl, o["sha256"], True, ""))
            lat.append((o["lm"] - kt).total_seconds() / 60.0)
        rows.append({"scan_key_time": kt, "available_time": I.available_time(kt, lms), "lastmod_max": max(lms),
                     "n_objects": 8, "stats": I.scan_stats(bt13, bt08, dm)})
        usable.append(hhmm)
        if keep:
            t13 = next(tl for (ch, _), tl in tiles.items() if ch == "C13")
            t08 = next(tl for (ch, _), tl in tiles.items() if ch == "C08")
            crops.append({"scan_key_time": kt, "raw13": I.assemble(tiles, "C13", dm, "raw"),
                          "raw08": I.assemble(tiles, "C08", dm, "raw"),
                          "so13": [t13.scale_factor, t13.add_offset], "so08": [t08.scale_factor, t08.add_offset]})
    silver = I.silver_frame(rows)
    status = "ok" if usable else "no_usable_scan"
    if notes["outage_slots"]:
        status = "partial_outage" if usable else "himawari_outage"
    dq = I.dq_record(day, SCANS_EXPECTED, sorted(folders), usable, missing, silver, lat,
                     {"C13": so["C13"], "C08": so["C08"]}, inv,
                     {"status": status, "keep_day_crops": keep, "window": state.get("window"),
                      "scan_notes": notes["scan_notes"], "unusable": notes["unusable"],
                      "outage_slots": notes["outage_slots"], "expected_gaps": ["0240", "1440"]})
    w = {}
    if keep and crops:
        w["crops"] = _put(store, k["crops"], I.crops_bytes(state[("dm", geom)], crops))
    if objs:
        w["manifest"] = _put(store, k["manifest"], I.manifest_bytes(objs))
    if len(silver):
        w["silver"] = _put(store, k["silver"], I.silver_bytes(rows))
    w["dq"] = _put(store, k["dq"], I.dq_bytes(dq))
    return {"day": day, "adopted": False, "dq": dq, "latencies": [round(x, 4) for x in lat], "timing": client.log,
            "seconds": round(time.time() - t0, 2), "writes": w}


def _obj_row(kt, o: dict, tl, sha, used: bool, note: str) -> dict:
    return {"scan_key_time": kt, "channel": o["channel"], "tile": o["tile"], "key": o["key"], "size": int(o["size"]),
            "etag": o["etag"], "last_modified": o["lm"], "sha256": sha,
            "latency_min": round((o["lm"] - kt).total_seconds() / 60.0, 4),
            "scale_factor": tl.scale_factor if tl else np.nan, "add_offset": tl.add_offset if tl else np.nan,
            "tile_row_offset": tl.row_offset if tl else -1, "tile_col_offset": tl.col_offset if tl else -1,
            "used": bool(used), "note": note}


# ---------------------------------------------------------------------------------------------- run-level rules
def latency_verdict(latencies: list[float], share_max: float = 0.01, any_max_min: float = 30.0) -> dict:
    """Pre-registered (availability.validation_on_h2_manifest): STOP if > 1 % of used objects have latency > 20 min
    or any object > 30 min."""
    a = np.asarray(latencies, "float64")
    n = int(a.size)
    share = float((a > 20.0).mean()) if n else 0.0
    mx = float(a.max()) if n else None
    ok = n > 0 and share <= share_max and (mx is not None and mx <= any_max_min)
    return {"n_used_objects": n, "share_gt20": round(share, 6), "n_gt20": int((a > 20).sum()),
            "n_gt30": int((a > 30).sum()), "max_min": None if mx is None else round(mx, 3),
            "p99_min": round(float(np.percentile(a, 99)), 3) if n else None,
            "share_max": share_max, "any_max_min": any_max_min, "pass": bool(ok),
            "rule": "STOP before Gold if > 1 % of used objects have latency > 20 min or any object > 30 min"}


def timing_summary(day_records: list[dict], active_days_total: int, part_minutes: float = 300.0) -> dict:
    """Per-object GET seconds / bytes over the downloaded days; projection for the full backfill."""
    g = [x for r in day_records if not r.get("adopted") for x in r["timing"]["get"]]
    li = [x for r in day_records if not r.get("adopted") for x in r["timing"]["list"]]
    days = [r for r in day_records if not r.get("adopted") and r["dq"]["status"] != "himawari_outage"]
    if not g or not days:
        return {"objects": len(g), "note": "no downloaded day in this run"}
    s = np.asarray([x[0] for x in g])
    b = np.asarray([x[1] for x in g], "float64")
    min_per_day = float(np.mean([r["seconds"] for r in days])) / 60.0
    proj = min_per_day * active_days_total
    parts = max(1, int(np.ceil(proj * 1.2 / part_minutes)))
    return {"objects": int(s.size), "get_s_mean": round(float(s.mean()), 4), "get_s_p95": round(float(np.percentile(
            s, 95)), 4), "get_MB_mean": round(float(b.mean()) / 1e6, 4),
            "MB_per_s_get": round(float(b.sum() / 1e6 / s.sum()), 3) if s.sum() else None,
            "list_requests": len(li), "list_s_mean": round(float(np.mean([x[0] for x in li])), 4) if li else None,
            "downloaded_days": len(days), "minutes_per_day_wall": round(min_per_day, 2),
            "active_days_full_backfill": active_days_total, "projected_minutes_full_backfill": round(proj, 1),
            "recommended_parts": parts, "part_budget_min": part_minutes,
            "rule": "parts = ceil(projected minutes x 1.2 / 300); D230: no total cap, start 6-8 parallel parts"}


# ---------------------------------------------------------------------------------------------- smoke preflight
CROSSCHECK_HHMM = ("0600", "1200", "1800")   # 13:00, 19:00, 01:00 local (one night scan per day); +10 / +20 min if absent
FLDK_BANDS = {"C13": 13, "C08": 8}
FLDK_SEGMENTS = (3, 4)                       # 2 km segments S03 (lines 1101-1650) and S04 (1651-2200), H0


def preflight(client: S.Client, pixels: np.ndarray, days=SMOKE_DAYS) -> dict:
    """H2 smoke (1) header offsets of all 4 tiles of both bands, STOP if any differs from the H0b layout;
    (2) cross-check ISatSS vs AHI-L1b-FLDK (own HSD parser) on 3 scans per smoke day, shifts 0 / +-1 px."""
    from src.ingestion import himawari_hsd as HSD
    out = {"scans": [], "layout_pass": True, "layout_expected": {t: list(v) for t, v in I.EXPECTED_OFFSETS.items()}}
    results = []
    for day in days:
        for base in CROSSCHECK_HHMM:
            kt0 = datetime.fromisoformat(f"{day}T{base[:2]}:{base[2:]}:00+00:00")
            chosen = None
            for add in (0, 10, 20):
                kt = kt0 + timedelta(minutes=add)
                try:
                    sel, _ = S.list_scan(client, day, f"{kt:%H%M}", kt)
                except S.HttpError:
                    continue
                if len(sel) == 8:
                    chosen = (kt, sel)
                    break
            if chosen is None:
                out["scans"].append({"day": day, "hhmm": base, "error": "no complete ISatSS scan within +20 min"})
                results.append({"scan": f"{day} {base}", "band": "-", "best": None, "best_p99": None})
                continue
            kt, sel = chosen
            tiles = {}
            try:
                for (ch, t), o in sorted(sel.items()):
                    body, _ = client.get(o["key"])
                    tiles[(ch, t)] = I.read_tile(body, ch, t)
            except (S.HttpError, I.TileError) as e:
                out["scans"].append({"day": day, "hhmm": f"{kt:%H%M}", "error": str(e)[:200]})
                results.append({"scan": f"{day} {kt:%H%M}", "band": "-", "best": None, "best_p99": None})
                continue
            rec = {"day": day, "hhmm": f"{kt:%H%M}", "offsets": {f"{ch}-{t}": [tl.row_offset, tl.col_offset]
                                                                for (ch, t), tl in sorted(tiles.items())}}
            try:
                I.check_offsets(tiles)
            except I.LayoutError as e:
                out["layout_pass"] = False
                rec["layout_error"] = str(e)
                out["scans"].append(rec)
                continue
            geom = next(iter(tiles.values())).geom
            dm = I.build_domain_map(geom, pixels)
            mask = dm.cell_i >= 0
            rec["window"] = {"rows": list(dm.rows), "cols": list(dm.cols)}
            rec["bands"] = {}
            for ch, band in FLDK_BANDS.items():
                bt = I.assemble(tiles, ch, dm)
                try:
                    segs = [HSD.parse(client.get(HSD.fldk_key(kt, band, s))[0]) for s in FLDK_SEGMENTS]
                except (S.HttpError, ValueError) as e:
                    rec["bands"][ch] = {"error": str(e)[:200]}
                    results.append({"scan": f"{day} {kt:%H%M}", "band": ch, "best": None, "best_p99": None})
                    continue
                fb = HSD.fldk_window(segs, (dm.rows[0], dm.rows[1] + 2), (dm.cols[0], dm.cols[1] + 2))
                cmp_ = HSD.compare_shifts(bt, dm.rows, dm.cols, fb, mask)
                rec["bands"][ch] = cmp_
                results.append({"scan": f"{day} {kt:%H%M}", "band": ch, **cmp_})
            out["scans"].append(rec)
    out["crosscheck"] = HSD.crosscheck_verdict([r for r in results])
    out["crosscheck_pass"] = bool(out["crosscheck"]["pass"])
    return out
