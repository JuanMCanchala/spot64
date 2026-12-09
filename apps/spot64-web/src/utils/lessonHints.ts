import type { Hint } from '../api/types';

/** A lesson's hints in ascending `level` (LessonSpec 1.0 section 2.6), whatever their list order. */
export function hintsByLevel(hints: readonly Hint[]): Hint[] {
  return [...hints].sort((a, b) => a.level - b.level);
}
