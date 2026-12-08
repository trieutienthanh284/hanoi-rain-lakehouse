"""Tests for build_flood_points.py — Nominatim is mocked; no network calls."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_flood_points as bfp  # noqa: E402

PIXELS = {p["id"] for p in json.loads(bfp.PIXELS_PATH.read_text(encoding="utf-8"))["pixels"]}


class FakeResp:
    def __init__(self, js):
        self.js = js

    def raise_for_status(self):
        pass

    def json(self):
        return self.js


class FakeSession:
    """Trả kết quả theo chuỗi truy vấn; ghi lại các lần gọi."""

    def __init__(self, table: dict[str, tuple[float, float] | None]):
        self.table = table
        self.calls: list[dict] = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": params, "headers": headers})
        hit = self.table.get(params["q"])
        if hit is None:
            return FakeResp([])
        dn = hit[2] if len(hit) > 2 else params["q"]
        return FakeResp([{"lat": str(hit[0]), "lon": str(hit[1]), "display_name": dn}])


def geocoder(tmp_path: Path, table=None, offline=False):
    sleeps: list[float] = []
    t = {"now": 0.0}
    g = bfp.Geocoder(tmp_path / "cache.json", offline=offline, session=FakeSession(table or {}),
                     sleep=lambda s: (sleeps.append(s), t.__setitem__("now", t["now"] + s)),
                     clock=lambda: t["now"])
    return g, sleeps


def row(**kw):
    base = {c: "" for c in bfp.COLUMNS}
    base.update({"point_id": "P1", "name": "Phố A", "ward": "Phường B", "kind": "point", "trigger_class": "unknown",
                 "pre_2025_season": "false", "n_events": "1"})
    base.update({k: str(v) for k, v in kw.items()})
    return base


def test_pixel_id():
    assert bfp.pixel_id(20.95, 105.75) == 3995257
    assert bfp.pixel_id(21.0285, 105.8542) in PIXELS


def test_fold():
    assert bfp.fold("  Phố  Bùi Xương Trạch ") == "pho bui xuong trach"
    assert bfp.fold("Đường Đội Cấn") == "duong doi can"


def test_merge_duplicates(tmp_path):
    g, _ = geocoder(tmp_path)
    rows = [
        row(point_id="P1", name="Phố Bùi Xương Trạch", ward="Phường Khương Đình", trigger_class=">100", n_events=2,
            sources="https://a.vn/1", first_seen="2024-05-30", last_seen="2024-05-30", lat=20.99, lon=105.82),
        row(point_id="P2", name="pho bui xuong trach", ward="phuong khuong dinh", trigger_class="70-100", n_events=3,
            sources="https://a.vn/1 | https://b.vn/2", first_seen="2025-10-07", last_seen="2025-10-07",
            pre_2025_season="true", lat=20.991, lon=105.821),
        row(point_id="P3", name="Phố Bùi Xương Trạch", ward="Phường Khác", lat=20.99, lon=105.82),
    ]
    pts, st = bfp.build(rows, PIXELS, g)
    assert len(pts) == 2 and st["merged"] == 1
    m = next(p for p in pts if p["id"] == "P1")
    assert m["n_events"] == 5
    assert m["sources"] == ["https://a.vn/1", "https://b.vn/2"]
    assert m["trigger_class"] == "70-100"
    assert m["first_seen"] == "2024-05-30" and m["last_seen"] == "2025-10-07"
    assert m["pre_2025_season"] is True


def test_stricter_trigger():
    assert bfp.stricter_trigger("unknown", ">100") == ">100"
    assert bfp.stricter_trigger("50-70", "70-100") == "50-70"
    assert bfp.stricter_trigger("unknown", "unknown") == "unknown"


def test_bbox_and_pixel_filter(tmp_path):
    g, _ = geocoder(tmp_path)
    rows = [
        row(point_id="IN", lat=21.03, lon=105.85),
        row(point_id="OUT_LAT", name="X", lat=21.6, lon=105.85),
        row(point_id="OUT_LON", name="Y", lat=21.0, lon=106.3),
        row(point_id="HCM", name="Z", lat=10.77, lon=106.70),
    ]
    pts, st = bfp.build(rows, PIXELS, g)
    assert [p["id"] for p in pts] == ["IN"]
    assert st["outside_bbox"] == 3
    assert pts[0]["pixel_id"] == bfp.pixel_id(21.03, 105.85)


def test_pixel_not_in_grid(tmp_path):
    g, _ = geocoder(tmp_path)
    # trong bbox nhưng ô không thuộc pixels.json -> bỏ
    bad = next((la, lo) for la in (20.55, 21.4) for lo in (105.35, 106.05)
               if bfp.pixel_id(la, lo) not in PIXELS)
    pts, st = bfp.build([row(lat=bad[0], lon=bad[1])], PIXELS, g)
    assert pts == [] and st["outside_pixels"] == 1


def test_geocode_mocked_cached_and_rate_limited(tmp_path):
    q1 = bfp.Geocoder.query_of("Phố A", "Phường B")
    q2 = bfp.Geocoder.query_of("Phố C", "")
    assert q1 == "Phố A, Phường B, Hà Nội, Việt Nam"
    assert q2 == "Phố C, Hà Nội, Việt Nam"
    g, sleeps = geocoder(tmp_path, {q1: (21.03, 105.85)})
    rows = [row(point_id="A"), row(point_id="C", name="Phố C", ward="")]
    pts, st = bfp.build(rows, PIXELS, g)
    assert [p["id"] for p in pts] == ["A"]
    assert st["geocoded"] == 1 and st["unresolved"] == 1
    assert rows[1]["geom_status"] == "unresolved" and rows[1]["lat"] == "" and rows[1]["lon"] == ""
    calls = g.session.calls
    assert len(calls) == 2
    assert calls[0]["url"] == bfp.NOMINATIM_URL
    assert calls[0]["params"]["countrycodes"] == "vn"
    assert calls[0]["headers"]["User-Agent"] == bfp.USER_AGENT
    assert sleeps and all(s <= bfp.MIN_INTERVAL_S for s in sleeps)  # lần 2 phải chờ đủ 1 s
    g.save()
    # lần chạy sau: chỉ dùng cache, không gọi mạng (kể cả kết quả rỗng)
    g2, _ = geocoder(tmp_path)
    g2.cache_path = tmp_path / "cache.json"
    g2.cache = json.loads(g2.cache_path.read_text(encoding="utf-8"))
    rows2 = [row(point_id="A"), row(point_id="C", name="Phố C", ward="")]
    pts2, _ = bfp.build(rows2, PIXELS, g2)
    assert [p["id"] for p in pts2] == ["A"] and g2.session.calls == []


def test_geocode_rejects_wrong_poi(tmp_path):
    q = bfp.Geocoder.query_of("Phường Yên Phụ", "")
    g, _ = geocoder(tmp_path, {q: (21.037, 105.802, "Agribank, Ngõ 92 Đường Nguyễn Khánh Toàn, Phường Nghĩa Đô, Hà Nội")})
    pts, st = bfp.build([row(name="Phường Yên Phụ", ward="")], PIXELS, g)
    assert pts == [] and st["unresolved"] == 1
    assert bfp.name_matches("Phố Đội Cấn", "Phố Đội Cấn, Liễu Giai, Phường Ngọc Hà, Hà Nội")
    assert not bfp.name_matches("Ngõ 176 Nghi Tàm", "Ngõ 276 Đường Nghi Tàm, Phường Hồng Hà, Hà Nội")


def test_offline_never_calls_network(tmp_path):
    g, _ = geocoder(tmp_path, {bfp.Geocoder.query_of("Phố A", "Phường B"): (21.03, 105.85)}, offline=True)
    pts, st = bfp.build([row()], PIXELS, g)
    assert pts == [] and st["unresolved"] == 1 and g.session.calls == []


def test_examples_skipped(tmp_path):
    g, _ = geocoder(tmp_path)
    pts, st = bfp.build([row(point_id="EXAMPLE-01", lat=21.03, lon=105.85)], PIXELS, g)
    assert pts == [] and st["examples_skipped"] == 1


def test_output_schema_and_size(tmp_path):
    g, _ = geocoder(tmp_path)
    pts, _ = bfp.build([row(lat=21.03, lon=105.85, sources="https://a.vn/1")], PIXELS, g)
    doc = bfp.output_doc(pts)
    assert doc["schema"] == "flood-points-v1" and doc["n_points"] == 1
    assert set(doc["points"][0]) == {"id", "name", "ward", "kind", "trigger_class", "pre_2025_season", "n_events",
                                     "first_seen", "last_seen", "sources", "lat", "lon", "pixel_id"}
    out = tmp_path / "fp.json"
    assert bfp.write_json(out, doc) < bfp.MAX_OUT_BYTES


def test_name_clipped_to_15_words(tmp_path):
    g, _ = geocoder(tmp_path)
    long = " ".join(f"w{i}" for i in range(30))
    pts, _ = bfp.build([row(name=long, lat=21.03, lon=105.85)], PIXELS, g)
    assert len(pts[0]["name"].split()) == 15


def test_committed_output_valid():
    if not bfp.OUT_PATH.exists():
        pytest.skip("chưa build flood_points.json")
    raw = bfp.OUT_PATH.read_bytes()
    assert len(raw) < bfp.MAX_OUT_BYTES
    doc = json.loads(raw)
    assert doc["schema"] == "flood-points-v1" and doc["n_points"] == len(doc["points"])
    for p in doc["points"]:
        assert p["pixel_id"] in PIXELS and bfp.in_bbox(p["lat"], p["lon"])
        assert p["pixel_id"] == bfp.pixel_id(p["lat"], p["lon"])
        assert len(p["name"].split()) <= 15
        assert not p["id"].upper().startswith("EXAMPLE")
