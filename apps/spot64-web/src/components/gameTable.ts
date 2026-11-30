import type { PlayerGameRead } from '../api/types';
import { variantLabel } from '../variants';
import { gameParts } from './gameLabel';

export type GameColumn = 'number' | 'white' | 'black' | 'result' | 'date' | 'variant' | 'lessons';
export interface GameOrder { column: GameColumn; descending: boolean }
export interface GameFilter { text: string; result: string; lessons: 'all' | 'with' | 'without' | 'unanalysed'; variant: string }
export const NO_FILTER: GameFilter = { text: '', result: 'all', lessons: 'all', variant: 'all' };

export interface GameRow {
  game: PlayerGameRead;
  /** The place in the server's order: the newest game is 1. */
  number: number;
  white: string;
  black: string;
  day: string;
  outcome: 'won' | 'lost' | 'drawn' | 'open' | undefined;
  lessons: string;
}

export function gameRow(game: PlayerGameRead, index: number, playerId: string): GameRow {
  const { white, black, day } = gameParts(game, playerId, true);
  const own = (game.white === playerId) !== (game.black === playerId);
  const winner = game.result === '1-0' ? game.white : game.result === '0-1' ? game.black : null;
  return {
    game, number: index + 1, white, black, day,
    outcome: game.result === '*' ? 'open' : !own ? undefined
      : winner === null ? 'drawn' : winner === playerId ? 'won' : 'lost',
    lessons: game.variant !== 'chess' ? `${variantLabel(game.variant)}, not analysed`
      : game.diagnosis_count === 0 ? 'No lessons yet' : `${game.diagnosis_count} ${game.diagnosis_count === 1 ? 'lesson' : 'lessons'}`,
  };
}

const plain = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

export function filterRows(rows: GameRow[], filter: GameFilter): GameRow[] {
  const words = plain(filter.text).split(/\s+/).filter(Boolean);
  return rows.filter(({ game, white, black, day, outcome }) => {
    const text = plain(`${white} ${black} ${day} ${game.date}`);
    return words.every(word => text.includes(word))
      && (filter.result === 'all' || filter.result === game.result || filter.result === outcome)
      && (filter.variant === 'all' || filter.variant === game.variant)
      && (filter.lessons === 'all' || (filter.lessons === 'with' ? game.diagnosis_count > 0
        : filter.lessons === 'without' ? game.variant === 'chess' && game.diagnosis_count === 0 : game.variant !== 'chess'));
  });
}

/** Known dates first in both directions: an unknown date is not an early date. */
const dateKey = (date: string) => /^\d{4}/.test(date) ? date.replace(/\?/g, '0') : '';

export function sortRows(rows: GameRow[], { column, descending }: GameOrder): GameRow[] {
  const sign = descending ? -1 : 1;
  const compare = (a: GameRow, b: GameRow): number => {
    if (column === 'number') return sign * (a.number - b.number);
    if (column === 'lessons') return sign * (a.game.diagnosis_count - b.game.diagnosis_count);
    const [x, y] = column === 'date' ? [dateKey(a.game.date), dateKey(b.game.date)]
      : column === 'result' ? [a.game.result, b.game.result]
        : column === 'variant' ? [variantLabel(a.game.variant), variantLabel(b.game.variant)]
          : [a[column], b[column]];
    if (column === 'date' && !x !== !y) return x ? -1 : 1;
    return sign * x.localeCompare(y);
  };
  // Equal rows keep the server's order.
  return [...rows].sort((a, b) => compare(a, b) || a.number - b.number);
}
