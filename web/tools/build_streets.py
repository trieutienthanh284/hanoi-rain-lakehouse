"""Danh mục tên đường/phố Hà Nội cho ô tìm kiếm -> web/public/data/streets.json (schema streets-v1).

Overpass API (miễn phí; hộp bao Hà Nội chia ô nhỏ, truy vấn tuần tự có giãn cách vì máy chủ công cộng hay quá tải;
cache thô ở web/data_src/streets_overpass.json để build lại không cần mạng): mọi way highway=* có name, `out center
tags`; way có điểm đại diện ngoài mọi phường/xã Hà Nội bị loại.
Gom theo tên (bỏ dấu, chữ thường); các way cùng tên cách nhau > SPLIT_KM được tách thành tuyến riêng (trùng tên ở
nơi khác, vd. Phố Tô Hiệu ở Cầu Giấy và Hà Đông). Mỗi tuyến: điểm đại diện = tâm way gần trọng tâm tuyến nhất,
bbox các tâm way, phường/xã hiện hành chứa điểm đại diện (wards.geojson).
Bỏ ngõ/ngách/hẻm/kiệt (quá nhiều, không phải tên đường).

Cách chạy (từ thư mục gốc repo):
    python web/tools/build_streets.py            # dùng cache nếu có, không có thì gọi Overpass
    python web/tools/build_streets.py --refresh  # gọi lại Overpass

Dữ liệu © OpenStreetMap contributors (ODbL).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_flood_points import USER_AGENT, _in_ring, fold, haversine_km  # noqa: E402

WEB = Path(__file__).resolve().parents[1]
RAW_PATH = WEB / "data_src" / "streets_overpass.json"
OUT_PATH = WEB / "public" / "data" / "streets.json"
WARDS_PATH = WEB / "public" / "data" / "wards.geojson"
OVERPASS_URLS = (  # máy chủ Overpass công cộng miễn phí, thử lần lượt khi một máy quá tải
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
SCHEMA = "streets-v1"
SPLIT_KM = 3.0
MAX_OUT_BYTES = 1_500_000
HIGHWAYS = ("motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|pedestrian|service|road")
# Hộp bao Hà Nội (theo wards.geojson), chia ô TILE_DEG độ: mỗi truy vấn nhỏ để máy chủ công cộng không từ chối.
# Way ngoài Hà Nội bị loại sau (điểm đại diện không thuộc phường/xã nào).
BBOX = (20.55, 105.28, 21.40, 106.03)  # S, W, N, E
TILE_DEG = 0.17
PAUSE_S = 5.0
TILE_DIR = WEB / "data_src" / "streets_tiles"  # tiến độ từng ô (tạm, xoá sau khi ghi cache)
SKIP = re.compile(r"^(?:ngo|ngach|hem|kiet|xom|duong noi bo|duong vao|loi vao|ngo\s*\d)\b")


def tiles(bbox: tuple[float, float, float, float] = BBOX, step: float = TILE_DEG) -> list[tuple[float, float, float, float]]:
    s, w, n, e = bbox
    out = []
    lat = s
    while lat < n:
        lon = w
        while lon < e:
            out.append((round(lat, 4), round(lon, 4), round(min(lat + step, n), 4), round(min(lon + step, e), 4)))
            lon += step
        lat += step
    return out


def query(tile: tuple[float, float, float, float]) -> str:
    s, w, n, e = tile
    return (f'[out:json][timeout:120];way({s},{w},{n},{e})["highway"~"^({HIGHWAYS})$"]["name"];out center tags;')


def _post(q: str) -> dict:
    import time

    import requests

    wait = 10.0
    for attempt in range(12):  # máy chủ công cộng hay quá tải (502/504/429): lùi theo cấp số nhân
        try:
            url = OVERPASS_URLS[attempt % len(OVERPASS_URLS)]
            r = requests.post(url, data={"data": q}, headers={"User-Agent": USER_AGENT}, timeout=200)
            ok = r.status_code == 200 and r.text.lstrip().startswith("{")
        except requests.RequestException as ex:
            r, ok = None, False
            print(f"Overpass lỗi mạng: {ex}", file=sys.stderr)
        if ok:
            raw = r.json()
            if "remark" in raw and "error" in raw["remark"].lower():
                ok = False
            else:
                return raw
        if attempt == 11:
            break
        print(f"Overpass {url.split('/')[2]} {getattr(r, 'status_code', '-')}, thử máy tiếp sau {wait:.0f} s", file=sys.stderr)
        time.sleep(wait)
        if attempt % len(OVERPASS_URLS) == len(OVERPASS_URLS) - 1:  # hết một vòng máy chủ: lùi lâu hơn
            wait = min(wait * 2, 240)
    raise SystemExit("Overpass không trả lời — chạy lại sau (tiến độ các ô đã xong được giữ)")


def fetch(refresh: bool) -> dict:
    if RAW_PATH.exists() and not refresh:
        return json.loads(RAW_PATH.read_text(encoding="utf-8"))
    import time

    TILE_DIR.mkdir(exist_ok=True)
    elements: dict[int, dict] = {}
    stamp = ""
    ts = tiles()
    for k, t in enumerate(ts):
        f = TILE_DIR / f"{k:03d}.json"
        if f.exists() and not refresh:
            part = json.loads(f.read_text(encoding="utf-8"))
        else:
            raw = _post(query(t))
            part = {"osm3s": raw.get("osm3s", {}), "elements": [
                {"id": e["id"], "name": e["tags"]["name"], "lat": round(e["center"]["lat"], 6),
                 "lon": round(e["center"]["lon"], 6)}
                for e in raw["elements"] if "center" in e and e.get("tags", {}).get("name")]}
            f.write_text(json.dumps(part, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print(f"ô {k + 1}/{len(ts)}: {len(part['elements'])} way", file=sys.stderr)
            time.sleep(PAUSE_S)
        stamp = max(stamp, part["osm3s"].get("timestamp_osm_base", ""))
        for e in part["elements"]:
            elements[e["id"]] = e
    slim = {"osm3s": {"timestamp_osm_base": stamp}, "elements": sorted(elements.values(), key=lambda e: e["id"])}
    if not slim["elements"]:
        raise SystemExit("Overpass trả 0 way — không ghi cache (kiểm tra truy vấn/hộp bao)")
    RAW_PATH.write_text(json.dumps(slim, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    for f in TILE_DIR.glob("*.json"):
        f.unlink()
    TILE_DIR.rmdir()
    return slim


def keep_name(name: str) -> bool:
    k = fold(name)
    return bool(k) and not SKIP.match(k) and not k.isdigit()


def clusters(pts: list[tuple[float, float]], km: float = SPLIT_KM) -> list[list[int]]:
    """Gom chỉ số điểm thành nhóm liên thông (hai điểm cách ≤ km thì cùng nhóm)."""
    n = len(pts)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            if find(i) != find(j) and haversine_km(pts[i], pts[j]) <= km:
                parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def load_ward_polys(path: Path) -> list[tuple[str, list[list[list[float]]]]]:
    out = []
    for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        out.append((f["properties"]["name"], [p[0] for p in polys]))
    return out


def ward_of(lat: float, lon: float, wards: list[tuple[str, list]]) -> str:
    for name, rings in wards:
        if any(_in_ring(lon, lat, r) for r in rings):
            return name
    return ""


def _lo(x: float) -> float:
    return math.floor(x * 1e4) / 1e4


def _hi(x: float) -> float:
    return math.ceil(x * 1e4) / 1e4


def build(elements: list[dict], wards: list[tuple[str, list]]) -> list[dict]:
    by: dict[str, dict] = {}
    for e in elements:
        name = " ".join(e["name"].split())
        if not keep_name(name):
            continue
        g = by.setdefault(fold(name), {"names": {}, "pts": []})
        g["names"][name] = g["names"].get(name, 0) + 1
        g["pts"].append((e["lat"], e["lon"]))
    out = []
    for g in by.values():
        name = max(g["names"].items(), key=lambda kv: (kv[1], kv[0]))[0]  # cách viết phổ biến nhất
        pts = g["pts"]
        for idx in clusters(pts):
            cp = [pts[i] for i in idx]
            mlat = sum(p[0] for p in cp) / len(cp)
            mlon = sum(p[1] for p in cp) / len(cp)
            lat, lon = min(cp, key=lambda p: (p[0] - mlat) ** 2 + (p[1] - mlon) ** 2)
            lats, lons = [p[0] for p in cp], [p[1] for p in cp]
            ward = ward_of(lat, lon, wards)
            if not ward:  # ngoài Hà Nội (ô truy vấn là hình chữ nhật)
                continue
            out.append({
                "n": name,
                "w": ward,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                # làm tròn ra ngoài để bbox luôn chứa điểm đại diện (lat/lon 5 chữ số)
                "b": [_lo(min(lons)), _lo(min(lats)), _hi(max(lons)), _hi(max(lats))],
                "k": len(cp),
            })
    out.sort(key=lambda s: (fold(s["n"]), -s["k"]))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    raw = fetch(a.refresh)
    streets = build(raw["elements"], load_ward_polys(WARDS_PATH))
    doc = {
        "schema": SCHEMA,
        "osm_timestamp": raw.get("osm3s", {}).get("timestamp_osm_base", ""),
        "attribution": "Tên đường © OpenStreetMap contributors (ODbL), qua Overpass API",
        "n": len(streets),
        "streets": streets,
    }
    body = (json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    if len(body) >= MAX_OUT_BYTES:
        raise SystemExit(f"streets.json = {len(body)} B ≥ {MAX_OUT_BYTES} B")
    OUT_PATH.write_bytes(body)
    print(f"{OUT_PATH.name}: {len(streets)} tuyến từ {len(raw['elements'])} way ({len(body)} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
