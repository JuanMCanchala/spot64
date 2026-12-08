import type { LessonSpec } from '../api/types';
import { Chess } from 'chess.js';

// Older generated paragraphs contain SAN sequences, sometimes with move numbers.
// Keep the teaching sentence brief. Replay controls use the checked claim below.
const san = String.raw`(?:O-O(?:-O)?|[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|(?:[a-h]x)?[a-h][1-8](?:=[QRBN])?)[+#]?`;
const move = String.raw`(?:\d+\.(?:\.\.)?\s*)?${san}`;
// Capture the leading boundary so this module also loads in older WebKit.
const variation = new RegExp(String.raw`(^|[^\w.])(The engine's mating line is: )?((${move})(?:\s+${move})+)(?![\w=+#])`, 'g');

export function LessonExplanationText({ lesson }: { lesson: LessonSpec }) {
  const text = lesson.explanation?.text;
  if (!text) return null;
  if (lesson.source.kind !== 'player_game') return <p>{text}</p>;
  const lines = new Set<string>();
  // Modern lessons cite verified moves from the original board. Old or imported
  // records can lack a valid citation; their explanation still displays.
  for (const claim of lesson.explanation?.claims ?? []) {
    if (!claim.line || claim.line.length < 2) continue;
    try {
      const board = new Chess(lesson.source.fen);
      lines.add(claim.line.map(uci => board.move(uci).san).join(' '));
    } catch { /* This saved citation cannot be replayed. */ }
  }
  if (lines.size === 0) return <p>{text}</p>;
  const continuations = [...lines];
  const summary = text.replace(variation, (original, boundary: string, mating: string | undefined, moves: string, first: string) => {
    const available = continuations.some(line => ` ${line} `.includes(` ${moves} `));
    if (!available) return original;
    return boundary + (mating ? `The threat starts with ${first}` : `${first} …`);
  });
  return <>
    <p>{summary}</p>
    <details key={lesson.lesson_id}><summary>Show continuation</summary>
      {continuations.map(line => <p key={line}>{line}</p>)}
    </details>
  </>;
}
