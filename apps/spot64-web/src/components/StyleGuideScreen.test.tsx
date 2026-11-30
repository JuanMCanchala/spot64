import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { StyleGuideScreen } from './StyleGuideScreen';

it('shows every token in tokens.css', () => {
  const css = readFileSync(resolve(process.cwd(), 'src/tokens.css'), 'utf8');
  const tokens = [...new Set([...css.matchAll(/^\s*(--[\w-]+):/gm)].map(match => match[1]))];
  render(<StyleGuideScreen />);
  const shown = new Set([...document.querySelectorAll('code')].map(element => element.textContent));
  expect(tokens.filter(token => !shown.has(token))).toEqual([]);
  expect(screen.getByRole('heading', { name: 'Style guide' })).toBeInTheDocument();
});
