import { useState, type ReactNode } from 'react';
import { ApiClient } from '../api/client';
import type { GameMoveReviewRead, ReviewBranchRead, ReviewComparisonRead } from '../api/types';
import { errorNotice } from './ErrorNotice';
import { Button, LoadingLine } from './Primitives';

interface Props {
  gameId: string;
  move: GameMoveReviewRead;
  preview: string[] | null;
  onPreview: (moves: string[] | null) => void;
}

export function ReviewMoveExplanation({ gameId, move, preview, onPreview }: Props) {
  const [result, setResult] = useState<ReviewComparisonRead | null>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ReactNode>(null);
  const explain = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await ApiClient.explainReviewMove(gameId, move.ply);
      setResult(data?.source_fen === move.source_fen && data.played.moves[0]?.uci === move.move_uci ? data : null);
    } catch (caught) {
      setError(errorNotice(caught, 'explain this move'));
    } finally { setLoading(false); }
  };

  const number = Number(move.source_fen.split(' ')[5]);
  const black = move.mover === 'black';
  const branch = (title: string, line: ReviewBranchRead) => <div role="group" aria-label={title}>
    <h4>{title} · {number}{black ? '…' : '.'} {line.moves[0].san}</h4>
    <p>{line.explanation}</p>
    <details><summary>Show moves on the board</summary>
      <div className="review-explanation__moves">
        {line.moves.map((item, index) => {
          const half = index + Number(black);
          const label = `${number + Math.floor(half / 2)}${half % 2 ? '…' : '.'} ${item.san}`;
          const prefix = line.moves.slice(0, index + 1).map(step => step.uci);
          return <Button key={index} aria-label={`Show ${label}`} aria-pressed={preview?.length === prefix.length && prefix.every((uci, i) => uci === preview[i])}
            onClick={() => onPreview(prefix)}>{label}</Button>;
        })}
      </div>
    </details>
  </div>;

  return <section className="review-explanation" aria-label="Move explanation">
    {result === undefined && !loading && <Button onClick={() => { void explain(); }}>Explain my move</Button>}
    {loading && <LoadingLine>Explaining your move…</LoadingLine>}
    {error}
    {result === null && <p>No saved line is available to explain this move.</p>}
    {result && <>
      {result.played.moves.length > 1 && <p>After your move, the line shows how the engine would continue.</p>}
      {branch(result.preferred ? 'You played' : 'You played the engine’s choice', result.played)}
      {result.preferred && branch('The engine preferred', result.preferred)}
      <div className="review-explanation__moves">
        <Button aria-pressed={preview?.length === 0} onClick={() => onPreview([])}>Before your move</Button>
        {preview && <Button onClick={() => onPreview(null)}>Return to game</Button>}
      </div>
    </>}
  </section>;
}
