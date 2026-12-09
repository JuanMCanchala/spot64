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

  it('opens at a preview step and shows nothing for a line without moves', () => {
    const onFrame = vi.fn();
    const { rerender } = render(<LinePlayback fen={FEN} moves={MOVES} label="Line 1" initialStep={1} active onFrame={onFrame} />);
    expect(onFrame).toHaveBeenCalledWith(expect.objectContaining({ step: 1 }));
    expect(group()).toHaveTextContent('Move 1 of 3: Qd4.');
    rerender(<LinePlayback fen={FEN} moves={[]} label="Line 1" active onFrame={onFrame} />);
    expect(screen.queryByRole('group', { name: 'Example: Line 1' })).toBeNull();
  });
});
