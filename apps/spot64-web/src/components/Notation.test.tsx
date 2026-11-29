import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { boardAnimation, saveGlide } from '../boardAppearance';
import { readNotationStyle, saveNotationStyle } from '../notationStyle';
import { commitAnalysisMoves, createAnalysisTree } from './analysisTree';
import { materialBalance, MaterialLine } from './MaterialLine';
import { NotationFrame } from './NotationPane';
import { ReplayRail } from './ReplayRail';
import { San } from './San';

afterEach(() => { cleanup(); vi.useRealTimers(); });

describe('figurine notation', () => {
  it('keeps the letters in the text and marks them as figurines', () => {
    const { container } = render(<San>{'exd8=Q+'}</San>);
    expect(container).toHaveTextContent('exd8=Q+');
    expect([...container.querySelectorAll('.figurine')].map(item => item.getAttribute('data-piece'))).toEqual(['Q']);
  });

  it('castling and pawn moves have no figurine', () => {
    const { container } = render(<><San>O-O-O</San> <San>bxc4</San></>);
    expect(container.querySelector('.figurine')).toBeNull();
  });

  it('the tabs and the zoom change the notation and are kept', () => {
    const { container } = render(<NotationFrame fen={createAnalysisTree().nodes[0].fen}><ol /></NotationFrame>);
    fireEvent.click(screen.getByRole('button', { name: 'Score sheet' }));
    expect(container.querySelector('.notation-body')).toHaveAttribute('data-layout', 'sheet');
    const before = readNotationStyle().size;
    fireEvent.click(screen.getByRole('button', { name: 'Larger' }));
    expect(readNotationStyle()).toMatchObject({ layout: 'sheet', size: before + 2 });
    expect(document.documentElement.style.getPropertyValue('--notation-size')).toBe(`${before + 2}px`);
    saveNotationStyle({ pieces: 'letters' });
    expect(document.documentElement.dataset.notation).toBe('letters');
  });
});

describe('the material line', () => {
  it('names what each side has more of', () => {
    expect(materialBalance('4k3/8/8/8/8/8/8/R3K3 w - - 0 1')).toMatchObject({ white: [['r', 1]], black: [], balance: 5 });
    render(<MaterialLine fen="4kb2/8/8/8/8/8/PP6/4K3 w - - 0 1" />);
    expect(screen.getByText(/White is ahead by 2 pawns\. Black is ahead by 1 bishop\./)).toBeInTheDocument();
  });
});

describe('the glide speed', () => {
  it('follows the setting, and reduced motion turns it off', () => {
    saveGlide('slow');
    expect(boardAnimation()).toEqual({ enabled: true, duration: 420 });
    expect(boardAnimation(true).enabled).toBe(false);
    saveGlide('off');
    expect(boardAnimation().enabled).toBe(false);
  });
});

describe('the replay bar', () => {
  const { tree } = commitAnalysisMoves(createAnalysisTree(), 0, ['e2e4', 'e7e5']);
  const props = { tree, flipped: false, onFlip: () => undefined, engineOn: false, onEngine: () => undefined, moreOpen: false, onMore: () => undefined };

  it('the slider opens a move', () => {
    const onSelect = vi.fn();
    render(<ReplayRail {...props} selected={0} onSelect={onSelect} />);
    fireEvent.change(screen.getByRole('slider', { name: 'Move on the board' }), { target: { value: '2' } });
    expect(onSelect).toHaveBeenCalledWith(2);
  });

  it('autoplay steps to the end and stops there', () => {
    vi.useFakeTimers();
    const onSelect = vi.fn();
    const { rerender } = render(<ReplayRail {...props} selected={1} onSelect={onSelect} />);
    fireEvent.click(screen.getByRole('button', { name: 'Autoplay' }));
    act(() => { vi.advanceTimersByTime(1400); });
    expect(onSelect).toHaveBeenCalledExactlyOnceWith(2);
    rerender(<ReplayRail {...props} selected={2} onSelect={onSelect} />);
    expect(screen.getByRole('button', { name: 'Autoplay' })).toHaveAttribute('aria-pressed', 'false');
  });
});
