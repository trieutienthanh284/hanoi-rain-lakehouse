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
    """Bảng q -> [(lat, lon, display_name)]; ghi lại các lần gọi."""

    def __init__(self, table: dict[str, list[tuple[float, float, str]]]):
        self.table = table
        self.calls: list[dict] = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": params, "headers": headers})
        return FakeResp([{"lat": str(a), "lon": str(b), "display_name": d} for a, b, d in self.table.get(params["q"], [])])


def geocoder(tmp_path: Path, table=None, offline=False):
    sleeps: list[float] = []
    t = {"now": 0.0}
    g = bfp.Geocoder(tmp_path / "cache.json", offline=offline, session=FakeSession(table or {}),
                     sleep=lambda s: (sleeps.append(s), t.__setitem__("now", t["now"] + s)),
                     clock=lambda: t["now"])
    return g, sleeps


def row(**kw):
    base = {c: "" for c in bfp.COLUMNS}
    base.update({"point_id": "P1", "name": "Phố A", "ward": "", "district_old": "", "kind": "segment",
                 "trigger_class": "unknown", "trigger_verified": "false", "pre_2025_season": "false",
                 "pre_2025_verified": "false", "verified": "true", "source_specific": "true", "in_old_list": "false",
                 "n_events": "1", "n_sources": "1"})
    base.update({k: str(v) for k, v in kw.items()})
    return base


def test_pixel_id():
    assert bfp.pixel_id(20.95, 105.75) == 3995257
    assert bfp.pixel_id(21.0285, 105.8542) in PIXELS


def test_csv_schema_matches_file():
    rows = bfp.read_csv(bfp.CSV_PATH)
    assert list(rows[0].keys()) == bfp.COLUMNS
    assert {r["kind"] for r in rows} <= set(bfp.KINDS)


def test_to_point_types_and_evidence():
    r = row(kind="area", trigger_verified="true", observed_dates="2025-09-30|2025-10-08", trigger_classes_seen="50-70|>100",
            sources="https://a.vn/1 | https://b.vn/2", n_events="2", evidence="ngắn gọn")
    p = bfp.to_point(r)
    assert p["kind"] == "area" and p["trigger_verified"] is True and p["pre_2025_verified"] is False
    assert p["observed_dates"] == ["2025-09-30", "2025-10-08"] and p["trigger_classes_seen"] == ["50-70", ">100"]
    assert p["sources"] == ["https://a.vn/1", "https://b.vn/2"] and p["n_events"] == 2
    assert p["evidence"] == "ngắn gọn"
    long = bfp.to_point(row(evidence=" ".join(["từ"] * 16)))
    assert "evidence" not in long


def test_street_parsing():
    assert bfp.main_street("Phố Thụy Khuê (đoạn dốc La Pho)") == "Phố Thụy Khuê"
    assert bfp.main_street("quốc lộ 3, đoạn qua xã Mai Lâm") == "quốc lộ 3"
    assert bfp.main_street("Đường 23B - Đoạn qua thôn Cổ Điển - Xã Hải Bối") == "Đường 23B"
    assert bfp.main_street("Phố Vân Hồ - Nguyễn Đình Chiểu (đoạn cổng Công viên Thống Nhất)") == "Phố Vân Hồ"
    assert bfp.main_street("từ số nhà 235 - 255 Cầu Giấy") == "Cầu Giấy"
    assert bfp.junction_streets("Ngã tư Phan Bội Châu - Lý Thường Kiệt") == ["Phan Bội Châu", "Lý Thường Kiệt"]
    assert bfp.junction_streets("Ngã ba Liên Trì – Nguyễn Gia Thiều") == ["Liên Trì", "Nguyễn Gia Thiều"]
    assert bfp.area_name("Khu vực chung cư Ecohome 1, Ecohome 2 và Ecohome 3") == "Khu vực chung cư Ecohome 1"
    assert bfp.core_of("Xã Đàn") == "xa dan"  # tên phố bắt đầu bằng 'Xã' không bị cắt


def test_plan_queries_by_kind():
    seg = bfp.plan_queries(row(name="Phố Minh Khai (đoạn chân cầu Vĩnh Tuy)", ward="Phường Vĩnh Tuy",
                               district_old="Hai Bà Trưng"))
    assert [q for q, _, _ in seg] == ["Phố Minh Khai, Phường Vĩnh Tuy, Hà Nội", "Phố Minh Khai, Hai Bà Trưng, Hà Nội",
                                      "Phố Minh Khai, Hà Nội"]
    assert {n for _, _, n in seg} == {"approx_street", "approx_street+loc"}
    pt = bfp.plan_queries(row(kind="point", name="Ngã tư Phan Bội Châu - Lý Thường Kiệt", ward="Phường Cửa Nam"))
    assert pt[0] == ("Phan Bội Châu và Lý Thường Kiệt, Hà Nội", "Phan Bội Châu", "intersection")
    assert pt[1][0] == "Phan Bội Châu, Phường Cửa Nam, Hà Nội"
    area = bfp.plan_queries(row(kind="area", name="khu đô thị Resco"))
    assert area == [("khu đô thị Resco, Hà Nội", "khu đô thị Resco", "approx_area")]


def test_name_matching_rejects_wrong_hits():
    assert bfp.name_matches("Phố Đội Cấn", "Phố Đội Cấn, Liễu Giai, Phường Ngọc Hà, Hà Nội")
    assert bfp.name_matches("155 Phùng Hưng", "155, Phố Phùng Hưng, Hàng Mã, Hà Nội")
    assert not bfp.name_matches("Phố Thụy Khuê", "Phường Thụy Khuê, Hà Nội, Việt Nam")  # cả phường
    assert not bfp.name_matches("Phố Yên Phụ", "Agribank, Ngõ 92, Phường Yên Phụ, Hà Nội")  # POI trong phường
    assert not bfp.name_matches("Ngõ 176 Nghi Tàm", "Ngõ 276 Đường Nghi Tàm, Hà Nội")


def test_geocode_segment_and_unresolved(tmp_path):
    q1 = "Phố Minh Khai, Phường Vĩnh Tuy, Hà Nội"
    g, sleeps = geocoder(tmp_path, {q1: [(21.0, 105.87, "Phố Minh Khai, Phường Vĩnh Tuy, Hà Nội")]})
    rows = [row(point_id="A", name="Phố Minh Khai (đoạn chân cầu Vĩnh Tuy)", ward="Phường Vĩnh Tuy"),
            row(point_id="B", name="Phố Không Có", ward="Phường X")]
    pts, st = bfp.build(rows, PIXELS, g)
    a, b = pts
    assert a["geom_status"] == "ok" and a["geom_note"] == "approx_street" and a["pixel_id"] == bfp.pixel_id(21.0, 105.87)
    assert b["geom_status"] == "unresolved" and b["lat"] is None and b["pixel_id"] is None
    assert rows[1]["geom_status"] == "unresolved" and rows[1]["lat"] == "" and rows[1]["lon"] == ""
    assert st["resolved"] == 1 and st["unresolved"] == 1
    calls = g.session.calls
    assert calls[0]["url"] == bfp.NOMINATIM_URL and calls[0]["params"]["countrycodes"] == "vn"
    assert calls[0]["headers"]["User-Agent"] == bfp.USER_AGENT
    assert len(calls) == 1 + 2  # B thử 'Phố Không Có, Phường X, Hà Nội' rồi 'Phố Không Có, Hà Nội'
    assert len(sleeps) == 2 and all(s <= bfp.MIN_INTERVAL_S for s in sleeps)  # ≤ 1 request/giây
    g.save()
    g2, _ = geocoder(tmp_path)  # lần sau: chỉ cache, kể cả kết quả rỗng
    pts2, _ = bfp.build([dict(r) for r in rows], PIXELS, g2)
    assert [p["geom_status"] for p in pts2] == ["ok", "unresolved"] and g2.session.calls == []


def test_bare_query_needs_locality(tmp_path):
    # truy vấn không kèm địa bàn chỉ nhận kết quả trong phường/quận cũ của điểm
    q = "Đường Phùng Hưng, Hà Nội"
    g, _ = geocoder(tmp_path, {q: [(21.03, 105.846, "Phố Phùng Hưng, Phường Hoàn Kiếm, Hà Nội"),
                                   (20.98, 105.79, "Đường Phùng Hưng, Phường Phúc La, Hà Nội")]})
    pts, _ = bfp.build([row(name="Đường Phùng Hưng (đoạn trước Bệnh viện 103)", ward="Phường Phúc La")], PIXELS, g)
    assert (pts[0]["lat"], pts[0]["lon"]) == (20.98, 105.79)


def test_intersection_note(tmp_path):
    q = "Phan Bội Châu và Lý Thường Kiệt, Hà Nội"
    g, _ = geocoder(tmp_path, {q: [(21.024, 105.844, "Phan Bội Châu - Lý Thường Kiệt, Phường Cửa Nam, Hà Nội")]})
    pts, _ = bfp.build([row(kind="point", name="Ngã tư Phan Bội Châu - Lý Thường Kiệt")], PIXELS, g)
    assert pts[0]["geom_note"] == "intersection"
    g2, _ = geocoder(tmp_path / "x", {q: [(21.024, 105.844, "Phố Phan Bội Châu, Phường Cửa Nam, Hà Nội")]})
    (tmp_path / "x").mkdir()
    pts2, _ = bfp.build([row(kind="point", name="Ngã tư Phan Bội Châu - Lý Thường Kiệt")], PIXELS, g2)
    assert pts2[0]["geom_note"] == "approx_street"


def test_no_merge_of_duplicates(tmp_path):
    g, _ = geocoder(tmp_path)
    rows = [row(point_id="X1", name="Khu TT18", kind="area", lat=21.0, lon=105.8),
            row(point_id="X2", name="Khu TT18", kind="area", lat=21.0, lon=105.8)]
    pts, _ = bfp.build(rows, PIXELS, g)
    assert [p["id"] for p in pts] == ["X1", "X2"]


def test_bbox_and_pixel_filter(tmp_path):
    g, _ = geocoder(tmp_path)
    bad = next((la, lo) for la in (20.55, 21.4) for lo in (105.35, 106.05) if bfp.pixel_id(la, lo) not in PIXELS)
    rows = [row(point_id="IN", lat=21.03, lon=105.85), row(point_id="OUT", lat=21.6, lon=105.85),
            row(point_id="HCM", lat=10.77, lon=106.70), row(point_id="NOCELL", lat=bad[0], lon=bad[1])]
    pts, st = bfp.build(rows, PIXELS, g)
    assert [p["id"] for p in pts] == ["IN"]
    assert st["outside_bbox"] == ["OUT", "HCM"] and st["outside_pixels"] == ["NOCELL"]
    assert st["manual"] == 4 and pts[0]["geom_note"] == "manual"


def test_offline_never_calls_network(tmp_path):
    g, _ = geocoder(tmp_path, {"Phố A, Hà Nội": [(21.03, 105.85, "Phố A, Hà Nội")]}, offline=True)
    pts, st = bfp.build([row()], PIXELS, g)
    assert pts[0]["geom_status"] == "unresolved" and g.session.calls == []


def test_old_cache_format(tmp_path):
    (tmp_path / "cache.json").write_text(json.dumps({"q1": {"lat": 1, "lon": 2, "display_name": "x"}, "q2": None}),
                                         encoding="utf-8")
    g, _ = geocoder(tmp_path)
    assert g.cache == {"q1": [{"lat": 1, "lon": 2, "display_name": "x"}], "q2": []}


def test_output_size(tmp_path):
    g, _ = geocoder(tmp_path)
    pts, _ = bfp.build([row(lat=21.03, lon=105.85, sources="https://a.vn/1")], PIXELS, g)
    doc = bfp.output_doc(pts)
    assert doc["schema"] == "flood-points-v1" and doc["n_points"] == 1 and doc["n_resolved"] == 1
    assert bfp.write_json(tmp_path / "fp.json", doc) < bfp.MAX_OUT_BYTES


def test_committed_output_valid():
    if not bfp.OUT_PATH.exists():
        pytest.skip("chưa build flood_points.json")
    raw = bfp.OUT_PATH.read_bytes()
    assert len(raw) < bfp.MAX_OUT_BYTES
    doc = json.loads(raw)
    rows = bfp.read_csv(bfp.CSV_PATH)
    assert doc["schema"] == "flood-points-v1" and doc["n_points"] == len(doc["points"])
    assert len({p["id"] for p in doc["points"]}) == len(doc["points"])
    assert {p["id"] for p in doc["points"]} <= {r["point_id"] for r in rows}
    for p in doc["points"]:
        assert p["kind"] in bfp.KINDS
        assert len(p["name"].split()) <= 15
        assert len(p.get("evidence", "").split()) <= 15
        if p["geom_status"] == "ok":
            assert p["pixel_id"] in PIXELS and bfp.in_bbox(p["lat"], p["lon"])
            assert p["pixel_id"] == bfp.pixel_id(p["lat"], p["lon"])
        else:
            assert p["lat"] is None and p["pixel_id"] is None


def test_ambiguous_street_name_unresolved(tmp_path):
    # phường cũ không có trong wards.geojson; hai phố cùng tên cách nhau > 3 km -> không đoán
    q = "Phố Tô Hiệu, Hà Nội"
    hits = [(21.045, 105.795, "Phố Tô Hiệu, Phường Nghĩa Đô, Hà Nội"), (20.965, 105.773, "Phố Tô Hiệu, Phường Hà Đông, Hà Nội")]
    g, _ = geocoder(tmp_path, {q: hits})
    g.wards = {}
    pts, st = bfp.build([row(name="Phố Tô Hiệu (đoạn trước Chi cục Thuế)", ward="Phường Hà Cầu")], PIXELS, g)
    assert pts[0]["geom_status"] == "unresolved"
    # cùng một tuyến (≤ 3 km) -> nhận kết quả đầu
    g2, _ = geocoder(tmp_path / "y", {q: [hits[0], (21.04, 105.80, "Phố Tô Hiệu, Phường Cầu Giấy, Hà Nội")]})
    g2.wards = {}
    pts2, _ = bfp.build([row(name="Phố Tô Hiệu", ward="Phường Nghĩa Tân")], PIXELS, g2)
    assert (pts2[0]["lat"], pts2[0]["lon"]) == (21.045, 105.795)


def test_ward_polygon_locality():
    ring = [[105.80, 21.00], [105.82, 21.00], [105.82, 21.02], [105.80, 21.02], [105.80, 21.00]]
    wards = {"dong da": [ring]}
    near = {"lat": 21.01, "lon": 105.81, "display_name": "Phố Thái Hà, Hà Nội"}
    far = {"lat": 21.10, "lon": 105.90, "display_name": "Phố Thái Hà, Hà Nội"}
    assert bfp.pick_in_locality([far, near], ["Phường Đống Đa"], wards) == [near]
    assert bfp.pick_in_locality([far], ["Phường Đống Đa"], wards) == []
