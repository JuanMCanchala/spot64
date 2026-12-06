# Weak squares in reviewed group 25

Stockfish’s best line shows a piece using a square that pawns cannot guard in **9 of 40** sampled game families (22.5%). In six lines the piece gives check. In three it newly attacks a rook. The other 31 lines produced no qualifying example. The nine matches establish a use for one square in each line. They do not establish a lasting weakness across several squares of that colour, or that the weak square explains the starting evaluation.

Of the nine matching lines, one book note gives the same checking move and continuation (43181). None explicitly gives the lack of a pawn guard as the reason. The cases below retain the note on its own move, including when that move led *into* the starting position.

## How the 40 families were chosen

1. Use the original 56-group assignments. Of 477 group 25 positions, 94 are in the validation or test partition. These partition names come from the game split. The original 56-group fit itself used all partitions.
2. Read all 168 positions in the human review packet, three from each group. Collect every game with a note immediately before or after each reviewed position. The game split maps those games to 138 distinct families. Excluding these families removes 45 of the 94 candidate positions.
3. Require each candidate’s attached games to resolve to one family and the same partition as the assignment. All 94 resolved. Take the lowest registry position ID in each remaining family. This removes nine later positions, leaving 21 validation and 19 test families. Select before reading the lines, explanations or book comments.
4. For duplicate game entries within a family, use the lowest attached game ID. Prefer a note on a move from the sampled position, then the earliest note ID. Otherwise use the note on the move into it. Check the FEN and White-relative score against the fit and replay the entire recorded line in algebraic notation.

The selection reproduced the draft’s 40 IDs, lines, scores, associated notes and nine matches. Four of 21 validation families and five of 19 test families matched. This measures the frequency of this check in the selected group. The sample does not measure how specific the idea is to group 25.

## What counts

Replay the stored single best Stockfish 11 line. In its first 12 half-moves, look for the first entry into the opponent’s half by a knight, bishop, rook or queen belonging to the side favoured by at least half a pawn. After the entry, no enemy pawn may guard that square or be able to guard it by advancing straight ahead on its current file. Even a blocked pawn counts as potential cover if it is on the right file far enough back. Exclude a piece that the opponent can legally capture on the next move.

The entering piece must itself check the king or newly attack a more valuable rook or queen. The attack test skips pieces pinned to their king. An attack on a rook is evidence of pressure. A claim that the rook is won would need the subsequent moves. For another game, follow the piece to its entry square, look for enemy pawns on the neighbouring files, then see what the piece actually attacks.

For a fresh position, pass the results of the [Stockfish 11 assessment](https://github.com/spot64-chess/spot64/issues/187) directly to `find_weak_square(board.fen(), result.line, result.group, result.score_cp_white)`. The returned `line` contains the moves from the starting board through the entry, and `explanation()` describes the position at that entry. The function returns `None` when it has no supported example.

## Reproduce the evaluation

From the repository root, with the annotated chess dataset available locally, run

```sh
uv run python -m benchmarks.factor_calibration.evaluate_weak_squares \
  /mnt/ironwolf/datasets/chess/classic-chess-annotated > /tmp/group-25.json
diff -u benchmarks/factor_calibration/weak-square-cases.json /tmp/group-25.json
uv run pytest -q tests/unit/test_weak_squares.py
```

The [40 recorded cases](weak-square-cases.json) include the family and registry IDs, partition, FEN, side to move, White-relative centipawn score, whole line in UCI and SAN, entry ply, explanation, source book and attached note. A null entry ply means the rule found no qualifying move. The regression test replays them without the research dataset or an engine installation.

## The nine matching lines

### 22327 · Williams, Elijah – Wyvill, Marmaduke

Black to move · Stockfish 11, depth 12 · **-1.50** pawns from White’s side

FEN `b2r1r1k/pq5p/1pn1p1p1/2p1PpP1/2P2Pn1/P1BP1NP1/3QB3/3RR1K1 b - - 1 28`

Best line `28...Nd4 29. Bxd4 Rxd4 30. Qc3 Rfd8 31. Qa1 R4d7 32. a4 Ne3 33. Rb1 Qc6 34. Qb2`

| What the line shows | What the book says |
| --- | --- |
| With 32...Ne3, Black’s knight moves from g4 to the dark square e3 and attacks the rook on d1. After that move, no white pawn guards e3, and none can reach a square that guards it just by moving straight ahead. | On **Kg8**, the move **from** this position. “Part of a profound and beautiful combination, which never could be perfected while the K. stood at his R's sq.” [Howard Staunton, The Chess Tournament (1852)](https://archive.org/details/bub_gb__SUCAAAAYAAJ) |

Different idea. Staunton explains why Black moved the king. In the engine line the knight later attacks the rook, which moves to b1.

### 24307 · Staunton, Howard – Cochrane, John

White to move · Stockfish 11, depth 12 · **-2.10** pawns from White’s side

FEN `r5k1/pp4pb/3p1r1p/2p2q1P/3n1N2/3P2Q1/P2B1RP1/5RK1 w - - 1 28`

Best line `28. Qh4 Qg5 29. Qxg5 hxg5 30. Nh3 Rh6 31. Bxg5 Re6 32. Bd2 Bxd3 33. Nf4 Bxf1 34. Nxe6 Nxe6 35. Kxf1`

| What the line shows | What the book says |
| --- | --- |
| With 32...Bxd3, Black’s bishop moves from h7 to the light square d3 and attacks the rook on f1. After that move, no white pawn guards d3, and none can reach a square that guards it just by moving straight ahead. | On **Be3**, the move **from** this position. “If Kt. to Kt.’s 6th, White replies with Kt. to K’s 7th (ch.), and wins at least, a Piece.” [Howard Staunton, The Chess-Player’s Companion (1849)](https://archive.org/details/chessplayerscom02staugoog) |

Different line. The note gives a reply to a knight move. In the engine line the bishop takes the rook on f1 one move after attacking it.

### 25260 · Horwitz, Bernhard – Staunton, Howard

White to move · Stockfish 11, depth 12 · **+1.19** pawns from White’s side

FEN `r4rk1/pp1b1ppp/1qnpp3/8/2PNP3/P2P4/1P3QPP/R3NRK1 w - - 1 18`

Best line `18. Nb5 d5 19. Qxb6 axb6 20. cxd5 exd5 21. Nc7 Ra5 22. Nxd5 Be6 23. Nc7 Rd8 24. Nxe6 fxe6`

| What the line shows | What the book says |
| --- | --- |
| With 21. Nc7, White’s knight moves from b5 to the dark square c7 and attacks the rook on a8. After that move, no black pawn guards c7, and none can reach a square that guards it just by moving straight ahead. | On **Nb5**, the move **from** this position. “Very cleverly played, as it wins a Pawn at the least.” [Howard Staunton, The Chess-Player’s Companion (1849)](https://archive.org/details/chessplayerscom02staugoog) |

Outcome only. The book praises the same first move, Nb5, for winning at least a pawn. The engine shows how the knight later attacks the rook on a8 and makes it move.

### 31208 · J. H. Blackburne – T. B. Wilson

Black to move · Stockfish 11, depth 12 · **+3.46** pawns from White’s side

FEN `r2q2kr/p3b1pp/1p3p2/1B2Q3/3p2b1/2N1B3/PPP3PP/3R1RK1 b - - 0 19`

Best line `19...Bxd1 20. Qe6+ Kf8 21. Rxd1 Bc5 22. Bf2 a6 23. Bc4 Qe8 24. Qxe8+ Rxe8 25. Bxd4 Bxd4+ 26. Rxd4 b5 27. Bb3 h6 28. Rd7 Re1+ 29. Kf2`

| What the line shows | What the book says |
| --- | --- |
| With 20. Qe6+, White’s queen moves from e5 to the light square e6 and checks the king on g8. After that move, no black pawn guards e6, and none can reach a square that guards it just by moving straight ahead. | On **Qxe5**, the move **into** this position. “The Manchester Evening News thus described the effect of this stroke: "The onlookers who had been watching the game entirely from Mr. Wilson's point of view, and evidently thought the blindfold player was getting the worst of it, were quite startled by this little bit of Morphy".” [J. H. Blackburne, Mr. Blackburne’s Games at Chess (1899)](https://dokumen.pub/blackburnes-chess-games-9780486238579-0486238571.html) |

Too little to judge. The note records the spectators’ surprise at White’s previous capture. The check comes after Black’s bishop takes the rook on d1.

### 31226 · J. H. Blackburne – F. O. Egger

Black to move · Stockfish 11, depth 12 · **+2.63** pawns from White’s side

FEN `r1b1kb1r/ppp1qppp/3p1n2/4N1B1/2B1P3/1QN5/PP3PPP/R3K2R b KQkq - 0 9`

Best line `9...Qxe5 10. Bxf7+ Kd8 11. Bh4 c6 12. O-O Kc7 13. Bg3`

| What the line shows | What the book says |
| --- | --- |
| With 10. Bxf7+, White’s bishop moves from c4 to the light square f7 and checks the king on e8. After that move, no black pawn guards f7, and none can reach a square that guards it just by moving straight ahead. | On **Qxe5**, the move **from** this position. “Black must lose a Pawn whatever he does.” [J. H. Blackburne, Mr. Blackburne’s Games at Chess (1899)](https://dokumen.pub/blackburnes-chess-games-9780486238579-0486238571.html) |

Outcome only. The note predicts a pawn loss. The bishop does take a pawn on f7 with check, but the author gives no pawn-guard explanation.

### 31764 · J. H. Blackburne – Mr. Lowe

Black to move · Stockfish 11, depth 12 · **+2.37** pawns from White’s side

FEN `r1q1k2r/pp1n1ppp/2p1n3/8/Q7/B1N1R3/P4PPP/3R2K1 b kq - 2 20`

Best line `20...Qc7 21. Qh4 c5 22. Nb5 Qd8 23. Nd6+ Kf8 24. Qxd8+ Rxd8 25. Nxb7 Ke7 26. Bb2 Nf6 27. Nxd8`

| What the line shows | What the book says |
| --- | --- |
| With 23. Nd6+, White’s knight moves from b5 to the dark square d6 and checks the king on e8. After that move, no black pawn guards d6, and none can reach a square that guards it just by moving straight ahead. | On **b6**, the move **from** this position. “This, of course, is lost time, but it is difficult to suggest a good move for him. P - QR 4 followed by P - QKt 4 might have been tried.” [J. H. Blackburne, Mr. Blackburne’s Games at Chess (1899)](https://dokumen.pub/blackburnes-chess-games-9780486238579-0486238571.html) |

Different line. The author discusses Black’s b6 and suggests a different pawn plan. The knight check occurs after Stockfish’s Qc7 instead.

### 34136 · NN – NN

White to move · Stockfish 11, depth 12 · **+1.94** pawns from White’s side

FEN `rnbq1k1r/ppp4p/3n1p2/2bpp1PQ/8/3P3N/PPP2P1P/RNB1KB1R w KQ - 0 10`

Best line `10. Nc3 c6 11. gxf6 Qxf6 12. Bg5 Qf7 13. Bh6+ Ke7 14. Qxe5+ Qe6 15. Qxe6+ Bxe6 16. Nf4 Bb4 17. Nxe6 Kxe6`

| What the line shows | What the book says |
| --- | --- |
| With 13. Bh6+, White’s bishop moves from g5 to the dark square h6 and checks the king on f8. After that move, no black pawn guards h6, and none can reach a square that guards it just by moving straight ahead. | On **gxf6**, the move **into** this position. “If the Black, at his ninth move, instead of taking the doubled pawn, had advanced his king's knight's pawn one square, the White should retire immediately his queen to king's second square, certain of maintaining the given pawn. I say to king's second square, for if the White queen had checked at adversary's king's rook's third square, the Black, by moving his king to its own square, would have forced the queen to move to rook's fourth square to prevent losing her. The losing of the queen is given by Salvio, in the Twentieth Chapter of his Fourth Book in a far more brilliant manner than that given above.” [John Cochrane, A Treatise on the Game of Chess (1822)](https://archive.org/download/atreatiseongame00riogoog/atreatiseongame00riogoog.pdf) |

Different line. The book examines an alternative to Black’s pawn capture. Its hypothetical queen check on h6 is a different move from the bishop check in the engine line.

### 35092 · Capablanca, Jose Raul – Schroeder, Alfred

White to move · Stockfish 11, depth 12 · **+1.58** pawns from White’s side

FEN `r3r1k1/5pp1/p3p2p/q1b3N1/Pp2Q3/1P2P3/5PPP/2R1K2R w K - 0 20`

Best line `20. Qh7+ Kf8 21. Ne4 Bb6 22. Qh8+ Ke7 23. Qxg7 Qf5 24. Nd6 Kxd6 25. Qg3+ Ke7 26. Qh4+ Kd6 27. O-O Ke5 28. Qxb4`

| What the line shows | What the book says |
| --- | --- |
| With 20. Qh7+, White’s queen moves from e4 to the light square h7 and checks the king on g8. After that move, no black pawn guards h7, and none can reach a square that guards it just by moving straight ahead. | On **h6**, the move **into** this position. “P — Kt 3 was much better. White would then have played Q — B 3!” [José Raúl Capablanca, My Chess Career (1920)](https://en.wikisource.org/wiki/My_Chess_Career) |

Different line. Capablanca recommends a different pawn move on the preceding turn and gives White’s queen reply. He does not describe the queen’s entry on h7 in the position shown.

### 43181 · Lipschuetz, Salomon – Weiss, Miksa

Black to move · Stockfish 11, depth 12 · **-2.04** pawns from White’s side

FEN `rnb1k2r/pp3ppp/8/3pP3/1b1P3q/8/P1P1KQPP/R1B2BNR b kq - 4 10`

Best line `10...Qe4+ 11. Kd1 Bc3 12. Bd3 Qg4+ 13. Be2 Qxd4+ 14. Qxd4 Bxd4 15. Rb1 Bb6 16. Kd2 O-O 17. Bb2 Rd8 18. Nf3 Nc6 19. h3 Be6 20. Bd3 Rac8`

| What the line shows | What the book says |
| --- | --- |
| With 10...Qe4+, Black’s queen moves from h4 to the light square e4 and checks the king on e2. After that move, no white pawn guards e4, and none can reach a square that guards it just by moving straight ahead. | On **Qxf2+**, the move **from** this position. “White was nicely caught to lose two Pawns anyhow, and in such a position Black need not have hurried to exchange Queens, and might have well proceeded with 10...Q—K5 ch.; 11 K—Q sq. (or 11 B—K3, 11 Q x BP ch.; 12 K—B3, 12 Q—K5 ch.; 13 K—K2, 13 Kt—B3, with a fine attack), 11...B—B6; 12 K—Kt sq., 12 B x P, with a much more easily won game than he obtained in actual play.” [William Steinitz, The Book of the Sixth American Chess Congress (1891)](https://archive.org/details/booksixthameric00steigoog) |

Partial agreement. Steinitz gives the same queen check on e4 as an alternative to exchanging queens and continues with Kd1 and Bc3, as Stockfish does. He describes the attack without attributing it to the pawn guard.

## Three of the 31 lines without a match

### 3981 · Alekhine, Alexander – Vajda, Arpad

White to move · Stockfish 11, depth 12 · **+1.46** pawns from White’s side

FEN `r1r2nk1/3q2p1/1p2pp1p/pb1p4/3P1N2/Q1R1P1NP/PP3PP1/2R3K1 w - - 0 23`

Best line `23. Rxc8 Rxc8 24. Rxc8 Qxc8 25. Qd6 Bd7 26. Qxb6 Qc1+ 27. Nf1 Qa1`

| What the line shows | What the book says |
| --- | --- |
| The rooks enter c8, but Black takes each one immediately. The exchanges on c8 do not give White a piece that can stay there on the next turn. | On **a5**, the move **into** this position. “It is curious that this plausible move leads to the inevitable loss of the game. 22. ....P—K 4 would also be bad, because of 23. Kt×P!, etc. On the other hand, 22. ....R×R; 23. Q×R, B—R 3!, or 23. R×R, P—K 4, would have yielded Black a satisfactory defence, temporarily at least.” [Alexander Alekhine, My Best Games of Chess 1908–1923 (1927)](https://archive.org/details/mybestgamesofche0000alex_f6z2) |

Different decision. Alekhine gives alternatives to the previous pawn move.

### 7349 · Zukertort, Johannes Hermann – Blackburne, Joseph Henry

White to move · Stockfish 11, depth 12 · **+1.46** pawns from White’s side

FEN `2r3k1/pbr1q2p/1p2pnp1/3p4/3P1P2/1P1BR3/PB1Q2PP/5RK1 w - - 0 23`

Best line `23. f5 Ne4 24. Bxe4 dxe4 25. f6 Qf7 26. Rc3 Rxc3 27. Bxc3 a5 28. Rf2`

| What the line shows | What the book says |
| --- | --- |
| White pushes the f-pawn twice. The pawn’s advance is visible in the line, but it supplies no qualifying entry by a knight, bishop, rook or queen. | On **f5**, the move **from** this position. “The commencement of a very great and admirable combination. (Steinitz.)” [Emanuel Lasker, Manual of Chess (1927)](https://archive.org/details/bwb_S0-CIH-670) |

Same first move. The book calls it a combination without identifying a weak square.

### 30660 · J. H. Blackburne – Mr. Chamier

Black to move · Stockfish 11, depth 12 · **+2.09** pawns from White’s side

FEN `r4rk1/pp1nbqpp/2p1bn2/3p2B1/3P3Q/2NBNR2/PPP3PP/5RK1 b - - 3 16`

Best line `16...h6 17. Bxh6 Qh5 18. Qxh5 Nxh5 19. Bf5 Bxf5 20. Nxf5 Rf7 21. Bc1 Ndf6 22. Re1 Re8 23. Bg5 Bf8 24. Rxe8 Nxe8`

| What the line shows | What the book says |
| --- | --- |
| White’s bishop takes on h6, but from there it neither gives check nor newly attacks a heavier piece. The recorded line goes on to exchange queens. | On **g6**, the move **from** this position. “Weakening, but he could do no better.” [J. H. Blackburne, Mr. Blackburne’s Games at Chess (1899)](https://dokumen.pub/blackburnes-chess-games-9780486238579-0486238571.html) |

Too little to judge. The book calls g6 weakening without naming a square. Stockfish starts with h6.
