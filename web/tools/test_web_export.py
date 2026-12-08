"""Tests for web/public/data (web-v1). Run after web_export.py; each JSON is loaded one at a time."""
from __future__ import annotations

import gzip
import hashlib
import json
import random
import warnings

import numpy as np
import pyarrow.parquet as pq
import pytest

import web_export as we

OUT = we.OUT
GZIP_WARN_BYTES = 150_000
PARITY_SEED = 20261209
OUTAGE_DAYS = {f"2025-10-{d:02d}" for d in range(12, 32)}


def load(rel):
    with open(OUT / rel, encoding="utf-8") as f:
        return json.load(f)


MANIFEST = load("manifest.json")
DAY_FILES = sorted(k for k in MANIFEST["files"] if k.startswith("days/"))
BLOCK_FILES = DAY_FILES + ["events/yagi.json"]
PIXELS = load("pixels.json")["pixels"]
RING = [i for i, p in enumerate(PIXELS) if not p["is_city"]]
CITY = [i for i, p in enumerate(PIXELS) if p["is_city"]]


def test_counts():
    assert len(DAY_FILES) == 184
    assert len(PIXELS) == 137 and len(CITY) == 47 and len(RING) == 90


def test_manifest_hashes():
    for rel, meta in MANIFEST["files"].items():
        data = (OUT / rel).read_bytes()
        assert hashlib.sha256(data).hexdigest() == meta["sha256"], rel
        assert len(data) == meta["bytes"], rel
    assert MANIFEST["banner_required"] is True and MANIFEST["banner"]["vi"] and MANIFEST["banner"]["en"]
    assert MANIFEST["attribution"]["replay"] and MANIFEST["attribution"]["himawari9"]


def _model_cols(m, f):
    return [f"p_{m}_{t}_{f}" for t in we.THRESHOLDS]


@pytest.mark.parametrize("rel", BLOCK_FILES)
def test_reason_null_invariant(rel):
    b = load(rel)
    n = b["rows"]
    assert b["pixels"] == [p["id"] for p in PIXELS]
    for m in we.MODELS:
        for f in we.FRAMES:
            r = np.array(b["reasons"][f"{m}_{f}"])
            assert len(r) == n
            for c in _model_cols(m, f):
                isnull = np.array([v is None for v in b["cols"][c]])
                assert (isnull == (r != 0)).all(), (rel, c)
                vals = np.array([v for v in b["cols"][c] if v is not None])
                assert vals.size == 0 or (vals.min() >= 0 and vals.max() <= 100), (rel, c)
    for c in ["label_mmh", "a6h_mm", "a24h_mm", "a6h_mm_hindsight", "a24h_mm_hindsight"]:
        r = np.array(b["reasons"][c])
        isnull = np.array([v is None for v in b["cols"][c]])
        assert (isnull == (r != 0)).all(), (rel, c)


@pytest.mark.parametrize("rel", BLOCK_FILES)
def test_v1_empty_on_ring(rel):
    b = load(rel)
    npix = len(b["pixels"])
    code = b["reason_codes"].index("v1_city_only")
    for f in we.FRAMES:
        r = np.array(b["reasons"][f"v1_{f}"]).reshape(-1, npix)
        assert (r[:, RING] == code).all(), (rel, f)
        assert not (r[:, CITY] == code).any(), (rel, f)
        for c in _model_cols("v1", f):
            v = np.array([x is None for x in b["cols"][c]]).reshape(-1, npix)
            assert v[:, RING].all(), (rel, c)


@pytest.mark.parametrize("rel", DAY_FILES)
def test_p4h_outage(rel):
    b = load(rel)
    day = b["date_utc"]
    code = b["reason_codes"].index("himawari_outage")
    for f in we.FRAMES:
        r = np.array(b["reasons"][f"p4h_{f}"])
        if day in OUTAGE_DAYS:
            assert (r == code).all(), (day, f)
            for c in _model_cols("p4h", f):
                assert all(x is None for x in b["cols"][c]), (day, c)
        else:
            assert not (r == code).any(), (day, f)
        assert not (np.array(b["reasons"][f"v1_{f}"]) == code).any()


PARITY_DAYS = random.Random(PARITY_SEED).sample(DAY_FILES, 5)


@pytest.mark.parametrize("rel", PARITY_DAYS)
def test_parity_with_parquet(rel):
    b = load(rel)
    day = b["date_utc"]
    print(f"parity day {day} (seed {PARITY_SEED})")
    cols = MANIFEST["contract"]["columns"]
    read = ["t0_utc", "pixel_id"] + cols["prob"] + cols["label"] + cols["mm"]
    df = pq.read_table(we.S / f"season/date={day}/replay.parquet", columns=read).to_pandas()
    df = df.sort_values(["t0_utc", "pixel_id"]).reset_index(drop=True)
    assert len(df) == b["rows"]
    worst = 0.0
    for c in cols["prob"]:
        src = df[c].astype("float64").to_numpy() * 100
        web = np.array([np.nan if v is None else v for v in b["cols"][c]], dtype="float64")
        assert (np.isnan(src) == np.isnan(web)).all(), c
        d = np.nanmax(np.abs(src - web), initial=0)
        worst = max(worst, d)
        assert d <= 0.5 + 1e-9, (c, d)
    for c, tol in [("label_mmh", 0.05 + 1e-6)] + [(c, 0.5 + 1e-6) for c in cols["mm"]]:
        src = df[c].astype("float64").to_numpy()
        web = np.array([np.nan if v is None else v for v in b["cols"][c]], dtype="float64")
        assert (np.isnan(src) == np.isnan(web)).all(), c
        assert np.nanmax(np.abs(src - web), initial=0) <= tol, c
    print(f"  max |dp| = {worst:.3f} percentage points")


def test_news():
    n = load("news.json")
    items = n["items"]
    assert items
    for it in items:
        for f in we.NEWS_FORBIDDEN:
            assert f not in it
        assert it["review_effective"] in we.NEWS_ALLOWED_REVIEW
        for k, v in it.items():
            if isinstance(v, str) and k != "source_uri":
                assert len(v.split()) <= we.NEWS_MAX_WORDS, (it["id"], k)
        for k in ("source_name", "source_uri", "event_date_start", "event_type"):
            assert k in it, (it["id"], k)
        assert isinstance(it["rain_pixel_ids"], list)
        d = it["event_date_start"]
        assert it["historical"] == (d is not None and int(d[:4]) < we.HISTORICAL_BEFORE_YEAR)
    print(f"news items {len(items)}, historical {sum(i['historical'] for i in items)}, "
          f"no date {sum(i['event_date_start'] is None for i in items)}")


def test_no_banned_wording_in_own_text():
    banned = [w.lower() for w in MANIFEST["web_text"]["never"]]
    text = json.dumps(MANIFEST["banner"], ensure_ascii=False).lower()
    for rel in ("events.json", "pixels.json"):
        text += (OUT / rel).read_text(encoding="utf-8").lower()
    assert not [w for w in banned if w in text]


def test_geo():
    w = load("wards.geojson")
    assert len(w["features"]) >= 100 and all(f["properties"]["name"] for f in w["features"])
    assert load("boundary.geojson")["features"]


def test_gzip_size_per_day():
    sizes = {}
    for rel in DAY_FILES:
        sizes[rel] = len(gzip.compress((OUT / rel).read_bytes(), 9))
    big = {k: v for k, v in sizes.items() if v > GZIP_WARN_BYTES}
    for k, v in big.items():
        warnings.warn(f"{k} gzip {v / 1e3:.1f} KB > 150 KB")
    v = np.array(list(sizes.values()))
    print(f"day gzip: mean {v.mean() / 1e3:.1f} KB, min {v.min() / 1e3:.1f} KB, max {v.max() / 1e3:.1f} KB, >150KB: {len(big)}")
