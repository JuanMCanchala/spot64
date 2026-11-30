import { useEffect, useLayoutEffect, useRef } from 'react';
import { analysisLineEnd, enterVariation, leaveVariation, type AnalysisTree } from './analysisTree';

/** Keys that a control or a dialog needs for itself stay with it. */
const OWN_KEYS = 'input, textarea, select, [contenteditable="true"], [role="alertdialog"], [role="dialog"], [aria-label="Choose promotion piece"], .critical-moment-review, .app-shell[data-drawer-open="true"]';

function target(tree: AnalysisTree, selected: number, key: string): number | null {
  const node = tree.nodes[selected];
  switch (key) {
    case 'ArrowLeft': return node.parent;
    case 'ArrowRight': return node.children[0] ?? null;
    case 'Home': return 0;
    case 'End': return analysisLineEnd(tree, selected);
    case 'ArrowDown': return enterVariation(tree, selected);
    case 'ArrowUp': return leaveVariation(tree, selected);
    default: return null;
  }
}

/** Step through the game from anywhere on the screen: arrows, Home and End, and up and down for variations. */
export function useLineKeys(tree: AnalysisTree | null, selected: number, onSelect: (id: number) => void, enabled = true): void {
  const latest = useRef({ tree, selected, onSelect });
  // Before paint: a key pressed as soon as a move shows starts from that move.
  useLayoutEffect(() => { latest.current = { tree, selected, onSelect }; });
  useEffect(() => {
    if (!enabled) return;
    const step = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
      if (event.target instanceof Element && event.target.closest(OWN_KEYS)) return;
      const { tree, selected, onSelect } = latest.current;
      if (!tree) return;
      const next = target(tree, selected, event.key);
      // With nowhere to go up or down, the key scrolls the page as usual.
      if (next === null) return;
      event.preventDefault();
      if (next !== selected) onSelect(next);
    };
    window.addEventListener('keydown', step);
    return () => window.removeEventListener('keydown', step);
  }, [enabled]);
}
