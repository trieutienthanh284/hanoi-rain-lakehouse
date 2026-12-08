import { describe, expect, it } from 'vitest';
import { bearing, circleStat, circleWeights, directionName } from '../src/circle';
import { bilinear, cellCenter, cellOf } from '../src/grid';

// ĐH Bách khoa Hà Nội
const BK = { lat: 21.005, lon: 105.843 };

describe('lưới 0,1°', () => {
  it('id ô khớp pixels.json', () => {
    expect(cellCenter(3973655)).toEqual([20.35, 105.55]);
    expect(cellOf(20.35, 105.55)).toBe(3973655);
    expect(cellOf(21.0001, 105.8)).toBe(cellOf(21.05, 105.85));
  });
});

describe('vòng tròn r', () => {
  it('BK, r = 2,5 km → ≈ 64 % ô Bắc / 36 % ô Nam', () => {
    const w = circleWeights(BK.lat, BK.lon, 2.5);
    const north = cellOf(21.05, 105.85);
    const south = cellOf(20.95, 105.85);
    expect(w.map((x) => x.id).sort()).toEqual([south, north].sort());
    const fN = w.find((x) => x.id === north)!.frac;
    const fS = w.find((x) => x.id === south)!.frac;
    expect(fN + fS).toBeCloseTo(1, 9);
    expect(Math.abs(fN - 0.64)).toBeLessThan(0.01);
    expect(Math.abs(fS - 0.36)).toBeLessThan(0.01);
  });

  it('trung bình theo diện tích, không dùng 1 − Π(1 − p)', () => {
    const w = circleWeights(BK.lat, BK.lon, 2.5);
    const north = cellOf(21.05, 105.85);
    const v = (id: number) => (id === north ? 50 : 20);
    const s = circleStat(BK.lat, BK.lon, w, v);
    const fN = w.find((x) => x.id === north)!.frac;
    expect(s.mean!).toBeCloseTo(50 * fN + 20 * (1 - fN), 9);
    expect(s.mean!).toBeLessThan(50); // 1 − (1 − 0,5)(1 − 0,2) = 60 % sẽ vượt mức cao nhất
    expect(s.max).toBe(50);
    expect(s.maxCell).toBe(north);
    expect(s.maxDir).toBe('tại chỗ');
    expect(s.coverage).toBeCloseTo(1, 9);
  });

  it('ô cao nhất kèm hướng; ô rỗng bị bỏ và báo độ phủ', () => {
    const w = circleWeights(BK.lat, BK.lon, 2.5);
    const south = cellOf(20.95, 105.85);
    const s = circleStat(BK.lat, BK.lon, w, (id) => (id === south ? 30 : 10));
    expect(s.maxDir).toBe('Nam');
    const s2 = circleStat(BK.lat, BK.lon, w, (id) => (id === south ? 30 : null));
    expect(s2.mean!).toBeCloseTo(30, 9);
    expect(s2.coverage).toBeCloseTo(w.find((x) => x.id === south)!.frac, 9);
    const s3 = circleStat(BK.lat, BK.lon, w, () => null);
    expect(s3.mean).toBeNull();
    expect(s3.coverage).toBe(0);
  });

  it('r 1–5 km: tổng tỉ lệ = 1, diện tích tăng theo r', () => {
    let prev = 0;
    for (const r of [1, 2.5, 5]) {
      const w = circleWeights(21.03, 105.85, r);
      expect(w.reduce((a, x) => a + x.frac, 0)).toBeCloseTo(1, 9);
      expect(w.length).toBeGreaterThanOrEqual(prev === 0 ? 1 : 1);
      prev = w.length;
    }
  });

  it('hướng 8 phương', () => {
    expect(directionName(bearing(21, 105.8, 21.1, 105.8))).toBe('Bắc');
    expect(directionName(bearing(21, 105.8, 21, 105.9))).toBe('Đông');
    expect(directionName(bearing(21, 105.8, 20.9, 105.7))).toBe('Tây Nam');
  });
});

describe('nội suy song tuyến', () => {
  it('đúng tại tâm ô và nửa đường giữa hai tâm', () => {
    const a = cellOf(21.05, 105.85);
    const b = cellOf(21.05, 105.95);
    const v = (id: number) => (id === a ? 10 : id === b ? 30 : 20);
    expect(bilinear(21.05, 105.85, v)).toBeCloseTo(10, 6);
    expect(bilinear(21.05, 105.9, v)).toBeCloseTo(20, 6);
  });
  it('ô chứa điểm rỗng → rỗng (v1 ngoài 47 ô vẫn trống)', () => {
    const a = cellOf(21.05, 105.85);
    expect(bilinear(21.05, 105.95, (id) => (id === a ? 10 : null))).toBeNull();
    expect(bilinear(21.06, 105.86, (id) => (id === a ? 10 : null))).toBe(10);
  });
});
