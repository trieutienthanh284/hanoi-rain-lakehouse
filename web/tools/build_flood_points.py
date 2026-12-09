"""Danh sách điểm có nguy cơ úng ngập -> web/public/data/flood_points.json (schema flood-points-v1).

Nguồn: web/data_src/flood_points.csv (UTF-8), đã làm sạch. Script gộp thêm các dòng trùng chỉ khác cách viết
("Ngã 3" = "Ngã ba", "Ngã 4" = "Ngã tư", "Ngã 5" = "Ngã năm", "P." = "phường", dấu/hoa thường): giữ id nhỏ nhất,
hợp nhất sources / observed_dates (merge_duplicates). Dòng bị gộp giữ nguyên trong CSV, geom_status = "merged".
Điểm thiếu lat/lon được geocode bằng Nominatim công khai (tối đa 1 request/giây, cache
web/data_src/geocode_cache.json). Không tìm được -> geom_status=unresolved, lat/lon trống, KHÔNG đoán toạ độ.
Chỉ thư viện chuẩn + requests.

Chiến lược geocode theo kind:
  segment / underpass : tên phố chính (bỏ phần trong ngoặc và phần "đoạn ...") + ward / district_old + Hà Nội
                        -> geom_note = approx_street
  point (ngã ba/tư/nút giao, "A - B") : "A và B, Hà Nội", rồi "A, <ward hoặc district_old>, Hà Nội"
                        -> geom_note = intersection (kết quả có cả A và B) | approx_street
  area                : tên khu + Hà Nội -> geom_note = approx_area
Kết quả Nominatim chỉ được nhận khi display_name chứa đúng tên phố/khu (bỏ dấu); truy vấn không kèm địa bàn
chỉ được nhận khi display_name chứa phường hoặc quận cũ của điểm (nếu điểm có ghi).

Toạ độ sửa tay: web/data_src/geocode_overrides.csv (point_id,lat,lon,status,note) được ưu tiên hơn lat/lon
trong CSV và hơn geocode_cache. status=ok cần lat/lon; status=unresolved buộc điểm thành unresolved (không geocode);
status=ok_edge như ok nhưng bỏ kiểm tra (b) — chỉ dùng cho toạ độ đã kiểm tay của điểm ở rìa một quận/huyện cũ kéo dài
(vd. Triều Khúc thuộc Thanh Trì cũ nhưng sát Thanh Xuân); note phải ghi nguồn.
Từ đầu tiên của note (trước " | ") là geom_note nếu thuộc GEOM_NOTES, ngược lại geom_note = "manual".

Kiểm tra hợp lệ (mọi điểm đã có toạ độ, kể cả override): (a) nằm trong bbox và trong 137 ô của pixels.json;
(b) nếu có district_old: cách tâm quận/huyện cũ đó ≤ district_limit_km() = max(6 km, 1,5 × √(diện tích/π)). Không đạt -> geom_status =
unresolved_suspect, lat/lon/pixel_id = null (không vẽ), liệt kê trong log build.

Cách chạy (từ thư mục gốc repo):
    python web/tools/build_flood_points.py              # geocode (nếu cần) + xuất JSON
    python web/tools/build_flood_points.py --offline    # không gọi mạng, chỉ dùng cache

Toạ độ © OpenStreetMap contributors (Nominatim, ODbL).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import time
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

WEB = Path(__file__).resolve().parents[1]
CSV_PATH = WEB / "data_src" / "flood_points.csv"
CACHE_PATH = WEB / "data_src" / "geocode_cache.json"
OVERRIDES_PATH = WEB / "data_src" / "geocode_overrides.csv"
PIXELS_PATH = WEB / "public" / "data" / "pixels.json"
OUT_PATH = WEB / "public" / "data" / "flood_points.json"
WARDS_PATH = WEB / "public" / "data" / "wards.geojson"  # ranh giới phường/xã hiện hành (OSM)
NEAR_WARD_KM = 1.5  # kết quả cách ranh phường/quận ≤ 1,5 km vẫn nhận (phố chạy qua nhiều phường)
SAME_STREET_KM = 3.0  # các kết quả cùng tên trong phạm vi này coi là cùng một tuyến (không trùng tên nơi khác)

SCHEMA = "flood-points-v1"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "hanoi-rain-lakehouse-thesis (github.com/trieutienthanh284)"
MIN_INTERVAL_S = 1.0
NOMINATIM_LIMIT = 5
BBOX = {"lat_min": 20.5, "lat_max": 21.45, "lon_min": 105.3, "lon_max": 106.1}
RES = 0.1
NCOL = 3600
MAX_NAME_WORDS = 15
MAX_EVIDENCE_WORDS = 15
MAX_OUT_BYTES = 200_000
CITY = "Hà Nội"

COLUMNS = [
    "point_id", "name", "ward", "district_old", "kind", "trigger_class", "trigger_verified",
    "trigger_classes_seen", "trigger_source", "pre_2025_season", "pre_2025_verified", "first_seen", "last_seen",
    "n_events", "observed_dates", "sources", "n_sources", "verified", "source_specific", "in_old_list",
    "evidence", "lat", "lon", "geom_status", "district_old_src",
]
# district_old_src: nguồn của district_old (không xuất ra JSON). "source" = có sẵn trong bài/văn bản nguồn;
# "ward_osm:relation/<id>" = suy từ phường/xã CŨ ở cột ward: tâm polygon boundary=historic của phường đó (OSM) nằm
# trong polygon quận/huyện cũ; "text:'…'" = địa danh nêu rõ trong tên/evidence; rỗng = không xác định được.
# Không bao giờ suy district_old từ lat/lon của điểm (nếu không, kiểm tra 6 km sẽ luôn đạt).
BOOL_COLS = ("trigger_verified", "pre_2025_season", "pre_2025_verified", "verified", "source_specific", "in_old_list")
INT_COLS = ("n_events", "n_sources")
LIST_COLS = ("trigger_classes_seen", "observed_dates")  # tách bởi "|"
KINDS = ("point", "segment", "underpass", "area")
TRIGGERS = ("50-70", "70-100", ">100", "unknown")
GEOM_NOTES = ("manual", "intersection", "approx_street", "approx_area")
OVERRIDE_STATUSES = ("ok", "ok_edge", "unresolved")
MAX_DISTRICT_KM = 6.0  # ngưỡng tối thiểu
DISTRICT_RADIUS_FACTOR = 1.5  # ngưỡng = max(6 km, 1,5 × bán kính tương đương √(diện tích/π))

# Tâm hình học (centroid theo diện tích) của 30 quận/huyện/thị xã Hà Nội trước sắp xếp 2025:
# (lat, lon, relation OSM, diện tích km² tính từ cùng polygon).
# Nguồn: ranh giới boundary=historic trên OpenStreetMap (© OpenStreetMap contributors, ODbL), lấy polygon qua
# Nominatim search/lookup (polygon_geojson=1) ngày 2026-12-09; tâm tính bằng công thức shoelace trên vòng ngoài
# (trừ vòng trong). Diện tích kiểm tra chéo với số liệu chính thức (vd. Hoàn Kiếm 5,4 km², Sóc Sơn 308 km²).
DISTRICT_CENTROIDS: dict[str, tuple[float, float, int, float]] = {
    "Quận Ba Đình": (21.0358, 105.8260, 9421136, 9.2),  # km²
    "Quận Hoàn Kiếm": (21.0290, 105.8538, 9421131, 5.4),  # km²
    "Quận Tây Hồ": (21.0693, 105.8199, 9421139, 24.7),  # km²
    "Quận Long Biên": (21.0425, 105.8940, 7115863, 60.2),  # km²
    "Quận Cầu Giấy": (21.0306, 105.7917, 9421132, 12.5),  # km²
    "Quận Đống Đa": (21.0155, 105.8250, 9421135, 10.0),  # km²
    "Quận Hai Bà Trưng": (21.0056, 105.8585, 9421134, 10.2),  # km²
    "Quận Hoàng Mai": (20.9745, 105.8632, 9421133, 40.2),  # km²
    "Quận Thanh Xuân": (20.9948, 105.8153, 9421130, 9.4),  # km²
    "Quận Nam Từ Liêm": (21.0126, 105.7615, 9421137, 32.2),  # km²
    "Quận Bắc Từ Liêm": (21.0720, 105.7613, 9421138, 45.5),  # km²
    "Quận Hà Đông": (20.9536, 105.7570, 9424587, 49.3),  # km²
    "Thị xã Sơn Tây": (21.0969, 105.4795, 7114847, 117.9),  # km²
    "Huyện Ba Vì": (21.1412, 105.3830, 7115003, 416.4),  # km²
    "Huyện Chương Mỹ": (20.8776, 105.6604, 7115367, 239.1),  # km²
    "Huyện Đan Phượng": (21.1139, 105.6774, 7115780, 78.5),  # km²
    "Huyện Đông Anh": (21.1368, 105.8409, 7114815, 186.5),  # km²
    "Huyện Gia Lâm": (21.0289, 105.9506, 7115759, 117.5),  # km²
    "Huyện Hoài Đức": (21.0241, 105.6995, 7115795, 85.5),  # km²
    "Huyện Mê Linh": (21.1835, 105.7058, 7114823, 141.5),  # km²
    "Huyện Mỹ Đức": (20.6868, 105.7203, 7115398, 227.5),  # km²
    "Huyện Phú Xuyên": (20.7356, 105.9011, 7115635, 174.5),  # km²
    "Huyện Phúc Thọ": (21.1171, 105.5837, 7114829, 120.4),  # km²
    "Huyện Quốc Oai": (20.9677, 105.5977, 7115194, 151.8),  # km²
    "Huyện Sóc Sơn": (21.2726, 105.8304, 7114806, 307.6),  # km²
    "Huyện Thạch Thất": (21.0189, 105.5302, 7115008, 188.5),  # km²
    "Huyện Thanh Oai": (20.8558, 105.7809, 7115593, 125.3),  # km²
    "Huyện Thanh Trì": (20.9327, 105.8409, 7115709, 63.2),  # km²
    "Huyện Thường Tín": (20.8450, 105.8748, 7115632, 131.1),  # km²
    "Huyện Ứng Hòa": (20.7119, 105.7993, 7115580, 189.2),  # km²
}
DISTRICT_PREFIX = re.compile(r"^(?:quan|huyen|thi xa)\s+")


def district_key(name: str) -> str:
    """'Quận Đống Đa' / 'Đống Đa' / 'đống đa' -> 'dong da'; 'Ứng Hoà' == 'Ứng Hòa'."""
    return DISTRICT_PREFIX.sub("", fold(name)).strip()


def _district(name: str) -> tuple[float, float, int, float] | None:
    if not (name or "").strip():
        return None
    for k, v in DISTRICT_CENTROIDS.items():
        if district_key(k) == district_key(name):
            return v
    return None


def district_centroid(name: str) -> tuple[float, float] | None:
    """Tâm quận/huyện cũ theo tên (có/không tiền tố, có/không dấu); None nếu rỗng hoặc không có trong bảng."""
    v = _district(name)
    return (v[0], v[1]) if v else None


def district_limit_km(name: str) -> float | None:
    """Khoảng cách tối đa tới tâm: 6 km cho quận nội thành; huyện rộng được nới theo bán kính tương đương
    (vd. Đông Anh 186 km² -> 11,5 km) để điểm ở rìa huyện không bị nghi sai."""
    v = _district(name)
    if v is None:
        return None
    return round(max(MAX_DISTRICT_KM, DISTRICT_RADIUS_FACTOR * math.sqrt(v[3] / math.pi)), 1)


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


# ---------- tiện ích thuần ----------

def fold(s: str) -> str:
    """Bỏ dấu tiếng Việt, chữ thường, gộp khoảng trắng, chuẩn hoá gạch nối."""
    s = (s or "").replace("đ", "d").replace("Đ", "D").replace("–", "-").replace("—", "-")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.lower().split())


def pixel_id(lat: float, lon: float) -> int:
    lat_idx = math.floor((lat + 90) / RES + 1e-9)
    lon_idx = math.floor((lon + 180) / RES + 1e-9)
    return lat_idx * NCOL + lon_idx


def in_bbox(lat: float, lon: float) -> bool:
    return BBOX["lat_min"] <= lat <= BBOX["lat_max"] and BBOX["lon_min"] <= lon <= BBOX["lon_max"]


def parse_bool(s: str) -> bool:
    return str(s).strip().lower() in ("true", "1", "yes")


def parse_int(s: str) -> int:
    try:
        return int(float(str(s).strip()))
    except ValueError:
        return 0


def parse_float(s: str) -> float | None:
    s = (s or "").strip()
    if not s:
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def split_sources(s: str) -> list[str]:
    return [u.strip() for u in (s or "").split(" | ") if u.strip()]


def split_bar(s: str) -> list[str]:
    return [x.strip() for x in (s or "").split("|") if x.strip()]


def n_words(s: str) -> int:
    return len((s or "").split())


# ---------- tách tên phố / khu từ tên điểm ----------

STREET_PREFIX = re.compile(r"^(?:đường|phố|đại lộ|tuyến đường|tuyến phố)\s+", re.IGNORECASE)
JUNCTION_PREFIX = re.compile(r"^(?:ngã\s*(?:ba|tư|năm|sáu|3|4|5)|nút giao|nút)\s+", re.IGNORECASE)
AREA_PREFIX = re.compile(r"^(?:khu vực|khu đô thị mới|khu đô thị|khu chung cư|chung cư|khu)\s+", re.IGNORECASE)
LOCALITY_PREFIX = re.compile(r"^(?:phường|xã|thị trấn|p\.|quận|huyện)\s*", re.IGNORECASE)
DASH = re.compile(r"\s*[-–—]\s*")


def strip_parens(s: str) -> str:
    return " ".join(re.sub(r"\([^)]*\)?", " ", s or "").split())


def cut_doan(s: str) -> str:
    """Bỏ phần ' - đoạn …', ', đoạn …', ' đoạn …'."""
    return re.split(r"\s*[-–,]?\s*\bđoạn\b", s, maxsplit=1, flags=re.IGNORECASE)[0].strip(" ,-–")


def main_street(name: str) -> str:
    """Tên phố chính của một đoạn: bỏ ngoặc, bỏ 'đoạn …', lấy phần trước dấu gạch nối đầu tiên."""
    s = cut_doan(strip_parens(name))
    s = re.sub(r"^(?:từ\s+)?số nhà\s+[\d\s\-–]+", "", s, flags=re.IGNORECASE)  # 'từ số nhà 235 - 255 Cầu Giấy'
    return " ".join(DASH.split(s)[0].split())


def junction_streets(name: str) -> list[str]:
    """'Ngã tư A - B - C (…)' -> ['A', 'B', 'C']; tên không có gạch nối -> [tên]."""
    s = JUNCTION_PREFIX.sub("", strip_parens(name)).strip()
    return [" ".join(p.split()) for p in DASH.split(s) if p.strip()]


def is_junction(name: str) -> bool:
    return bool(JUNCTION_PREFIX.match(strip_parens(name)))


def area_name(name: str) -> str:
    s = re.split(r",|\bvà\b", strip_parens(name), maxsplit=1)[0]
    return " ".join(s.split())


def core_of(name: str, locality: bool = False) -> str:
    """Phần lõi để so với display_name: bỏ dấu, bỏ tiền tố loại đường/khu (hoặc phường/xã/quận), bỏ số nhà đầu."""
    s = name.strip()
    for rx in ((LOCALITY_PREFIX,) if locality else (STREET_PREFIX, AREA_PREFIX)):
        s = rx.sub("", s).strip()
    s = re.sub(r"^\d+[a-zA-Z]?\s+", "", s)  # '155 Phùng Hưng' -> 'Phùng Hưng'
    return fold(s)


def display_head(display_name: str, n: int = 3) -> str:
    """Ba thành phần đầu của display_name = tên đối tượng (+ số nhà, + đường chứa nó); phần sau là địa bàn."""
    segs = [fold(x) for x in display_name.split(",")[:n]]
    # bỏ thành phần là địa bàn (phường/xã/quận…) để tên phường không bị nhận nhầm là tên phố
    return ", ".join(x for x in segs if not re.match(r"^(?:phuong|xa|quan|huyen|thi tran)\s", x))


def name_matches(name: str, display_name: str) -> bool:
    """Tên phải nằm ở phần đầu display_name — tránh nhận phường cùng tên hoặc một POI bất kỳ trong phường."""
    core = core_of(name)
    first = fold(display_name.split(",")[0])
    if re.match(r"^(?:phuong|xa|quan|huyen|thi tran)\s", first):  # kết quả là cả một phường/xã -> không nhận
        return False
    if not core:
        return False
    # Tên phải là trọn phần cuối của một thành phần (hoặc của một vế 'A - B'), tính theo từ: nhận 'Ngõ 158 Phố Ngọc Hà'
    # cho 'Ngọc Hà', nhưng không nhận 'Đường Nguyễn Hoàng Tôn' cho 'Nguyễn Hoàng' hay 'Cầu Thanh Trì' cho 'Thành'.
    for seg in display_head(display_name).split(", "):
        for part in DASH.split(strip_parens(seg)):
            part = part.strip()
            if part == core or part.endswith(" " + core):
                return True
    return False


def locality_matches(localities: list[str], display_name: str) -> bool:
    d = fold(display_name)
    return any(core_of(x, True) and core_of(x, True) in d for x in localities)


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = math.pi / 180
    dla, dlo = (b[0] - a[0]) * r, (b[1] - a[1]) * r
    h = math.sin(dla / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin(dlo / 2) ** 2
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(h)))


def load_wards(path: Path) -> dict[str, list[list[list[float]]]]:
    """{lõi tên phường/xã: [vòng ngoài của từng polygon ([lon, lat], ...)]}."""
    out: dict[str, list[list[list[float]]]] = {}
    for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        out.setdefault(core_of(f["properties"]["name"], True), []).extend(p[0] for p in polys)
    return out


def _in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def near_ward(lat: float, lon: float, rings: list[list[list[float]]], km: float = NEAR_WARD_KM) -> bool:
    for ring in rings:
        if _in_ring(lon, lat, ring):
            return True
        if any(haversine_km((lat, lon), (y, x)) <= km for x, y in ring):
            return True
    return False


def pick_in_locality(cands: list[dict], locs: list[str], wards: dict) -> list[dict]:
    """Lọc kết quả của truy vấn không kèm địa bàn cho một điểm có ghi phường/quận (thường là tên CŨ, trước 2025):
    1) nằm trong/gần ranh phường-xã hiện hành cùng tên, hoặc display_name có tên phường/quận đó; nếu không
    2) mọi kết quả cùng tên nằm trong SAME_STREET_KM -> một tuyến duy nhất, nhận; trùng tên nơi khác -> bỏ hết."""
    if not cands:
        return []
    known = [wards[k] for k in (core_of(x, True) for x in locs) if k in wards]
    ok = [h for h in cands
          if locality_matches(locs, h.get("display_name", ""))
          or any(near_ward(h["lat"], h["lon"], rings) for rings in known)]
    if ok:
        return ok
    if known:
        return []  # biết ranh phường mà không kết quả nào gần đó -> không đoán
    pts = [(h["lat"], h["lon"]) for h in cands]
    spread = max(haversine_km(a, b) for a in pts for b in pts)
    return cands[:1] if spread <= SAME_STREET_KM else []


def plan_queries(row: dict) -> list[tuple[str, str, str]]:
    """Các truy vấn theo thứ tự thử: (q, tên phải khớp, geom_note). Note kết thúc '+loc' = truy vấn không kèm
    địa bàn của một điểm có ghi địa bàn -> kết quả phải nằm trong phường/quận cũ đó."""
    name = row["name"].strip()
    kind = row["kind"].strip()
    locs = [x for x in (row.get("ward", "").strip(), row.get("district_old", "").strip()) if x]
    out: list[tuple[str, str, str]] = []

    def street_queries(street: str, note: str) -> None:
        if not street:
            return
        for loc in locs:
            out.append((f"{street}, {loc}, {CITY}", street, note))
        out.append((f"{street}, {CITY}", street, note + ("+loc" if locs else "")))

    if kind == "area":
        a = area_name(name)
        out.append((f"{a}, {CITY}", a, "approx_area"))
        return dedupe(out)
    if kind == "point" or is_junction(name):
        parts = junction_streets(name)
        if len(parts) >= 2:
            out.append((f"{parts[0]} và {parts[1]}, {CITY}", parts[0], "intersection"))
            street_queries(parts[0], "approx_street")
            street_queries(parts[1], "approx_street")
        elif parts:
            street_queries(parts[0], "approx_street")
        return dedupe(out)
    if kind == "underpass":
        street_queries(main_street(name), "approx_street")
        inner = re.search(r"\(([^)]*)\)", name)
        if inner:
            sub = junction_streets(inner.group(1))
            if len(sub) >= 2:
                out.append((f"{sub[0]} và {sub[1]}, {CITY}", sub[0], "intersection"))
                street_queries(sub[0], "approx_street")
        m = re.search(r"(đại lộ [^,(]+)", name, flags=re.IGNORECASE)
        if m:
            street_queries(" ".join(m.group(1).split()), "approx_street")
        return dedupe(out)
    street_queries(main_street(name), "approx_street")
    return dedupe(out)


def dedupe(qs: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    seen: set[str] = set()
    out = []
    for q in qs:
        if q[0] not in seen:
            seen.add(q[0])
            out.append(q)
    return out


# ---------- CSV ----------

def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    missing = [c for c in COLUMNS if rows and c not in rows[0]]
    if missing:
        raise SystemExit(f"{path}: thiếu cột {missing}")
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(rows[0].keys()) if rows else COLUMNS
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def read_overrides(path: Path) -> dict[str, dict]:
    """{point_id: {"status", "lat", "lon", "geom_note", "note"}}; file không có -> {}. Dòng sai -> dừng build."""
    if not path.exists():
        return {}
    out: dict[str, dict] = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        need = ["point_id", "lat", "lon", "status", "note"]
        if rd.fieldnames != need:
            raise SystemExit(f"{path}: cột phải là {need}, đang là {rd.fieldnames}")
        for i, r in enumerate(rd, start=2):
            pid, status = r["point_id"].strip(), r["status"].strip()
            lat, lon = parse_float(r["lat"]), parse_float(r["lon"])
            if not pid or status not in OVERRIDE_STATUSES:
                raise SystemExit(f"{path}:{i}: point_id rỗng hoặc status '{status}' không thuộc {OVERRIDE_STATUSES}")
            if pid in out:
                raise SystemExit(f"{path}:{i}: {pid} lặp lại")
            has = status != "unresolved"
            if has and (lat is None or lon is None):
                raise SystemExit(f"{path}:{i}: {pid} status={status} nhưng thiếu lat/lon")
            note = " ".join((r["note"] or "").split())
            if status == "ok_edge" and not note:
                raise SystemExit(f"{path}:{i}: {pid} status=ok_edge phải ghi nguồn trong note")
            head = note.split(" | ", 1)[0].strip()
            out[pid] = {"status": "ok" if has else status, "lat": lat if has else None, "lon": lon if has else None,
                        "geom_note": head if head in GEOM_NOTES else "manual", "note": note,
                        "skip_district": status == "ok_edge"}
    return out


# ---------- gộp trùng ----------

DUP_SUBS = [
    (re.compile(r"\bnga 3\b"), "nga ba"),
    (re.compile(r"\bnga 4\b"), "nga tu"),
    (re.compile(r"\bnga 5\b"), "nga nam"),
    (re.compile(r"(?:^|(?<=[\s,(]))p\.\s*"), "phuong "),
]


def dup_key(s: str) -> str:
    """Khoá so trùng: bỏ dấu/hoa thường; 'Ngã 3'='Ngã ba', 'Ngã 4'='Ngã tư', 'Ngã 5'='Ngã năm', 'P.'='phường';
    bỏ dấu câu thừa."""
    k = fold(s)
    for rx, sub in DUP_SUBS:
        k = rx.sub(sub, k)
    k = re.sub(r"[,;.]", " ", k)
    k = re.sub(r"\s*-\s*", " - ", k)
    return " ".join(k.split())


def _union(a: list[str], b: list[str]) -> list[str]:
    return list(dict.fromkeys([*a, *b]))


def merge_rows(keep: dict, other: dict) -> dict:
    """Hợp nhất `other` vào `keep` (giữ point_id của `keep`): sources / observed_dates / trigger_classes_seen hợp lại,
    first_seen nhỏ nhất, last_seen lớn nhất, cờ boolean OR, trường rỗng lấy từ dòng kia."""
    m = dict(keep)
    src = _union(split_sources(keep["sources"]), split_sources(other["sources"]))
    m["sources"] = " | ".join(src)
    m["n_sources"] = str(len(src))
    dates = sorted(set(split_bar(keep["observed_dates"])) | set(split_bar(other["observed_dates"])))
    m["observed_dates"] = "|".join(dates)
    m["n_events"] = str(max(len(dates), parse_int(keep["n_events"]), parse_int(other["n_events"])))
    m["trigger_classes_seen"] = "|".join(_union(split_bar(keep["trigger_classes_seen"]),
                                                split_bar(other["trigger_classes_seen"])))
    for c, f in (("first_seen", min), ("last_seen", max)):
        vals = [x for x in (keep[c].strip(), other[c].strip()) if x]
        m[c] = f(vals) if vals else ""
    for c in BOOL_COLS:
        m[c] = "true" if parse_bool(keep[c]) or parse_bool(other[c]) else "false"
    if keep["trigger_class"].strip() in ("", "unknown") and other["trigger_class"].strip() not in ("", "unknown"):
        for c in ("trigger_class", "trigger_source"):
            m[c] = other[c]
    for c in ("ward", "district_old", "district_old_src", "evidence", "lat", "lon"):
        if not (m.get(c) or "").strip() and (other.get(c) or "").strip():
            m[c] = other[c]
    return m


def merge_duplicates(rows: list[dict]) -> tuple[list[dict], dict[str, list[str]]]:
    """Gộp các dòng có cùng dup_key(name) và cùng quận cũ (hoặc một bên để trống). Trả (dòng sau gộp theo thứ tự id
    giữ lại, {id giữ: [id bị gộp]}). Không sửa `rows`."""
    by_key: dict[str, list[dict]] = {}
    for r in rows:
        by_key.setdefault(dup_key(r["name"]), []).append(r)
    merged: dict[str, list[str]] = {}
    drop: set[str] = set()
    out: dict[str, dict] = {}
    for group in by_key.values():
        group = sorted(group, key=lambda r: r["point_id"].strip())
        while group:
            keep, rest = group[0], []
            for o in group[1:]:
                dk, do = district_key(keep["district_old"]), district_key(o["district_old"])
                if dk and do and dk != do:
                    rest.append(o)
                    continue
                keep = merge_rows(keep, o)
                merged.setdefault(keep["point_id"].strip(), []).append(o["point_id"].strip())
                drop.add(o["point_id"].strip())
            out[keep["point_id"].strip()] = keep
            group = rest
    return [out[r["point_id"].strip()] for r in rows if r["point_id"].strip() not in drop], merged


def check_location(lat: float, lon: float, district_old: str, pixel_ids: set[int]) -> list[str]:
    """Lý do một toạ độ bị nghi sai (rỗng = hợp lệ): ngoài bbox / ngoài 137 ô / xa tâm quận-huyện cũ > 6 km."""
    if not in_bbox(lat, lon):
        return [f"ngoài bbox Hà Nội ({lat}, {lon})"]
    why = []
    px = pixel_id(lat, lon)
    if px not in pixel_ids:
        why.append(f"pixel_id {px} không thuộc 137 ô của pixels.json")
    c, lim = district_centroid(district_old), district_limit_km(district_old)
    if c is not None and lim is not None:
        d = haversine_km((lat, lon), c)
        if d > lim:
            why.append(f"cách tâm {district_old} {d:.1f} km > {lim:g} km")
    return why


# ---------- geocode ----------

class Geocoder:
    """Nominatim công khai, ≤ 1 request/giây, cache theo chuỗi truy vấn (cả kết quả rỗng)."""

    def __init__(self, cache_path: Path, offline: bool = False, session=None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        self.cache_path = cache_path
        self.offline = offline
        self.session = session
        self.sleep = sleep
        self.clock = clock
        self.last = -1e9
        self.requests = 0
        self.cache: dict[str, list[dict]] = {}
        self.wards = load_wards(WARDS_PATH) if WARDS_PATH.exists() else {}
        if cache_path.exists():
            raw = json.loads(cache_path.read_text(encoding="utf-8"))
            # định dạng cũ: một kết quả (dict) hoặc None
            self.cache = {q: (v if isinstance(v, list) else ([v] if v else [])) for q, v in raw.items()}

    def search(self, q: str) -> list[dict] | None:
        """Danh sách kết quả (lat, lon, display_name); None nếu offline và chưa có trong cache."""
        if q in self.cache:
            return self.cache[q]
        if self.offline:
            return None
        if self.session is None:
            import requests  # chỉ cần khi thật sự gọi mạng

            self.session = requests.Session()
        wait = MIN_INTERVAL_S - (self.clock() - self.last)
        if wait > 0:
            self.sleep(wait)
        self.last = self.clock()
        self.requests += 1
        r = self.session.get(
            NOMINATIM_URL,
            params={
                "q": q, "format": "jsonv2", "limit": NOMINATIM_LIMIT, "countrycodes": "vn",
                "viewbox": f"{BBOX['lon_min']},{BBOX['lat_max']},{BBOX['lon_max']},{BBOX['lat_min']}", "bounded": 1,
            },
            headers={"User-Agent": USER_AGENT, "Accept-Language": "vi"},
            timeout=30,
        )
        r.raise_for_status()
        hits = [{"lat": round(float(h["lat"]), 6), "lon": round(float(h["lon"]), 6),
                 "display_name": h.get("display_name", "")} for h in r.json()]
        self.cache[q] = hits
        return hits

    def locate(self, row: dict) -> tuple[float, float, str, str] | None:
        """(lat, lon, geom_note, query) theo kế hoạch truy vấn; None = không tìm được (không đoán)."""
        locs = [x for x in (row.get("ward", "").strip(), row.get("district_old", "").strip()) if x]
        for q, must, note in plan_queries(row):
            need_loc = note.endswith("+loc")
            note = note.removesuffix("+loc")
            cands = [h for h in self.search(q) or [] if name_matches(must, h.get("display_name", ""))]
            if need_loc:
                cands = pick_in_locality(cands, locs, self.wards)
            for h in cands:
                d = h.get("display_name", "")
                if note == "intersection":
                    both = q.rsplit(",", 1)[0].split(" và ")
                    if not all(name_matches(o, d) for o in both):
                        note = "approx_street"
                return h["lat"], h["lon"], note, q
        return None

    def save(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.cache, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(self.cache_path)


# ---------- build ----------

def to_point(r: dict) -> dict:
    kind = r["kind"].strip()
    trig = r["trigger_class"].strip()
    p: dict = {
        "id": r["point_id"].strip(),
        "name": " ".join(r["name"].split()[:MAX_NAME_WORDS]),
        "ward": r["ward"].strip(),
        "district_old": r["district_old"].strip(),
        "kind": kind if kind in KINDS else "point",
        "trigger_class": trig if trig in TRIGGERS else "unknown",
        "trigger_source": r["trigger_source"].strip(),
        "first_seen": r["first_seen"].strip() or None,
        "last_seen": r["last_seen"].strip() or None,
        "sources": split_sources(r["sources"]),
    }
    for c in BOOL_COLS:
        p[c] = parse_bool(r[c])
    for c in INT_COLS:
        p[c] = parse_int(r[c])
    for c in LIST_COLS:
        p[c] = split_bar(r[c])
    ev = " ".join(r.get("evidence", "").split())
    if ev and n_words(ev) <= MAX_EVIDENCE_WORDS:
        p["evidence"] = ev
    return p


def build(rows: list[dict], pixel_ids: set[int], geocoder: Geocoder,
          overrides: dict[str, dict] | None = None, merged: dict[str, list[str]] | None = None
          ) -> tuple[list[dict], dict]:
    """Mỗi dòng (đã qua merge_duplicates) -> một điểm. Điểm unresolved / unresolved_suspect vẫn xuất (lat/lon/pixel_id = null,
    không vẽ). Thứ tự nguồn toạ độ: geocode_overrides.csv > lat/lon trong CSV > geocode (cache/Nominatim)."""
    overrides = overrides or {}
    merged = merged or {}
    st = {"rows": len(rows), "resolved": 0, "unresolved": 0, "suspect": 0, "manual": 0, "geocoded": 0,
          "override": 0, "override_unresolved": [], "outside_bbox": [], "outside_pixels": [], "far_district": [],
          "suspect_lines": [], "unknown_district": set(), "unresolved_names": [], "geom_note": Counter()}
    ids = {r["point_id"].strip() for r in rows} | {x for v in merged.values() for x in v}
    st["unused_overrides"] = sorted(set(overrides) - ids)
    points: list[dict] = []

    def unresolved(p: dict, r: dict, status: str = "unresolved") -> None:
        r["geom_status"] = status
        points.append({**p, "lat": None, "lon": None, "pixel_id": None, "geom_status": status, "geom_note": None})

    for r in rows:
        p = to_point(r)
        if merged.get(p["id"]):
            p["merged_ids"] = merged[p["id"]]
        if not p["id"] or not p["name"]:
            log(f"bỏ dòng thiếu point_id/name: {r}")
            continue
        ov = overrides.get(p["id"])
        if ov is not None and ov["status"] == "unresolved":
            st["unresolved"] += 1
            st["override_unresolved"].append(p["id"])
            st["unresolved_names"].append(f"{p['id']} {p['name']} (override: {ov['note']})")
            unresolved(p, r)
            continue
        if ov is not None:
            lat, lon, note = ov["lat"], ov["lon"], ov["geom_note"]
            st["override"] += 1
        else:
            lat, lon = parse_float(r.get("lat", "")), parse_float(r.get("lon", ""))
            note = "manual"
            if lat is None or lon is None:
                hit = geocoder.locate(r)
                if hit is None:
                    r["lat"] = r["lon"] = ""
                    st["unresolved"] += 1
                    st["unresolved_names"].append(f"{p['id']} {p['name']}")
                    unresolved(p, r)
                    continue
                lat, lon, note, _ = hit
                st["geocoded"] += 1
            else:
                st["manual"] += 1
        lat, lon = round(lat, 5), round(lon, 5)  # làm tròn trước để pixel_id khớp toạ độ xuất ra
        if p["district_old"] and district_centroid(p["district_old"]) is None:
            st["unknown_district"].add(p["district_old"])
        skip = ov is not None and ov.get("skip_district")
        why = check_location(lat, lon, "" if skip else p["district_old"], pixel_ids)
        if why:
            for w, key in (("ngoài bbox", "outside_bbox"), ("137 ô", "outside_pixels"), ("tâm", "far_district")):
                if any(w in x for x in why):
                    st[key].append(p["id"])
            st["suspect"] += 1
            st["suspect_lines"].append(f"{p['id']} {p['name']} ({lat}, {lon}): {'; '.join(why)}")
            unresolved(p, r, "unresolved_suspect")
            continue
        r["geom_status"] = "ok"  # toạ độ geocode nằm trong geocode_cache.json; lat/lon trong CSV chỉ để nhập tay
        st["resolved"] += 1
        st["geom_note"][note] += 1
        points.append({**p, "lat": lat, "lon": lon, "pixel_id": pixel_id(lat, lon), "geom_status": "ok",
                       "geom_note": note})
    return points, st


def summary_table(points: list[dict], st: dict) -> str:
    lines = [
        f"Tổng dòng CSV: {st['rows']}",
        f"  resolved (vẽ được): {st['resolved']}",
        f"    nguồn toạ độ trước kiểm tra: override {st['override']}, geocode {st['geocoded']}, toạ độ tay {st['manual']}",
        f"  unresolved: {st['unresolved']}  (trong đó do override: {st['override_unresolved']})",
        f"  unresolved_suspect: {st['suspect']}",
        f"    ngoài bbox Hà Nội: {st['outside_bbox']}",
        f"    ngoài 137 ô: {st['outside_pixels']}",
        f"    xa tâm quận/huyện cũ quá ngưỡng: {st['far_district']}",
        f"  geom_note: {dict(st['geom_note'])}",
        "",
        "trigger_class × trigger_verified (resolved / unresolved):",
        f"  {'trigger_class':<14}{'verified':>12}{'chưa kiểm':>12}",
    ]
    for t in TRIGGERS:
        cells = []
        for v in (True, False):
            sel = [p for p in points if p["trigger_class"] == t and p["trigger_verified"] is v]
            ok = sum(1 for p in sel if p["geom_status"] == "ok")
            cells.append(f"{ok} / {len(sel) - ok}")
        lines.append(f"  {t:<14}{cells[0]:>12}{cells[1]:>12}")
    return "\n".join(lines)


def output_doc(points: list[dict], now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    return {
        "schema": SCHEMA,
        "generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "attribution": "Danh sách điểm ngập: Sở Xây dựng / Công ty Thoát nước Hà Nội (qua báo chí), "
                       "TT Dự báo KTTV quốc gia, báo chí; toạ độ © OpenStreetMap contributors (Nominatim, ODbL)",
        "n_points": len(points),
        "n_resolved": sum(1 for p in points if p["geom_status"] == "ok"),
        "n_suspect": sum(1 for p in points if p["geom_status"] == "unresolved_suspect"),
        "points": points,
    }


def write_json(path: Path, doc: dict) -> int:
    raw = (json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    if len(raw) >= MAX_OUT_BYTES:
        raise SystemExit(f"{path.name} = {len(raw)} B ≥ {MAX_OUT_BYTES} B")
    tmp = path.with_suffix(".json.tmp")
    tmp.write_bytes(raw)
    tmp.replace(path)
    return len(raw)


# ---------- main ----------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--csv", type=Path, default=CSV_PATH)
    ap.add_argument("--out", type=Path, default=OUT_PATH)
    ap.add_argument("--overrides", type=Path, default=OVERRIDES_PATH)
    ap.add_argument("--offline", action="store_true", help="không gọi Nominatim, chỉ dùng cache")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")

    rows = read_csv(a.csv)
    overrides = read_overrides(a.overrides)
    pixel_ids = {p["id"] for p in json.loads(PIXELS_PATH.read_text(encoding="utf-8"))["pixels"]}
    geo = Geocoder(CACHE_PATH, offline=a.offline)
    use, merged = merge_duplicates(rows)
    try:
        points, st = build(use, pixel_ids, geo, overrides, merged)
    finally:
        geo.save()
    # ghi lại geom_status (ok/unresolved/unresolved_suspect/merged) vào CSV gốc; dòng gộp giữ nguyên dữ liệu
    status = {r["point_id"].strip(): r.get("geom_status", "") for r in use}
    gone = {x for v in merged.values() for x in v}
    for r in rows:
        pid = r["point_id"].strip()
        r["geom_status"] = "merged" if pid in gone else status.get(pid, r.get("geom_status", ""))
    write_csv(a.csv, rows)
    for k, v in merged.items():
        print(f"  gộp trùng: {k} <- {v}")
    size = write_json(a.out, output_doc(points))
    print(f"{a.out.name}: {len(points)} điểm ({size} B); {geo.requests} request Nominatim mới")
    print(summary_table(points, st))
    print(f"  pre_2025_verified: {sum(1 for p in points if p['pre_2025_verified'])}")
    for n in st["suspect_lines"]:
        print(f"  unresolved_suspect: {n}")
        log(f"NGHI SAI TOẠ ĐỘ, không vẽ: {n}")
    for n in st["unresolved_names"]:
        print(f"  unresolved: {n}")
    if st["unused_overrides"]:
        log(f"cảnh báo: override không khớp point_id nào: {st['unused_overrides']}")
    if st["unknown_district"]:
        log(f"cảnh báo: district_old không có trong DISTRICT_CENTROIDS (bỏ qua kiểm tra 6 km): {sorted(st['unknown_district'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
