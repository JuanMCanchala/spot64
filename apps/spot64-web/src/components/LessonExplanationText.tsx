import type { LessonSpec } from '../api/types';
import { Chess } from 'chess.js';

// Older generated paragraphs contain SAN sequences, sometimes with move numbers.
// Leave individual moves in their teaching sentence and keep the sequence available on request.
const san = String.raw`(?:O-O(?:-O)?|[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|(?:[a-h]x)?[a-h][1-8](?:=[QRBN])?)[+#]?`;
const move = String.raw`(?:\d+\.(?:\.\.)?\s*)?${san}`;
// Capture the leading boundary so this module also loads in older WebKit.
const variation = new RegExp(String.raw`(^|[^\w.])((${move})(?:\s+${move})+)(?![\w=+#])`, 'g');

export function LessonExplanationText({ lesson }: { lesson: LessonSpec }) {
  const text = lesson.explanation?.text;
  if (!text) return null;
  if (lesson.source.kind !== 'player_game') return <p>{text}</p>;
  const lines = new Set<string>();
  const summary = text.replace(variation, (_match, boundary: string, line: string, first: string) => {
    lines.add(line);
    return boundary + first + ' …';
  }).replace(/The engine's mating line is: (\S+)(?: …)?\./g, 'The threat starts with $1.');
  // Modern lessons cite verified moves from the original board. Old or imported
  // records can lack a valid citation; their explanation still displays.
  for (const claim of lesson.explanation?.claims ?? []) {
    if (!claim.line || claim.line.length < 2) continue;
    try {
      const board = new Chess(lesson.source.fen);
      lines.add(claim.line.map(uci => board.move(uci).san).join(' '));
    } catch { /* This saved citation cannot be replayed. */ }
  }
  return <>
    <p>{summary}</p>
    {lines.size > 0 && <details key={lesson.lesson_id}><summary>Show continuation</summary>
      {[...lines].map(line => <p key={line}>{line}</p>)}
    </details>}
  </>;
}
