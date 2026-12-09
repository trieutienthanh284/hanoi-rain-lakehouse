import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { cellOf } from '../src/grid';
import {
  a6hThreshold,
  alertSlots,
  extendHeld,
  haversineKm,
  heldLevelsAt,
  heldPointLevel,
  STEP_MS,
  timeLookback,
  levelsAt,
  isMapped,
  nearbyAlerts,
  pointLevel,
  sourceCounts,
  type FloodPoint,
  type FloodPointRecord,
  type FloodPointsDoc,
  type FloodRules,
} from '../src/floodpoints';
import { Frames, type DayFile, type Pixel } from '../src/data';

const DATA = join(__dirname, '..', 'public', 'data');
const read = (p: string) => JSON.parse(readFileSync(join(DATA, p), 'utf8'));
const rules = read('flood_points_rules.json') as FloodRules;

const rec = (id: string, tr: FloodPoint['trigger_class'] = 'unknown', sources: string[] = []): FloodPointRecord => ({
  id, name: id, ward: '', district_old: '', kind: 'point', trigger_class: tr, trigger_verified: false,
  trigger_classes_seen: [], trigger_source: 'none', pre_2025_season: false, pre_2025_verified: false,
  first_seen: null, last_seen: null, n_events: 1, observed_dates: [], sources, n_sources: sources.length,
  verified: true, source_specific: true, in_old_list: false, lat: null, lon: null, pixel_id: null,
  geom_status: 'unresolved', geom_note: null,
});

/** Giá trị theo cột; cột không có -> null. */
const vals = (o: Record<string, number | null>) => (c: string) => (c in o ? o[c] : null);

describe('flood_points_rules.json', () => {
  it('tạm thời v2 (O2), đủ hằng số theo đặc tả, ngưỡng số không đổi', () => {
    expect(rules.status).toBe('provisional-v2');
    expect(rules.note).toBe('Luật chọn sau khi xem số liệu 2025; replay 2025 chỉ minh hoạ, không phải đánh giá.');
    expect(rules.a6h_threshold_mm).toEqual({ '50-70': 60, '70-100': 85, '>100': 110, unknown: 110 });
    expect(rules.operational.high_a6h_factor).toBe(1.5);
    expect(rules.operational.high_a24h_mm).toBe(270);
    expect(rules.operational.threshold_scale).toBe(1);
    expect(rules.operational.possible_prob_any).toEqual([]);
    expect(rules.operational.hold_steps).toBe(6);
    expect(rules.hindsight.hold_steps).toBe(6);
    expect(rules.hindsight.high_a6h_factor).toBe(1.5);
    expect(rules.hindsight.threshold_scale).toBe(0.45);
    expect(rules.hindsight.high_a24h_mm).toBe(150);
    expect(rules.hindsight.possible_prob_any).toEqual([]);
  });
  it('ngưỡng theo lớp', () => {
    expect(a6hThreshold(rules, '50-70', false)).toBe(60);
    expect(a6hThreshold(rules, 'unknown', false)).toBe(110);
    expect(a6hThreshold(rules, 'không-có', false)).toBe(110);
    expect(a6hThreshold(rules, '50-70', true)).toBeCloseTo(27, 9);
  });
});

describe('pointLevel — vận hành (GC)', () => {
  const L = (o: Record<string, number | null>, tr = '50-70') => pointLevel(rules, tr, false, vals(o));
  it('đúng ngưỡng vàng (A6h = T) -> possible', () => {
    expect(L({ a6h_mm: 60, a24h_mm: 60, p_v1_7p6_F30: 25, p_v1_2p5_F30: 0 })).toBe('possible');
    expect(L({ a6h_mm: 60, a24h_mm: 60 })).toBe('possible');
  });
  it('(1) A6h ≥ T, xác suất thấp -> vẫn possible (O2: bỏ điều kiện xác suất)', () => {
    expect(L({ a6h_mm: 60, a24h_mm: 60, p_v1_7p6_F30: 0, p_v1_2p5_F30: 0 })).toBe('possible');
    expect(L({ a6h_mm: 70, a24h_mm: 70, p_v1_7p6_F30: 3, p_v1_2p5_F30: 10 })).toBe('possible');
    // xác suất rỗng (ngoài 47 ô của v1) không còn chặn
    expect(L({ a6h_mm: 70, a24h_mm: 70, p_v1_7p6_F30: null, p_v1_2p5_F30: null })).toBe('possible');
  });
  it('cơ chế điều kiện xác suất (nếu cấu hình có) vẫn hoạt động', () => {
    const r1: FloodRules = {
      ...rules,
      operational: { ...rules.operational, possible_prob_any: [{ col: 'p_v1_7p6_F30', min: 0.25 }, { col: 'p_v1_2p5_F30', min: 0.6 }] },
    };
    const L1 = (o: Record<string, number | null>) => pointLevel(r1, '50-70', false, vals(o));
    expect(L1({ a6h_mm: 60, a24h_mm: 60, p_v1_7p6_F30: 25, p_v1_2p5_F30: 0 })).toBe('possible');
    expect(L1({ a6h_mm: 60, a24h_mm: 60, p_v1_7p6_F30: 24, p_v1_2p5_F30: 59 })).toBe('none');
    expect(L1({ a6h_mm: 70, a24h_mm: 70 })).toBeNull();
    expect(L1({ a6h_mm: 70, a24h_mm: 70, p_v1_2p5_F30: 61 })).toBe('possible');
  });
  it('dưới ngưỡng A6h -> none dù xác suất cao', () => {
    expect(L({ a6h_mm: 59.9, a24h_mm: 100, p_v1_7p6_F30: 90, p_v1_2p5_F30: 100 })).toBe('none');
  });
  it('đỏ: A6h = 1,5 × T hoặc A24h = 270 (không cần xác suất)', () => {
    expect(L({ a6h_mm: 90, a24h_mm: 90 })).toBe('high');
    expect(L({ a6h_mm: 89.9, a24h_mm: 100, p_v1_7p6_F30: 0, p_v1_2p5_F30: 0 })).toBe('possible'); // dưới đỏ, trên vàng
    expect(L({ a6h_mm: 0, a24h_mm: 270 })).toBe('high');
    expect(L({ a6h_mm: 0, a24h_mm: 269.9, p_v1_7p6_F30: 0, p_v1_2p5_F30: 0 })).toBe('none');
    expect(L({ a6h_mm: 165, a24h_mm: 0 }, 'unknown')).toBe('high');
    expect(L({ a6h_mm: 164, a24h_mm: 0, p_v1_7p6_F30: 50 }, 'unknown')).toBe('possible');
  });
  it('null', () => {
    expect(L({ a6h_mm: null, a24h_mm: 500, p_v1_7p6_F30: 90 })).toBeNull();
    // A24h rỗng không chặn nhánh A6h
    expect(L({ a6h_mm: 95, a24h_mm: null })).toBe('high');
    // dưới ngưỡng A6h: không cần xác suất
    expect(L({ a6h_mm: 10, a24h_mm: null })).toBe('none');
  });
});

describe('pointLevel — so với thực tế (IMERG, hậu kiểm)', () => {
  const L = (o: Record<string, number | null>, tr = '>100') => pointLevel(rules, tr, true, vals(o));
  it('dùng cột hindsight, ngưỡng × 0,45, không dùng xác suất', () => {
    // T = 110 × 0,45 = 49,5
    expect(L({ a6h_mm_hindsight: 49.5, a24h_mm_hindsight: 0 })).toBe('possible');
    expect(L({ a6h_mm_hindsight: 49.4, a24h_mm_hindsight: 0 })).toBe('none');
    expect(L({ a6h_mm_hindsight: 74.25, a24h_mm_hindsight: 0 })).toBe('high');
    expect(L({ a6h_mm_hindsight: 74.2, a24h_mm_hindsight: 0 })).toBe('possible');
    expect(L({ a6h_mm_hindsight: 0, a24h_mm_hindsight: 150 })).toBe('high');
    expect(L({ a6h_mm_hindsight: 0, a24h_mm_hindsight: 149.9 })).toBe('none');
  });
  it('bỏ qua cột vận hành', () => {
    expect(L({ a6h_mm: 500, a24h_mm: 500, a6h_mm_hindsight: 0, a24h_mm_hindsight: 0 })).toBe('none');
    expect(L({ a6h_mm: 500, a6h_mm_hindsight: null, a24h_mm_hindsight: 500 })).toBeNull();
  });
});

describe('levelsAt / alertSlots / nearbyAlerts trên bảng giả', () => {
  const pt = (id: string, lat: number, lon: number, tr: FloodPoint['trigger_class'] = 'unknown'): FloodPoint => ({
    ...rec(id, tr), lat, lon, pixel_id: cellOf(lat, lon), geom_status: 'ok',
  });
  const a = pt('a', 21.03, 105.85);
  const b = pt('b', 21.031, 105.851, '50-70'); // cùng ô với a
  const c = pt('c', 21.2, 105.85);
  const table = {
    value(col: string, t: number, id: number) {
      if (col !== 'a6h_mm') return col === 'p_v1_7p6_F30' ? 30 : 0;
      if (id === a.pixel_id) return [0, 70, 200][t];
      return null;
    },
  };
  it('nhiều điểm cùng ô sáng khác nhau theo lớp; ô không có giá trị -> null', () => {
    const l1 = levelsAt(table, 1, [a, b, c], rules, false);
    expect(l1.get('a')).toBe('none');
    expect(l1.get('b')).toBe('possible');
    expect(l1.get('c')).toBeNull();
    const l2 = levelsAt(table, 2, [a, b, c], rules, false);
    expect([l2.get('a'), l2.get('b')]).toEqual(['high', 'high']);
  });
  it('alertSlots', () => {
    expect(alertSlots(table, 3, [a, b, c], rules, false)).toEqual([false, true, true]);
    expect(alertSlots(table, 3, [a, c], rules, false)).toEqual([false, false, true]);
  });
  it('nearbyAlerts: đếm theo bán kính, sắp theo khoảng cách', () => {
    const lv = levelsAt(table, 2, [a, b, c], rules, false);
    const s = nearbyAlerts([a, b, c], lv, 21.03, 105.85, 1);
    expect([s.possible, s.high]).toEqual([0, 2]);
    expect(s.nearest.map((x) => x.p.id)).toEqual(['a', 'b']);
    expect(haversineKm(21, 105, 21, 105)).toBe(0);
    expect(haversineKm(21, 105.8, 21.1, 105.8)).toBeCloseTo(11.12, 1);
  });
});

describe('giữ icon (hold_steps = 6, bước 30 phút)', () => {
  const pt = (id: string, lat: number, lon: number, tr: FloodPoint['trigger_class'] = '50-70'): FloodPoint => ({
    ...rec(id, tr), lat, lon, pixel_id: cellOf(lat, lon), geom_status: 'ok',
  });
  const a = pt('a', 21.03, 105.85); // T = 60, đỏ khi A6h ≥ 90
  /** Bảng giả theo thời gian: a6h_mm theo mốc (ms bắt đầu t0, bước 30 phút); ô khác -> null. */
  const table = (t0: number, a6h: (number | null)[], col = 'a6h_mm') => ({
    times: a6h.map((_, k) => t0 + k * STEP_MS),
    slotOf(ms: number) {
      return this.times.indexOf(ms);
    },
    value(c: string, t: number, id: number) {
      if (id !== a.pixel_id) return null;
      if (c === col) return a6h[t];
      return 0;
    },
  });
  const at = (f: ReturnType<typeof table>, slot: number, prev: ReturnType<typeof table> | null = null, hs = false) =>
    heldPointLevel(rules, a.trigger_class, hs, a.pixel_id, timeLookback(f.times[slot], [f, prev]));

  it('(2) giữ mức cao nhất trong 6 bước rồi tắt ở bước 7', () => {
    const t0 = Date.UTC(2025, 8, 30, 0, 0);
    // mốc 0: vàng; mốc 1: đỏ; sau đó mưa giảm về 0
    const f = table(t0, [70, 95, 0, 0, 0, 0, 0, 0, 0, 0]);
    expect(at(f, 0)).toEqual({ level: 'possible', held: false });
    expect(at(f, 1)).toEqual({ level: 'high', held: false });
    for (let s = 2; s <= 7; s++) expect(at(f, s), `mốc ${s}`).toEqual({ level: 'high', held: true });
    expect(at(f, 8)).toEqual({ level: 'none', held: false }); // bước 7 sau mốc đỏ cuối -> tắt
    // mốc hiện tại vàng nhưng đỏ trong 6 bước trước -> giữ đỏ
    const g = table(t0, [95, 70]);
    expect(at(g, 1)).toEqual({ level: 'high', held: true });
    // mốc hiện tại không có dữ liệu -> không giữ
    const h = table(t0, [95, null]);
    expect(at(h, 1)).toEqual({ level: null, held: false });
  });

  it('(3) giữ qua ranh giới ngày (dùng tệp ngày trước)', () => {
    const day1 = Date.UTC(2025, 8, 29, 0, 0);
    const prev = table(day1, Array.from({ length: 48 }, (_, k) => (k === 45 ? 100 : 0))); // 22:30Z đỏ
    const cur = table(day1 + 86400000, Array.from({ length: 48 }, () => 0));
    // 00:00Z hôm sau = 3 bước sau 22:30Z; 01:30Z = 6 bước; 02:00Z = 7 bước
    expect(at(cur, 0, prev)).toEqual({ level: 'high', held: true });
    expect(at(cur, 3, prev)).toEqual({ level: 'high', held: true });
    expect(at(cur, 4, prev)).toEqual({ level: 'none', held: false });
    // không có tệp ngày trước -> không giữ được
    expect(at(cur, 0, null)).toEqual({ level: 'none', held: false });
  });

  it('hậu kiểm cũng giữ 6 bước; heldLevelsAt trả tập điểm đang giữ', () => {
    const t0 = Date.UTC(2025, 8, 30, 0, 0);
    const f = table(t0, [30, 0, 0, 0, 0, 0, 0, 0], 'a6h_mm_hindsight'); // T hậu kiểm = 27
    expect(at(f, 6, null, true)).toEqual({ level: 'possible', held: true });
    expect(at(f, 7, null, true)).toEqual({ level: 'none', held: false });
    const b = pt('b', 21.2, 105.85);
    const r = heldLevelsAt(timeLookback(f.times[3], [f]), [a, b], rules, true);
    expect(r.levels.get('a')).toBe('possible');
    expect(r.levels.get('b')).toBeNull();
    expect([...r.held]).toEqual(['a']);
  });

  it('extendHeld kéo dài vạch đỏ thêm n mốc, không vượt cuối', () => {
    expect(extendHeld([2, 3], 2, 10)).toEqual([2, 3, 4, 5]);
    expect(extendHeld([8], 6, 10)).toEqual([8, 9]);
    expect(extendHeld([], 6, 10)).toEqual([]);
  });
});

describe('nguồn / điểm unresolved', () => {
  it('sourceCounts đếm mỗi điểm một lần cho mỗi nguồn', () => {
    const pts = [rec('a', 'unknown', ['u1', 'u2']), rec('b', 'unknown', ['u1', 'u1']), rec('c')];
    expect(sourceCounts(pts)).toEqual([
      { url: 'u1', n: 2 },
      { url: 'u2', n: 1 },
    ]);
  });
  it('unresolved không được tính', () => {
    expect(isMapped(rec('a'))).toBe(false);
    expect(isMapped({ ...rec('a'), lat: 21, lon: 105.8, pixel_id: cellOf(21, 105.8), geom_status: 'ok' })).toBe(true);
    expect(isMapped({ ...rec('a'), geom_status: 'unresolved_suspect' })).toBe(false);
  });
  it('unknown dùng ngưỡng của >100', () => {
    expect(a6hThreshold(rules, 'unknown', false)).toBe(a6hThreshold(rules, '>100', false));
  });
});

describe('flood_points.json', () => {
  const doc = read('flood_points.json') as FloodPointsDoc;
  const pixels = new Set((read('pixels.json') as { pixels: Pixel[] }).pixels.map((p) => p.id));
  it('schema, kích thước, ô hợp lệ', () => {
    expect(doc.schema).toBe('flood-points-v1');
    expect(readFileSync(join(DATA, 'flood_points.json')).length).toBeLessThan(200_000);
    expect(doc.n_points).toBe(doc.points.length);
    expect(doc.points.filter(isMapped).length).toBeGreaterThan(0);
    for (const p of doc.points) {
      expect(['point', 'segment', 'underpass', 'area']).toContain(p.kind);
      expect(p.name.split(/\s+/).length, p.id).toBeLessThanOrEqual(15);
      if (!isMapped(p)) continue;
      expect(pixels.has(p.pixel_id), p.id).toBe(true);
      expect(cellOf(p.lat, p.lon), p.id).toBe(p.pixel_id);
    }
  });
  it('tính được trên tệp ngày thật (30/09/2025)', () => {
    const f = new Frames(read('days/2025-09-30.json') as DayFile);
    const slots = alertSlots(f, f.times.length, doc.points.filter(isMapped), rules, false);
    expect(slots.length).toBe(48);
    expect(slots.some(Boolean)).toBe(true);
  });
  it('giữ icon trên dữ liệu thật: HN_FP_057, hậu kiểm, 30/09/2025 19:30 giờ VN đang giữ đỏ', () => {
    const f = new Frames(read('days/2025-09-30.json') as DayFile);
    const p = doc.points.filter(isMapped).find((x) => x.id === 'HN_FP_057')!;
    expect(p).toBeDefined();
    const at = (h: number, m: number) => heldLevelsAt(timeLookback(Date.UTC(2025, 8, 30, h, m), [f]), [p], rules, true);
    const r = at(12, 30); // 19:30 VN
    expect([r.levels.get(p.id), r.held.has(p.id)]).toEqual(['high', true]);
    const off = at(16, 0); // 23:00 VN — hết 6 bước giữ (tool/flood_points_stats.py: sáng tới 23:00)
    expect(off.levels.get(p.id)).toBe('none');
  });
});
