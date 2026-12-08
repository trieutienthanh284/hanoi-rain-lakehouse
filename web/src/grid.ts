// Lưới 0,1° của gói REPLAY: id = hàng * 3600 + cột, tâm ô = (-90 + (hàng + 0,5)·0,1, -180 + (cột + 0,5)·0,1).

export const RES = 0.1;
export const NCOL = 3600;

export function cellOf(lat: number, lon: number): number {
  const row = Math.floor((lat + 90) / RES + 1e-9);
  const col = Math.floor((lon + 180) / RES + 1e-9);
  return row * NCOL + col;
}

export function cellCenter(id: number): [number, number] {
  const row = Math.floor(id / NCOL);
  const col = id - row * NCOL;
  return [round4(-90 + (row + 0.5) * RES), round4(-180 + (col + 0.5) * RES)];
}

export function cellBounds(id: number): [number, number, number, number] {
  const [lat, lon] = cellCenter(id);
  return [round4(lon - RES / 2), round4(lat - RES / 2), round4(lon + RES / 2), round4(lat + RES / 2)];
}

function round4(x: number): number {
  return Math.round(x * 1e4) / 1e4;
}

/** Ô lưới quanh một vùng, giá trị theo id ô (null = không có giá trị). */
export type CellValue = (id: number) => number | null | undefined;

/**
 * Nội suy song tuyến từ tâm 4 ô lân cận. Ô không có giá trị bị bỏ và trọng số được chuẩn hoá lại.
 * Trả null nếu ô chứa điểm không có giá trị (để vùng trống của mô hình, ví dụ v1 ngoài 47 ô, vẫn trống).
 */
export function bilinear(lat: number, lon: number, value: CellValue): number | null {
  const own = value(cellOf(lat, lon));
  if (own === null || own === undefined) return null;
  const fy = (lat + 90) / RES - 0.5;
  const fx = (lon + 180) / RES - 0.5;
  const r0 = Math.floor(fy);
  const c0 = Math.floor(fx);
  const ty = fy - r0;
  const tx = fx - c0;
  let s = 0;
  let w = 0;
  for (const [dr, dc, wt] of [
    [0, 0, (1 - ty) * (1 - tx)],
    [0, 1, (1 - ty) * tx],
    [1, 0, ty * (1 - tx)],
    [1, 1, ty * tx],
  ] as const) {
    if (wt <= 0) continue;
    const v = value((r0 + dr) * NCOL + (c0 + dc));
    if (v === null || v === undefined) continue;
    s += v * wt;
    w += wt;
  }
  return w > 0 ? s / w : own;
}
