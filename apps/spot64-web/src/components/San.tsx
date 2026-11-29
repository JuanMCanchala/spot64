import { Fragment } from 'react';
import './Figurine.css';

/** A piece icon. Its letter stays in the text, for screen readers, for copying and for the letters setting. */
export function Figurine({ letter }: { letter: string }) {
  return <span className="figurine" data-piece={letter}>{letter}</span>;
}

/** A printed move: its piece letters become figurines. */
export function San({ children }: { children: string }) {
  return <>{children.split(/([KQRBN])/).map((part, index) => index % 2 ? <Figurine key={index} letter={part} /> : part && <Fragment key={index}>{part}</Fragment>)}</>;
}
