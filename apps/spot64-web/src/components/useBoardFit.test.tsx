import { renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { openBoardAnchor, useBoardFit } from './useBoardFit';

/** A workspace whose top is `top` px down the window, with the page scrolled `scrollY` px. */
function workspace(top: number, scrollY: number, anchorTop?: number) {
  document.body.innerHTML = '';
  const host = document.createElement('main');
  const anchor = document.createElement('div');
  if (anchorTop !== undefined) anchor.setAttribute('data-board-anchor', '');
  const area = document.createElement('div');
  area.className = 'board-workspace';
  const frame = document.createElement('div');
  const board = document.createElement('div');
  frame.append(board);
  area.append(frame);
  anchor.append(area);
  host.append(anchor);
  document.body.append(host);
  const box = (y: number) => ({ top: y, bottom: y, height: 0 } as DOMRect);
  vi.spyOn(area, 'getBoundingClientRect').mockReturnValue(box(top));
  vi.spyOn(anchor, 'getBoundingClientRect').mockReturnValue(box(anchorTop ?? 0));
  vi.stubGlobal('scrollY', scrollY);
  vi.stubGlobal('innerHeight', 900);
  return { area, element: { current: board } };
}

const available = (area: HTMLElement) => area.style.getPropertyValue('--board-available-height');

const windowWidth = (wide: boolean) => vi.stubGlobal('matchMedia', (query: string) => ({ matches: wide && query === '(min-width: 960px)' }));

describe('useBoardFit', () => {
  beforeEach(() => windowWidth(true));
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it('sizes a board at the top of a page from its unscrolled page position', () => {
    const { area, element } = workspace(100, 50);
    renderHook(() => useBoardFit(element, { current: null }));
    expect(available(area)).toBe('750px');
  });

  it('sizes a board under an anchor from where the page scrolls the anchor to, not from below the window', () => {
    // The anchor opens 1,000 px down the page; its board starts 120 px under the anchor.
    const { area, element } = workspace(1120, 0, 1000);
    renderHook(() => useBoardFit(element, { current: null }));
    expect(available(area)).toBe('780px');
  });

  it('sizes a board under an anchor from the button above the anchor that opens it', () => {
    const { area, element } = workspace(1120, 0, 1000);
    const anchor = area.parentElement!;
    anchor.id = 'retry-1';
    const toggle = document.createElement('button');
    toggle.setAttribute('aria-controls', 'retry-1');
    anchor.before(toggle);
    vi.spyOn(toggle, 'getBoundingClientRect').mockReturnValue({ top: 940, bottom: 984, height: 44 } as DOMRect);
    renderHook(() => useBoardFit(element, { current: null }));
    expect(available(area)).toBe('720px');
  });

  it('sizes a board under an anchor in a narrow window, which opens it where it is, from its page position', () => {
    windowWidth(false);
    const { area, element } = workspace(1120, 0, 1000);
    renderHook(() => useBoardFit(element, { current: null }));
    expect(available(area)).toBe('-220px');
  });

  it('keeps the size of a board under an anchor as the page scrolls', () => {
    const { area, element } = workspace(-280, 1400, -400);
    renderHook(() => useBoardFit(element, { current: null }));
    expect(available(area)).toBe('780px');
  });
});

describe('openBoardAnchor', () => {
  beforeEach(() => windowWidth(true));
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); document.body.innerHTML = ''; });

  it('focuses the anchor without the focus scroll and scrolls its top to the top of the window', () => {
    const anchor = document.createElement('div');
    anchor.tabIndex = -1;
    document.body.append(anchor);
    const focus = vi.spyOn(anchor, 'focus');
    const scroll = vi.fn();
    anchor.scrollIntoView = scroll;
    openBoardAnchor(anchor);
    expect(focus).toHaveBeenCalledWith({ preventScroll: true });
    expect(scroll).toHaveBeenCalledWith({ block: 'start' });
    expect(anchor).toHaveFocus();
  });

  it('scrolls to the button just above the anchor that opens it, and keeps the focus on the anchor', () => {
    const toggle = document.createElement('button');
    toggle.setAttribute('aria-controls', 'retry-1');
    const anchor = document.createElement('div');
    anchor.id = 'retry-1';
    anchor.tabIndex = -1;
    document.body.append(toggle, anchor);
    const scroll = vi.fn();
    toggle.scrollIntoView = scroll;
    anchor.scrollIntoView = vi.fn();
    openBoardAnchor(anchor);
    expect(scroll).toHaveBeenCalledWith({ block: 'start' });
    expect(anchor.scrollIntoView).not.toHaveBeenCalled();
    expect(anchor).toHaveFocus();
  });

  it('leaves a narrow window, whose board takes its width, to the focus scroll', () => {
    windowWidth(false);
    const anchor = document.createElement('div');
    anchor.tabIndex = -1;
    document.body.append(anchor);
    const focus = vi.spyOn(anchor, 'focus');
    anchor.scrollIntoView = vi.fn();
    openBoardAnchor(anchor);
    expect(focus).toHaveBeenCalledWith();
    expect(anchor.scrollIntoView).not.toHaveBeenCalled();
    expect(anchor).toHaveFocus();
  });
});
