import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import * as T from '../src/text';
import { NEVER, violations, walk } from './wording';

const ROOT = join(__dirname, '..');

describe('câu chữ bắt buộc', () => {
  it('nguyên văn', () => {
    expect(T.PRODUCT).toBe('dự báo tức thời mưa (theo ước lượng vệ tinh IMERG)');
    expect(T.ICON_NOTE).toBe('chỉ báo dựa trên mưa tích lũy, không phải dự báo ngập. Không có icon ≠ không ngập');
    expect(T.ICON_GC_NOTE).toBe('icon GC (vận hành) có thể trễ hoặc báo thừa so với icon IMERG (hậu kiểm)');
    expect(T.NEWS_NOTE).toBe('Tin lịch sử từ báo chí, không phải dự báo ngập');
    expect(T.HEAVY_LABEL).toContain('thử nghiệm');
  });
  it('được dùng trong giao diện', () => {
    const main = readFileSync(join(ROOT, 'src', 'main.ts'), 'utf8');
    for (const k of ['PRODUCT', 'ICON_NOTE', 'ICON_GC_NOTE', 'NEWS_NOTE', 'BANNER_NOTES', 'HEAVY_LABEL', 'LIMITS'])
      expect(main).toContain(`T.${k}`);
    for (const k of ['manifest.banner.vi', 'at.replay', 'at.himawari9', 'at.wards', 'at.boundary', 'OpenFreeMap', 'OpenStreetMap contributors'])
      expect(main).toContain(k);
  });
  it('banner có đủ 4 ghi chú (A1, p4h trống 12–31/10, tháng 10, 30/9 & 31/10)', () => {
    const all = T.BANNER_NOTES.map((n) => n.text).join(' ');
    for (const s of ['A1', '01/05/2025', '12–31/10/2025', 'Himawari-9', 'final fit', 'IMERG Late', '30/9', '31/10/2025', '+30', '+60'])
      expect(all).toContain(s);
  });
});

describe('câu chữ cấm', () => {
  it('bộ kiểm bắt được vi phạm và bỏ qua câu phủ định', () => {
    expect(NEVER).toContain('dự báo ngập');
    expect(violations('đây là dự báo ngập cho Hà Nội')).toHaveLength(1);
    expect(violations('Xác suất ngập 30 %')).toHaveLength(1);
    expect(violations('không phải dự báo ngập')).toHaveLength(0);
    expect(violations('\\u0064\\u1EF1 báo ngập')).toHaveLength(1);
  });
  it('không xuất hiện trong src/ và index.html ngoài câu phủ định', () => {
    const files = [...walk(join(ROOT, 'src'), ['.ts', '.css', '.html']), join(ROOT, 'index.html')];
    expect(files.length).toBeGreaterThan(5);
    for (const f of files) expect(violations(readFileSync(f, 'utf8')), f).toEqual([]);
  });
});
