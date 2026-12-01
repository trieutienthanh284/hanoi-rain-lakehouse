"""P4H protocol amendment 1 (configs/p4h_amendment_1.yaml; user decision 2026-12-02, option B; DECISIONS D253).

The top-level `amendment` block is hash-locked with the SAME method as src/models/p4fg.py:90-91 (prereg_sha):
sha256(json.dumps(yaml.safe_load(file)["amendment"], sort_keys=True).encode()). load_amendment() refuses a different
hash ("stop and ask"), like p4h.load_cfg() for the pre-registration (D244). The amendment never changes the
pre_registered block of configs/model_p4h.yaml (its sha is checked here too).

Rule (applied when building Gold; Silver / Bronze are not rewritten):
* a scan is UNUSABLE if any of its 8 objects has latency = LastModified - key_time > 30 min (30.0 exactly is usable);
* unusable scans are treated as non-existent everywhere (scan at pt, H-b earlier scan, completeness);
* acceptance: the pre-registered latency rule recomputed on the objects of USABLE scans only must give 0 objects
  > 30 min and share > 20 min <= 1 %, else STOP (no Gold).
Light module on purpose (yaml + hashlib + pandas): the pure rule functions are shared by the cloud unit `amend-check`,
the Gold builder (src/gold/p4h_him.py) and the real-data check reports/p4h/h3b_amend_check.py.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
AMEND_PATH = ROOT / "configs" / "p4h_amendment_1.yaml"
AMENDMENT_SHA = "c19a0d40fd5d944bd19f54215c6ffe7266b732c06e0432529f99600a413644fe"
AMENDMENT_ID = 1
LATENCY_MAX_MIN = 30.0          # amendment.rule.latency_max_min (strict >: 30.0 exactly is usable)
SHARE20_MAX = 0.01              # amendment.acceptance.share_over_20_min_max (pre-registered value, unchanged)
NS_MIN = 60 * 10**9


def amendment_sha(raw: dict) -> str:
    """Identical method to src/models/p4fg.py:90-91, applied to the `amendment` block."""
    return hashlib.sha256(json.dumps(raw["amendment"], sort_keys=True).encode()).hexdigest()


def file_sha(path: Path | None = None) -> str | None:
    """AMENDMENT_SHA of a file, or None if it is missing / unreadable / has no `amendment` block."""
    p = Path(path or AMEND_PATH)
    try:
        raw = yaml.safe_load(p.read_text(encoding="utf-8"))
        return amendment_sha(raw)
    except (OSError, KeyError, TypeError, yaml.YAMLError):
        return None


def load_amendment(path: Path | None = None) -> dict:
    from src.models import p4h as P4H
    raw = yaml.safe_load(Path(path or AMEND_PATH).read_text(encoding="utf-8"))
    got = amendment_sha(raw)
    if got != AMENDMENT_SHA:
        raise RuntimeError("amendment block of configs/p4h_amendment_1.yaml changed after DECISIONS D253 "
                           f"({got} != {AMENDMENT_SHA}): stop and ask (TASK P4H H3b)")
    a = raw["amendment"]
    if a["pre_registered_sha"] != P4H.PREREG_SHA_P4H:
        raise RuntimeError("amendment 1 refers to another pre-registration hash: stop and ask")
    if float(a["rule"]["latency_max_min"]) != LATENCY_MAX_MIN or \
            float(a["acceptance"]["share_over_20_min_max"]) != SHARE20_MAX or \
            int(a["acceptance"]["objects_over_30_min_max"]) != 0:
        raise RuntimeError("amendment 1 values differ from the code constants: stop and ask")
    return a


# ============================================================================ pure rule
def _ns(s) -> np.ndarray:
    s = pd.Series(s)
    if s.dt.tz is not None:
        s = s.dt.tz_convert("UTC").dt.tz_localize(None)
    return s.astype("datetime64[ns]").to_numpy().view("int64")


def late_mask_ns(key_ns: np.ndarray, lastmod_ns: np.ndarray) -> np.ndarray:
    """True where LastModified - key_time > 30 min (exact integer nanoseconds; 30.0 min -> False)."""
    return (np.asarray(lastmod_ns, "int64") - np.asarray(key_ns, "int64")) > int(LATENCY_MAX_MIN * NS_MIN)


def unusable_from_manifest(man: pd.DataFrame) -> np.ndarray:
    """Unusable scan key times (ns, sorted) from manifest rows: used objects only (used == True when the column
    exists), any object with last_modified - scan_key_time > 30 min."""
    m = man
    if "used" in m.columns:
        m = m[m["used"].astype(bool)]
    if not len(m):
        return np.array([], "int64")
    k, lm = _ns(m["scan_key_time"]), _ns(m["last_modified"])
    return np.unique(k[late_mask_ns(k, lm)])


def unusable_from_silver(silver: pd.DataFrame) -> np.ndarray:
    """Unusable scan key times (ns, sorted) from Silver rows: lastmod_max - scan_key_time > 30 min (lastmod_max = the
    latest LastModified of the scan's 8 used objects, so this equals the manifest rule)."""
    if not len(silver):
        return np.array([], "int64")
    k, lm = _ns(silver["scan_key_time"]), _ns(silver["lastmod_max"])
    return np.unique(k[late_mask_ns(k, lm)])


def acceptance(man: pd.DataFrame) -> dict:
    """The pre-registered latency rule recomputed on the used objects of USABLE scans only (amendment.acceptance)."""
    m = man[man["used"].astype(bool)] if "used" in man.columns else man
    k, lm = _ns(m["scan_key_time"]), _ns(m["last_modified"])
    bad = np.isin(k, np.unique(k[late_mask_ns(k, lm)]))
    lat = (lm[~bad] - k[~bad]) / NS_MIN
    n = int(lat.size)
    n20, n30 = int((lat > 20).sum()), int((lat > LATENCY_MAX_MIN).sum())
    share = n20 / n if n else 0.0
    return {"n_objects_all": int(len(k)), "n_unusable_scans": int(np.unique(k[bad]).size),
            "n_objects_excluded": int(bad.sum()), "n_objects_usable": n, "n_over_20": n20,
            "share_over_20": round(share, 6), "n_over_30": n30,
            "max_latency_min": round(float(lat.max()), 3) if n else None,
            "pass": bool(n30 == 0 and share <= SHARE20_MAX)}
