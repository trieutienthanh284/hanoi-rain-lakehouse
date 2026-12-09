"""Thống kê nhanh lớp "Điểm có nguy cơ úng ngập" — CHỈ ĐỌC web/public/data (flood_points.json, flood_points_rules.json,
days/*.json). Tính lại mức icon theo đúng luật của src/floodpoints.ts (pointLevel + giữ icon hold_steps).

    python web/tools/flood_points_stats.py                       # mặc định ngày 2025-09-30 (giờ VN), điểm HN_FP_057
    python web/tools/flood_points_stats.py --date 2025-08-26 --point HN_FP_001
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "public" / "data"
VN = timezone(timedelta(hours=7))
STEP = timedelta(minutes=30)
EPS = 1e-9
RANK = {"none": 0, "possible": 1, "high": 2}


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


class Day:
    def __init__(self, doc: dict):
        self.doc = doc
        self.n = len(doc["pixels"])
        self.pix = {pid: i for i, pid in enumerate(doc["pixels"])}
        self.times = [datetime.strptime(t, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc) for t in doc["t0_utc"]]

    def value(self, col: str, t: int, pid: int):
        p = self.pix.get(pid)
        arr = self.doc["cols"].get(col)
        if p is None or arr is None:
            return None
        return arr[t * self.n + p]


class Series:
    """Tra giá trị theo thời điểm qua nhiều tệp ngày (UTC)."""

    def __init__(self, days: list[Day]):
        self.idx = {}
        for d in days:
            for k, t in enumerate(d.times):
                self.idx[t] = (d, k)

    def get(self, when: datetime, col: str, pid: int):
        hit = self.idx.get(when)
        return None if hit is None else hit[0].value(col, hit[1], pid)

    def has(self, when: datetime) -> bool:
        return when in self.idx


def point_level(rules: dict, trigger: str, hindsight: bool, get) -> str | None:
    """Bản Python của pointLevel (src/floodpoints.ts)."""
    m = rules["hindsight" if hindsight else "operational"]
    base = rules["a6h_threshold_mm"].get(trigger, rules["a6h_threshold_mm"]["unknown"])
    t = base * m["threshold_scale"]
    a6h = get(m["a6h_col"])
    if a6h is None:
        return None
    a24h = get(m["a24h_col"])
    if a6h >= m["high_a6h_factor"] * t - EPS:
        return "high"
    if a24h is not None and a24h >= m["high_a24h_mm"] - EPS:
        return "high"
    if a6h < t - EPS:
        return "none"
    if not m["possible_prob_any"]:
        return "possible"
    seen = False
    for c in m["possible_prob_any"]:
        v = get(c["col"])
        if v is None:
            continue
        seen = True
        if v >= c["min"] * rules["prob_data_scale"] - EPS:
            return "possible"
    return "none" if seen else None


def held_level(rules: dict, trigger: str, hindsight: bool, pid: int, s: Series, when: datetime) -> tuple[str | None, bool]:
    def at(k: int):
        w = when - k * STEP
        if not s.has(w):
            return None
        return point_level(rules, trigger, hindsight, lambda c: s.get(w, c, pid))

    cur = at(0)
    if cur is None or cur == "high":
        return cur, False
    best = cur
    for k in range(1, int(rules["hindsight" if hindsight else "operational"].get("hold_steps", 0)) + 1):
        lv = at(k)
        if lv is not None and RANK[lv] > RANK[best]:
            best = lv
    return best, best != cur


def runs(slots: list[tuple[datetime, str | None, bool]]) -> list[str]:
    """Gom các mốc sáng liên tiếp thành khoảng 'HH:MM–HH:MM' (giờ VN; mốc cuối + 30 phút)."""
    out, start, prev = [], None, None
    for when, lv, _ in slots + [(None, None, False)]:
        on = lv in ("possible", "high")
        if on and start is None:
            start = when
        if not on and start is not None:
            stop = (prev + STEP).astimezone(VN)
            out.append(f"{start.astimezone(VN):%H:%M}–{'24:00' if stop.date() > start.astimezone(VN).date() else f'{stop:%H:%M}'}")
            start = None
        prev = when
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--date", default="2025-09-30", help="ngày theo giờ VN (YYYY-MM-DD)")
    ap.add_argument("--point", default="HN_FP_057")
    a = ap.parse_args(argv)
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8")

    doc = load(DATA / "flood_points.json")
    rules = load(DATA / "flood_points_rules.json")
    pts = doc["points"]
    mapped = [p for p in pts if p["geom_status"] == "ok" and p["pixel_id"] is not None]
    print(f"flood_points.json: {len(pts)} điểm, {len(mapped)} có toạ độ (n_resolved={doc.get('n_resolved')}), "
          f"luật {rules['status']}")

    d0 = datetime.strptime(a.date, "%Y-%m-%d").replace(tzinfo=VN)
    start, end = d0.astimezone(timezone.utc), (d0 + timedelta(days=1)).astimezone(timezone.utc)
    days = []
    for k in (-2, -1, 0, 1):  # đủ để phủ ngày VN + mốc giữ icon trước 00:00 VN
        p = DATA / "days" / f"{(start + timedelta(days=k)).date()}.json"
        if p.exists():
            days.append(Day(load(p)))
    s = Series(days)
    whens = [start + k * STEP for k in range(int((end - start) / STEP)) if s.has(start + k * STEP)]
    print(f"ngày {a.date} (giờ VN): {len(whens)}/48 mốc có dữ liệu")

    for hs, label in ((False, rules["operational"]["label"]), (True, rules["hindsight"]["label"])):
        lit, lit_high, held_only = set(), set(), 0
        for p in mapped:
            ever = False
            for w in whens:
                lv, held = held_level(rules, p["trigger_class"], hs, p["pixel_id"], s, w)
                if lv in ("possible", "high"):
                    ever = True
                    if lv == "high":
                        lit_high.add(p["id"])
            if ever:
                lit.add(p["id"])
        print(f"  {label}: {len(lit)}/{len(mapped)} điểm từng sáng icon (trong đó {len(lit_high)} từng đỏ)")

    p = next((x for x in pts if x["id"] == a.point), None)
    if p is None:
        print(f"không có điểm {a.point}")
        return 1
    print(f"{a.point} {p['name']} — {p['geom_status']} ({p['lat']}, {p['lon']}), ngưỡng lớp {p['trigger_class']}")
    if p["pixel_id"] is None:
        return 0
    for hs, label in ((False, rules["operational"]["label"]), (True, rules["hindsight"]["label"])):
        slots = [(w, *held_level(rules, p["trigger_class"], hs, p["pixel_id"], s, w)) for w in whens]
        r = runs(slots)
        detail = ", ".join(f"{w.astimezone(VN):%H:%M} {lv}{'*' if h else ''}" for w, lv, h in slots if lv in ("possible", "high"))
        print(f"  {label}: sáng {'; '.join(r) if r else 'không lúc nào'}")
        if detail:
            print(f"    chi tiết (* = đang giữ): {detail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
