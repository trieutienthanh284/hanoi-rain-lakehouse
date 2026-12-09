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


def test_dup_key_normalisation():
    k = bfp.dup_key
    assert k("Ngã 3 Mỹ Đình - Thiên Hiền") == k("Ngã ba Mỹ Đình – Thiên Hiền") == k("ngã ba my dinh-thien hien")
    assert k("Ngã 4 Sở") == k("Ngã tư Sở") and k("Ngã 5 Đường Thành") == k("Ngã năm Đường Thành")
    assert k("Khu TT18, P. Phú La") == k("Khu TT18, phường Phú La") == k("khu tt18 phuong phu la")
    assert k("Ngã ba Mỹ Đình") != k("Ngã tư Mỹ Đình")
    assert k("Phố Lê Lợi") != k("Phố Lê Lai")


def test_merge_duplicates_keeps_smallest_id():
    rows = [
        row(point_id="HN_FP_045", name="Ngã ba Mỹ Đình - Thiên Hiền", kind="point", sources="https://a.vn/1",
            n_sources=1, observed_dates="2025-09-30", first_seen="2025-09-30", last_seen="2025-09-30"),
        row(point_id="HN_FP_050", name="Phố Khác"),
        row(point_id="HN_FP_084", name="Ngã 3 Mỹ Đình - Thiên Hiền", kind="point", trigger_class="70-100",
            sources="https://b.vn/2 | https://a.vn/1", n_sources=2, observed_dates="2025-10-08",
            first_seen="2025-10-08", last_seen="2025-10-08", verified="true"),
        row(point_id="HN_FP_042", name="Khu TT18, phường Phú La", ward="phường Phú La", district_old="Hà Đông",
            kind="area", observed_dates="2025-09-30", sources="https://c.vn/3"),
        row(point_id="HN_FP_083", name="Khu TT18, P. Phú La", ward="P. Phú La", district_old="Hà Đông",
            kind="area", observed_dates="2025-08-26", sources="https://d.vn/4"),
    ]
    before = [dict(r) for r in rows]
    out, merged = bfp.merge_duplicates(rows)
    assert rows == before  # không sửa đầu vào
    assert [r["point_id"] for r in out] == ["HN_FP_045", "HN_FP_050", "HN_FP_042"]
    assert merged == {"HN_FP_045": ["HN_FP_084"], "HN_FP_042": ["HN_FP_083"]}
    a = out[0]
    assert a["sources"] == "https://a.vn/1 | https://b.vn/2" and a["n_sources"] == "2"
    assert a["observed_dates"] == "2025-09-30|2025-10-08" and a["n_events"] == "2"
    assert (a["first_seen"], a["last_seen"]) == ("2025-09-30", "2025-10-08")
    assert a["trigger_class"] == "70-100"  # unknown được thay bằng lớp đã biết
    b = out[2]
    assert b["observed_dates"] == "2025-08-26|2025-09-30" and b["sources"] == "https://c.vn/3 | https://d.vn/4"
    assert b["ward"] == "phường Phú La"


def test_merge_respects_district():
    rows = [row(point_id="X1", name="Phố A", district_old="Hoàn Kiếm"),
            row(point_id="X2", name="Phố A", district_old="Hà Đông"),
            row(point_id="X3", name="phố a", district_old="")]
    out, merged = bfp.merge_duplicates(rows)
    assert [r["point_id"] for r in out] == ["X1", "X2"] and merged == {"X1": ["X3"]}


def test_build_records_merged_ids(tmp_path):
    g, _ = geocoder(tmp_path)
    rows = [row(point_id="X1", name="Khu TT18", kind="area", lat=21.0, lon=105.8),
            row(point_id="X2", name="Khu TT18", kind="area", lat=21.0, lon=105.8)]
    use, merged = bfp.merge_duplicates(rows)
    pts, _ = bfp.build(use, PIXELS, g, None, merged)
    assert [p["id"] for p in pts] == ["X1"] and pts[0]["merged_ids"] == ["X2"]


def test_committed_duplicates_merged():
    doc = json.loads(bfp.OUT_PATH.read_text(encoding="utf-8"))
    by = {p["id"]: p for p in doc["points"]}
    assert "HN_FP_083" not in by and "HN_FP_084" not in by
    assert by["HN_FP_042"]["merged_ids"] == ["HN_FP_083"] and by["HN_FP_045"]["merged_ids"] == ["HN_FP_084"]
    assert set(by["HN_FP_042"]["observed_dates"]) == {"2025-08-26", "2025-09-30"}
    assert set(by["HN_FP_045"]["observed_dates"]) == {"2025-09-30", "2025-10-08"}
    keys = [(bfp.dup_key(p["name"]), bfp.district_key(p["district_old"])) for p in doc["points"]]
    assert len(keys) == len(set(keys))


def test_bbox_and_pixel_filter(tmp_path):
    g, _ = geocoder(tmp_path)
    bad = next((la, lo) for la in (20.55, 21.4) for lo in (105.35, 106.05) if bfp.pixel_id(la, lo) not in PIXELS)
    rows = [row(point_id="IN", lat=21.03, lon=105.85), row(point_id="OUT", lat=21.6, lon=105.85),
            row(point_id="HCM", lat=10.77, lon=106.70), row(point_id="NOCELL", lat=bad[0], lon=bad[1])]
    pts, st = bfp.build(rows, PIXELS, g)
    # điểm không đạt vẫn xuất nhưng là unresolved_suspect, không có toạ độ (không vẽ)
    assert [p["id"] for p in pts] == ["IN", "OUT", "HCM", "NOCELL"]
    assert [p["geom_status"] for p in pts] == ["ok"] + ["unresolved_suspect"] * 3
    assert all(p["lat"] is None and p["pixel_id"] is None for p in pts[1:])
    assert [r["geom_status"] for r in rows] == ["ok"] + ["unresolved_suspect"] * 3
    assert st["outside_bbox"] == ["OUT", "HCM"] and st["outside_pixels"] == ["NOCELL"]
    assert st["suspect"] == 3 and st["resolved"] == 1 and len(st["suspect_lines"]) == 3
    assert st["manual"] == 4 and pts[0]["geom_note"] == "manual"
    doc = bfp.output_doc(pts)
    assert doc["n_points"] == 4 and doc["n_resolved"] == 1 and doc["n_suspect"] == 3


# ---------- quy tắc khoảng cách tới tâm quận/huyện cũ ----------

def test_district_table_complete_and_inside_bbox():
    assert len(bfp.DISTRICT_CENTROIDS) == 30  # 12 quận + 1 thị xã + 17 huyện trước 2025
    for name, (la, lo, rel, km2) in bfp.DISTRICT_CENTROIDS.items():
        assert bfp.in_bbox(la, lo), name
        assert rel > 0 and 5 < km2 < 450
    assert bfp.district_centroid("Đống Đa") == bfp.district_centroid("Quận Đống Đa") == (21.0155, 105.825)
    assert bfp.district_centroid("Ứng Hoà") == bfp.district_centroid("Huyện Ứng Hòa")
    assert bfp.district_centroid("") is None and bfp.district_centroid("Quận Không Có") is None


def test_district_distance_rule():
    c = bfp.district_centroid("Hoàn Kiếm")
    assert bfp.check_location(21.0200, 105.8480, "Hoàn Kiếm", PIXELS) == []  # Quang Trung – Trần Quốc Toản
    # toạ độ geocode sai cũ của HN_FP_066 (Sơn Tây) nếu điểm có ghi Hoàn Kiếm -> nghi sai
    why = bfp.check_location(21.02081, 105.60918, "Hoàn Kiếm", PIXELS)
    assert len(why) == 1 and "Hoàn Kiếm" in why[0] and "> 6 km" in why[0]
    # ngay trên / dưới ngưỡng 6 km (dịch theo kinh tuyến)
    dlat = bfp.MAX_DISTRICT_KM / 111.195
    assert bfp.check_location(round(c[0] + dlat * 0.98, 5), c[1], "Hoàn Kiếm", PIXELS) == []
    assert bfp.check_location(round(c[0] + dlat * 1.02, 5), c[1], "Hoàn Kiếm", PIXELS) != []
    # không có district_old, hoặc quận không có trong bảng -> chỉ kiểm tra bbox/ô
    assert bfp.check_location(21.02081, 105.60918, "", PIXELS) == []
    assert bfp.check_location(21.02081, 105.60918, "Quận Không Có", PIXELS) == []


def test_build_marks_far_point_suspect(tmp_path):
    q = "Phố Quang Trung, Hoàn Kiếm, Hà Nội"
    g, _ = geocoder(tmp_path, {q: [(21.02081, 105.60918, "Phố Quang Trung, Phường Sơn Tây, Hà Nội")]})
    rows = [row(point_id="FAR", name="Phố Quang Trung", district_old="Hoàn Kiếm"),
            row(point_id="NEAR", lat=21.0200, lon=105.8480, district_old="Hoàn Kiếm")]
    pts, st = bfp.build(rows, PIXELS, g)
    assert pts[0]["geom_status"] == "unresolved_suspect" and pts[0]["lat"] is None and pts[0]["geom_note"] is None
    assert pts[1]["geom_status"] == "ok"
    assert st["far_district"] == ["FAR"] and st["geocoded"] == 1 and st["suspect"] == 1
    assert rows[0]["geom_status"] == "unresolved_suspect"


# ---------- geocode_overrides.csv ----------

def write_overrides(path: Path, lines: list[str]) -> Path:
    path.write_text("point_id,lat,lon,status,note\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_override_beats_cache_and_csv(tmp_path):
    q = "Phố A, Hà Nội"
    g, _ = geocoder(tmp_path, {q: [(21.12, 105.63, "Phố A, Hà Nội")]})
    ov = bfp.read_overrides(write_overrides(tmp_path / "ov.csv", [
        'P1,21.0200,105.8480,ok,"intersection | node OSM 1"',
        'P2,21.0100,105.8200,ok,ghi chú tự do',
        'P3,,,unresolved,chưa chắc vị trí',
    ]))
    assert ov["P1"]["geom_note"] == "intersection" and ov["P2"]["geom_note"] == "manual"
    assert ov["P3"] == {"status": "unresolved", "lat": None, "lon": None, "geom_note": "manual", "note": "chưa chắc vị trí",
                        "skip_district": False}
    rows = [row(point_id="P1"), row(point_id="P2", lat=21.05, lon=105.85), row(point_id="P3", lat=21.03, lon=105.85),
            row(point_id="P4")]
    pts, st = bfp.build(rows, PIXELS, g, ov)
    by = {p["id"]: p for p in pts}
    assert (by["P1"]["lat"], by["P1"]["lon"], by["P1"]["geom_note"]) == (21.02, 105.848, "intersection")  # hơn cache
    assert (by["P2"]["lat"], by["P2"]["lon"]) == (21.01, 105.82)  # hơn lat/lon trong CSV
    assert by["P3"]["geom_status"] == "unresolved" and by["P3"]["lat"] is None  # buộc unresolved dù CSV có toạ độ
    assert (by["P4"]["lat"], by["P4"]["lon"]) == (21.12, 105.63)  # không có override -> cache
    assert st["override"] == 2 and st["override_unresolved"] == ["P3"] and st["geocoded"] == 1
    assert [c["params"]["q"] for c in g.session.calls] == [q]  # P1 có override -> không geocode


def test_override_still_validated(tmp_path):
    g, _ = geocoder(tmp_path)
    ov = bfp.read_overrides(write_overrides(tmp_path / "ov.csv", ["P1,21.0208,105.6092,ok,sai quận"]))
    pts, st = bfp.build([row(point_id="P1", district_old="Hoàn Kiếm")], PIXELS, g, ov)
    assert pts[0]["geom_status"] == "unresolved_suspect" and st["far_district"] == ["P1"]


def test_override_ok_edge_skips_district_only(tmp_path):
    g, _ = geocoder(tmp_path)
    ov = bfp.read_overrides(write_overrides(tmp_path / "ov.csv", [
        'P1,20.98585,105.798446,ok_edge,"approx_street | rìa huyện, đã kiểm tay"',
        'P2,20.98585,105.798446,ok,"approx_street | cùng toạ độ nhưng không đánh dấu"',
        'P3,22.0,105.8,ok_edge,ngoài bbox',
    ]))
    assert ov["P1"]["status"] == "ok" and ov["P1"]["skip_district"] and ov["P1"]["geom_note"] == "approx_street"
    rows = [row(point_id=x, district_old="Thanh Trì") for x in ("P1", "P2", "P3")]
    pts, st = bfp.build(rows, PIXELS, g, ov)
    by = {p["id"]: p for p in pts}
    assert by["P1"]["geom_status"] == "ok"
    assert by["P2"]["geom_status"] == "unresolved_suspect" and st["far_district"] == ["P2"]
    assert by["P3"]["geom_status"] == "unresolved_suspect"  # vẫn kiểm bbox / 137 ô
    assert st["outside_bbox"] == ["P3"]
    with pytest.raises(SystemExit):
        bfp.read_overrides(write_overrides(tmp_path / "bad.csv", ["P1,21,105.8,ok_edge,"]))


def test_override_file_errors(tmp_path):
    assert bfp.read_overrides(tmp_path / "missing.csv") == {}
    for bad in (["P1,,,ok,thiếu toạ độ"], ["P1,21,105.8,maybe,status lạ"], ["P1,21,105.8,ok,a", "P1,21,105.8,ok,b"],
                [",21,105.8,ok,rỗng"]):
        with pytest.raises(SystemExit):
            bfp.read_overrides(write_overrides(tmp_path / "bad.csv", bad))
    (tmp_path / "cols.csv").write_text("point_id,lat,lon\nP1,21,105.8\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        bfp.read_overrides(tmp_path / "cols.csv")


def test_committed_overrides():
    ov = bfp.read_overrides(bfp.OVERRIDES_PATH)
    ids = {r["point_id"] for r in bfp.read_csv(bfp.CSV_PATH)}
    assert set(ov) <= ids
    assert ov["HN_FP_101"]["status"] == "unresolved"
    expect = {"HN_FP_066": (21.0200, 105.8480), "HN_FP_082": (20.9700, 105.7770), "HN_FP_145": (21.0072, 105.8249)}
    for pid, c in expect.items():
        o = ov[pid]
        assert o["status"] == "ok" and o["note"]
        assert bfp.haversine_km((o["lat"], o["lon"]), c) < 0.3, pid  # gần toạ độ tham chiếu đã cho
        assert bfp.check_location(round(o["lat"], 5), round(o["lon"], 5), "", PIXELS) == []
    for o in ov.values():
        assert o["note"], "mỗi override phải ghi nguồn"
    # HN_FP_057 Triều Khúc: gần toạ độ tham khảo (trước ĐH Công nghệ GTVT); HN_FP_038 QL3 qua Mai Lâm (Đông Anh)
    assert ov["HN_FP_057"]["skip_district"] and bfp.haversine_km(
        (ov["HN_FP_057"]["lat"], ov["HN_FP_057"]["lon"]), (20.9855, 105.7985)) < 0.3
    assert bfp.haversine_km((ov["HN_FP_038"]["lat"], ov["HN_FP_038"]["lon"]), (21.0907, 105.8898)) < 1.5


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
    assert doc["n_suspect"] == sum(1 for p in doc["points"] if p["geom_status"] == "unresolved_suspect")
    ov = bfp.read_overrides(bfp.OVERRIDES_PATH)
    by = {p["id"]: p for p in doc["points"]}
    for pid, o in ov.items():
        if o["status"] == "unresolved":
            assert by[pid]["geom_status"] == "unresolved"
        elif by[pid]["geom_status"] == "ok":
            assert (by[pid]["lat"], by[pid]["lon"]) == (round(o["lat"], 5), round(o["lon"], 5))
    assert len({p["id"] for p in doc["points"]}) == len(doc["points"])
    assert {p["id"] for p in doc["points"]} <= {r["point_id"] for r in rows}
    pid_skip = {k: o["skip_district"] for k, o in ov.items()}
    for p in doc["points"]:
        assert p["kind"] in bfp.KINDS
        assert len(p["name"].split()) <= 15
        assert len(p.get("evidence", "").split()) <= 15
        assert p["geom_status"] in ("ok", "unresolved", "unresolved_suspect")
        if p["geom_status"] == "ok":
            assert p["pixel_id"] in PIXELS and bfp.in_bbox(p["lat"], p["lon"])
            assert p["pixel_id"] == bfp.pixel_id(p["lat"], p["lon"])
            skip = pid_skip.get(p["id"], False)
            assert bfp.check_location(p["lat"], p["lon"], "" if skip else p["district_old"], PIXELS) == []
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


def test_district_old_filled_with_provenance():
    rows = bfp.read_csv(bfp.CSV_PATH)
    for r in rows:
        d, src = r["district_old"].strip(), r["district_old_src"].strip()
        if not d:
            assert src == "", r["point_id"]
            continue
        assert bfp.district_centroid(d) is not None, (r["point_id"], d)  # tên quận/huyện có trong bảng tâm
        assert src == "source" or src.startswith("ward_osm:relation/") or src.startswith("text:"), (r["point_id"], src)
        if src.startswith("ward_osm:"):
            assert r["ward"].strip(), r["point_id"]  # chỉ suy từ cột ward, không từ toạ độ


def test_name_must_be_whole_trailing_words():
    # lỗi cũ: chuỗi con được nhận -> 'Nguyễn Hoàng' thành 'Nguyễn Hoàng Tôn', 'Đường Thành' thành 'Cầu Thanh Trì'
    assert not bfp.name_matches("Đường Nguyễn Hoàng", "Đường Nguyễn Hoàng Tôn, Đông Khu, Phường Xuân Đỉnh, Hà Nội")
    assert not bfp.name_matches("Đường Thành", "Đường xe máy Cầu Thanh Trì, Thôn 1, Xã Bát Tràng, Hà Nội")
    assert bfp.name_matches("Đường Thành", "Phố Đường Thành, Tổ dân phố Cửa Đông 3, Phường Hoàn Kiếm, Hà Nội")
    assert bfp.name_matches("Phố Ngọc Hà", "Ngõ 158 Phố Ngọc Hà, Vạn Bảo, Phường Ngọc Hà, Hà Nội")
    assert bfp.name_matches("Phan Bội Châu", "Phan Bội Châu - Lý Thường Kiệt, Phường Cửa Nam, Hà Nội")
    assert bfp.name_matches("Đại lộ Thăng Long", "Đại lộ Thăng Long (Láng - Hoà Lạc), Tây Mỗ, Phường Tây Mỗ, Hà Nội")


def test_district_limit_scales_with_area():
    for d in ("Hoàn Kiếm", "Đống Đa", "Nam Từ Liêm", "Hà Đông"):
        assert bfp.district_limit_km(d) == bfp.MAX_DISTRICT_KM  # nội thành: 6 km
    assert 11 < bfp.district_limit_km("Đông Anh") < 12  # 186 km²
    assert bfp.district_limit_km("Ba Vì") > bfp.district_limit_km("Sóc Sơn") > bfp.district_limit_km("Đông Anh")
    assert bfp.district_limit_km("") is None
    # HN_FP_056 (Đường 23B, Hải Bối): cách tâm Đông Anh 6,2 km nhưng trong xã Hải Bối -> không còn bị nghi sai
    assert bfp.check_location(21.10914, 105.78926, "Đông Anh", PIXELS) == []
    # HN_FP_140 geocode cũ (Nguyễn Hoàng Tôn, Xuân Đỉnh) với Nam Từ Liêm vẫn bị bắt (8,0 km > 6 km)
    assert bfp.check_location(21.07219, 105.80415, "Nam Từ Liêm", PIXELS) != []
