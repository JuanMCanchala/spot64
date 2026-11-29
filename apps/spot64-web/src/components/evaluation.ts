import { Chess } from 'chess.js';
import type { PositionAnalysisLine } from '../api/types';

export type EngineLine = PositionAnalysisLine;

export function evaluationLabel(line: PositionAnalysisLine): string {
  if (line.mate !== null) return `${line.mate < 0 ? '−' : '+'}M${Math.abs(line.mate)}`;
  if (line.score_cp === null) return 'Unscored';
  const score = line.score_cp / 100;
  return `${score >= 0 ? '+' : ''}${score.toFixed(2)}`;
}

/** White's share of the evaluation bar, on the curve the server's reviews use (learning/tolerance.py). */
export function lineProbability(line: PositionAnalysisLine): number | null {
  if (line.mate !== null) return line.mate > 0 ? 1 : 0;
  return line.score_cp === null ? null : 1 / (1 + Math.exp(-0.00368208 * line.score_cp));
}

/** The result of an ended position for White, or null while the game goes on. */
export function finishedProbability(fen: string): number | null {
  const game = new Chess(fen);
  if (game.isCheckmate()) return game.turn() === 'w' ? 0 : 1;
  return game.isStalemate() || game.isInsufficientMaterial() ? 0.5 : null;
}
