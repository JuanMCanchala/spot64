"""UCI engine double that replays a recorded ``eval`` session.

FAKE_TRACE_STDOUT names a recorded standard-output transcript (``uci``, then
``position``, ``eval`` and ``quit``). On ``uci`` the double prints the
transcript up to and including ``uciok``; on ``eval`` it prints the rest.
FAKE_TRACE_STDERR, when set, names a file printed to standard error on
``eval`` (Laser prints its table there). FAKE_TRACE_HANG set: ``eval`` never
answers. FAKE_TRACE_FLOOD set to ``handshake`` (one endless line), ``stdout`` or
``stderr``: the double prints up to 8 MB there and logs ``flood done`` if all of
it was read. FAKE_TRACE_HEAVY_STDERR set: it prints 200 KB to standard error
before ``uciok``. Every command is logged to FAKE_TRACE_LOG.
"""

import os
import sys
import time

transcript = open(os.environ["FAKE_TRACE_STDOUT"], encoding="utf-8").read().splitlines(True)
cut = next(i for i, line in enumerate(transcript) if line.strip() == "uciok") + 1
flood = os.environ.get("FAKE_TRACE_FLOOD")


def print_flood(stream, text):
    for _ in range(8 * 1024 // 64):
        stream.write(text * (64 * 1024 // len(text)))
        stream.flush()
    with open(os.environ["FAKE_TRACE_LOG"], "a", encoding="utf-8") as done:
        done.write("flood done\n")


stderr_path = os.environ.get("FAKE_TRACE_STDERR")

with open(os.environ["FAKE_TRACE_LOG"], "a", encoding="utf-8") as log:
    for raw in sys.stdin:
        line = raw.strip()
        log.write(line + "\n")
        log.flush()
        if line == "uci":
            if os.environ.get("FAKE_TRACE_HEAVY_STDERR"):
                sys.stderr.write("x" * 200_000)
                sys.stderr.flush()
            if flood == "handshake":
                print_flood(sys.stdout, "x" * 64)
            sys.stdout.write("".join(transcript[:cut]))
            sys.stdout.flush()
        elif line == "eval":
            if os.environ.get("FAKE_TRACE_HANG"):
                time.sleep(60)
            if flood in ("stdout", "stderr"):
                print_flood(getattr(sys, flood), "info string noise\n")
            sys.stdout.write("".join(transcript[cut:]))
            sys.stdout.flush()
            if stderr_path:
                sys.stderr.write(open(stderr_path, encoding="utf-8").read())
                sys.stderr.flush()
        elif line == "quit":
            break
