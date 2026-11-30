import { useState } from 'react';
import type { Engine } from './useEngine';
import { evaluationLabel } from './evaluation';
import { Button } from './Primitives';
import { San } from './San';
import './EnginePane.css';

interface Props {
  engine: Engine;
  /** The position the lines start from: it numbers their moves. */
  fen: string;
  onPlay: (moves: string[]) => void;
  /** The moves under the pointer or the focus, or null when it leaves the lines. */
  onPreview: (moves: string[] | null) => void;
}

const engineLineId = (index: number) => `line-${index + 1}`;

/** "12." before a White move, and "12…" when a line opens with Black. */
function moveNumber(fen: string, index: number): string | null {
  const fields = fen.split(' ');
  const black = fields[1] === 'b';
  const half = index + (black ? 1 : 0);
  if (half % 2 === 1 && index > 0) return null;
  return `${Number(fields[5]) + Math.floor(half / 2)}${half % 2 === 1 ? '…' : '.'}`;
}

/** One row per line: the score, then the moves. A row opens to show a long line. */
export function EnginePane({ engine, fen, onPlay, onPreview }: Props) {
  const { evaluation, explanation } = engine;
  const [pinned, setPinned] = useState<{ of: unknown; claim: number } | null>(null);
  const [hovered, setHovered] = useState<{ of: unknown; claim: number } | null>(null);
  const [opened, setOpened] = useState<{ of: unknown; lines: number[] } | null>(null);
  const lines = evaluation.state === 'ready' ? evaluation.lines : [];
  const open = opened?.of === fen ? opened.lines : [];
  const claims = explanation.state === 'ready' ? explanation.result.claims : [];
  // A highlight belongs to the explanation it was made in.
  const own = (mark: typeof pinned) => mark && explanation.state === 'ready' && mark.of === explanation.result ? mark.claim : null;
  const highlight = claims[own(hovered) ?? own(pinned) ?? -1];
  const cites = (index: number, move: number) =>
    highlight !== undefined && highlight.line_id === engineLineId(index) && move < highlight.moves.length;
  const result = explanation.state === 'ready' ? explanation.result : null;
  const depth = lines[0]?.depth;
  const on = evaluation.state !== 'off';

  return <section className="analysis-engine on-wood felt" data-testid="multipv-lines" aria-label="Engine evaluation" aria-busy={evaluation.state === 'loading'}>
    <header className="analysis-engine__header">
      <h3>Engine<span className="visually-hidden"> evaluation</span></h3>
      <p className="meta">{depth ? `Depth ${depth}` : evaluation.state === 'loading' ? 'Thinking…' : ''}</p>
      {lines.length > 0 && <Button onClick={() => { void engine.explain(); }} disabled={explanation.state === 'loading'}>
        {explanation.state === 'ready' ? 'Explain lines again' : 'Explain lines'}
      </Button>}
      <button type="button" className="engine-switch" role="switch" aria-checked={on} aria-label="Engine" onClick={() => { onPreview(null); engine.toggle(); }} />
    </header>
    <p className="visually-hidden">White perspective: positive favours White; negative favours Black. M means mate.</p>
    <div className="analysis-engine__body">
      {evaluation.state === 'off' && <p className="visually-hidden">The engine is off.</p>}
      {evaluation.state === 'loading' && <p role="status" className="analysis-engine__note">Analysing current position… You can keep moving.</p>}
      {evaluation.state === 'error' && <div className="analysis-engine__error">
        <p role="alert">{evaluation.busy ? 'Engine busy or unavailable. ' : ''}{evaluation.message}</p>
        <Button onClick={engine.retry}>Retry</Button>
      </div>}
      {evaluation.state === 'ready' && (lines.length ? <ol className="analysis-engine-lines" onMouseLeave={() => onPreview(null)}>
        {lines.map((line, index) => <li key={index}
          data-highlighted={highlight?.line_id === engineLineId(index) ? 'true' : undefined}
          data-open={open.includes(index) ? 'true' : undefined}>
          <strong data-leads={(line.mate ?? line.score_cp ?? 0) < 0 ? 'black' : 'white'}
            aria-label={`Line ${index + 1} evaluation ${evaluationLabel(line)}`}>{evaluationLabel(line)}</strong>
          <div className="engine-line" role="group" aria-label={`Engine line ${index + 1}`}>
            {line.moves.map((move, moveIndex) => {
              const prefix = () => line.moves.slice(0, moveIndex + 1).map(item => item.uci);
              const number = moveNumber(fen, moveIndex);
              return <span key={moveIndex} className="engine-line__move">
                {number && <span className="engine-line__number" aria-hidden="true">{number}</span>}
                <Button className={cites(index, moveIndex) ? 'analysis-line-move--cited' : ''}
                  data-cited={cites(index, moveIndex) ? 'true' : undefined}
                  aria-label={`Play line ${index + 1} through ${moveIndex + 1}: ${move.san}`}
                  onMouseEnter={() => onPreview(prefix())}
                  onFocus={() => onPreview(prefix())} onBlur={() => onPreview(null)}
                  onClick={() => onPlay(prefix())}><San>{move.san}</San></Button>
              </span>;
            })}
          </div>
          <button type="button" className="engine-line__open" aria-expanded={open.includes(index)} aria-label={`Show all of line ${index + 1}`}
            onMouseEnter={() => onPreview(null)}
            onClick={() => setOpened({ of: fen, lines: open.includes(index) ? open.filter(item => item !== index) : [...open, index] })} />
        </li>)}
      </ol> : <p className="analysis-engine__note">No legal continuation: this position has ended.</p>)}
      {lines.length > 0 && explanation.state !== 'idle' && <section className="analysis-line-explanation"
        data-testid="line-explanation" aria-label="Line explanation" aria-busy={explanation.state === 'loading'}>
        {explanation.state === 'loading' && <p role="status">Explaining the engine lines…</p>}
        {explanation.state === 'error' && <p role="alert">{explanation.message}</p>}
        {result && <>
          <ol className="analysis-line-claims" aria-label="Explanation claims">
            {claims.map((claim, index) => {
              const rank = claim.line_id.replace('line-', '');
              const mark = { of: result, claim: index };
              return <li key={index}>
                <button type="button" className="analysis-line-claim" aria-pressed={own(pinned) === index}
                  aria-label={`Line ${rank}: ${claim.text}`}
                  onMouseEnter={() => setHovered(mark)} onMouseLeave={() => setHovered(null)}
                  onFocus={() => setHovered(mark)} onBlur={() => setHovered(null)}
                  onClick={() => setPinned(own(pinned) === index ? null : mark)}>
                  <span className="analysis-line-claim__line" aria-hidden="true">Line {rank}</span>
                  <span>{claim.text}</span>
                </button>
              </li>;
            })}
          </ol>
          <p className="analysis-line-explanation__source">
            {result.source === 'narrator'
              ? 'Worded by your configured model; every claim was checked against the engine lines.'
              : 'Template explanation from the engine lines.'}
            {' '}Hover or select a claim to highlight the moves it cites.
          </p>
        </>}
      </section>}
    </div>
  </section>;
}
