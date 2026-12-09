import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useState } from 'react';
import { LinePlayback, PLAYBACK_START_MS, PLAYBACK_STEP_MS } from './LinePlayback';
import type { PlaybackFrame } from './linePlayback';

const FEN = '1b2k3/8/8/4N3/8/8/8/3QK3 w - - 0 1';
const MOVES = ['d1d4', 'e8e7', 'e1f2'];

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { cleanup(); vi.useRealTimers(); });

function Harness({ onFrame }: { onFrame: (frame: PlaybackFrame | null) => void }) {
  const [shown, setShown] = useState<PlaybackFrame | null>(null);
  return <>
    <LinePlayback fen={FEN} moves={MOVES} explanation="Qd4 defends the knight on e5." label="Line 1" active={shown !== null}
      onFrame={frame => { setShown(frame); onFrame(frame); }} />
    <button type="button" onClick={() => { setShown(null); onFrame(null); }}>Back to the game</button>
  </>;
}

const group = () => screen.getByRole('group', { name: 'Example: Line 1' });
const button = (name: string) => screen.getByRole('button', { name });
const advance = (ms: number) => act(() => { vi.advanceTimersByTime(ms); });

describe('LinePlayback', () => {
  it('plays, stops where the example makes its point, and continues', () => {
    const onFrame = vi.fn();
    render(<Harness onFrame={onFrame} />);
    expect(group()).toHaveTextContent('3-move example.');
    fireEvent.click(button('Play example'));
    expect(onFrame).toHaveBeenLastCalledWith(expect.objectContaining({ step: 0, fen: FEN }));
    expect(button('Pause')).toBeTruthy();
    advance(PLAYBACK_START_MS);
    // Qd4 is played, then the example waits on the knight and its new defender.
    expect(onFrame).toHaveBeenLastCalledWith(expect.objectContaining({ step: 1, san: 'Qd4',
      marks: [expect.objectContaining({ command: 'highlight_piece', squares: ['d4', 'e5'], pulse: true })] }));
    expect(group()).toHaveTextContent('Move 1 of 3: Qd4. The queen on d4 now defends the knight on e5. Paused here. Continue to see the rest.');
    advance(PLAYBACK_STEP_MS * 3);
    expect(onFrame).toHaveBeenCalledTimes(2);
    fireEvent.click(button('Continue'));
    advance(PLAYBACK_STEP_MS);
    expect(onFrame).toHaveBeenLastCalledWith(expect.objectContaining({ step: 2, san: 'Ke7' }));
    advance(PLAYBACK_STEP_MS);
    expect(onFrame).toHaveBeenLastCalledWith(expect.objectContaining({ step: 3, san: 'Kf2' }));
    expect(button('Play example')).toBeTruthy();
    expect(button('Next move')).toBeDisabled();
  });

  it('pauses, steps both ways and replays from the beginning', () => {
    const onFrame = vi.fn();
    render(<Harness onFrame={onFrame} />);
    expect(button('Previous move')).toBeDisabled();
    fireEvent.click(button('Next move'));
    fireEvent.click(button('Next move'));
    expect(onFrame).toHaveBeenLastCalledWith(expect.objectContaining({ step: 2, moves: ['d1d4', 'e8e7'] }));
    fireEvent.click(button('Previous move'));
    expect(onFrame).toHaveBeenLastCalledWith(expect.objectContaining({ step: 1 }));
    fireEvent.click(button('Continue'));
    fireEvent.click(button('Pause'));
    advance(PLAYBACK_STEP_MS * 2);
    expect(onFrame).toHaveBeenLastCalledWith(expect.objectContaining({ step: 1 }));
    fireEvent.click(button('Replay'));
    expect(onFrame).toHaveBeenLastCalledWith(expect.objectContaining({ step: 0, fen: FEN }));
    advance(PLAYBACK_START_MS);
    expect(onFrame).toHaveBeenLastCalledWith(expect.objectContaining({ step: 1 }));
  });

  it('stops and forgets its step when the board goes back to the game', () => {
    const onFrame = vi.fn();
    render(<Harness onFrame={onFrame} />);
    fireEvent.click(button('Play example'));
    fireEvent.click(button('Back to the game'));
    advance(PLAYBACK_STEP_MS * 4);
    expect(onFrame).toHaveBeenLastCalledWith(null);
    expect(group()).toHaveTextContent('3-move example.');
    expect(button('Play example')).toBeTruthy();
  });

  it('on a phone, brings into view the board nearest to the example, also on Continue', () => {
    vi.stubGlobal('scrollBy', vi.fn());
    vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === '(max-width: 959px)', media: query,
      onchange: null, addListener: vi.fn(), removeListener: vi.fn(), addEventListener: vi.fn(), removeEventListener: vi.fn(), dispatchEvent: vi.fn() }));
    const scrolled: Element[] = [];
    const original = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = function (this: Element) { scrolled.push(this); };
    // Two boards on one page, as in Review with a key-moment lesson open: the example drives the second.
    render(<main>
      <section><div className="coach-board__frame" data-testid="review-board" /></section>
      <section><div className="coach-board__frame" data-testid="lesson-board" />
        <div><LinePlayback fen={FEN} moves={MOVES} label="Line 1" active onFrame={vi.fn()} /></div></section>
    </main>);
    const lesson = screen.getByTestId('lesson-board');
    // jsdom lays nothing out: every box is at 0, so each step counts as out of view.
    lesson.getBoundingClientRect = () => ({ top: -500, bottom: -100, left: 0, right: 0, width: 0, height: 400, x: 0, y: -500, toJSON: () => ({}) });
    fireEvent.click(button('Next move'));
    expect(scrolled).toEqual([lesson]);
    fireEvent.click(button('Continue'));
    expect(scrolled).toEqual([lesson, lesson]);
    Element.prototype.scrollIntoView = original;
    vi.unstubAllGlobals();
  });

  it('opens at a preview step and shows nothing for a line without moves', () => {
    const onFrame = vi.fn();
    const { rerender } = render(<LinePlayback fen={FEN} moves={MOVES} label="Line 1" initialStep={1} active onFrame={onFrame} />);
    expect(onFrame).toHaveBeenCalledWith(expect.objectContaining({ step: 1 }));
    expect(group()).toHaveTextContent('Move 1 of 3: Qd4.');
    rerender(<LinePlayback fen={FEN} moves={[]} label="Line 1" active onFrame={onFrame} />);
    expect(screen.queryByRole('group', { name: 'Example: Line 1' })).toBeNull();
  });
});
