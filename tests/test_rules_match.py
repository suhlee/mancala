#!/usr/bin/env python3
"""Check that the server's rules and the page's rules stay the same game.

Remote play has two copies of Kalah: `src/kalah.js` runs on the phone (so a move
can be animated as soon as it is tapped) and `app.py` runs on the server (so both
phones agree). If the two ever drift, a phone would animate one board and be
handed another. This test plays random games through both and compares every
position.

    python3 tests/test_rules_match.py            # needs node or `pip install quickjs`

Both engines get the same move sequence; the boards must match exactly after
every move, including whose turn it is and who won.
"""

import json
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app as backend  # noqa: E402

GAMES = 60
MAX_PLIES = 200


def play_in_python(seed):
    """Play one random game with app.py's rules; return the moves and the boards."""
    rng = random.Random(seed)
    state = backend.new_state()
    moves = []
    boards = [state]
    while not state["over"] and len(moves) < MAX_PLIES:
        legal = backend.legal_moves(state)
        if not legal:
            break
        move = rng.choice(legal)
        moves.append(move)
        state = backend.step(state, move)["state"]
        boards.append(state)
    return moves, boards


def run_js(games):
    """Replay the same sequences in the browser engine and return its boards."""
    engine = (ROOT / "src" / "kalah.js").read_text(encoding="utf-8")
    driver = """
globalThis.__OUT__ = JSON.stringify(%s.map(function (moves) {
  var s = Kalah.create();
  var boards = [{pits: s.pits.slice(), stores: s.stores.slice(), turn: s.turn, over: s.over, winner: s.winner}];
  for (var k = 0; k < moves.length; k++) {
    s = Kalah.step(s, moves[k]).state;
    boards.push({pits: s.pits.slice(), stores: s.stores.slice(), turn: s.turn, over: s.over, winner: s.winner});
  }
  return boards;
}));
""" % json.dumps([g[0] for g in games])

    script = (engine + "\n;\n" + driver
              + "\nif (typeof console !== 'undefined') console.log(globalThis.__OUT__);\n")
    node = shutil.which("node") or shutil.which("nodejs")
    if node:
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as fh:
            fh.write(script)
            path = fh.name
        try:
            out = subprocess.run([node, path], capture_output=True, text=True)
        finally:
            os.unlink(path)
        if out.returncode != 0:
            raise SystemExit("node failed:\n" + out.stderr)
        return json.loads(out.stdout.strip().splitlines()[-1])
    try:
        import quickjs  # type: ignore
    except ImportError:
        raise SystemExit("no JavaScript runtime: install node or `pip install quickjs`")
    ctx = quickjs.Context()
    ctx.eval(script)
    return json.loads(ctx.get("__OUT__"))


def normalise(board):
    return {
        "pits": list(board["pits"]),
        "stores": list(board["stores"]),
        "turn": board["turn"],
        "over": bool(board["over"]),
        "winner": board["winner"],
    }


def main():
    rng = random.Random(2024)
    games = []
    for n in range(GAMES):
        moves, boards = play_in_python(rng.randrange(1 << 30))
        games.append((moves, boards))

    js_boards = run_js(games)

    checked = 0
    mismatches = []
    for (moves, boards), js in zip(games, js_boards):
        for k, board in enumerate(boards):
            a = normalise(board)
            b = normalise(js[k])
            checked += 1
            if a != b:
                mismatches.append((moves[:k], a, b))
                break

    total_moves = sum(len(m) for m, _ in games)
    if mismatches:
        moves, a, b = mismatches[0]
        print("MISMATCH after moves %r" % (moves,))
        print("  python:", a)
        print("  js    :", b)
        print("%d of %d positions differ" % (len(mismatches), checked))
        return 1

    print("✓ both engines agree on %d positions from %d random games (%d moves)"
          % (checked, GAMES, total_moves))
    return 0


if __name__ == "__main__":
    sys.exit(main())
