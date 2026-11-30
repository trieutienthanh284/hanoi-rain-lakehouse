"""P4H H2 — HSD parser moved from reports/p4h/h0_hsd_parse.py (synthetic segments) and the smoke cross-check rule
(shift detection 0 / +-1 px, p99 <= 0.5 K, one best shift for every scan and band). No network."""
import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import _himawari_fakes as FK  # noqa: E402

from src.ingestion import himawari_hsd as HSD  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _tb(n_lines=6, n_cols=8, base=240.0):
    return base + np.arange(n_lines * n_cols, dtype="float64").reshape(n_lines, n_cols) * 0.5


def test_parse_header_and_calibration_roundtrip():
    tb = _tb()
    for compress in (True, False):
        meta, counts = HSD.parse(FK.hsd_segment(13, 1101, 6, 8, tb=tb, compress=compress))
        assert meta["b2"]["n_lines"] == 6 and meta["b2"]["n_columns"] == 8 and meta["b5"]["band"] == 13
        assert meta["b7"]["first_line_number"] == 1101 and meta["b7"]["segment_seq"] == 3
        assert meta["b3"]["COFF"] == 2750.5 and meta["b1"]["satellite"] == "Himawari-9"
        assert counts.shape == (6, 8) and counts.dtype == np.dtype("<u2")
        out = HSD.to_tb(counts, meta["b5"])
        assert np.nanmax(np.abs(out - tb)) < 0.05
    meta, counts = HSD.parse(FK.hsd_segment(8, 1651, 6, 8, tb=_tb(base=200.0)))
    assert np.nanmax(np.abs(HSD.to_tb(counts, meta["b5"]) - _tb(base=200.0))) < 0.2


def test_bad_counts_are_nan_and_truncation_raises():
    c = np.full((2, 3), 20000, "<u2")
    c[0, 0], c[0, 1], c[0, 2] = 65535, 65534, 1                 # error, outside scan, valid
    meta, counts = HSD.parse(FK.hsd_segment(13, 1, 2, 3, counts=c))
    tb = HSD.to_tb(counts, meta["b5"])
    assert np.isnan(tb[0, 0]) and np.isnan(tb[0, 1]) and np.isfinite(tb[0, 2]) and np.isfinite(tb[1]).all()
    c2 = np.full((2, 3), 20000, "<u2")
    c2[1, 1] = 5000
    meta, counts = HSD.parse(FK.hsd_segment(13, 1, 2, 3, counts=c2, valid_bits=12))
    assert np.isnan(HSD.to_tb(counts, meta["b5"])[1, 1])        # counts >= 2^valid_bits -> NaN
    raw = FK.hsd_segment(13, 1, 2, 3, counts=c, compress=False)
    with pytest.raises(ValueError, match="truncated"):
        HSD.parse(raw[:-4])


def test_same_result_as_the_h0_parser(tmp_path):
    src = ROOT / "reports/p4h/h0_hsd_parse.py"
    if not src.is_file():
        pytest.skip("H0 script not in this tree (public repo)")
    spec = importlib.util.spec_from_file_location("h0p", src)
    h0 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h0)
    f = tmp_path / "seg.DAT.bz2"
    f.write_bytes(FK.hsd_segment(13, 1101, 6, 8, tb=_tb()))
    m0, c0 = h0.parse(str(f))
    m1, c1 = HSD.parse(f.read_bytes())
    assert np.array_equal(c0, c1) and all(m0["b5"][k] == v for k, v in m1["b5"].items())
    assert m0["b7"]["first_line_number"] == m1["b7"]["first_line_number"] == 1101
    assert np.allclose(h0.to_tb(c0, m0["b5"]), HSD.to_tb(c1, m1["b5"]), equal_nan=True)


def test_fldk_window_across_segments():
    segs = [HSD.parse(FK.hsd_segment(13, 1, 4, 5, tb=_tb(4, 5))), HSD.parse(FK.hsd_segment(13, 5, 4, 5,
                                                                                            tb=_tb(4, 5, 260.0)))]
    w = HSD.fldk_window(segs, (3, 6), (2, 4))                     # lines 3-4 from seg 1, 5-6 from seg 2
    assert w.shape == (4, 3)
    assert np.allclose(w[:2], _tb(4, 5)[2:4, 1:4], atol=0.05) and np.allclose(w[2:], _tb(4, 5, 260.0)[0:2, 1:4],
                                                                              atol=0.05)
    assert np.isnan(HSD.fldk_window(segs, (9, 10), (1, 2))).all()


def _field_case(dr, dc, H=30, W=40, r0=100, c0=200):
    rows, cols = (r0, r0 + H - 1), (c0, c0 + W - 1)
    rr, cc = np.meshgrid(np.arange(r0, r0 + H), np.arange(c0, c0 + W), indexing="ij")
    isat = FK.bt_field(rr, cc)
    # fldk window: lines rows[0] .. rows[1] + 2, columns cols[0] .. cols[1] + 2; line L holds field(L - 1 - dr)
    LL, CC = np.meshgrid(np.arange(rows[0], rows[1] + 3), np.arange(cols[0], cols[1] + 3), indexing="ij")
    fl = FK.bt_field(LL - 1 - dr, CC - 1 - dc)
    return isat, rows, cols, fl, np.ones((H, W), bool)


@pytest.mark.parametrize("shift", [(0, 0), (1, 0), (0, -1), (-1, 1)])
def test_shift_detection(shift):
    r = HSD.compare_shifts(*_field_case(*shift))
    assert r["best"] == f"{shift[0]},{shift[1]}" and r["best_p99"] < 1e-9
    assert all(v["p99"] > 1.0 for k, v in r["shifts"].items() if k != r["best"])


def test_crosscheck_verdict_rules():
    ok = [HSD.compare_shifts(*_field_case(0, -1)) | {"scan": f"s{i}", "band": b} for i in range(3) for b in "AB"]
    v = HSD.crosscheck_verdict(ok)
    assert v["pass"] and v["best_shift_dr_dc"] == "0,-1" and v["n_scan_band"] == 6
    mixed = ok[:-1] + [HSD.compare_shifts(*_field_case(0, 0)) | {"scan": "s9", "band": "B"}]
    v = HSD.crosscheck_verdict(mixed)                              # inconsistent best shifts -> STOP
    assert not v["pass"] and v["best_shift_dr_dc"] is None and v["best_shifts_seen"] == ["0,-1", "0,0"]
    isat, rows, cols, fl, m = _field_case(0, 0)
    noisy = HSD.compare_shifts(isat + np.random.default_rng(1).normal(0, 0.6, isat.shape), rows, cols, fl, m)
    v = HSD.crosscheck_verdict([noisy | {"scan": "s", "band": "A"}])
    assert noisy["best"] == "0,0" and noisy["best_p99"] > 0.5 and not v["pass"]   # p99 > 0.5 K -> STOP
    assert not HSD.crosscheck_verdict([])["pass"]


def test_fldk_key_format():
    t = datetime(2025, 9, 30, 18, 0, tzinfo=timezone.utc)
    assert HSD.fldk_key(t, 13, 3) == "AHI-L1b-FLDK/2025/09/30/1800/HS_H09_20250930_1800_B13_FLDK_R20_S0310.DAT.bz2"
    assert HSD.fldk_key(t, 8, 4).endswith("_B08_FLDK_R20_S0410.DAT.bz2")
