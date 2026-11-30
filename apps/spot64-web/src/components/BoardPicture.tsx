import './boardMaterials.generated.css';
import './BoardPicture.css';
import { readBoardAppearance, type PieceSet } from '../boardAppearance';

/** A still board in its wooden frame, for decoration and for the preview in Settings. It has no name and no controls. */
export function BoardPicture({ ranks, pieceSet = readBoardAppearance().pieceSet }: { ranks: string; pieceSet?: PieceSet }) {
  const rows = ranks.split('/').map(row => [...row].flatMap(code => (/\d/.test(code) ? Array<string>(Number(code)).fill('') : [code])));
  return <div className="board-picture" aria-hidden="true">
    <div className="board-picture__squares" style={{ aspectRatio: `8 / ${rows.length}`, gridTemplateRows: `repeat(${rows.length}, 1fr)`, backgroundSize: `100% ${800 / rows.length}%, 25% ${200 / rows.length}%` }}>
      {rows.flatMap((row, rank) => row.map((code, file) => code ? <img key={`${rank}${file}`} alt="" draggable={false} style={{ gridArea: `${rank + 1} / ${file + 1}` }} src={pieceImage(pieceSet, code)} /> : null))}
    </div>
  </div>;
}

/** `code` is a FEN letter: capital for White. */
export function pieceImage(set: PieceSet, code: string): string {
  return `/pieces/${set}/${code === code.toUpperCase() ? 'w' : 'b'}${code.toUpperCase()}.svg`;
}
