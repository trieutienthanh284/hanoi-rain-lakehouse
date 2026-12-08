"""Danh sách điểm có nguy cơ úng ngập -> web/public/data/flood_points.json (schema flood-points-v1).

Nguồn: web/data_src/flood_points.csv (UTF-8), đã làm sạch và gộp trùng sẵn — script KHÔNG gộp lại.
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
    "evidence", "lat", "lon", "geom_status",
]
BOOL_COLS = ("trigger_verified", "pre_2025_season", "pre_2025_verified", "verified", "source_specific", "in_old_list")
INT_COLS = ("n_events", "n_sources")
LIST_COLS = ("trigger_classes_seen", "observed_dates")  # tách bởi "|"
KINDS = ("point", "segment", "underpass", "area")
TRIGGERS = ("50-70", "70-100", ">100", "unknown")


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
    return bool(core) and core in display_head(display_name)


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


def build(rows: list[dict], pixel_ids: set[int], geocoder: Geocoder) -> tuple[list[dict], dict]:
    """Mỗi dòng CSV -> một điểm (không gộp). Điểm unresolved vẫn xuất (lat/lon/pixel_id = null, không vẽ)."""
    st = {"rows": len(rows), "resolved": 0, "unresolved": 0, "manual": 0, "geocoded": 0, "outside_bbox": [],
          "outside_pixels": [], "unresolved_names": [], "geom_note": Counter()}
    points: list[dict] = []
    for r in rows:
        p = to_point(r)
        if not p["id"] or not p["name"]:
            log(f"bỏ dòng thiếu point_id/name: {r}")
            continue
        lat, lon = parse_float(r.get("lat", "")), parse_float(r.get("lon", ""))
        note = "manual"
        if lat is None or lon is None:
            hit = geocoder.locate(r)
            if hit is None:
                r["geom_status"] = "unresolved"
                r["lat"] = r["lon"] = ""
                st["unresolved"] += 1
                st["unresolved_names"].append(f"{p['id']} {p['name']}")
                points.append({**p, "lat": None, "lon": None, "pixel_id": None, "geom_status": "unresolved",
                               "geom_note": None})
                continue
            lat, lon, note, _ = hit
            st["geocoded"] += 1
        else:
            st["manual"] += 1
        r["geom_status"] = "ok"  # toạ độ geocode nằm trong geocode_cache.json; lat/lon trong CSV chỉ để nhập tay
        lat, lon = round(lat, 5), round(lon, 5)  # làm tròn trước để pixel_id khớp toạ độ xuất ra
        if not in_bbox(lat, lon):
            log(f"bỏ {p['id']} {p['name']}: ngoài bbox Hà Nội ({lat}, {lon})")
            st["outside_bbox"].append(p["id"])
            continue
        px = pixel_id(lat, lon)
        if px not in pixel_ids:
            log(f"bỏ {p['id']} {p['name']}: pixel_id {px} không thuộc 137 ô của pixels.json")
            st["outside_pixels"].append(p["id"])
            continue
        st["resolved"] += 1
        st["geom_note"][note] += 1
        points.append({**p, "lat": lat, "lon": lon, "pixel_id": px, "geom_status": "ok", "geom_note": note})
    return points, st


def summary_table(points: list[dict], st: dict) -> str:
    lines = [
        f"Tổng dòng CSV: {st['rows']}",
        f"  resolved (vẽ được): {st['resolved']}  (geocode thành công {st['geocoded']}, toạ độ tay {st['manual']},"
        f" trước khi lọc bbox/ô)",
        f"  unresolved: {st['unresolved']}",
        f"  bỏ vì ngoài bbox Hà Nội: {len(st['outside_bbox'])} {st['outside_bbox']}",
        f"  bỏ vì ngoài 137 ô: {len(st['outside_pixels'])} {st['outside_pixels']}",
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
    ap.add_argument("--offline", action="store_true", help="không gọi Nominatim, chỉ dùng cache")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")

    rows = read_csv(a.csv)
    pixel_ids = {p["id"] for p in json.loads(PIXELS_PATH.read_text(encoding="utf-8"))["pixels"]}
    geo = Geocoder(CACHE_PATH, offline=a.offline)
    try:
        points, st = build(rows, pixel_ids, geo)
    finally:
        geo.save()
    write_csv(a.csv, rows)  # ghi lại geom_status (ok/unresolved)
    size = write_json(a.out, output_doc(points))
    print(f"{a.out.name}: {len(points)} điểm ({size} B); {geo.requests} request Nominatim mới")
    print(summary_table(points, st))
    print(f"  pre_2025_verified: {sum(1 for p in points if p['pre_2025_verified'])}")
    for n in st["unresolved_names"]:
        print(f"  unresolved: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
