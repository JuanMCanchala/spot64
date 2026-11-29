import { useEffect, useMemo, useRef, useState, type ComponentPropsWithoutRef, type CSSProperties } from 'react';
import { analysisLineEnd, analysisMoveLabel, analysisReplay, type AnalysisTree } from './analysisTree';
import { BoardIcon, type BoardIconName } from './BoardIcon';
import { Button } from './Primitives';

/** Time on each move when the line plays by itself. */
const AUTOPLAY_MS = 1400;

interface Props extends Omit<ComponentPropsWithoutRef<'div'>, 'onSelect'> {
  tree: AnalysisTree;
  selected: number;
  onSelect: (id: number) => void;
  flipped: boolean;
  onFlip: () => void;
  engineOn: boolean;
  onEngine: () => void;
  moreOpen: boolean;
  onMore: () => void;
}

/** The slim bar right under the board. At phone width it is the toolbar at the foot of the window. */
export function ReplayRail({ tree, selected, onSelect, flipped, onFlip, engineOn, onEngine, moreOpen, onMore, ...group }: Props) {
  const { parent, children } = tree.nodes[selected];
  const { path, selectedPly } = useMemo(() => analysisReplay(tree, selected), [tree, selected]);
  const [playing, setPlaying] = useState(false);
  const next = children[0];
  const step = useRef(onSelect);
  useEffect(() => { step.current = onSelect; });
  useEffect(() => {
    if (!playing) return;
    if (next === undefined) { setPlaying(false); return; }
    const timer = window.setTimeout(() => step.current(next), AUTOPLAY_MS);
    return () => window.clearTimeout(timer);
  }, [playing, next]);
  const key = (name: BoardIconName & ('First' | 'Previous' | 'Next' | 'Last'), shortcut: string, to: number | null | undefined) =>
    <Button data-step={name} disabled={to === null || to === undefined} title={`${name} (${shortcut})`} onClick={() => { setPlaying(false); onSelect(to!); }}>
      <BoardIcon name={name} /><span className="visually-hidden">{name}</span>
    </Button>;
  return <div role="group" {...group} className="replay-rail">
    {key('First', 'Home', parent === null ? null : 0)}
    {key('Previous', '←', parent)}
    {key('Next', '→', next)}
    {key('Last', 'End', children.length ? analysisLineEnd(tree, selected) : null)}
    <input type="range" className="replay-rail__slider" aria-label="Move on the board" min={0} max={Math.max(1, path.length - 1)} value={selectedPly}
      disabled={path.length < 2} aria-valuetext={analysisMoveLabel(tree, selected)}
      style={{ '--share': `${100 * selectedPly / Math.max(1, path.length - 1)}%` } as CSSProperties}
      onChange={event => { setPlaying(false); onSelect(path[Number(event.target.value)]); }} />
    <Button data-tool="flip" className="replay-rail__tool" aria-pressed={flipped} aria-label="Flip board" title="Flip board" onClick={onFlip}><BoardIcon name="flip" /></Button>
    <Button data-tool="play" className="replay-rail__tool" aria-pressed={playing} aria-label="Autoplay" title="Autoplay" disabled={!playing && next === undefined}
      onClick={() => setPlaying(on => !on)}><BoardIcon name={playing ? 'pause' : 'play'} /></Button>
    <Button className="replay-rail__phone" aria-pressed={engineOn} aria-label="Engine lines" onClick={onEngine}><BoardIcon name="engine" /></Button>
    <Button className="replay-rail__phone" aria-expanded={moreOpen} aria-label="More" onClick={onMore}><BoardIcon name="more" /></Button>
  </div>;
}
