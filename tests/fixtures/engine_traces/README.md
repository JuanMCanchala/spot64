# Evaluation trace fixtures

Each file is an engine's output for `uci`, `position fen <FEN>`, `eval` and
`quit`. The parsers in `src/spot64/providers/engine/trace.py` read them.
Every file is a real recording, not a hand-written copy.

Position 1 is
`r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4`;
position 2 is `2r3k1/5ppp/p3p3/1p1n4/3P4/P4N2/1P2RPPP/6K1 b - - 0 25`.
The file name ends in the position number.

## From the engine compatibility set

Recorded on 2026-11-28 from the binaries already built .

The options were not noted then. On 2026-11-28 the binaries below, with no
option set, gave each of the six files again, byte for byte.

| Files | Engine | Commit | Build | Options |
|---|---|---|---|---|
| `stockfish11-1.txt`, `-2.txt` | Stockfish 11 (classical only) | tag `sf_11` (`c3483fa`) | `make build` in `src`, 64-bit, POPCNT, no PEXT (the `x86-64-modern` settings; the exact `ARCH=` argument was not kept), gcc 15.2.0 | none |
| `fairy-stockfish14-1.txt`, `-2.txt` | Fairy-Stockfish 14, no network loaded | tag `fairy_sf_14` (`f3e6969`) | not built: the release file `fairy-stockfish_x86-64` | none |
| `rodent-v1.2-1.txt`, `-2.txt` | Rodent V 1.2, run from its own folder | tag `Rodent_v_1.2` (`b53ffaf`) | `GOAMD64=v3 go build -p 8 -ldflags="-s -w"` | none |

## Built for the trace parsers

Built and recorded on 2026-11-28 on Linux with gcc 15.2.0. The UCI options
sent before `position fen` are listed in the Options column.

| Files | Engine | Commit | Build command | Options |
|---|---|---|---|---|
| `stockfish2.1-1.txt`, `-2.txt` | Stockfish 2.1 | tag `sf_2.1` (`315c583`) | `make build ARCH=x86-64-modern COMP=gcc` in `src` | none |
| `stockfish8-1.txt`, `-2.txt` | Stockfish 8 | tag `sf_8` (`369eff4`) | `make build ARCH=x86-64-modern COMP=gcc` in `src` | none |
| `stockfish15.1-1.txt`, `-2.txt` | Stockfish 15.1 | tag `sf_15.1` (`758f9c9`) | `make build ARCH=x86-64-avx2 COMP=gcc` in `src` | `Use NNUE` false |
| `rubichess-1.txt`, `-2.txt` | RubiChess 20261103 | `263f15d` | `make build` in `src` | `Use_NNUE` false |
| `vajolet2-1.txt`, `-2.txt` | Vajolet2 3.2.0 | tag `Vajolet2_3.2` (`ab0ce1e`) | `cmake -DVAJOLET_CPU_TYPE=64NEW -DCMAKE_BUILD_TYPE=Release ..` and `make Vajolet` in `build` | none |
| `laser-1.stdout.txt`, `laser-1.stderr.txt`, and the same for 2 | Laser 1.8 beta | `6e60f3a` | `make` in `src` | none |

Laser prints the table on standard error and the UCI lines on standard
output, so each Laser position has two files. The other engines print
nothing on standard error.

## Binaries

The SHA-256 of each binary on the test machine. The counts in
[docs/engines.md](../../../docs/engines.md#cross-check-report) come from these.

| Engine | Binary SHA-256 |
|---|---|
| Stockfish 2.1 | `70feeb4a857d1821cbbdc0291ab259df51857220345f8a53342f1d6df3df4242` |
| Stockfish 8 | `69b96d34a2fd4094ac82958f447619f3b971193ab69df451a4ad32c6c82431c9` |
| Stockfish 11 | `4d3ae69a83fe356e9a20e33bbbebbec839e7f122e9048d4a182c0a21f1049474` |
| Stockfish 15.1 | `8cc39c1c5a6026c336a452a69b5fa9e3af99b42d5ae40ec0c6b24b0ed3a83b14` |
| Fairy-Stockfish 14 | `ab6b85823152e78654092dc2fbb154956a559c6ef0455d728268544390ee150f` |
| Rodent V 1.2 | `9987fb98c14ea21d8667a57f68175e9503048980af27d57f025ee9e00142e55f` |
| RubiChess 20261103 | `bb47b63605134af573338c202dfa0421a8fa233eecf85df544de1799089afc2a` |
| Vajolet2 3.2.0 | `22f96fa9fd7962ea2af7293116f2ec2075ac02bec28fdd2bd16870504d3524fa` |
| Laser 1.8 beta | `b84ea8aab57f61c55ea7c8764f7bd9c977a0f84fd8fde61724b8a750bf98f4b1` |
