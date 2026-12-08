import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';

export const DATA = join(__dirname, '..', 'public', 'data');
const manifest = JSON.parse(readFileSync(join(DATA, 'manifest.json'), 'utf8'));
/** Danh sách cấm lấy từ manifest.web_text.never (bản thân danh sách này không phải chữ hiển thị nên không quét). */
export const NEVER: string[] = manifest.web_text.never;
const NEGATIONS = ['không phải ', 'not a ', 'not '];

export function decode(s: string): string {
  return s.replace(/\\u([0-9a-fA-F]{4})/g, (_, h) => String.fromCharCode(parseInt(h, 16))).normalize('NFC');
}

/** Các lần xuất hiện cụm cấm KHÔNG nằm trong câu phủ định. */
export function violations(text: string): string[] {
  const low = decode(text).toLowerCase();
  const out: string[] = [];
  for (const phrase of NEVER) {
    const p = phrase.toLowerCase();
    let i = low.indexOf(p);
    while (i >= 0) {
      const before = low.slice(Math.max(0, i - 12), i);
      if (!NEGATIONS.some((n) => before.endsWith(n))) out.push(`${phrase} @${i}: …${low.slice(Math.max(0, i - 40), i + p.length + 10)}…`);
      i = low.indexOf(p, i + 1);
    }
  }
  return out;
}

export function walk(dir: string, exts: string[]): string[] {
  const out: string[] = [];
  for (const n of readdirSync(dir)) {
    const p = join(dir, n);
    if (statSync(p).isDirectory()) out.push(...walk(p, exts));
    else if (exts.some((e) => n.endsWith(e))) out.push(p);
  }
  return out;
}
