import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { cellOf } from '../src/grid';
import {
  a6hThreshold,
  alertSlots,
  haversineKm,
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
  it('tạm thời, đủ hằng số theo đặc tả', () => {
    expect(rules.status).toBe('provisional');
    expect(rules.a6h_threshold_mm).toEqual({ '50-70': 60, '70-100': 85, '>100': 110, unknown: 110 });
    expect(rules.operational.high_a6h_factor).toBe(1.5);
    expect(rules.operational.high_a24h_mm).toBe(270);
    expect(rules.operational.possible_prob_any).toEqual([
      { col: 'p_v1_7p6_F30', min: 0.25 },
      { col: 'p_v1_2p5_F30', min: 0.6 },
    ]);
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
  it('đúng ngưỡng vàng (A6h = T, xác suất đúng biên) -> possible', () => {
    expect(L({ a6h_mm: 60, a24h_mm: 60, p_v1_7p6_F30: 25, p_v1_2p5_F30: 0 })).toBe('possible');
    expect(L({ a6h_mm: 60, a24h_mm: 60, p_v1_7p6_F30: 0, p_v1_2p5_F30: 60 })).toBe('possible');
  });
  it('dưới ngưỡng xác suất -> none', () => {
    expect(L({ a6h_mm: 60, a24h_mm: 60, p_v1_7p6_F30: 24, p_v1_2p5_F30: 59 })).toBe('none');
  });
  it('dưới ngưỡng A6h -> none dù xác suất cao', () => {
    expect(L({ a6h_mm: 59.9, a24h_mm: 100, p_v1_7p6_F30: 90, p_v1_2p5_F30: 100 })).toBe('none');
  });
  it('đỏ: A6h = 1,5 × T hoặc A24h = 270 (không cần xác suất)', () => {
    expect(L({ a6h_mm: 90, a24h_mm: 90 })).toBe('high');
    expect(L({ a6h_mm: 89.9, a24h_mm: 100, p_v1_7p6_F30: 0, p_v1_2p5_F30: 0 })).toBe('none');
    expect(L({ a6h_mm: 0, a24h_mm: 270 })).toBe('high');
    expect(L({ a6h_mm: 0, a24h_mm: 269.9, p_v1_7p6_F30: 0, p_v1_2p5_F30: 0 })).toBe('none');
    expect(L({ a6h_mm: 165, a24h_mm: 0 }, 'unknown')).toBe('high');
    expect(L({ a6h_mm: 164, a24h_mm: 0, p_v1_7p6_F30: 50 }, 'unknown')).toBe('possible');
  });
  it('null', () => {
    expect(L({ a6h_mm: null, a24h_mm: 500, p_v1_7p6_F30: 90 })).toBeNull();
    // đạt vàng nhưng mọi xác suất rỗng (ví dụ ngoài 47 ô của v1) -> không quyết định được
    expect(L({ a6h_mm: 70, a24h_mm: 70 })).toBeNull();
    // một xác suất rỗng, cái kia có -> dùng cái có
    expect(L({ a6h_mm: 70, a24h_mm: 70, p_v1_2p5_F30: 61 })).toBe('possible');
    expect(L({ a6h_mm: 70, a24h_mm: 70, p_v1_2p5_F30: 10 })).toBe('none');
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
});
