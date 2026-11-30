"""P4H (TASK_P4H_HIMAWARI.md) — configuration loader with the pre-registration guard (DECISIONS D244).

The `pre_registered` block of configs/model_p4h.yaml is hash-locked: sha256 of
json.dumps(yaml.safe_load(file)["pre_registered"], sort_keys=True).encode() — the same method as
src/models/p4fg.py:90-91 (prereg_sha). Every P4H job loads the config through load_cfg(); a different hash raises
RuntimeError ("stop and ask"): a pre-registered value may never change after the hash was published
(public commit 2d70f940da0f26879794897294a43f83b4a614eb, 2026-11-30).
This module is light on purpose (yaml + hashlib only): the Himawari backfill runner does not install LightGBM.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CFG_PATH = ROOT / "configs" / "model_p4h.yaml"
PREREG_SHA_P4H = "c991d8673b8977d00da9da4205edb1557facf8fce56a4ab7a61b100cc9bfa134"


def prereg_sha(raw: dict) -> str:
    """Identical to src/models/p4fg.py:90-91 (checked by tests/test_himawari_job.py)."""
    return hashlib.sha256(json.dumps(raw["pre_registered"], sort_keys=True).encode()).hexdigest()


def load_cfg(path: Path | None = None) -> dict:
    raw = yaml.safe_load(Path(path or CFG_PATH).read_text(encoding="utf-8"))
    got = prereg_sha(raw)
    if got != PREREG_SHA_P4H:
        raise RuntimeError("pre-registered block of configs/model_p4h.yaml changed after DECISIONS D244 "
                           f"({got} != {PREREG_SHA_P4H}): stop and ask (TASK P4H)")
    return raw
