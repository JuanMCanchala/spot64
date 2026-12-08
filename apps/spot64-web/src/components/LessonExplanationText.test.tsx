import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { LessonExplanationText } from './LessonExplanationText';
import { reviewLesson } from './review.test-fixtures';

describe('player-facing lesson explanations', () => {
  it.each([
    ["The engine's mating line is: Qh4+ g3 Qxg3#.", 'The threat starts with Qh4+.', 'Qh4+ g3 Qxg3#'],
    ['Consider 1.e4 e5 2.Nf3 before committing.', 'Consider 1.e4 … before committing.', '1.e4 e5 2.Nf3'],
    ['Kb3+ Kb1 Qb2# ends the game.', 'Kb3+ … ends the game.', 'Kb3+ Kb1 Qb2#'],
    ['Try (Kb3+ Kb1 Qb2#).', 'Try (Kb3+ …).', 'Kb3+ Kb1 Qb2#'],
  ])('keeps the summary when the saved prose has no verified replay', (text, summary, line) => {
    render(<LessonExplanationText lesson={{ ...reviewLesson, explanation: { text } }} />);
    expect(screen.getByText(summary)).toBeVisible();
    expect(screen.queryByText('Show continuation')).toBeNull();
    expect(screen.queryByText(line)).toBeNull();
  });

  it('leaves moves embedded in a word or after a dot alone', () => {
    const text = 'Leave file4 e5 and file.e4 e5 as written.';
    render(<LessonExplanationText lesson={{ ...reviewLesson, explanation: { text } }} />);
    expect(screen.getByText(text)).toBeVisible();
    expect(screen.queryByText('Show continuation')).toBeNull();
  });

  it('replays a modern citation from the saved FEN and tolerates an invalid older citation', () => {
    const text = 'Develop the knight.';
    render(<LessonExplanationText lesson={{ ...reviewLesson, explanation: { text, claims: [
      { text, line: ['e2e4', 'e7e5', 'g1f3'] }, { text, line: ['e2e4', 'a1a8'] },
    ] } }} />);
    expect(screen.getByText(text)).toBeVisible();
    const summary = screen.getByText('Show continuation');
    expect(summary.closest('details')!.open).toBe(false);
    fireEvent.click(summary);
    expect(screen.getByText('e4 e5 Nf3')).toBeVisible();
  });

  it('keeps a single mating move in the sentence', () => {
    render(<LessonExplanationText lesson={{ ...reviewLesson, explanation: { text: "The engine's mating line is: Qh4#." } }} />);
    expect(screen.getByText('The threat starts with Qh4#.')).toBeVisible();
    expect(screen.queryByText('Show continuation')).toBeNull();
  });

  it('preserves authored notation', () => {
    const text = 'Compare 1.e4 e5 2.Nf3 with the game.';
    render(<LessonExplanationText lesson={{ ...reviewLesson, source: { ...reviewLesson.source, kind: 'external' }, explanation: { text } }} />);
    expect(screen.getByText(text)).toBeVisible();
    expect(screen.queryByText('Show continuation')).toBeNull();
  });
});
