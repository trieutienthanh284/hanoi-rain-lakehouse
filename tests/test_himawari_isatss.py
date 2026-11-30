"""P4H H2 — ISatSS reader, invalid rule, geostationary geolocation, crop + 0.1 deg cell assignment, the 19 Silver
statistics with the pre-registered window / 50 % / both-valid rules, availability time and deterministic serialisation.
Synthetic data only (h5py tiles at the real H0b layout); no network."""
import io
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import _himawari_fakes as FK  # noqa: E402

from src.ingestion import himawari_isatss as I  # noqa: E402

G = FK.GEOM


def test_grid_constants_equal_gold_grid():
    from src.gold import features as F
    g = F.Grid()
    assert (I.LAT_IDX_MIN, I.LON_IDX_MIN, I.N_LAT, I.N_LON, I.RES) == (g.lat_idx_min, g.lon_idx_min, g.n_lat,
                                                                          g.n_lon, g.res)
    pid = np.array([1102 * 3600 + 2850, 1124 * 3600 + 2870])
    i, j = I.pixel_ij(pid)
    gi, gj = g.ij(pid)
    assert np.array_equal(i, gi) and np.array_equal(j, gj)
    lat, lon = g.latlon(pid)
    ci, cj = I.cell_of(lat, lon)                       # a cell centre lies in its own cell
    assert np.array_equal(ci, gi) and np.array_equal(cj, gj)
    assert np.array_equal(I.pixel_id(ci, cj), pid)


def test_reader_scale_offset_and_invalid_rule():
    raw = np.full((4, 5), 3000, "int16")
    sf, ao = FK.SO["C13"]
    raw[0, 0] = -32768                                  # fill
    raw[0, 1] = int(np.floor((149.99 - ao) / sf))       # < 150 K
    raw[0, 2] = int(np.ceil((150.0 - ao) / sf))         # >= 150 K: valid
    raw[0, 3] = int(np.ceil((350.01 - ao) / sf))        # > 350 K
    raw[0, 4] = int(np.floor((350.0 - ao) / sf))        # <= 350 K: valid
    t = I.read_tile(FK.tile_bytes("C13", "T016", raw=raw), "C13", "T016")
    assert (t.scale_factor, t.add_offset) == (sf, ao) and t.raw.dtype == np.int16
    assert (t.row_offset, t.col_offset) == (1100, 550) and t.geom[8] == "y"
    nan = ~np.isfinite(t.bt)
    assert nan[0].tolist() == [True, True, False, True, False] and not nan[1:].any()
    assert t.bt[1, 1] == pytest.approx(3000 * sf + ao, abs=1e-4)
    assert t.x_index[0] == 550 and t.y_index[-1] == 1103


@pytest.mark.parametrize("kw,msg", [({"unsigned": True}, "_Unsigned"), ({"channel_id": 8}, "channel_id")])
def test_reader_rejects_unexpected_files(kw, msg):
    with pytest.raises(I.TileError, match=msg):
        I.read_tile(FK.tile_bytes("C13", "T016", size=8, **kw), "C13", "T016")
    with pytest.raises(I.TileError):
        I.read_tile(b"not a netcdf file", "C13", "T016")


def test_geolocation_known_points_and_pyproj():
    lat, lon = I.geos_inverse(0.0, 0.0, G)
    assert float(lat) == pytest.approx(0.0, abs=1e-9) and float(lon) == pytest.approx(140.7, abs=1e-9)
    # tile centres written in the headers (reports/p4h/h0b_nc_header.json): index = offset + 275
    for (r, c), (la, lo) in {(1375, 825): (27.934550259632505, 93.44138109521296),
                             (1925, 1375): (15.558583780205865, 113.31000765966428)}.items():
        a, b = I.geos_inverse(*I.index_to_angle(c, r, G), G)
        assert float(a) == pytest.approx(la, abs=2e-3) and float(b) == pytest.approx(lo, abs=2e-3)
    x, y = I.index_to_angle(np.array([1100.0, 1600.0]), np.array([1650.0, 1700.0]), G)
    la, lo = I.geos_inverse(x, y, G)
    fx, fy = I.geos_forward(la, lo, G)
    assert np.allclose(fx, x, atol=1e-12) and np.allclose(fy, y, atol=1e-12)
    off = I.geos_inverse(0.2, 0.0, G)                    # beyond the Earth limb (~0.152 rad)
    assert np.isnan(off[0])
    pyproj = pytest.importorskip("pyproj")
    p = pyproj.Proj(proj="geos", lon_0=140.7, h=35785831.0, a=6378137.0, b=6356752.31414, sweep="y")
    rng = np.random.default_rng(0)
    c, r = rng.uniform(600, 2100, 500), rng.uniform(1100, 2100, 500)
    x, y = I.index_to_angle(c, r, G)
    la, lo = I.geos_inverse(x, y, G)
    plo, pla = p(x * 35785831.0, y * 35785831.0, inverse=True)
    assert np.nanmax(np.abs(la - pla)) < 1e-8 and np.nanmax(np.abs(lo - plo)) < 1e-8


def test_cell_of_boundaries():
    i, j = I.cell_of(np.array([19.5, 19.4999, 22.4999, 22.5, 21.0]), np.array([104.3, 104.3, 107.0999, 105.0, 107.1]))
    assert i.tolist() == [0, -1, 29, -1, -1] and j.tolist() == [0, -1, 27, -1, -1]


def _tiles(so=None):
    return {(ch, t): I.read_tile(FK.tile_bytes(ch, t, so=so), ch, t) for ch in ("C13", "C08") for t in FK.OFFS}


@pytest.fixture(scope="module")
def tiles():
    return _tiles()


@pytest.fixture(scope="module")
def dmap(tiles):
    pix = np.array([I.pixel_id(10, 10), I.pixel_id(0, 0), I.pixel_id(29, 27)])
    return I.build_domain_map(next(iter(tiles.values())).geom, pix)


def test_domain_map_crop_and_cell_assignment(tiles, dmap):
    assert I.check_offsets(tiles) == {f"{ch}-{t}": list(FK.OFFS[t]) for ch in ("C13", "C08") for t in FK.OFFS}
    # window covers the H0b domain window (rows 1596-1739, cols 1047-1185) and lies inside the 4 tiles
    assert dmap.rows[0] <= 1596 and dmap.rows[1] >= 1739 and dmap.cols[0] <= 1047 and dmap.cols[1] >= 1185
    assert dmap.rows[0] >= 1100 and dmap.rows[1] <= 2199 and dmap.cols[0] >= 550 and dmap.cols[1] <= 1649
    assert len({(int(a), int(b)) for a, b in zip(dmap.cell_i.ravel(), dmap.cell_j.ravel()) if a >= 0}) == 840
    # every pixel of a window lies in the cell that contains its centre
    for pid, w in dmap.windows.items():
        i, j = I.pixel_ij(pid)
        li, lj = dmap.cell_i.ravel()[w["cell"]], dmap.cell_j.ravel()[w["cell"]]
        assert (li == i).all() and (lj == j).all() and len(w["cell"]) >= 10
        lat, lon = dmap.lat.ravel()[w["cell"]], dmap.lon.ravel()[w["cell"]]
        assert ((lat >= (i + 1095) * 0.1 - 90 - 1e-4) & (lat < (i + 1096) * 0.1 - 90 + 1e-4)).all()
        assert ((lon >= (j + 2843) * 0.1 - 180 - 1e-4) & (lon < (j + 2844) * 0.1 - 180 + 1e-4)).all()
    # clipping to the 30 x 28 domain: a corner cell has 4 cells in n3x3 and 9 in n5x5; an inner cell 9 and 25
    ncell = lambda idx: len({(int(a), int(b)) for a, b in zip(dmap.cell_i.ravel()[idx], dmap.cell_j.ravel()[idx])})
    corner, inner = dmap.windows[int(I.pixel_id(0, 0))], dmap.windows[int(I.pixel_id(10, 10))]
    assert (ncell(corner["n3x3"]), ncell(corner["n5x5"])) == (4, 9)
    assert (ncell(inner["n3x3"]), ncell(inner["n5x5"])) == (9, 25)
    assert set(inner["cell"]) <= set(inner["n3x3"]) <= set(inner["n5x5"])
    # assembled crop across the 4 tiles equals the field at the global row / column (tile boundaries 1650 / 1100)
    bt = I.assemble(tiles, "C13", dmap)
    rr, cc = np.meshgrid(np.arange(dmap.rows[0], dmap.rows[1] + 1), np.arange(dmap.cols[0], dmap.cols[1] + 1),
                         indexing="ij")
    assert np.nanmax(np.abs(bt - FK.bt_field(rr, cc, "C13"))) < 0.04
    raw = I.assemble(tiles, "C08", dmap, "raw")
    assert raw.dtype == np.int16 and (raw != I.INT16_INVALID).all()


def test_layout_errors(tiles):
    bad = dict(tiles)
    t = I.read_tile(FK.tile_bytes("C13", "T017", size=8, offsets=(1100, 1650)), "C13", "T017")
    bad[("C13", "T017")] = t
    with pytest.raises(I.LayoutError, match="T017"):
        I.check_offsets(bad)
    g2 = list(FK.GEOM)
    g2[4] = 140.0
    bad = dict(tiles)
    bad[("C08", "T027")] = I.read_tile(FK.tile_bytes("C08", "T027", size=8, geom=tuple(g2)), "C08", "T027")
    with pytest.raises(I.LayoutError, match="geometry"):
        I.check_offsets(bad)
    with pytest.raises(I.LayoutError, match="sweep"):
        I.geos_inverse(0, 0, (*FK.GEOM[:8], "x"))


def _dm_small(windows: dict) -> I.DomainMap:
    z = np.zeros((1, 100), "int64")
    return I.DomainMap(FK.GEOM, (0, 0), (0, 99), z, z, z.astype("float32"), z.astype("float32"), windows)


def test_statistics_and_rules():
    pid = 1100 * 3600 + 2850
    cell, n3, n5 = np.arange(10), np.arange(20), np.arange(40)
    dm = _dm_small({pid: {"cell": cell, "n3x3": n3, "n5x5": n5}})
    b13 = np.full(100, np.nan, "float32")
    b13[:10] = [200, 210, 220, 230, 234, 236, 240, 250, 260, 270]
    b13[10:20] = [np.nan] * 10                        # n3x3: exactly 10 of 20 valid -> computed (not < 50 %)
    b13[20:40] = [np.nan] * 11 + [300.0] * 9          # n5x5: 19 of 40 valid -> NaN
    b08 = np.full(100, 220.0, "float32")
    b08[:5] = np.nan                                  # cell: 5 of 10 b08 valid -> b08_mean computed
    s = I.scan_stats(b13.reshape(1, 100), b08.reshape(1, 100), dm)
    v = b13[:10].astype("float64")
    assert s["b13_min"][0] == 200 and s["b13_mean"][0] == pytest.approx(v.mean())
    assert s["b13_p10"][0] == pytest.approx(np.percentile(v, 10))
    assert s["frac_lt235"][0] == pytest.approx(0.5) and s["frac_lt220"][0] == pytest.approx(0.2)
    assert s["b13_mean_n3x3"][0] == pytest.approx(v.mean()) and s["frac_lt235_n3x3"][0] == pytest.approx(0.5)
    assert np.isnan(s["b13_min_n5x5"][0]) and np.isnan(s["frac_lt220_n5x5"][0])
    assert s["b08_mean"][0] == pytest.approx(220.0) and s["n_valid_b08_cell"][0] == 5
    # wv_ir only where both bands are valid: pixels 5..9 -> 220 - b13
    d = 220.0 - b13[5:10]
    assert s["wv_ir_max"][0] == pytest.approx(d.max()) and s["wv_ir_min"][0] == pytest.approx(d.min())
    assert s["n_valid_wv_cell"][0] == 5 and np.isnan(s["wv_ir_max_n3x3"][0])   # 5 of 20 both valid
    assert (s["n_px_cell"][0], s["n_px_n3x3"][0], s["n_px_n5x5"][0]) == (10, 20, 40)
    assert (s["n_valid_b13_cell"][0], s["n_valid_b13_n3x3"][0], s["n_valid_b13_n5x5"][0]) == (10, 10, 19)
    assert len(I.STAT_COLUMNS) == 19 and len(set(I.STAT_COLUMNS)) == 19
    b13b = b13.copy()
    b13b[:5] = np.nan
    b13b[5] = np.nan                                  # 4 of 10 valid -> every cell b13 statistic NaN
    s2 = I.scan_stats(b13b.reshape(1, 100), b08.reshape(1, 100), dm)
    assert all(np.isnan(s2[c][0]) for c in I.STATS_B13)


def test_keys_times_and_availability():
    k = FK.isat_key(FK.utc("2024-07-15T06:10:00"), "C13", "T026")
    p = I.parse_key(k)
    assert p["channel"] == "C13" and p["tile"] == "T026" and p["res"] == "020"
    assert p["s_time"] == FK.utc("2024-07-15T06:10:00")
    assert I.parse_key("AHI-L2-FLDK-ISatSS/2024/07/15/0610/OR_HFD-040-B12-M1C13-T026_GH9_s20241970610000_c1.nc") \
        is None
    kt = FK.utc("2024-07-15T06:10:00")
    assert I.available_time(kt, [kt + timedelta(minutes=13)]) == kt + timedelta(minutes=20)
    assert I.available_time(kt, [kt + timedelta(minutes=13), kt + timedelta(minutes=25)]) == kt + timedelta(minutes=25)
    assert I.parse_stime("20251960600000") == FK.utc("2025-07-15T06:00:00")


def test_serialisation_is_deterministic(tiles, dmap):
    bt13, bt08 = I.assemble(tiles, "C13", dmap), I.assemble(tiles, "C08", dmap)
    kt = FK.utc("2025-09-30T06:00:00")
    rows = [{"scan_key_time": kt, "available_time": kt + timedelta(minutes=20), "lastmod_max": kt,
             "n_objects": 8, "stats": I.scan_stats(bt13, bt08, dmap)}]
    a, b = I.silver_bytes(rows), I.silver_bytes(rows)
    assert a == b
    df = pd.read_parquet(io.BytesIO(a))
    assert len(df) == 3 and set(I.STAT_COLUMNS + I.NVALID_COLUMNS) <= set(df.columns)
    assert str(df["available_time"].dtype) == "datetime64[us, UTC]" and df["b13_mean"].dtype == np.float32
    scans = [{"scan_key_time": kt, "raw13": I.assemble(tiles, "C13", dmap, "raw"),
              "raw08": I.assemble(tiles, "C08", dmap, "raw"), "so13": [0.0642, 69.0], "so08": [0.1235, 69.0]}]
    c1, c2 = I.crops_bytes(dmap, scans), I.crops_bytes(dmap, scans)
    assert c1 == c2
    z = np.load(io.BytesIO(c1))
    assert z["b13_raw"].shape == (1, *dmap.shape) and z["b13_raw"].dtype == np.int16
    assert z["window_rows_cols"].tolist() == [*dmap.rows, *dmap.cols]
    dq = I.dq_record("2025-09-30", 142, ["0600"], ["0600"], ["0610"], df, [13.0, 25.0], {"C13": {(0.06, 69.0)}},
                     {"b13": 1, "b08": 2, "domain_px": 10}, {"status": "ok"})
    assert dq["latency_min_used_objects"]["n_gt20"] == 1 and dq["silver_code_sha"] == I.silver_code_sha()
    assert I.dq_bytes(dq) == I.dq_bytes(dict(dq))
