import { describe, expect, it } from 'vitest';
import { linePosition } from './linePosition';

const AFTER_E4 = 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1';
const AFTER_E4_E5 = 'rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2';

describe('linePosition', () => {
  it('plays UCI moves', () => {
    expect(linePosition(AFTER_E4, ['e7e5'], 1)).toBe(AFTER_E4_E5);
  });

  it('plays SAN moves from LessonSpec 0.1 and 0.2 lessons', () => {
    expect(linePosition(AFTER_E4, ['e5'], 1)).toBe(AFTER_E4_E5);
    expect(linePosition(AFTER_E4, ['e5', 'Nf3', 'Nc6'], 3)).toBe(linePosition(AFTER_E4, ['e7e5', 'g1f3', 'b8c6'], 3));
  });

  it('throws on an illegal move', () => {
    expect(() => linePosition(AFTER_E4, ['e4'], 1)).toThrow();
  });
});
