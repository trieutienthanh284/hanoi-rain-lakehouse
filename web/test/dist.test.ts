import { existsSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { gzipSync } from 'node:zlib';
import { describe, expect, it } from 'vitest';
import { decode, violations, walk } from './wording';

const DIST = join(__dirname, '..', 'dist');

describe('dist/', () => {
  it('đã build', () => expect(existsSync(join(DIST, 'index.html'))).toBe(true));
  const files = existsSync(DIST) ? walk(DIST, ['.html', '.js']).filter((f) => !f.includes(`${'/'}data${'/'}`)) : [];
  it('câu chữ cấm không có trong dist/*.html|js (ngoài câu phủ định)', () => {
    expect(files.length).toBeGreaterThan(1);
    for (const f of files) expect(violations(readFileSync(f, 'utf8')), f).toEqual([]);
  });
  it('câu bắt buộc có trong bundle', () => {
    const all = decode(files.map((f) => readFileSync(f, 'utf8')).join('\n'));
    for (const s of [
      'dự báo tức thời mưa (theo ước lượng vệ tinh IMERG)',
      'chỉ báo dựa trên mưa tích lũy, không phải dự báo ngập. Không có icon ≠ không ngập',
      'icon GC (vận hành) có thể trễ hoặc báo thừa so với icon IMERG (hậu kiểm)',
      'Tin lịch sử từ báo chí, không phải dự báo ngập',
    ])
      expect(all).toContain(s);
  });
  it('JS gzip (không tính MapLibre) < 400 KB', () => {
    const js = files.filter((f) => f.endsWith('.js'));
    const own = js.filter((f) => !/maplibre/.test(f));
    const gz = own.reduce((a, f) => a + gzipSync(readFileSync(f)).length, 0);
    console.log('JS gzip không tính MapLibre:', (gz / 1024).toFixed(1), 'KB;', own.map((f) => `${f.split('/').pop()} ${(statSync(f).size / 1024).toFixed(0)}KB`).join(', '));
    expect(gz).toBeLessThan(400 * 1024);
  });
  it('dữ liệu được sao chép', () => {
    expect(existsSync(join(DIST, 'data', 'manifest.json'))).toBe(true);
    expect(existsSync(join(DIST, 'data', 'days', '2025-10-31.json'))).toBe(true);
  });
});
