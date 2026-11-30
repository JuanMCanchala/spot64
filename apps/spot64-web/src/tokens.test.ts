import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

const css = readFileSync(resolve(process.cwd(), 'src/tokens.css'), 'utf8');

function block(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`);
  expect(start, selector).toBeGreaterThanOrEqual(0);
  const body = css.slice(css.indexOf('{', start) + 1, css.indexOf('}', start));
  return Object.fromEntries([...body.matchAll(/(--[\w-]+):\s*([^;]+);/g)].map(([, name, value]) => [name, value]));
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map(index => {
    const channel = Number.parseInt(hex.slice(index, index + 2), 16) / 255;
    return channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [x, y] = [luminance(a), luminance(b)];
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

const root = block(':root');
const darkRoles = block(":root[data-appearance='dark']");

/** [foreground, backgrounds, minimum]: 4.5 for text, 3 for controls and marks (WCAG AA). */
const PAIRS: [string, string[], number][] = [
  ['--ink', ['--ground', '--ground-2', '--surface', '--surface-2', '--field', '--button-top', '--button-bottom'], 4.5],
  ['--muted', ['--ground', '--ground-2', '--surface', '--surface-2'], 4.5],
  ['--primary-ink', ['--primary', '--primary-top', '--primary-bottom'], 4.5],
  ['--selected-ink', ['--selected'], 4.5],
  ['--success', ['--ground', '--surface', '--surface-2'], 4.5],
  ['--danger', ['--ground', '--surface', '--surface-2', '--field'], 4.5],
  ['--variation', ['--field', '--surface', '--surface-2'], 4.5],
  ['--comment', ['--field', '--surface', '--surface-2'], 4.5],
  ['--border', ['--ground', '--surface', '--field'], 3],
  ['--focus', ['--ground', '--surface', '--surface-2'], 3],
  ['--wood-ink', ['--walnut', '--walnut-2', '--walnut-3', '--mahogany', '--felt', '--felt-2', '--felt-3'], 4.5],
  ['--wood-muted', ['--walnut', '--walnut-2', '--walnut-3', '--felt', '--felt-2', '--felt-3'], 4.5],
  ['--mark-ink', ['--maple', '--maple-2', '--accent'], 4.5],
  ['--brass-2', ['--walnut', '--walnut-2'], 3],
  ['--brass-2', ['--felt', '--felt-2', '--felt-3'], 4.5],
  ['--meter-good', ['--surface'], 4.5],
  ['--meter-fair', ['--surface'], 4.5],
  ['--meter-low', ['--surface'], 4.5],
  ['--meter-good', ['--meter-unlit'], 3],
  ['--meter-fair', ['--meter-unlit'], 3],
  ['--meter-low', ['--meter-unlit'], 3],
];

for (const [theme, tokens] of [['light', root], ['dark', { ...root, ...darkRoles }]] as const) {
  describe(`${theme} contrast`, () => {
    for (const [foreground, backgrounds, minimum] of PAIRS) {
      it.each(backgrounds)(`${foreground} on %s is at least ${minimum}:1`, background => {
        expect(contrast(tokens[foreground], tokens[background])).toBeGreaterThanOrEqual(minimum);
      });
    }
  });
}

it('the device dark theme and the chosen dark theme are the same', () => {
  expect(block(":root:not([data-appearance='light']):not([data-appearance='dark'])")).toEqual(darkRoles);
});

it('the number, mark and star inside the selected move have the foreground of the selected move', () => {
  const pane = readFileSync(resolve(process.cwd(), 'src/components/NotationPane.css'), 'utf8');
  const selected = [...pane.matchAll(/^([^\n{}]*\[aria-current='step'\][^\n{}]*) \{[^}]*?(?<![-\w])color: var\((--[\w-]+)\)/gm)];
  expect(selected.some(([, selector]) => selector.includes('.notation-number'))).toBe(true);
  expect(new Set(selected.map(([, , color]) => color))).toEqual(new Set(['--mark-ink']));
});
