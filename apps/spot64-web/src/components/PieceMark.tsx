// Flat piece marks, drawn by Sydney Lewis for karchess.in and contributed to Spot64 under GPL-3.0-or-later.
const paths = {
  king: 'M30 4h4v6h6v4h-6v6.2c5.7 1.8 10 7.2 10 13.6 0 4.3-2 8.2-5 10.7l3 4.5H22l3-4.5C22 42 20 38.1 20 33.8c0-6.4 4.3-11.8 10-13.6V14h-6v-4h6V4zm-12 48h28v3H18v-3zm-2 5h32v3H16v-3z',
  queen: 'M14 12a3 3 0 1 1 0 6 3 3 0 0 1 0-6zm36 0a3 3 0 1 1 0 6 3 3 0 0 1 0-6zM32 8a3 3 0 1 1 0 6 3 3 0 0 1 0-6zM22 14a3 3 0 1 1 0 6 3 3 0 0 1 0-6zm20 0a3 3 0 1 1 0 6 3 3 0 0 1 0-6zM14 22l4 18c3 5 8 8 14 8s11-3 14-8l4-18-9 6-5-12-4 12-4-12-5 12-9-6zM18 50h28v3H18v-3zm-2 5h32v3H16v-3z',
  knight: 'M22 6c-2 4-4 7-4 12 0 3 1 5 2 7l-6 6c-3 3-4 6-4 10 0 2 1 4 3 4h2c1-3 3-5 6-5 2 0 3 1 3 3-4 2-6 5-6 9h28V35c0-12-6-22-15-27-1-1-2-2-3-2h-6zm6 6a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3zM16 52h32v3H16v-3zm-2 5h36v3H14v-3z',
  bishop: 'M32 4c2 0 4 2 4 4 0 1-1 3-2 3 4 3 12 11 12 22 0 6-3 11-7 13l2 4H23l2-4c-4-2-7-7-7-13 0-11 8-19 12-22-1 0-2-2-2-3 0-2 2-4 4-4zm-3 22h6v3h-6v-3zm-6 26h18v3H23v-3zm-3 5h24v3H20v-3z',
  rook: 'M14 8h7v6h6V8h10v6h6V8h7v14l-4 4v18l4 4v6H14v-6l4-4V26l-4-4V8zm6 44h24v3H20v-3zm-3 5h30v3H17v-3z',
  pawn: 'M32 8a8 8 0 1 1 0 16 8 8 0 0 1 0-16zm-6 18h12l3 8v6c0 4-2 8-5 10l3 6H25l3-6c-3-2-5-6-5-10v-6l3-8zM22 52h20v3H22v-3zm-3 5h26v3H19v-3z',
};
export function PieceMark({ piece }: { piece: keyof typeof paths }) {
  return <svg className="piece-mark" viewBox="0 0 64 64" aria-hidden="true" focusable="false"><path fill="currentColor" d={paths[piece]} /></svg>;
}
