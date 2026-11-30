import type { GameReviewRead } from '../api/types';
import { EvaluationGraph } from './EvaluationGraph';

interface Props {
  review: GameReviewRead;
  selectedPly: number;
  onSelectedPlyChange: (ply: number) => void;
}

export function ReviewProbabilityGraph({ review, selectedPly, onSelectedPlyChange }: Props) {
  const moments = new Set(review.key_moments.map(moment => moment.ply));
  return <EvaluationGraph title="White win probability" testId="review-graph-ply" selected={selectedPly} onSelect={onSelectedPlyChange} points={[
    { id: 0, probability: review.initial_white_probability, label: 'Initial position' },
    ...review.moves.map(move => ({
      id: move.ply, probability: move.white_probability, band: move.is_owner_move ? move.band : null, moment: moments.has(move.ply),
      label: `${move.source_fen.split(' ')[5]}${move.mover === 'white' ? '.' : '...'} ${move.san}`,
    })),
  ]} />;
}
