"""Danh sách điểm có nguy cơ úng ngập -> web/public/data/flood_points.json (schema flood-points-v1).

Nguồn: web/data_src/flood_points.csv (UTF-8). Dòng thiếu lat/lon được geocode bằng Nominatim công khai
(tối đa 1 request/giây, có cache web/data_src/geocode_cache.json). Không tìm được -> geom_status=unresolved,
giữ lat/lon trống, KHÔNG đoán toạ độ. Chỉ thư viện chuẩn + requests.

Cách chạy (từ thư mục gốc repo):
    python web/tools/build_flood_points.py                 # geocode (nếu cần) + xuất JSON
    python web/tools/build_flood_points.py --offline       # không gọi mạng, chỉ dùng cache
    python web/tools/build_flood_points.py --seed-news     # thêm dòng seed từ public/data/news.json vào CSV

Toạ độ © OpenStreetMap contributors (Nominatim, ODbL).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

WEB = Path(__file__).resolve().parents[1]
CSV_PATH = WEB / "data_src" / "flood_points.csv"
CACHE_PATH = WEB / "data_src" / "geocode_cache.json"
PIXELS_PATH = WEB / "public" / "data" / "pixels.json"
NEWS_PATH = WEB / "public" / "data" / "news.json"
OUT_PATH = WEB / "public" / "data" / "flood_points.json"

SCHEMA = "flood-points-v1"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "hanoi-rain-lakehouse-thesis (github.com/trieutienthanh284)"
MIN_INTERVAL_S = 1.0
BBOX = {"lat_min": 20.5, "lat_max": 21.45, "lon_min": 105.3, "lon_max": 106.1}
RES = 0.1
NCOL = 3600
MAX_NAME_WORDS = 15
MAX_OUT_BYTES = 200_000
SEASON_2025_START = "2025-05-01"

COLUMNS = [
    "point_id", "name", "ward", "kind", "trigger_class", "trigger_source", "pre_2025_season",
    "first_seen", "last_seen", "n_events", "sources", "lat", "lon", "geom_status",
]
KINDS = ("point", "segment", "underpass")
# Thứ tự độ nhạy: lớp kích hoạt ở lượng mưa thấp hơn là "nghiêm" hơn; unknown xếp cuối.
TRIGGER_ORDER = ("50-70", "70-100", ">100", "unknown")
EXAMPLE_PREFIX = "EXAMPLE"


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


# ---------- tiện ích thuần ----------

def fold(s: str) -> str:
    """Chuẩn hoá tên: bỏ dấu tiếng Việt, chữ thường, gộp khoảng trắng."""
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.lower().split())


def pixel_id(lat: float, lon: float) -> int:
    lat_idx = math.floor((lat + 90) / RES + 1e-9)
    lon_idx = math.floor((lon + 180) / RES + 1e-9)
    return lat_idx * NCOL + lon_idx


TYPE_WORDS = ("duong", "pho", "phuong", "xa", "dai lo", "khu do thi", "tuyen duong", "tuyen pho")


def name_matches(name: str, display_name: str) -> bool:
    """Kết quả Nominatim chỉ được nhận khi tên (bỏ dấu, bỏ tiền tố loại đường/phường) có trong display_name.

    Tránh nhận nhầm một POI bất kỳ (ngân hàng, toà nhà…) mà Nominatim trả về cho truy vấn tự do.
    """
    core = fold(name)
    for w in sorted(TYPE_WORDS, key=len, reverse=True):
        if core.startswith(w + " "):
            core = core[len(w) + 1:]
            break
    return bool(core) and core in fold(display_name)


def in_bbox(lat: float, lon: float) -> bool:
    return BBOX["lat_min"] <= lat <= BBOX["lat_max"] and BBOX["lon_min"] <= lon <= BBOX["lon_max"]


def stricter_trigger(a: str, b: str) -> str:
    ra = TRIGGER_ORDER.index(a) if a in TRIGGER_ORDER else len(TRIGGER_ORDER) - 1
    rb = TRIGGER_ORDER.index(b) if b in TRIGGER_ORDER else len(TRIGGER_ORDER) - 1
    return TRIGGER_ORDER[min(ra, rb)]


def parse_bool(s: str) -> bool:
    return str(s).strip().lower() in ("true", "1", "yes")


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


def clip_words(s: str, n: int = MAX_NAME_WORDS) -> str:
    w = (s or "").split()
    return " ".join(w[:n])


# ---------- CSV ----------

def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    missing = [c for c in COLUMNS if rows and c not in rows[0]]
    if missing:
        raise SystemExit(f"{path}: thiếu cột {missing}")
    return rows


def write_csv(path: Path, rows: Iterable[dict]) -> None:
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in COLUMNS})
    tmp.replace(path)


# ---------- geocode ----------

class Geocoder:
    """Nominatim công khai, ≤ 1 request/giây, cache theo chuỗi truy vấn. Không có kết quả -> None (cache cả None)."""

    def __init__(self, cache_path: Path, offline: bool = False, session=None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        self.cache_path = cache_path
        self.offline = offline
        self.session = session
        self.sleep = sleep
        self.clock = clock
        self.last = -1e9
        self.requests = 0
        self.cache: dict[str, dict | None] = {}
        if cache_path.exists():
            self.cache = json.loads(cache_path.read_text(encoding="utf-8"))

    @staticmethod
    def query_of(name: str, ward: str) -> str:
        parts = [p.strip() for p in (name, ward) if p and p.strip()]
        return ", ".join(parts + ["Hà Nội", "Việt Nam"])

    def lookup(self, name: str, ward: str) -> tuple[float, float] | None:
        """Toạ độ nếu Nominatim trả kết quả có chứa đúng tên; ngược lại None (không đoán)."""
        q = self.query_of(name, ward)
        hit = self.cache[q] if q in self.cache else self._fetch(q)
        if not hit or not name_matches(name, hit.get("display_name", "")):
            return None
        return hit["lat"], hit["lon"]

    def _fetch(self, q: str) -> dict | None:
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
            params={"q": q, "format": "jsonv2", "limit": 1, "countrycodes": "vn"},
            headers={"User-Agent": USER_AGENT, "Accept-Language": "vi"},
            timeout=30,
        )
        r.raise_for_status()
        js = r.json()
        hit = {"lat": round(float(js[0]["lat"]), 6), "lon": round(float(js[0]["lon"]), 6),
               "display_name": js[0].get("display_name", "")} if js else None
        self.cache[q] = hit
        return hit

    def save(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.cache, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(self.cache_path)


# ---------- build ----------

def build(rows: list[dict], pixel_ids: set[int], geocoder: Geocoder) -> tuple[list[dict], dict]:
    stats = {"rows": len(rows), "examples_skipped": 0, "geocoded": 0, "unresolved": 0, "outside_bbox": 0,
             "outside_pixels": 0, "merged": 0}
    unresolved_names: list[str] = []
    groups: dict[tuple[str, str], dict] = {}
    for r in rows:
        pid = (r.get("point_id") or "").strip()
        if pid.upper().startswith(EXAMPLE_PREFIX):
            stats["examples_skipped"] += 1
            continue
        name = clip_words((r.get("name") or "").strip())
        ward = (r.get("ward") or "").strip()
        if not name:
            log(f"bỏ {pid}: thiếu tên")
            continue
        lat, lon = parse_float(r.get("lat", "")), parse_float(r.get("lon", ""))
        if lat is None or lon is None:
            hit = geocoder.lookup(name, ward)
            if hit is None:
                r["geom_status"] = "unresolved"
                r["lat"] = r["lon"] = ""
                stats["unresolved"] += 1
                unresolved_names.append(f"{pid} {name}")
                continue
            lat, lon = hit
            r["geom_status"] = "ok"  # toạ độ geocode nằm trong geocode_cache.json; lat/lon trong CSV chỉ để nhập tay
            stats["geocoded"] += 1
        else:
            r["geom_status"] = "ok"
        lat, lon = round(lat, 5), round(lon, 5)  # làm tròn trước để pixel_id khớp toạ độ xuất ra
        if not in_bbox(lat, lon):
            log(f"bỏ {pid} {name}: ngoài bbox Hà Nội ({lat}, {lon})")
            stats["outside_bbox"] += 1
            continue
        px = pixel_id(lat, lon)
        if px not in pixel_ids:
            log(f"bỏ {pid} {name}: pixel_id {px} không có trong pixels.json")
            stats["outside_pixels"] += 1
            continue
        kind = (r.get("kind") or "point").strip()
        trig = (r.get("trigger_class") or "unknown").strip()
        pt = {
            "id": pid,
            "name": name,
            "ward": ward,
            "kind": kind if kind in KINDS else "point",
            "trigger_class": trig if trig in TRIGGER_ORDER else "unknown",
            "pre_2025_season": parse_bool(r.get("pre_2025_season", "")),
            "n_events": int(parse_float(r.get("n_events", "")) or 0),
            "first_seen": (r.get("first_seen") or "").strip() or None,
            "last_seen": (r.get("last_seen") or "").strip() or None,
            "sources": split_sources(r.get("sources", "")),
            "lat": lat,
            "lon": lon,
            "pixel_id": px,
        }
        key = (fold(name), fold(ward))
        g = groups.get(key)
        if g is None:
            groups[key] = pt
            continue
        stats["merged"] += 1
        g["n_events"] += pt["n_events"]
        g["sources"] += [u for u in pt["sources"] if u not in g["sources"]]
        g["trigger_class"] = stricter_trigger(g["trigger_class"], pt["trigger_class"])
        g["pre_2025_season"] = g["pre_2025_season"] or pt["pre_2025_season"]
        dates_f = [d for d in (g["first_seen"], pt["first_seen"]) if d]
        dates_l = [d for d in (g["last_seen"], pt["last_seen"]) if d]
        g["first_seen"] = min(dates_f) if dates_f else None
        g["last_seen"] = max(dates_l) if dates_l else None
    points = sorted(groups.values(), key=lambda p: p["id"])
    stats["unresolved_names"] = unresolved_names
    return points, stats


def summary(points: list[dict], stats: dict) -> dict:
    by = {k: 0 for k in TRIGGER_ORDER}
    for p in points:
        by[p["trigger_class"]] += 1
    return {
        "n_points": len(points),
        "by_trigger_class": by,
        "unresolved": stats["unresolved"],
        "pre_2025_season": sum(1 for p in points if p["pre_2025_season"]),
        **{k: stats[k] for k in ("rows", "examples_skipped", "geocoded", "outside_bbox", "outside_pixels", "merged")},
    }


def output_doc(points: list[dict], now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    return {
        "schema": SCHEMA,
        "generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "attribution": "Danh sách điểm ngập: Sở Xây dựng / Công ty Thoát nước Hà Nội (qua báo chí), "
                       "TT Dự báo KTTV quốc gia, báo chí; toạ độ © OpenStreetMap contributors (Nominatim, ODbL)",
        "n_points": len(points),
        "points": points,
    }


def write_json(path: Path, doc: dict) -> int:
    data = json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n"
    raw = data.encode("utf-8")
    if len(raw) >= MAX_OUT_BYTES:
        raise SystemExit(f"{path.name} = {len(raw)} B ≥ {MAX_OUT_BYTES} B")
    tmp = path.with_suffix(".json.tmp")
    tmp.write_bytes(raw)
    tmp.replace(path)
    return len(raw)


# ---------- seed từ news.json ----------

SEED_LEVELS = ("street", "feature", "ward")
# Chỉ tin ghi nhận ngập/ảnh hưởng; tin đo mưa theo phường không phải điểm ngập.
SEED_EVENT_TYPES = ("flood_observation", "flood_impact")
GENERIC_NAMES = {"noi thanh", "ha noi", "ha noi city"}


def _ward_from_text(text: str) -> str:
    """Lấy 'phường X' / 'xã X' nếu bản tin ghi rõ; không suy đoán."""
    import re

    m = re.search(r"\b((?:phường|xã)\s+[^,()]+)", text or "", flags=re.IGNORECASE)
    if not m:
        return ""
    w = m.group(1).strip()
    return w[0].upper() + w[1:]


def _seed_name(it: dict) -> str:
    import re

    name = it.get("feature_name") or it.get("location_text_verbatim") or ""
    name = re.sub(r"\([^)]*\)", "", name)
    name = re.split(r"[,|]", name)[0].strip()
    return clip_words(name)


def seed_rows_from_news(items: list[dict], existing: list[dict]) -> list[dict]:
    have = {(fold(r["name"]), fold(r.get("ward", ""))) for r in existing}
    have_src = {u for r in existing for u in split_sources(r.get("sources", ""))}
    groups: dict[tuple[str, str, str], dict] = {}
    for it in items:
        if it.get("location_level") not in SEED_LEVELS or it.get("event_type") not in SEED_EVENT_TYPES:
            continue
        if it.get("source_uri") in have_src:
            continue
        name = _seed_name(it)
        if not name or fold(name) in GENERIC_NAMES:
            continue
        lvl = it["location_level"]
        ward = name if lvl == "ward" else _ward_from_text(it.get("location_text_verbatim", ""))
        date = it.get("event_date_start") or ""
        key = (fold(name), fold(ward), date)
        g = groups.get(key)
        if g is None:
            groups[key] = g = {"name": name, "ward": ward, "level": lvl, "date": date, "sources": []}
        if it["source_uri"] not in g["sources"]:
            g["sources"].append(it["source_uri"])
    out = []
    n = sum(1 for r in existing if r["point_id"].startswith("N"))
    for g in sorted(groups.values(), key=lambda g: (g["date"], fold(g["name"]))):
        if (fold(g["name"]), fold(g["ward"])) in have and not g["date"]:
            continue
        n += 1
        out.append({
            "point_id": f"N{n:03d}",
            "name": g["name"],
            "ward": g["ward"],
            "kind": "segment" if g["level"] == "street" else "point",
            "trigger_class": "unknown",
            "trigger_source": "news.json (seed)",
            "pre_2025_season": str(bool(g["date"]) and g["date"] < SEASON_2025_START).lower(),
            "first_seen": g["date"],
            "last_seen": g["date"],
            "n_events": "1",
            "sources": " | ".join(g["sources"]),
            "lat": "",
            "lon": "",
            "geom_status": "",
        })
    return out


# ---------- main ----------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--csv", type=Path, default=CSV_PATH)
    ap.add_argument("--out", type=Path, default=OUT_PATH)
    ap.add_argument("--offline", action="store_true", help="không gọi Nominatim, chỉ dùng cache")
    ap.add_argument("--seed-news", action="store_true", help="thêm dòng seed từ public/data/news.json vào CSV rồi dừng")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    rows = read_csv(a.csv)
    if a.seed_news:
        items = json.loads(NEWS_PATH.read_text(encoding="utf-8"))["items"]
        new = seed_rows_from_news(items, rows)
        write_csv(a.csv, rows + new)
        print(f"Đã thêm {len(new)} dòng seed từ news.json vào {a.csv}")
        return 0

    pixel_ids = {p["id"] for p in json.loads(PIXELS_PATH.read_text(encoding="utf-8"))["pixels"]}
    geo = Geocoder(CACHE_PATH, offline=a.offline)
    try:
        points, stats = build(rows, pixel_ids, geo)
    finally:
        geo.save()
    write_csv(a.csv, rows)  # ghi lại geom_status (ok/unresolved)
    size = write_json(a.out, output_doc(points))
    s = summary(points, stats)
    print(f"{a.out.name}: {s['n_points']} điểm, {size} B; {geo.requests} request Nominatim")
    print(f"  theo trigger_class: {s['by_trigger_class']}")
    print(f"  unresolved: {s['unresolved']}; pre_2025_season: {s['pre_2025_season']}")
    print(f"  dòng CSV: {s['rows']} (ví dụ bỏ qua {s['examples_skipped']}); geocode mới/cache: {s['geocoded']}; "
          f"ngoài bbox: {s['outside_bbox']}; ngoài pixels.json: {s['outside_pixels']}; gộp trùng: {s['merged']}")
    for n in stats["unresolved_names"]:
        print(f"  unresolved: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
