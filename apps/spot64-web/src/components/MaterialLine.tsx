import { useMemo } from 'react';
import { Figurine } from './San';

const VALUES = { p: 1, n: 3, b: 3, r: 5, q: 9 } as const;
const NAMES = { p: 'pawn', n: 'knight', b: 'bishop', r: 'rook', q: 'queen' } as const;
type Counted = keyof typeof VALUES;

/** What each side has more of, and the balance in pawns. */
export function materialBalance(fen: string) {
  const ahead = { white: [] as [Counted, number][], black: [] as [Counted, number][] };
  let balance = 0;
  const board = fen.split(' ')[0];
  for (const piece of ['q', 'r', 'b', 'n', 'p'] as const) {
    const difference = [...board].filter(square => square === piece.toUpperCase()).length - [...board].filter(square => square === piece).length;
    balance += difference * VALUES[piece];
    if (difference !== 0) ahead[difference > 0 ? 'white' : 'black'].push([piece, Math.abs(difference)]);
  }
  return { ...ahead, balance };
}

/** One line under the moves: the pieces that each side has more of. */
export function MaterialLine({ fen }: { fen: string }) {
  const { white, black, balance } = useMemo(() => materialBalance(fen), [fen]);
  const words = (side: string, pieces: [Counted, number][]) => pieces.length
    ? `${side} is ahead by ${pieces.map(([piece, count]) => `${count} ${NAMES[piece]}${count > 1 ? 's' : ''}`).join(', ')}. ` : '';
  const icons = (pieces: [Counted, number][]) => pieces.map(([piece, count]) =>
    <span key={piece}>{Array.from({ length: count }, (_, index) => piece === 'p' ? <span key={index} className="figurine" data-piece="P">P</span> : <Figurine key={index} letter={piece.toUpperCase()} />)}</span>);
  return <p className="material-line">
    <span className="visually-hidden">Material: {words('White', white)}{words('Black', black)}{white.length + black.length === 0 ? 'equal.' : ''}</span>
    <span aria-hidden="true">Material</span>
    <span className="material-line__pieces" aria-hidden="true">
      {white.length + black.length === 0 ? '=' : <>{icons(white)}<span className="material-line__against">{white.length && black.length ? ' : ' : ''}</span><span className="material-line__black">{icons(black)}</span></>}
    </span>
    {balance !== 0 && <strong aria-hidden="true">{balance > 0 ? `+${balance}` : `−${-balance}`}</strong>}
  </p>;
}
