"""P4H H3.1 — Gold Himawari side table `table_v4_him` (TASK_P4H_HIMAWARI.md H3; design configs/model_p4h.yaml
`pre_registered`, sha256 c991d867…, DECISIONS D244). Not a flood model; labels are IMERG (satellite estimate).

Pure functions (no store, no network) so that tests check every rule on synthetic Silver:

* keys      = exactly the B0 rows (pixel_id, t0, lead_min) of one Gold table_v2 month (gid a4a6329bcf13), taken from
              the Gold partition, never from Silver; key per pre_registered.storage.gold: (pixel_id, t0, lead_min = frame).
              Features depend on (pixel_id, t0) only (pre_registered.features.frame_dependence).
* pt        = t0 + 10 min: pre_registered.data.prediction_time ("frames.issue_offset_min, configs/model_v2.yaml:13");
              the Gold column prediction_time carries the same value and is checked against it (assert_pt).
* amendment 1 (configs/p4h_amendment_1.yaml, sha c19a0d40…, DECISIONS D253): a scan is UNUSABLE if any of its 8
              objects has LastModified - key_time > 30 min (Silver: lastmod_max - scan_key_time > 30 min; 30.0 exactly
              is usable). Unusable scans are dropped from the scan table before anything else, so they are never the
              scan at pt, never an H-b earlier scan and never counted as complete (exclude_unusable / scan_table).
* used scan = the latest COMPLETE USABLE scan (8/8 objects, Silver n_objects == 8) with available_time <= pt and
              key_time >= pt - 60 min (features.scan_lookback_min); none -> every Himawari feature NaN.
* H-a (16)  = the Silver cell / n3x3 / n5x5 B13 statistics renamed him_<stat> + him_age_min = (pt - key_time) / 1 min.
* H-b (7)   = used scan minus the earlier scan of delta D in {10, 20, 30} min: the USABLE scan whose key_time lies in
              [t_scan - D - 5, t_scan - D + 5] min, nearest to t_scan - D (tie -> earlier key_time); it is used only if
              its available_time <= pt, else NaN (DECISIONS: the nearest scan of the window is chosen first, then the
              availability is checked; a later-uploaded nearest scan is never replaced by another one).
* H-c (4)   = him_b08_mean, him_wv_ir_max, him_wv_ir_min, him_wv_ir_max_n3x3 of the used scan.
* outage    = pt on a UTC day in pre_registered.outage.period (2025-10-12..31) -> all NaN (no scan, no earlier scan).
* audit     = him_scan_key_time, him_scan_avail, him_prev_avail_max (max available_time of the scans used by H-b);
              never features (no him_scan_* / him_prev_* name is in a feature list).
* G2        = per month: 0 rows with him_scan_avail > pt or him_prev_avail_max > pt, 0 duplicate keys, row count = B0
              row count of the month; NaN share per feature reported.
* hid       = first 12 hex of sha256 over {sid, PREREG_SHA_P4H, gid, AMENDMENT_SHA, build version} + this file (same
              pattern as gid / nid / cid / sid).
* gate      = backfill_gate: done.json (latency_pass, sid) OR STOP_LATENCY.json + amendment file hash + a passing
              amend-check of the same sid (amendment 1); anything else refuses.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

CODE_ROOT = Path(__file__).resolve().parents[2]
HID_CODE = ["src/gold/p4h_him.py"]
BUILD_VERSION = "p4h-him-2"            # 2: amendment 1 (unusable scans excluded)
GOLD_PREFIX = "lake/v1/gold/met_training/table_v4_him/"
KEYS = ["pixel_id", "t0", "lead_min"]
AUDIT = ["him_scan_key_time", "him_scan_avail", "him_prev_avail_max"]
PT_OFFSET_MIN = 10                 # pre_registered.data.prediction_time = t0 + 10 min (configs/model_v2.yaml:13)
DELTAS = (10, 20, 30)
NS_MIN = 60 * 10**9
NAT = np.iinfo("int64").min


# ============================================================================ names
def groups(p4h_cfg: dict) -> dict[str, list[str]]:
    """{'h_a': [...16], 'h_b': [...7], 'h_c': [...4]} exactly as pre-registered (order kept)."""
    g = p4h_cfg["pre_registered"]["features"]["groups"]
    return {k: list(g[k]) for k in ("h_a", "h_b", "h_c")}


def feature_names(p4h_cfg: dict) -> list[str]:
    g = groups(p4h_cfg)
    return g["h_a"] + g["h_b"] + g["h_c"]


def silver_map(p4h_cfg: dict) -> dict[str, str]:
    """Gold feature -> Silver statistic for every H-a / H-c column that is a plain rename (him_<stat>)."""
    from src.ingestion.himawari_isatss import STAT_COLUMNS
    g = groups(p4h_cfg)
    out = {}
    for c in g["h_a"] + g["h_c"]:
        if c == "him_age_min":
            continue
        s = c[len("him_"):]
        if s not in STAT_COLUMNS:
            raise ValueError(f"{c}: Silver has no statistic {s}")
        out[c] = s
    return out


# ============================================================================ time rules
def outage_days(p4h_cfg: dict) -> tuple[date, date]:
    a, b = p4h_cfg["pre_registered"]["outage"]["period"]
    return date.fromisoformat(a), date.fromisoformat(b)


def prediction_time(t0: pd.Series) -> pd.Series:
    return t0 + pd.Timedelta(minutes=PT_OFFSET_MIN)


def assert_pt(gold: pd.DataFrame) -> None:
    """The Gold prediction_time column must equal t0 + 10 min on every row (time contract of table_v2)."""
    if "prediction_time" not in gold.columns:
        return
    bad = (gold["prediction_time"] != prediction_time(gold["t0"])).to_numpy()
    if bad.any():
        raise RuntimeError(f"{int(bad.sum())} Gold rows with prediction_time != t0 + {PT_OFFSET_MIN} min")


def _ns(s) -> np.ndarray:
    s = pd.Series(s)
    if s.dt.tz is not None:
        s = s.dt.tz_convert("UTC").dt.tz_localize(None)
    return s.astype("datetime64[ns]").to_numpy().view("int64")


def _ts(v: np.ndarray) -> pd.Series:
    a = np.asarray(v, "int64")
    return pd.Series(pd.to_datetime(np.where(a == NAT, np.datetime64("NaT", "ns"), a.view("datetime64[ns]")),
                                     utc=True)).astype("datetime64[us, UTC]")


def unusable_keys(silver: pd.DataFrame) -> np.ndarray:
    """Amendment 1: key times (ns, sorted) of the Silver scans with lastmod_max - scan_key_time > 30 min."""
    from src.models import p4h_amend as PA
    if len(silver) and "lastmod_max" not in silver.columns:
        raise RuntimeError("Silver without lastmod_max: amendment 1 cannot be applied (stop)")
    return PA.unusable_from_silver(silver)


def exclude_unusable(silver: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    """(Silver without the rows of unusable scans, their key times in ns). Unusable scans are non-existent from here."""
    bad = unusable_keys(silver)
    if not bad.size:
        return silver, bad
    keep = ~np.isin(_ns(silver["scan_key_time"]), bad)
    return silver.loc[keep].reset_index(drop=True), bad


def scan_table(silver: pd.DataFrame) -> pd.DataFrame:
    """One row per complete USABLE scan (n_objects == 8, amendment 1 applied): key (ns), avail (ns), sorted by key
    time."""
    if not len(silver):
        return pd.DataFrame({"key": np.array([], "int64"), "avail": np.array([], "int64")})
    s, _ = exclude_unusable(silver)
    if "n_objects" in s.columns:
        s = s[s["n_objects"].astype(int) == 8]
    t = pd.DataFrame({"key": _ns(s["scan_key_time"]), "avail": _ns(s["available_time"])}).drop_duplicates()
    if t["key"].duplicated().any():
        raise RuntimeError("Silver scan with more than one available_time")
    return t.sort_values("key").reset_index(drop=True)


def choose_scans(pt: np.ndarray, key: np.ndarray, avail: np.ndarray, lookback_min: float) -> np.ndarray:
    """Index of the used scan for every pt: max key_time among scans with avail <= pt and key >= pt - lookback;
    -1 if none."""
    out = np.full(len(pt), -1, "int64")
    lb = int(round(lookback_min * NS_MIN))
    for n, p in enumerate(pt):
        ok = np.flatnonzero((avail <= p) & (key >= p - lb) & (key <= p))
        if ok.size:
            out[n] = ok[np.argmax(key[ok])]
    return out


def earlier_scan(i: int, pt: int, key: np.ndarray, avail: np.ndarray, delta_min: int, half_min: float = 5.0) -> int:
    """Earlier scan of delta D for the used scan i (pre_registered.features.definitions.earlier_scan): nearest key time
    to key[i] - D within +-5 min (tie -> earlier key time); used only if its available_time <= pt; -1 otherwise."""
    if i < 0:
        return -1
    tgt = key[i] - delta_min * NS_MIN
    h = int(round(half_min * NS_MIN))
    c = np.flatnonzero((key >= tgt - h) & (key <= tgt + h))
    if not c.size:
        return -1
    d = np.abs(key[c] - tgt)
    best = c[d == d.min()]
    j = int(best[np.argmin(key[best])])
    return j if avail[j] <= pt else -1


# ============================================================================ features of one month
def compute(keys: pd.DataFrame, silver: pd.DataFrame, p4h_cfg: dict) -> pd.DataFrame:
    """keys: (pixel_id, t0, lead_min) B0 rows; silver: Silver rows (pixel_id, scan_key_time, available_time,
    n_objects, 19 statistics) of the days needed (month + the previous UTC day). Returns keys + 27 features + 3 audit
    columns in the order of `keys`."""
    pr = p4h_cfg["pre_registered"]
    g = groups(p4h_cfg)
    smap = silver_map(p4h_cfg)
    lookback = float(pr["features"]["scan_lookback_min"])
    oa, ob = outage_days(p4h_cfg)
    k = keys[KEYS].copy()
    k["t0"] = k["t0"].astype("datetime64[ns, UTC]")
    t0u = np.unique(_ns(k["t0"]))
    ptu = t0u + PT_OFFSET_MIN * NS_MIN
    silver, _ = exclude_unusable(silver)          # amendment 1: unusable scans do not exist for any rule below
    sc = scan_table(silver)
    key, av = sc["key"].to_numpy("int64"), sc["avail"].to_numpy("int64")
    used = choose_scans(ptu, key, av, lookback)
    ptd = pd.to_datetime(ptu.view("datetime64[ns]")).date
    out_mask = np.array([oa <= d <= ob for d in ptd], bool)
    used[out_mask] = -1
    prev = {D: np.array([earlier_scan(int(i), int(p), key, av, D) for i, p in zip(used, ptu)], "int64")
            for D in DELTAS}
    tt = pd.DataFrame({"t0_ns": t0u, "pt_ns": ptu,
                       "used_key": np.where(used >= 0, key[np.maximum(used, 0)] if len(key) else NAT, NAT),
                       "used_av": np.where(used >= 0, av[np.maximum(used, 0)] if len(av) else NAT, NAT)})
    pav = np.full(len(tt), NAT, "int64")
    for D in DELTAS:
        j = prev[D]
        tt[f"prev_key_{D}"] = np.where(j >= 0, key[np.maximum(j, 0)] if len(key) else NAT, NAT)
        pav = np.where(j >= 0, np.maximum(pav, av[np.maximum(j, 0)] if len(av) else NAT), pav)
    tt["prev_av_max"] = pav
    # unique (pixel, t0) rows -> statistics of the used and the earlier scans
    u = k[["pixel_id", "t0"]].drop_duplicates().reset_index(drop=True)
    u["t0_ns"] = _ns(u["t0"])
    u = u.merge(tt, on="t0_ns", how="left", validate="many_to_one")
    stats = sorted(set(smap.values()))
    if len(silver):
        sv = pd.DataFrame({"pixel_id": silver["pixel_id"].to_numpy("int64"), "skey": _ns(silver["scan_key_time"])})
        for s in stats:
            sv[s] = silver[s].to_numpy("float64")
        sv = sv.drop_duplicates(["pixel_id", "skey"])
    else:
        sv = pd.DataFrame({"pixel_id": np.array([], "int64"), "skey": np.array([], "int64"),
                           **{s: np.array([], "float64") for s in stats}})

    def look(col: str) -> pd.DataFrame:
        q = pd.DataFrame({"pixel_id": u["pixel_id"].to_numpy("int64"), "skey": u[col].to_numpy("int64")})
        return q.merge(sv, on=["pixel_id", "skey"], how="left", validate="many_to_one")
    cur = look("used_key")
    out = pd.DataFrame({"pixel_id": u["pixel_id"].to_numpy("int64"), "t0": u["t0"]})
    for c in g["h_a"]:
        if c == "him_age_min":
            age = (u["pt_ns"].to_numpy("int64") - u["used_key"].to_numpy("int64")) / NS_MIN
            out[c] = np.where(u["used_key"].to_numpy("int64") == NAT, np.nan, age)
        else:
            out[c] = cur[smap[c]].to_numpy("float64")
    pv = {D: look(f"prev_key_{D}") for D in DELTAS}
    for c in g["h_b"]:
        # him_d_b13_min_10 / him_d_b13_mean_20 / him_d_frac_lt235_30 -> statistic and delta
        body, D = c[len("him_d_"):].rsplit("_", 1)
        out[c] = cur[body].to_numpy("float64") - pv[int(D)][body].to_numpy("float64")
    for c in g["h_c"]:
        out[c] = cur[smap[c]].to_numpy("float64")
    out["him_scan_key_time"] = _ts(u["used_key"].to_numpy("int64")).to_numpy()
    out["him_scan_avail"] = _ts(u["used_av"].to_numpy("int64")).to_numpy()
    out["him_prev_avail_max"] = _ts(u["prev_av_max"].to_numpy("int64")).to_numpy()
    res = k.merge(out, on=["pixel_id", "t0"], how="left", validate="many_to_one")
    if len(res) != len(keys):
        raise RuntimeError("side table join changed the row count")
    for c in feature_names(p4h_cfg):
        res[c] = res[c].astype("float32")
    for c in AUDIT:
        res[c] = pd.to_datetime(res[c], utc=True).astype("datetime64[us, UTC]")
    res["t0"] = res["t0"].astype("datetime64[us, UTC]")
    res["lead_min"] = res["lead_min"].astype("int16")
    return res[KEYS + feature_names(p4h_cfg) + AUDIT]


# ============================================================================ G2 and identity
def g2_check(df: pd.DataFrame, b0_rows: int, p4h_cfg: dict) -> dict:
    """Time contract G2 of one month partition + structural checks; violations > 0 -> STOP (no write)."""
    pt = prediction_time(df["t0"].astype("datetime64[ns, UTC]"))
    sa = df["him_scan_avail"].astype("datetime64[ns, UTC]")
    pa = df["him_prev_avail_max"].astype("datetime64[ns, UTC]")
    sk = df["him_scan_key_time"].astype("datetime64[ns, UTC]")
    lb = pd.Timedelta(minutes=float(p4h_cfg["pre_registered"]["features"]["scan_lookback_min"]))
    feats = feature_names(p4h_cfg)
    present = df[feats].notna().any(axis=1).to_numpy()
    v = {"scan_avail_gt_pt": int((sa > pt).sum()), "prev_avail_gt_pt": int((pa > pt).sum()),
         "scan_key_outside_lookback": int(((sk < pt - lb) | (sk > pt)).sum()),
         "features_without_scan": int((present & sa.isna().to_numpy()).sum()),
         "duplicate_keys": int(df.duplicated(KEYS).sum()),
         "row_count_diff": int(len(df) - b0_rows)}
    v["violations"] = int(sum(abs(x) for x in v.values()))
    v["g2_violations"] = v["scan_avail_gt_pt"] + v["prev_avail_gt_pt"]
    return v


def nan_share(df: pd.DataFrame, p4h_cfg: dict) -> dict:
    return {c: round(float(df[c].isna().mean()), 6) if len(df) else None for c in feature_names(p4h_cfg)}


def gold_him_id(sid: str, prereg_sha: str, gid: str, amendment_sha: str) -> str:
    h = hashlib.sha256(json.dumps({"sid": sid, "prereg": prereg_sha, "gid": gid, "amend": amendment_sha,
                                   "v": BUILD_VERSION}, sort_keys=True).encode())
    for f in HID_CODE:
        h.update((CODE_ROOT / f).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def part_key(hid: str, y: int, m: int, name: str = "part.parquet") -> str:
    return f"{GOLD_PREFIX}hid={hid}/month={y:04d}-{m:02d}/{name}"


def silver_days(y: int, m: int) -> list[date]:
    """UTC days whose Silver scans a month needs: the previous day (lookback 60 min + D 30 + 5 min) + the month."""
    first = date(y, m, 1)
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return [first - timedelta(days=1) + timedelta(days=k) for k in range((nxt - first).days + 1)]


# ============================================================================ backfill gate
def active_days(p4h_cfg: dict) -> list[str]:
    """Backfill days with Himawari data: pre_registered.data.months minus the outage period (2025-10-12..31)."""
    oa, ob = outage_days(p4h_cfg)
    out = []
    for ym in p4h_cfg["pre_registered"]["data"]["months"]:
        y, m = int(ym[:4]), int(ym[5:7])
        d = date(y, m, 1)
        while d.month == m:
            if not (oa <= d <= ob):
                out.append(d.isoformat())
            d += timedelta(days=1)
    return out


def backfill_gate(store, run_prefix: str, silver_prefix: str, sid: str, p4h_cfg: dict, amend_check: dict | None = None,
                  require_amend_check: bool = True, amend_path=None) -> tuple[bool, dict]:
    """Accept iff (A) <run_prefix>done.json with latency_pass true and sid == the Silver sid and no STOP_* file, OR
    (B, amendment 1) the only STOP file is STOP_LATENCY.json AND configs/p4h_amendment_1.yaml has the hash
    AMENDMENT_SHA AND (when require_amend_check) `amend_check` = the amend-check result of THIS run passed for the same
    sid and the same AMENDMENT_SHA; plus, on both paths, every active day has lake/.../sid=<sid>/date=D/dq.json.
    require_amend_check=False is only for the pre-run check of the job (the amend-check unit has not run yet); every
    unit that reads or writes Gold calls the gate with require_amend_check=True. Any other combination refuses."""
    from src.models import p4h_amend as PA
    dk = run_prefix + "done.json"
    rec: dict = {"run_prefix": run_prefix, "silver_prefix": silver_prefix, "sid": sid, "path": None}
    listing = store.list(run_prefix)
    stops = sorted(k[len(run_prefix):] for k in listing if k[len(run_prefix):].startswith("STOP"))
    rec["stop_files"] = stops
    if dk in listing:
        d = json.loads(store.get(dk))
        rec["done"] = {k: d.get(k) for k in ("latency_pass", "sid", "silver_code_sha", "finished_utc", "run_id")}
        if d.get("latency_pass") is not True:
            return False, rec | {"reason": "done.json latency_pass is not true"}
        if d.get("sid") != sid:
            return False, rec | {"reason": f"done.json sid {d.get('sid')} != Silver sid {sid}"}
        if stops:
            return False, rec | {"reason": f"STOP file(s) under the backfill run: {stops[:5]}"}
        rec["path"] = "done"
    elif stops == ["STOP_LATENCY.json"]:
        got = PA.file_sha(amend_path)
        rec["amendment_sha_file"] = got
        if got is None:
            return False, rec | {"reason": "STOP_LATENCY.json without done.json and no amendment file"}
        if got != PA.AMENDMENT_SHA:
            return False, rec | {"reason": f"amendment file hash {got[:12]} != AMENDMENT_SHA {PA.AMENDMENT_SHA[:12]}"}
        if require_amend_check:
            a = amend_check or {}
            rec["amend_check"] = {k: a.get(k) for k in ("pass", "sid", "amendment_sha", "n_unusable_scans")}
            if not a:
                return False, rec | {"reason": "STOP_LATENCY.json: amend-check of this run missing"}
            if a.get("sid") != sid:
                return False, rec | {"reason": f"amend-check sid {a.get('sid')} != Silver sid {sid}"}
            if a.get("amendment_sha") != PA.AMENDMENT_SHA:
                return False, rec | {"reason": "amend-check made with another amendment hash"}
            if a.get("pass") is not True:
                return False, rec | {"reason": "amend-check did not pass"}
            rec["path"] = "amendment_1"
        else:
            rec["path"] = "amendment_1_pending_check"
    elif stops:
        return False, rec | {"reason": f"STOP file(s) under the backfill run: {stops[:5]}"}
    else:
        return False, rec | {"reason": "done.json missing"}
    have = store.list(silver_prefix)
    miss = [dd for dd in active_days(p4h_cfg) if f"{silver_prefix}date={dd}/dq.json" not in have]
    rec["active_days"] = len(active_days(p4h_cfg))
    rec["missing_dq"] = miss[:20]
    rec["missing_dq_n"] = len(miss)
    if miss:
        return False, rec | {"reason": f"{len(miss)} active day(s) without dq.json (first {miss[:3]})"}
    return True, rec | {"reason": "ok"}
