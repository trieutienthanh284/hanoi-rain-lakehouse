"""Test build_streets.py (không gọi mạng): chia ô, lọc tên, gom tuyến, loại way ngoài Hà Nội."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_streets as bs  # noqa: E402

SQUARE = [("Phường A", [[[105.79, 20.98], [105.81, 20.98], [105.81, 20.99], [105.79, 20.99], [105.79, 20.98]]])]


def test_tiles_cover_bbox_without_gaps():
    ts = bs.tiles((20.0, 105.0, 20.5, 105.4), 0.2)
    assert len(ts) == 3 * 2
    assert min(t[0] for t in ts) == 20.0 and max(t[2] for t in ts) == 20.5
    assert min(t[1] for t in ts) == 105.0 and max(t[3] for t in ts) == 105.4
    assert all(t[0] < t[2] and t[1] < t[3] for t in ts)


def test_keep_name_skips_alleys():
    assert bs.keep_name("Phố Triều Khúc")
    assert bs.keep_name("Đường Giải Phóng")
    assert not bs.keep_name("Ngõ 54 Triều Khúc")
    assert not bs.keep_name("Ngách 3")
    assert not bs.keep_name("123")


def test_build_groups_by_name_and_drops_outside_hanoi():
    els = [
        {"id": 1, "name": "Phố Triều Khúc", "lat": 20.985, "lon": 105.798},
        {"id": 2, "name": "Phố  Triều Khúc", "lat": 20.986, "lon": 105.800},  # khoảng trắng thừa: cùng tuyến
        {"id": 3, "name": "Ngõ 1", "lat": 20.985, "lon": 105.799},
        {"id": 4, "name": "Đường Ngoài", "lat": 22.0, "lon": 106.5},  # ngoài mọi phường
    ]
    out = bs.build(els, SQUARE)
    assert [s["n"] for s in out] == ["Phố Triều Khúc"]
    assert out[0]["w"] == "Phường A" and out[0]["k"] == 2
    w, s, e, n = out[0]["b"]
    assert w <= 105.798 <= e and s <= 20.985 <= n


def test_build_splits_same_name_far_apart():
    sq2 = SQUARE + [("Phường B", [[[105.70, 20.90], [105.72, 20.90], [105.72, 20.92], [105.70, 20.92], [105.70, 20.90]]])]
    els = [
        {"id": 1, "name": "Phố Tô Hiệu", "lat": 20.985, "lon": 105.80},
        {"id": 2, "name": "Phố Tô Hiệu", "lat": 20.91, "lon": 105.71},
    ]
    assert sorted(s["w"] for s in bs.build(els, sq2)) == ["Phường A", "Phường B"]


def test_bbox_contains_rounded_point():
    els = [
        {"id": 1, "name": "Phố X", "lat": 20.981234, "lon": 105.791234},
        {"id": 2, "name": "Phố X", "lat": 20.981236, "lon": 105.791236},
    ]
    (s,) = bs.build(els, SQUARE)
    w, so, e, n = s["b"]
    assert w <= s["lon"] <= e and so <= s["lat"] <= n
