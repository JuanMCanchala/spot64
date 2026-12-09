import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { LessonExplanationText } from './LessonExplanationText';
import { reviewLesson } from './review.test-fixtures';

describe('player-facing lesson explanations', () => {
  it.each([
    "The engine's mating line is: Qh4+ g3 Qxg3#.",
    'Consider 1.e4 e5 2.Nf3 before committing.',
    'Kb3+ Kb1 Qb2# ends the game.',
    'Try (Kb3+ Kb1 Qb2#).',
    'The plan is Qc8+ Qc4 Rc1+.',
  ])('keeps all the saved words without a verified replay: %s', (text) => {
    render(<LessonExplanationText lesson={{ ...reviewLesson, explanation: { text } }} />);
    expect(screen.getByText(text)).toBeVisible();
    expect(screen.queryByText('Show continuation')).toBeNull();
  });

  it('leaves moves embedded in a word or after a dot alone', () => {
    const text = 'Leave file4 e5 and file.e4 e5 as written.';
    render(<LessonExplanationText lesson={{ ...reviewLesson, explanation: { text } }} />);
    expect(screen.getByText(text)).toBeVisible();
    expect(screen.queryByText('Show continuation')).toBeNull();
  });

  it('replays a modern citation from the saved FEN and tolerates an invalid older citation', () => {
    const text = 'Try e4 e5 Nf3. Compare d4 d5 Nc3.';
    render(<LessonExplanationText lesson={{ ...reviewLesson, explanation: { text, claims: [
      { text, evidence_ref: 'line-1', disclosure_level: 1, line: ['e2e4', 'e7e5', 'g1f3'] }, { text, evidence_ref: 'line-2', disclosure_level: 1, line: ['e2e4', 'a1a8'] },
    ] } }} />);
    expect(screen.getByText('Try e4 …. Compare d4 d5 Nc3.')).toBeVisible();
    const summary = screen.getByText('Show continuation');
    expect(summary.closest('details')!.open).toBe(false);
    fireEvent.click(summary);
    expect(screen.getByText('e4 e5 Nf3')).toBeVisible();
  });

  it('keeps a single mating move in the sentence', () => {
    render(<LessonExplanationText lesson={{ ...reviewLesson, explanation: { text: "The engine's mating line is: Qh4#." } }} />);
    expect(screen.getByText("The engine's mating line is: Qh4#.")).toBeVisible();
    expect(screen.queryByText('Show continuation')).toBeNull();
  });

  it('preserves authored notation', () => {
    const text = 'Compare 1.e4 e5 2.Nf3 with the game.';
    render(<LessonExplanationText lesson={{ ...reviewLesson, source: { ...reviewLesson.source, kind: 'external' }, explanation: { text } }} />);
    expect(screen.getByText(text)).toBeVisible();
    expect(screen.queryByText('Show continuation')).toBeNull();
  });
});
