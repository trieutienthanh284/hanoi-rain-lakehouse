"""P5(a) web_export: REPLAY pkg=2026-12 (replay-v2) -> static JSON for the web (schema web-v1).

Read-only on the sources; writes only under web/public/data/ (each file via a temp file + os.replace).
One partition at a time; the process RSS is checked after every day (limit RSS_LIMIT_MB).

Sources (override the dev-repo root with env HFL_DEV_REPO):
  S = <dev>/reports/p4h/cloud/h6/fdf02cc8a32a/files/reports/h6/staging/   (replay package)
  E = <dev>/data/gold/event_catalog/                                       (evidence catalog)
  R = <dev>/data/reference/                                                (boundary, OSM admin units)

Wording: rainfall nowcast replay; probabilities are rain-rate exceedance probabilities of a nowcast
model, not flood probabilities; observed rain = IMERG (satellite estimate), not rain gauges.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import psutil

DEV = Path(os.environ.get("HFL_DEV_REPO", "D:/flood lakehouse/hanoi-flood-lakehouse"))
S = DEV / "reports/p4h/cloud/h6/fdf02cc8a32a/files/reports/h6/staging"
E = DEV / "data/gold/event_catalog"
R = DEV / "data/reference"
REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "web/public/data"

SCHEMA = "web-v1"
RSS_LIMIT_MB = 400
NEWS_ALLOWED_REVIEW = ("auto_checked", "ai_reviewed", "human_reviewed")
NEWS_FORBIDDEN = ("extracted_text", "reasons", "note")
NEWS_MAX_WORDS = 15
HISTORICAL_BEFORE_YEAR = 2023
MODELS = ("v1", "p4h")
THRESHOLDS = ("2p5", "7p6")
FRAMES = ("F0", "F30", "F60")
ICON_CODES = ["none", "possible", "high", "no_data"]
MM_REASON = "no_data"  # reason code for a null accumulation / label value (not in the source dictionary)

BANNER = {
    "vi": ("Replay dự báo mưa tức thời (nowcast) mùa mưa 2025 cho 137 pixel 0,1° quanh Hà Nội — "
           "không phải dự báo hay xác suất về ngập lụt. Xác suất là xác suất vượt ngưỡng cường độ mưa "
           "(2,5 / 7,6 mm/h) của mô hình nowcast. Mưa quan trắc: IMERG (ước tính vệ tinh), không phải trạm đo mưa. "
           "Icon là chỉ báo tích luỹ mưa. v1 là mô hình chính thức; p4h là ứng viên (chỉ demo)."),
    "en": ("Rainfall nowcast replay, 2025 rainy season, 137 pixels (0.1°) around Hanoi — not a forecast or "
           "probability of flooding. Probabilities are rain-rate exceedance probabilities (2.5 / 7.6 mm/h) of a "
           "nowcast model. Observed rain: IMERG (satellite estimate), not rain gauges. Icons are a "
           "rain-accumulation indicator. v1 is the official model; p4h is a candidate (demo only)."),
}


# ----------------------------------------------------------------------------- helpers
def rss_mb() -> float:
    return psutil.Process().memory_info().rss / 1e6


def check_rss(where: str) -> float:
    m = rss_mb()
    if m > RSS_LIMIT_MB:
        raise MemoryError(f"RSS {m:.0f} MB > {RSS_LIMIT_MB} MB at {where}")
    return m


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dumps(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def load_json(p: Path):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def find_key(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = find_key(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_key(v, key)
            if r is not None:
                return r
    return None


# ----------------------------------------------------------------------------- column contract
def select_columns(dictionary: dict) -> dict:
    """web-v1 column contract, names taken from the real column_dictionary.json."""
    cols = list(dictionary)
    prob = [c for c in cols if re.fullmatch(r"p_(v1|p4h)_(2p5|7p6)_F(0|30|60)", c)]
    expected_prob = [f"p_{m}_{t}_{f}" for m in MODELS for f in FRAMES for t in THRESHOLDS]
    assert sorted(prob) == sorted(expected_prob), (prob, expected_prob)
    reasons = [c for c in cols if re.fullmatch(r"reason_(v1|p4h)_F(0|30|60)", c)]
    assert len(reasons) == 6, reasons
    heavy = [c for c in cols if re.fullmatch(r"display_heavy_F(0|30|60)", c)]
    assert len(heavy) == 3, heavy
    label = [c for c in ("label_mmh",) if c in cols]
    label_meta = [c for c in ("label_product", "label_source") if c in cols]
    mm = [c for c in ("a6h_mm", "a24h_mm", "a6h_mm_hindsight", "a24h_mm_hindsight") if c in cols]
    icons = [c for c in ("icon", "icon_hindsight") if c in cols]
    assert len(label) == 1 and len(label_meta) == 2 and len(mm) == 4 and len(icons) == 2
    sel = {"prob": [c for c in expected_prob], "reason": reasons, "heavy": heavy, "label": label,
           "label_meta": label_meta, "mm": mm, "icon": icons}
    flat = [c for v in sel.values() for c in v]
    forbidden = [c for c in flat if c.startswith(("p_raw_", "gsmap_")) or "m1b" in c or "_m2_" in c]
    assert not forbidden, forbidden
    return sel


def reason_codes(dictionary: dict) -> list[str]:
    codes = list(dictionary["reason_v1_F0"]["values"].keys())
    for c in ("reason_p4h_F0",):
        for k in dictionary[c]["values"]:
            if k not in codes:
                codes.append(k)
    assert codes[0] == ""
    codes.append(MM_REASON)
    return codes


# ----------------------------------------------------------------------------- source verification
def verify_sources(manifest: dict) -> dict:
    report = {}
    for rel, meta in manifest["files"].items():
        p = S / rel
        sha = sha256_file(p)
        size = p.stat().st_size
        rows = pq.ParquetFile(p).metadata.num_rows
        if (sha, size, rows) != (meta["sha256"], meta["bytes"], meta["rows"]):
            raise ValueError(f"source mismatch {rel}: {sha} {size} {rows} vs {meta}")
        report[rel] = meta["sha256"]
    for rel, want in manifest["side_files"].items():
        got = sha256_file(S / rel)
        if got != want:
            raise ValueError(f"side file mismatch {rel}: {got} vs {want}")
    return report


# ----------------------------------------------------------------------------- replay -> columnar JSON
def frame_of(col: str) -> str:
    return col.rsplit("_", 1)[1]


def build_block(path: Path, sel: dict, rcodes: list[str], pixel_ids: list[int] | None, extra: dict) -> tuple[dict, list]:
    read_cols = ["t0_utc", "t0_local", "pixel_id", "lat", "lon", "is_city"] + [c for v in sel.values() for c in v]
    df = pq.read_table(path, columns=read_cols).to_pandas()
    df = df.sort_values(["t0_utc", "pixel_id"], kind="stable").reset_index(drop=True)
    t0 = df["t0_utc"].drop_duplicates().tolist()
    pix = df["pixel_id"].drop_duplicates().sort_values().tolist()
    nt, npix = len(t0), len(pix)
    assert len(df) == nt * npix, ("grid not full", path, len(df), nt, npix)
    assert (df["pixel_id"].to_numpy().reshape(nt, npix) == np.array(pix)[None, :]).all()
    if pixel_ids is not None:
        assert pix == pixel_ids, "pixel list differs from pixels.json"
    first = df.iloc[:npix]
    pixels = [{"id": int(r.pixel_id), "lat": round(float(r.lat), 4), "lon": round(float(r.lon), 4),
               "is_city": bool(r.is_city)} for r in first.itertuples()]

    rindex = {c: i for i, c in enumerate(rcodes)}
    cols, reasons = {}, {}
    # model probabilities: integer percent 0..100, reason shared by the 2.5 and 7.6 column of a model/frame
    for m in MODELS:
        for f in FRAMES:
            rc = df[f"reason_{m}_{f}"].fillna("").astype(str)
            unknown = set(rc.unique()) - set(rindex)
            assert not unknown, unknown
            reasons[f"{m}_{f}"] = rc.map(rindex).astype(int).tolist()
            for t in THRESHOLDS:
                c = f"p_{m}_{t}_{f}"
                v = df[c].astype("float64").to_numpy()
                assert np.nanmin(v, initial=0) >= 0 and np.nanmax(v, initial=0) <= 1, c
                out = np.rint(v * 100)
                cols[c] = [None if np.isnan(x) else int(x) for x in out]
    for c in sel["heavy"]:
        s = df[c].astype("boolean")
        cols[c] = [None if x is pd.NA else int(x) for x in s.tolist()]
    # mm: label 0.1 mm/h, accumulations 1 mm
    for c in sel["label"] + sel["mm"]:
        v = df[c].astype("float64").to_numpy()
        if c in sel["label"]:
            cols[c] = [None if np.isnan(x) else float(round(x, 1)) for x in v]
        else:
            cols[c] = [None if np.isnan(x) else int(np.rint(x)) for x in v]
        reasons[c] = [rindex[MM_REASON] if np.isnan(x) else 0 for x in v]
    icon_index = {c: i for i, c in enumerate(ICON_CODES)}
    for c in sel["icon"]:
        s = df[c].astype(str)
        unknown = set(s.unique()) - set(icon_index)
        assert not unknown, (c, unknown)
        cols[c] = s.map(icon_index).astype(int).tolist()
    const = {}
    for c in sel["label_meta"]:
        u = df[c].astype(str).unique().tolist()
        const[c] = u[0] if len(u) == 1 else u
    t_local = df["t0_local"].iloc[::npix].astype(str).tolist()
    block = {
        "schema": SCHEMA,
        **extra,
        "layout": "flat arrays, index = t_index * n_pixels + pixel_index",
        "t0_utc": [t.strftime("%Y-%m-%dT%H:%MZ") for t in t0],
        "t0_local": t_local,
        "pixels": pix,
        "rows": nt * npix,
        "const": const,
        "reason_codes": rcodes,
        "icon_codes": ICON_CODES,
        "cols": cols,
        "reasons": reasons,
    }
    del df
    return block, pixels


# ----------------------------------------------------------------------------- news (evidence catalog)
def cut_words(s: str, n: int = NEWS_MAX_WORDS) -> str:
    return " ".join(s.split()[:n])


def build_news() -> list[dict]:
    ev = pd.read_parquet(E / "events.parquet")
    ov = pd.read_parquet(E / "review_overlay.parquet", columns=["record_id", "review_effective"])
    ovm = dict(zip(ov["record_id"], ov["review_effective"]))
    # overlay is the source of the review value; events.review_effective must agree where both exist
    eff = [ovm.get(r, e) for r, e in zip(ev["silver_record_id"], ev["review_effective"])]
    mismatch = sum(1 for r, e in zip(ev["silver_record_id"], ev["review_effective"])
                   if r in ovm and isinstance(e, str) and ovm[r] != e)
    assert mismatch == 0, f"review_effective mismatch events vs overlay: {mismatch}"
    ev = ev.assign(review_effective=eff)
    ev = ev[ev["review_effective"].isin(NEWS_ALLOWED_REVIEW)]
    keep_text = ["source_name", "source_uri", "event_type", "feature_name", "location_text_verbatim",
                 "temporal_text", "rain_period_text", "flood_depth_text", "location_level", "confidence",
                 "review_effective"]
    out = []
    for r in ev.sort_values(["event_date_start", "silver_record_id"]).itertuples(index=False):
        d = r._asdict()
        item = {"id": d["silver_record_id"]}
        for c in keep_text:
            v = d.get(c)
            if isinstance(v, str) and v.strip():
                item[c] = v if c == "source_uri" else cut_words(v)
        for c in ("event_date_start", "event_date_end"):
            v = d.get(c)
            item[c] = None if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)[:10]
        for c in ("rainfall_mm", "flood_depth_m"):
            v = d.get(c)
            if v is not None and not (isinstance(v, float) and np.isnan(v)):
                item[c] = float(v)
        px = d.get("rain_pixel_ids")
        item["rain_pixel_ids"] = [] if px is None else [int(x) for x in list(px)]
        item["historical"] = bool(item["event_date_start"] and int(item["event_date_start"][:4]) < HISTORICAL_BEFORE_YEAR)
        for f in NEWS_FORBIDDEN:
            item.pop(f, None)
        out.append(item)
    return out


# ----------------------------------------------------------------------------- geometry
def geo_to_bytes(gdf, props: list[str]) -> bytes:
    import shapely
    feats = []
    for r in gdf.itertuples(index=False):
        g = shapely.set_precision(r.geometry, 1e-5)
        feats.append({"type": "Feature", "properties": {p: getattr(r, p) for p in props},
                      "geometry": json.loads(shapely.to_geojson(g))})
    return dumps({"type": "FeatureCollection", "features": feats})


def build_geo() -> tuple[bytes, bytes, int, int, dict]:
    import geopandas as gpd
    b = gpd.read_file(R / "hanoi_city_boundary.geojson")
    b["geometry"] = b.geometry.simplify(0.001, preserve_topology=True)
    b["name"] = "Hà Nội"
    a = gpd.read_file(R / "hanoi_city_admin_osm_20261012.gpkg")
    hn = a[(a["level"].astype(str) == "4") & (a["era"] == "current") & (a["name"] == "Thành phố Hà Nội")]
    assert len(hn) == 1, len(hn)
    w = a[(a["level"].astype(str) == "6") & (a["era"] == "current")].copy()
    w = w[w.representative_point().within(hn.geometry.iloc[0])].copy()
    w["geometry"] = w.geometry.simplify(0.0003, preserve_topology=True)
    w["kind"] = w["name"].str.split().str[0]
    w["osm_id"] = w["osm_id"].astype(str)
    w["name_en"] = w["name_en"].where(w["name_en"].notna(), None)
    w = w.sort_values("name")
    info = {"wards_filter": "OSM admin level 6, era current, representative point inside OSM 'Thành phố Hà Nội' (level 4, current)",
            "wards_kinds": w["kind"].value_counts().to_dict()}
    return (geo_to_bytes(b, ["name"]), geo_to_bytes(w, ["osm_id", "name", "name_en", "kind"]), len(b), len(w), info)


# ----------------------------------------------------------------------------- main
def main() -> int:
    manifest = load_json(S / "_manifest.json")
    dictionary = load_json(S / "column_dictionary.json")
    index = load_json(S / "events/index.json")
    print("columns in column_dictionary.json:", len(dictionary))
    print(", ".join(dictionary))
    sel = select_columns(dictionary)
    print("\nweb-v1 selected:", json.dumps(sel))
    rcodes = reason_codes(dictionary)
    print("reason codes:", rcodes)

    print("verifying sha256 of", len(manifest["files"]), "partitions ...")
    verify_sources(manifest)
    print("sources OK; rss", round(rss_mb()), "MB")

    files: dict[str, dict] = {}

    def emit(rel: str, data: bytes, rows: int):
        write_atomic(OUT / rel, data)
        files[rel] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                      "gzip_bytes": len(gzip.compress(data, 9)), "rows": rows}

    pixel_ids, pixels = None, None
    season = sorted(k for k in manifest["files"] if k.startswith("season/"))
    max_rss = 0.0
    for rel in season:
        day = rel.split("date=")[1].split("/")[0]
        block, px = build_block(S / rel, sel, rcodes, pixel_ids, {"date_utc": day, "event": "season"})
        if pixel_ids is None:
            pixel_ids, pixels = block["pixels"], px
        emit(f"days/{day}.json", dumps(block), block["rows"])
        del block
        max_rss = max(max_rss, check_rss(day))
    print(f"{len(season)} days written; max rss {max_rss:.0f} MB")

    yrel = index["events"]["yagi"]["file"]
    block, _ = build_block(S / yrel, sel, rcodes, pixel_ids,
                           {"event": "yagi", "days_local": index["events"]["yagi"]["days_local"]})
    emit("events/yagi.json", dumps(block), block["rows"])
    del block
    max_rss = max(max_rss, check_rss("yagi"))

    emit("pixels.json", dumps({"schema": SCHEMA, "pixels": pixels}), len(pixels))

    events = []
    for eid, e in index["events"].items():
        item = {"id": eid, "days_local": e["days_local"], "label_product": e.get("label_product")}
        if eid == "yagi":
            item.update(file="events/yagi.json", sources=e.get("sources"))
        else:
            item.update(day_files=[f"days/{p.split('date=')[1].split('/')[0]}.json" for p in e["partitions"]],
                        filter="t0_local starts with one of days_local",
                        t0_utc_from=e.get("t0_utc_from"), t0_utc_to=e.get("t0_utc_to"))
        events.append(item)
    emit("events.json", dumps({"schema": SCHEMA, "events": events,
                               "wettest_definition": index.get("wettest_definition")}), len(events))

    news = build_news()
    emit("news.json", dumps({"schema": SCHEMA, "max_words_per_text_field": NEWS_MAX_WORDS,
                             "review_effective_kept": list(NEWS_ALLOWED_REVIEW),
                             "historical_rule": f"event_date_start before {HISTORICAL_BEFORE_YEAR}-01-01",
                             "wording": "Evidence catalog; absence of evidence is not absence of flooding; no flood probability.",
                             "items": news}), len(news))
    max_rss = max(max_rss, check_rss("news"))

    bnd, wards, nb, nw, ginfo = build_geo()
    emit("boundary.geojson", bnd, nb)
    emit("wards.geojson", wards, nw)
    max_rss = max(max_rss, check_rss("geo"))

    replay_card = __import__("yaml").safe_load(open(REPO / "docs/metadata/datasets/replay.yaml", encoding="utf-8"))
    him_card = __import__("yaml").safe_load(open(REPO / "docs/metadata/datasets/himawari9.yaml", encoding="utf-8"))
    osm_prov = load_json(R / "hanoi_city_admin_osm_20261012.provenance.json")
    bnd_prov = load_json(R / "hanoi_city_boundary.provenance.json")
    out_manifest = {
        "schema": SCHEMA,
        "banner": BANNER,
        "banner_required": True,
        "attribution": {
            "replay": find_key(replay_card, "attribution_on_web"),
            "himawari9": find_key(him_card, "attribution_on_web"),
            "wards": f"© {osm_prov['licence']}",
            "boundary": f"geoBoundaries {bnd_prov['boundaryID']} ({bnd_prov['license']})",
        },
        "web_text": manifest.get("web_text"),
        "notes": manifest.get("notes"),
        "source": {
            "package": manifest["package"], "schema": manifest["schema"], "run_id": manifest["run_id"],
            "job": manifest["job"], "code_sha": manifest["code_sha"],
            "manifest_sha256": sha256_file(S / "_manifest.json"),
            "side_files": manifest["side_files"],
            "partitions_verified": len(manifest["files"]),
            "event_catalog": {n: sha256_file(E / n) for n in ("events.parquet", "review_overlay.parquet", "schema.json")},
            "reference": {n: sha256_file(R / n) for n in ("hanoi_city_boundary.geojson", "hanoi_city_admin_osm_20261012.gpkg")},
        },
        "contract": {
            "date_basis": "days/YYYY-MM-DD.json = UTC day of the source partition (t0_utc 00:00..23:30)",
            "columns": sel,
            "probability": "integer percent 0..100 = round(p * 100), p on the p_* scale (never p_raw_*)",
            "label_mmh": "mm/h rounded to 0.1", "accumulations": "mm rounded to 1",
            "null": "a null value always has reason code != 0; reason 0 ('') = value present",
            "reasons_keys": "reasons['<model>_<frame>'] covers p_<model>_2p5_<frame> and p_<model>_7p6_<frame>; reasons['<mm column>'] covers that column",
            "reason_codes": rcodes, "icon_codes": ICON_CODES,
            "excluded": "gsmap_gc_mmh, gsmap_age_min, p_raw_*, m1b / m2 columns, 0.5 mm/h threshold",
            "geo": ginfo,
        },
        "files": files,
    }
    write_atomic(OUT / "manifest.json", json.dumps(out_manifest, ensure_ascii=False, indent=1).encode("utf-8"))

    days = [v for k, v in files.items() if k.startswith("days/")]
    total = sum(v["bytes"] for v in files.values()) + (OUT / "manifest.json").stat().st_size
    print(f"files: {len(files) + 1}; total {total / 1e6:.2f} MB; "
          f"day gzip mean {np.mean([d['gzip_bytes'] for d in days]) / 1e3:.1f} KB, max {max(d['gzip_bytes'] for d in days) / 1e3:.1f} KB; "
          f"news {len(news)}; wards {nw}; max rss {max_rss:.0f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
