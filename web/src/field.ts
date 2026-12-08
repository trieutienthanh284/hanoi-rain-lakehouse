import { bilinear, type CellValue } from './grid';

/** 4 bậc xanh ngọc → xanh dương → chàm cho xác suất (%); ≥ 50 % gộp thành "khả năng cao". Dưới bậc đầu: trong suốt.
 * Bậc thấp nhất (#38BDF8) đủ đậm để tách khỏi vùng không mưa ngay ở độ trong suốt ~50 %. */
export const BINS = [
  { from: 10, to: 20, label: '10–20 %', color: [56, 189, 248] }, // #38BDF8
  { from: 20, to: 35, label: '20–35 %', color: [37, 99, 235] }, // #2563EB
  { from: 35, to: 50, label: '35–50 %', color: [79, 70, 229] }, // #4F46E5
  { from: 50, to: 101, label: '≥ 50 % — khả năng cao', color: [55, 48, 163] }, // #3730A3
] as const;

export function binOf(p: number | null): number {
  if (p === null || Number.isNaN(p)) return -1;
  for (let i = BINS.length - 1; i >= 0; i--) if (p >= BINS[i].from) return i;
  return -1;
}

export interface FieldExtent {
  west: number;
  south: number;
  east: number;
  north: number;
  /** độ / điểm ảnh */
  step: number;
}

export function fieldSize(e: FieldExtent): { w: number; h: number } {
  return { w: Math.round((e.east - e.west) / e.step), h: Math.round((e.north - e.south) / e.step) };
}

/** Ảnh RGBA của trường xác suất nội suy song tuyến từ lưới 0,1°. */
export function renderField(e: FieldExtent, value: CellValue, alpha = 255): Uint8ClampedArray {
  const { w, h } = fieldSize(e);
  const out = new Uint8ClampedArray(w * h * 4);
  for (let y = 0; y < h; y++) {
    const lat = e.north - (y + 0.5) * e.step;
    for (let x = 0; x < w; x++) {
      const lon = e.west + (x + 0.5) * e.step;
      const b = binOf(bilinear(lat, lon, value));
      if (b < 0) continue;
      const o = (y * w + x) * 4;
      const c = BINS[b].color;
      out[o] = c[0];
      out[o + 1] = c[1];
      out[o + 2] = c[2];
      out[o + 3] = alpha;
    }
  }
  return out;
}
