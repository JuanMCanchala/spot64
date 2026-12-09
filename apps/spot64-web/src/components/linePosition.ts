import { Chess } from 'chess.js';

const UCI_MOVE = /^[a-h][1-8][a-h][1-8][qrbn]?$/;

/**
 * Calculate a read-only line preview without changing the live game.
 * Moves are UCI; SAN is also accepted because LessonSpec 0.1 and 0.2 lessons may use it (SPEC 7.1).
 */
export function linePosition(fen: string, moves: string[], count: number): string {
  const chess = new Chess(fen);
  for (const move of moves.slice(0, count)) {
    if (UCI_MOVE.test(move)) {
      chess.move({ from: move.slice(0, 2), to: move.slice(2, 4), promotion: move.slice(4) || undefined });
    } else {
      chess.move(move);
    }
  }
  return chess.fen();
}
