"""P4H H2 — NOAA ISatSS Himawari-9 tiles (AHI-L2-FLDK-ISatSS, Sectorized_CMI) -> per-scan 0.1 deg Silver statistics.

Everything that determines the bytes of the Himawari Silver, the Bronze manifest and the Bronze crops lives in this
module (its sha256 = `silver_code_sha`, written into every dq.json; the backfill refuses to adopt a day written by
other code). Pre-registered rules: configs/model_p4h.yaml `pre_registered` (hash c991d867…, DECISIONS D244).

* Reader (h5py, from bytes): Sectorized_CMI int16 + scale_factor/add_offset from its attributes; invalid if
  raw == -32768 or BT = raw * scale_factor + add_offset outside [150, 350] K -> NaN (himawari_source.invalid_value_rule).
  Header: tile_row_offset / tile_column_offset (global attributes), x / y (int16 + scale/offset, microradian) and
  fixedgrid_projection (geostationary, sweep y).
* Geolocation: exact closed-form geostationary inverse/forward on the ellipsoid (the PROJ `geos` formulas, sweep y);
  pyproj is not a runner dependency. Checked against pyproj (when installed) and the tile centres of the headers.
* Grid: the 0.1 deg domain grid of src/gold/features.py:28-41 (lat_idx_min 1095, lon_idx_min 2843, 30 x 28 cells;
  pixel_id = lat_idx * 3600 + lon_idx). A 2 km pixel belongs to the cell containing its centre.
* Windows (aggregation): cell, n3x3, n5x5 = 2 km pixels of the 1 / 3x3 / 5x5 block of cells centred on the cell,
  clipped to the 30 x 28 domain; NaN if < 50 % of the window's pixels are valid (valid in every band the statistic
  uses); fractions over valid pixels; p10 = numpy.percentile(..., 10) (linear).
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------------------------- constants
BUCKET_URL = "https://noaa-himawari9.s3.amazonaws.com"
PRODUCT = "AHI-L2-FLDK-ISatSS"
CHANNELS = {"b13": "C13", "b08": "C08"}
TILES = ("T016", "T017", "T026", "T027")
# H0b layout (reports/p4h/h0b_probe.json geometry; T016 / T027 from headers, T017 / T026 row-major numbering)
EXPECTED_OFFSETS = {"T016": (1100, 550), "T017": (1100, 1100), "T026": (1650, 550), "T027": (1650, 1100)}
INT16_INVALID = -32768
BT_RANGE_K = (150.0, 350.0)
MIN_VALID_SHARE = 0.5
AVAIL_FLOOR_MIN = 20
KEY_RE = re.compile(r"OR_HFD-(?P<res>\d{3})-B(?P<bits>\d{2})-M1(?P<ch>C\d{2})-(?P<tile>T\d{3})_GH9_"
                    r"s(?P<s>\d{14})_c(?P<c>\d{14})\.nc$")
# 0.1 deg domain grid = src/gold/features.py:28-41 (Grid dataclass); repeated here so that the runner does not import
# the Gold feature code; tests/test_himawari_isatss.py checks the identity with features.Grid
LAT_IDX_MIN, LON_IDX_MIN, N_LAT, N_LON, RES = 1095, 2843, 30, 28, 0.1
STATS_B13 = ("b13_min", "b13_mean", "b13_p10", "frac_lt235", "frac_lt220")
WINDOWS = ("cell", "n3x3", "n5x5")
STAT_COLUMNS = ([s for s in STATS_B13] + [f"{s}_n3x3" for s in STATS_B13] + [f"{s}_n5x5" for s in STATS_B13]
                + ["b08_mean", "wv_ir_max", "wv_ir_min", "wv_ir_max_n3x3"])          # 19 (H1 design, H-a 15 + H-c 4)
NVALID_COLUMNS = ["n_px_cell", "n_px_n3x3", "n_px_n5x5", "n_valid_b13_cell", "n_valid_b13_n3x3", "n_valid_b13_n5x5",
                  "n_valid_b08_cell", "n_valid_wv_cell", "n_valid_wv_n3x3"]


def silver_code_sha() -> str:
    return hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]


# ---------------------------------------------------------------------------------------------- keys / times
def parse_stime(s: str) -> datetime:
    """'sYYYYJJJHHMMSSt' digits (14) -> UTC datetime (tenths of seconds dropped)."""
    y, doy, hh, mm, ss = int(s[0:4]), int(s[4:7]), int(s[7:9]), int(s[9:11]), int(s[11:13])
    return datetime(y, 1, 1, hh, mm, ss, tzinfo=timezone.utc) + timedelta(days=doy - 1)


def parse_key(key: str) -> dict | None:
    m = KEY_RE.search(key)
    if not m:
        return None
    d = m.groupdict()
    return {"res": d["res"], "bits": d["bits"], "channel": d["ch"], "tile": d["tile"], "s_time": parse_stime(d["s"]),
            "c_time": parse_stime(d["c"])}


def available_time(key_time: datetime, last_modified: list[datetime]) -> datetime:
    """Pre-registered (availability.available_time): max(key_time + 20 min, latest LastModified of the used objects)."""
    return max([key_time + timedelta(minutes=AVAIL_FLOOR_MIN), *last_modified])


# ---------------------------------------------------------------------------------------------- reader
class TileError(ValueError):
    """Object unreadable or not of the expected layout (the scan is then unusable)."""


class LayoutError(RuntimeError):
    """Tile offsets or geometry differ from the H0b layout: stop the job (never silently re-mapped)."""


def _a(v) -> float:
    return float(np.asarray(v).ravel()[0])


def _s(v) -> str:
    if isinstance(v, bytes):
        return v.decode("utf-8", "replace")
    if isinstance(v, np.ndarray):
        v = v.ravel()[0]
        return v.decode() if isinstance(v, bytes) else str(v)
    return str(v)


@dataclass
class Tile:
    channel: str
    tile: str
    raw: np.ndarray            # int16 [rows, cols]
    bt: np.ndarray             # float32 K, NaN where invalid
    scale_factor: float
    add_offset: float
    row_offset: int
    col_offset: int
    geom: tuple                # (x_scale, x_offset, y_scale, y_offset, lon_0, h, a, b, sweep) microradian / metres
    x_index: np.ndarray        # int global column index of each tile column
    y_index: np.ndarray        # int global row index of each tile row


def bt_from_raw(raw: np.ndarray, scale_factor: float, add_offset: float) -> np.ndarray:
    """Pre-registered invalid rule: raw == -32768 or BT outside [150, 350] K -> NaN."""
    bt = raw.astype("float64") * scale_factor + add_offset
    bad = (raw == INT16_INVALID) | (bt < BT_RANGE_K[0]) | (bt > BT_RANGE_K[1]) | ~np.isfinite(bt)
    bt[bad] = np.nan
    return bt.astype("float32")


def read_tile(data: bytes, channel: str | None = None, tile: str | None = None) -> Tile:
    import h5py
    try:
        with h5py.File(io.BytesIO(data), "r") as h:
            ds = h["Sectorized_CMI"]
            if ds.dtype != np.int16:
                raise TileError(f"Sectorized_CMI dtype {ds.dtype}, expected int16")
            if "_Unsigned" in ds.attrs and _s(ds.attrs["_Unsigned"]).lower() == "true":
                raise TileError("Sectorized_CMI declares _Unsigned = true (unexpected encoding)")
            raw = ds[()]
            sf, ao = _a(ds.attrs["scale_factor"]), _a(ds.attrs["add_offset"])
            ga = h.attrs
            ro, co = int(_a(ga["tile_row_offset"])), int(_a(ga["tile_column_offset"]))
            ch = f"C{int(_a(ga['channel_id'])):02d}" if "channel_id" in ga else channel
            xs, ys = h["x"], h["y"]
            xi, yi = xs[()].astype("int64"), ys[()].astype("int64")
            p = h["fixedgrid_projection"].attrs
            geom = (round(_a(xs.attrs["scale_factor"]), 12), round(_a(xs.attrs["add_offset"]), 9),
                    round(_a(ys.attrs["scale_factor"]), 12), round(_a(ys.attrs["add_offset"]), 9),
                    _a(p["longitude_of_projection_origin"]), _a(p["perspective_point_height"]),
                    _a(p["semi_major"]), _a(p["semi_minor"]), _s(p["sweep_angle_axis"]))
    except TileError:
        raise
    except Exception as e:                                         # noqa: BLE001 - any decode problem = unreadable
        raise TileError(f"unreadable ISatSS tile: {e!r}"[:300]) from e
    if raw.ndim != 2 or raw.shape != (len(yi), len(xi)):
        raise TileError(f"shape {raw.shape} vs x {len(xi)} / y {len(yi)}")
    if channel and ch != channel:
        raise TileError(f"channel_id {ch} != key channel {channel}")
    if not (np.array_equal(xi, co + np.arange(len(xi))) and np.array_equal(yi, ro + np.arange(len(yi)))):
        raise TileError("x / y indices are not tile_column_offset / tile_row_offset + 0..n-1")
    return Tile(ch, tile or "", raw, bt_from_raw(raw, sf, ao), sf, ao, ro, co, geom, xi, yi)


# ---------------------------------------------------------------------------------------------- geolocation
def _consts(geom: tuple) -> dict:
    lon0, h, a, b, sweep = geom[4:9]
    if sweep != "y":
        raise LayoutError(f"sweep_angle_axis {sweep!r}, expected 'y' (Himawari)")
    rg = 1.0 + h / a
    return {"lon0": lon0, "rg": rg, "rp": b / a, "rp2": (b / a) ** 2, "rpi2": (a / b) ** 2, "C": rg * rg - 1.0}


def geos_inverse(x_rad, y_rad, geom: tuple) -> tuple[np.ndarray, np.ndarray]:
    """Scan angles (radians) -> geodetic lat/lon (degrees); NaN off the Earth disk. PROJ geos e_inverse, sweep y."""
    k_ = _consts(geom)
    x, y = np.asarray(x_rad, "float64"), np.asarray(y_rad, "float64")
    vx = -1.0
    vy = np.tan(x)
    vz = np.tan(y) * np.hypot(1.0, vy)
    aa = vy * vy + (vz / k_["rp"]) ** 2 + vx * vx
    bb = 2.0 * k_["rg"] * vx
    det = bb * bb - 4.0 * aa * k_["C"]
    with np.errstate(invalid="ignore"):
        k = (-bb - np.sqrt(det)) / (2.0 * aa)
    X, Y, Z = k_["rg"] + k * vx, vy * k, vz * k
    lam = np.arctan2(Y, X)
    phi = np.arctan(Z * np.cos(lam) / X)
    phi = np.arctan(k_["rpi2"] * np.tan(phi))
    lat, lon = np.degrees(phi), np.degrees(lam) + k_["lon0"]
    off = ~(det >= 0)
    return np.where(off, np.nan, lat), np.where(off, np.nan, lon)


def geos_forward(lat_deg, lon_deg, geom: tuple) -> tuple[np.ndarray, np.ndarray]:
    """Geodetic lat/lon (degrees) -> scan angles x, y (radians). PROJ geos e_forward, sweep y (no visibility test)."""
    k_ = _consts(geom)
    lam = np.radians(np.asarray(lon_deg, "float64") - k_["lon0"])
    phi = np.arctan(k_["rp2"] * np.tan(np.radians(np.asarray(lat_deg, "float64"))))
    r = k_["rp"] / np.hypot(k_["rp"] * np.cos(phi), np.sin(phi))
    vx, vy, vz = r * np.cos(lam) * np.cos(phi), r * np.sin(lam) * np.cos(phi), r * np.sin(phi)
    tmp = k_["rg"] - vx
    return np.arctan(vy / tmp), np.arctan(vz / np.hypot(vy, tmp))


def index_to_angle(col, row, geom: tuple) -> tuple[np.ndarray, np.ndarray]:
    """Global column / row index (int16 x / y of the file) -> scan angles in radians (x = idx * scale + offset, urad)."""
    xs, xo, ys, yo = geom[:4]
    return (np.asarray(col, "float64") * xs + xo) * 1e-6, (np.asarray(row, "float64") * ys + yo) * 1e-6


def angle_to_index(x_rad, y_rad, geom: tuple) -> tuple[np.ndarray, np.ndarray]:
    xs, xo, ys, yo = geom[:4]
    return (np.asarray(x_rad) * 1e6 - xo) / xs, (np.asarray(y_rad) * 1e6 - yo) / ys


# ---------------------------------------------------------------------------------------------- domain mapping
def cell_of(lat, lon) -> tuple[np.ndarray, np.ndarray]:
    """(i, j) of the 0.1 deg domain cell containing (lat, lon); outside the 30 x 28 domain -> -1."""
    li = np.floor((np.asarray(lat) + 90.0) / RES).astype("float64")
    lj = np.floor((np.asarray(lon) + 180.0) / RES).astype("float64")
    i, j = li - LAT_IDX_MIN, lj - LON_IDX_MIN
    ok = np.isfinite(i) & np.isfinite(j) & (i >= 0) & (i < N_LAT) & (j >= 0) & (j < N_LON)
    return np.where(ok, i, -1).astype("int64"), np.where(ok, j, -1).astype("int64")


def pixel_id(i, j):
    return (np.asarray(i, "int64") + LAT_IDX_MIN) * 3600 + np.asarray(j, "int64") + LON_IDX_MIN


def pixel_ij(pid) -> tuple[np.ndarray, np.ndarray]:
    p = np.asarray(pid, "int64")
    return p // 3600 - LAT_IDX_MIN, p % 3600 - LON_IDX_MIN


@dataclass
class DomainMap:
    geom: tuple
    rows: tuple[int, int]          # global row range of the crop window, inclusive
    cols: tuple[int, int]          # global column range, inclusive
    cell_i: np.ndarray             # [H, W] cell row of each crop pixel (-1 outside the domain)
    cell_j: np.ndarray
    lat: np.ndarray
    lon: np.ndarray
    windows: dict                  # pixel_id -> {"cell": idx, "n3x3": idx, "n5x5": idx} flat crop indices

    @property
    def shape(self) -> tuple[int, int]:
        return self.rows[1] - self.rows[0] + 1, self.cols[1] - self.cols[0] + 1


def domain_window(geom: tuple, margin: int = 2) -> tuple[tuple[int, int], tuple[int, int]]:
    """Global row / column range covering every 2 km pixel whose centre lies in the 30 x 28 cell domain (boundary
    projected densely with geos_forward, + margin pixels)."""
    la0, la1 = (LAT_IDX_MIN * RES - 90.0, (LAT_IDX_MIN + N_LAT) * RES - 90.0)
    lo0, lo1 = (LON_IDX_MIN * RES - 180.0, (LON_IDX_MIN + N_LON) * RES - 180.0)
    t = np.linspace(0.0, 1.0, 301)
    lat = np.r_[la0 + 0 * t, la1 + 0 * t, la0 + (la1 - la0) * t, la0 + (la1 - la0) * t]
    lon = np.r_[lo0 + (lo1 - lo0) * t, lo0 + (lo1 - lo0) * t, lo0 + 0 * t, lo1 + 0 * t]
    c, r = angle_to_index(*geos_forward(lat, lon, geom), geom)
    return ((int(math.floor(r.min())) - margin, int(math.ceil(r.max())) + margin),
            (int(math.floor(c.min())) - margin, int(math.ceil(c.max())) + margin))


def build_domain_map(geom: tuple, silver_pixels: np.ndarray) -> DomainMap:
    rows, cols = domain_window(geom)
    rr, cc = np.meshgrid(np.arange(rows[0], rows[1] + 1), np.arange(cols[0], cols[1] + 1), indexing="ij")
    lat, lon = geos_inverse(*index_to_angle(cc, rr, geom), geom)
    ci, cj = cell_of(lat, lon)
    flat_i, flat_j = ci.ravel(), cj.ravel()
    cells: dict[tuple[int, int], np.ndarray] = {}
    order = np.argsort(flat_i * 1000 + flat_j, kind="stable")
    key = (flat_i * 1000 + flat_j)[order]
    bounds = np.flatnonzero(np.diff(key)) + 1
    for grp in np.split(order, bounds):
        i0, j0 = int(flat_i[grp[0]]), int(flat_j[grp[0]])
        if i0 >= 0:
            cells[(i0, j0)] = np.sort(grp)
    if len(cells) != N_LAT * N_LON:
        raise LayoutError(f"crop window covers {len(cells)} of {N_LAT * N_LON} domain cells")
    win = {}
    pi, pj = pixel_ij(silver_pixels)
    for pid, i, j in zip(np.asarray(silver_pixels, "int64"), pi, pj):
        w = {}
        for name, r in (("cell", 0), ("n3x3", 1), ("n5x5", 2)):
            parts = [cells[(a, b)] for a in range(i - r, i + r + 1) for b in range(j - r, j + r + 1)
                     if 0 <= a < N_LAT and 0 <= b < N_LON]
            w[name] = np.sort(np.concatenate(parts))
        win[int(pid)] = w
    return DomainMap(geom, rows, cols, ci, cj, lat.astype("float32"), lon.astype("float32"), win)


def check_offsets(tiles: dict) -> dict:
    """tiles: {(channel, tile): Tile}. Offsets must equal the H0b layout; geometry identical across tiles."""
    seen = {}
    for (ch, t), tl in tiles.items():
        seen[f"{ch}-{t}"] = [tl.row_offset, tl.col_offset]
        if (tl.row_offset, tl.col_offset) != EXPECTED_OFFSETS[t]:
            raise LayoutError(f"{ch}-{t} offsets ({tl.row_offset}, {tl.col_offset}) != H0b {EXPECTED_OFFSETS[t]}")
    geoms = {tl.geom for tl in tiles.values()}
    if len(geoms) != 1:
        raise LayoutError(f"tiles of one scan differ in geometry: {sorted(map(str, geoms))[:2]}")
    return seen


def assemble(tiles: dict, channel: str, dm: DomainMap, field: str = "bt") -> np.ndarray:
    """Crop window [H, W] of one channel from its 4 tiles (field 'bt' float32 NaN or 'raw' int16)."""
    H, W = dm.shape
    out = np.full((H, W), np.nan if field == "bt" else INT16_INVALID, dtype="float32" if field == "bt" else "int16")
    filled = np.zeros((H, W), bool)
    for (ch, _t), tl in tiles.items():
        if ch != channel:
            continue
        a = getattr(tl, field)
        r0, r1 = max(dm.rows[0], tl.row_offset), min(dm.rows[1], tl.row_offset + a.shape[0] - 1)
        c0, c1 = max(dm.cols[0], tl.col_offset), min(dm.cols[1], tl.col_offset + a.shape[1] - 1)
        if r0 > r1 or c0 > c1:
            continue
        out[r0 - dm.rows[0]:r1 - dm.rows[0] + 1, c0 - dm.cols[0]:c1 - dm.cols[0] + 1] = \
            a[r0 - tl.row_offset:r1 - tl.row_offset + 1, c0 - tl.col_offset:c1 - tl.col_offset + 1]
        filled[r0 - dm.rows[0]:r1 - dm.rows[0] + 1, c0 - dm.cols[0]:c1 - dm.cols[0] + 1] = True
    if not filled.all():
        raise LayoutError(f"crop window of {channel} not covered by the tiles ({int((~filled).sum())} px missing)")
    return out


# ---------------------------------------------------------------------------------------------- statistics
def _b13_stats(v: np.ndarray, n_total: int) -> tuple[list[float], int]:
    ok = v[np.isfinite(v)]
    if n_total == 0 or ok.size < MIN_VALID_SHARE * n_total:
        return [np.nan] * 5, int(ok.size)
    o = ok.astype("float64")
    return [float(o.min()), float(o.mean()), float(np.percentile(o, 10)), float((o < 235.0).mean()),
            float((o < 220.0).mean())], int(ok.size)


def scan_stats(bt13: np.ndarray, bt08: np.ndarray, dm: DomainMap) -> dict[str, np.ndarray]:
    """19 statistics + valid counts for every Silver pixel of one scan (arrays aligned with sorted pixel ids)."""
    f13, f08 = bt13.ravel(), bt08.ravel()
    wv = f08.astype("float64") - f13.astype("float64")             # NaN unless both bands valid
    pids = sorted(dm.windows)
    cols = {c: np.full(len(pids), np.nan) for c in STAT_COLUMNS}
    nv = {c: np.zeros(len(pids), "int32") for c in NVALID_COLUMNS}
    for k, pid in enumerate(pids):
        w = dm.windows[pid]
        for name, suf in (("cell", ""), ("n3x3", "_n3x3"), ("n5x5", "_n5x5")):
            idx = w[name]
            vals, n = _b13_stats(f13[idx], idx.size)
            for s, x in zip(STATS_B13, vals):
                cols[s + suf][k] = x
            nv[f"n_px_{name}"][k] = idx.size
            nv[f"n_valid_b13_{name}"][k] = n
        idx = w["cell"]
        v8 = f08[idx]
        ok8 = v8[np.isfinite(v8)]
        nv["n_valid_b08_cell"][k] = ok8.size
        if ok8.size >= MIN_VALID_SHARE * idx.size and idx.size:
            cols["b08_mean"][k] = float(ok8.astype("float64").mean())
        d = wv[idx]
        okd = d[np.isfinite(d)]
        nv["n_valid_wv_cell"][k] = okd.size
        if okd.size >= MIN_VALID_SHARE * idx.size and idx.size:
            cols["wv_ir_max"][k], cols["wv_ir_min"][k] = float(okd.max()), float(okd.min())
        idx3 = w["n3x3"]
        d3 = wv[idx3]
        ok3 = d3[np.isfinite(d3)]
        nv["n_valid_wv_n3x3"][k] = ok3.size
        if ok3.size >= MIN_VALID_SHARE * idx3.size and idx3.size:
            cols["wv_ir_max_n3x3"][k] = float(ok3.max())
    return {"pixel_id": np.asarray(pids, "int64"), **cols, **nv}


def domain_invalid_counts(bt13: np.ndarray, bt08: np.ndarray, dm: DomainMap) -> tuple[int, int, int]:
    """(invalid B13 px, invalid B08 px, domain px) over the 2 km pixels whose centre lies in the 30 x 28 domain."""
    m = dm.cell_i >= 0
    return int((~np.isfinite(bt13[m])).sum()), int((~np.isfinite(bt08[m])).sum()), int(m.sum())


# ---------------------------------------------------------------------------------------------- serialisation
def _parquet_bytes(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    df.to_parquet(buf, index=False, compression="zstd")
    return buf.getvalue()


def silver_frame(rows: list[dict]) -> pd.DataFrame:
    """rows: one dict per usable scan: scan_key_time, available_time, lastmod_max, n_objects, stats (scan_stats)."""
    parts = []
    for r in rows:
        s = r["stats"]
        n = len(s["pixel_id"])
        f = pd.DataFrame({"pixel_id": s["pixel_id"],
                          "scan_key_time": pd.Series([r["scan_key_time"]] * n, dtype="datetime64[us, UTC]"),
                          "available_time": pd.Series([r["available_time"]] * n, dtype="datetime64[us, UTC]"),
                          "lastmod_max": pd.Series([r["lastmod_max"]] * n, dtype="datetime64[us, UTC]"),
                          "n_objects": np.int16(r["n_objects"])})
        for c in STAT_COLUMNS:
            f[c] = s[c].astype("float32")
        for c in NVALID_COLUMNS:
            f[c] = s[c].astype("int16")
        parts.append(f)
    if not parts:
        return pd.DataFrame()
    return pd.concat(parts, ignore_index=True).sort_values(["scan_key_time", "pixel_id"]).reset_index(drop=True)


def silver_bytes(rows: list[dict]) -> bytes:
    return _parquet_bytes(silver_frame(rows))


MANIFEST_COLUMNS = ["scan_key_time", "channel", "tile", "key", "size", "etag", "last_modified", "sha256",
                    "latency_min", "scale_factor", "add_offset", "tile_row_offset", "tile_col_offset", "used",
                    "note"]


def manifest_bytes(objs: list[dict]) -> bytes:
    df = pd.DataFrame(objs, columns=MANIFEST_COLUMNS)
    for c in ("scan_key_time", "last_modified"):
        df[c] = pd.to_datetime(df[c], utc=True).astype("datetime64[us, UTC]")
    df = df.sort_values(["scan_key_time", "channel", "tile", "key"]).reset_index(drop=True)
    return _parquet_bytes(df)


def crops_bytes(dm: DomainMap, scans: list[dict]) -> bytes:
    """Deterministic compressed .npz (zip entries with a fixed timestamp): raw int16 crops of both bands per usable
    scan + scale/offset + key times + the crop window (np.load reads it)."""
    arrays = {
        "scan_key_time_unix_s": np.asarray([int(s["scan_key_time"].timestamp()) for s in scans], "int64"),
        "b13_raw": np.stack([s["raw13"] for s in scans]) if scans else np.zeros((0, *dm.shape), "int16"),
        "b08_raw": np.stack([s["raw08"] for s in scans]) if scans else np.zeros((0, *dm.shape), "int16"),
        "scale_offset_b13": np.asarray([s["so13"] for s in scans], "float64").reshape(-1, 2),
        "scale_offset_b08": np.asarray([s["so08"] for s in scans], "float64").reshape(-1, 2),
        "window_rows_cols": np.asarray([*dm.rows, *dm.cols], "int64"),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, arr in arrays.items():
            zi = zipfile.ZipInfo(f"{name}.npy", date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            b = io.BytesIO()
            np.lib.format.write_array(b, np.ascontiguousarray(arr), allow_pickle=False)
            z.writestr(zi, b.getvalue(), compresslevel=6)
    return buf.getvalue()


def dq_record(day: str, expected: int, listed: list[str], usable: list[str], missing: list[str], silver: pd.DataFrame,
              latencies: list[float], scale_offsets: dict, invalid: dict, notes: dict) -> dict:
    lat = np.asarray(latencies, "float64")

    def q(p):
        return round(float(np.percentile(lat, p)), 3) if lat.size else None
    nan_share = {c: (round(float(silver[c].isna().mean()), 6) if len(silver) else None) for c in STAT_COLUMNS}
    return {"source": "himawari9_isatss", "date": day, "status": notes.get("status", "ok"),
            "scans_expected": expected, "scans_listed": len(listed), "scans_present": len(usable),
            "scans_usable": len(usable), "missing_hhmm": missing, "rows": int(len(silver)),
            "nan_count_b13": invalid.get("b13", 0), "nan_count_b08": invalid.get("b08", 0),
            "domain_px_per_scan": invalid.get("domain_px"), "nan_share": nan_share,
            "latency_min_used_objects": {"n": int(lat.size), "min": q(0), "median": q(50), "p95": q(95),
                                         "p99": q(99), "max": q(100), "n_gt20": int((lat > 20).sum()),
                                         "n_gt30": int((lat > 30).sum())},
            "scale_offset_seen": {k: sorted(map(list, v)) for k, v in scale_offsets.items()},
            "silver_code_sha": silver_code_sha(), **{k: v for k, v in notes.items() if k != "status"}}


def dq_bytes(dq: dict) -> bytes:
    return json.dumps(dq, indent=1, sort_keys=True, default=str).encode()
