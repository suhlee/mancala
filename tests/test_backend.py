#!/usr/bin/env python3
"""Backend tests for the 🌐 원격 대전 room (app.py).

Run with the standard library plus Flask:

    python3 tests/test_backend.py

Every check uses Flask's test client, so nothing is listening on a port and the
database lives in a throwaway directory.
"""

import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="mancala-test-")
sys.path.insert(0, str(ROOT))

import app as backend  # noqa: E402  (needs DATA_DIR first)

PASSED = []
FAILED = []


def ok(cond, name):
    if cond:
        PASSED.append(name)
    else:
        FAILED.append(name)
        print("  FAIL  " + name)


def eq(actual, expected, name):
    if actual != expected:
        print("        expected %r, got %r" % (expected, actual))
    ok(actual == expected, name)


def hdr(user, role="member"):
    return {"X-User": user, "X-User-Role": role}


client = backend.app.test_client()


def post(path, user, body=None, role="member"):
    return client.post(path, headers=hdr(user, role), json=body or {})


def get(path, user, role="member"):
    return client.get(path, headers=hdr(user, role))


# ---------------------------------------------------------------- load
print("# /api/load")
first = get("/api/load", "alice")
second = get("/api/load", "bob")
eq(first.status_code, 200, "load answers 200")
body = first.get_json()
ok(body.get("supports_remote") is True, "load advertises remote play")
eq(body, second.get_json(), "load answers the same thing to everyone (the page must not keep reloading)")

# ---------------------------------------------------------------- no user
print("# a caller with no X-User")
eq(client.get("/api/room").status_code, 401, "a request without X-User is refused")

# ---------------------------------------------------------------- joining
print("# joining")
a = post("/api/room/join", "alice", {"name": "아빠"}, role="owner")
eq(a.status_code, 200, "the first player joins")
ja = a.get_json()
eq(ja["you"]["seat"], 0, "the first player takes seat 0")
eq(ja["seats"][0]["name"], "아빠", "their name is kept")
eq(ja["partner_here"], False, "the room knows nobody else is here yet")
eq(ja["waiting"], True, "the first player is waiting for a partner")
eq(ja["your_turn"], True, "seat 0 starts")
eq(len(ja["state"]["pits"]), 12, "the board is handed out with the room")
eq(ja["state"]["pits"], [4] * 12, "a fresh room has four seeds in every pit")

b = post("/api/room/join", "bob")
jb = b.get_json()
eq(jb["you"]["seat"], 1, "the second player takes seat 1")
eq(jb["seats"][1]["name"], "플레이어 2", "a player who gives no name gets one")
eq(jb["partner_here"], True, "both players are in the room")
eq(jb["your_turn"], False, "seat 1 waits for seat 0")

c = post("/api/room/join", "carol", {"name": "친구"})
eq(c.status_code, 409, "a third person cannot take a seat")
eq(c.get_json()["code"], "room_full", "and is told the room is full")

again = post("/api/room/join", "bob", {"name": "승민"}).get_json()
eq(again["you"]["seat"], 1, "joining again keeps the same seat")
eq(again["seats"][1]["name"], "승민", "and may rename the seat")

# ---------------------------------------------------------------- moving
print("# moving")
move = post("/api/room/move", "alice", {"pit": 0})
eq(move.status_code, 200, "the player to move can sow")
jm = move.get_json()
eq(jm["state"]["pits"][0], 0, "the chosen pit is emptied")
eq(jm["state"]["pits"][1:5], [5, 5, 5, 5], "the seeds went to the next pits")
eq(jm["event_seq"], 1, "the room counts the event")
eq(jm["last_move"]["seat"], 0, "the move is attributed to seat 0")
eq(jm["last_event"], "move", "the room says what happened")
eq(jm["state"]["turn"], 1, "the turn passed to seat 1")

early = post("/api/room/move", "alice", {"pit": 1})
eq(early.status_code, 409, "the same player cannot move twice")
eq(early.get_json()["code"], "not_your_turn", "and is told why")

wrong = post("/api/room/move", "bob", {"pit": 3})
eq(wrong.status_code, 409, "a player cannot touch the other side")
eq(wrong.get_json()["code"], "bad_move", "the server refuses that pit")

silly = post("/api/room/move", "bob", {"pit": 99})
eq(silly.status_code, 400, "a pit that does not exist is a bad request")

bob_move = post("/api/room/move", "bob", {"pit": 6}).get_json()
eq(bob_move["state"]["pits"][6], 0, "seat 1 sows from their own row")
eq(bob_move["event_seq"], 2, "the counter advances again")
eq(bob_move["state"]["turn"], 0, "back to seat 0")

# ---------------------------------------------------------------- a whole game
print("# a game to the end")
start = post("/api/room/new", "alice")
eq(start.get_json()["state"]["pits"], [4] * 12, "a new deal starts from the opening position")
seq_before = start.get_json()["event_seq"]
eq(start.get_json()["last_event"], "new", "the room says a new game began")

state = start.get_json()["state"]
players = {0: "alice", 1: "bob"}
plies = 0
while not state["over"] and plies < 200:
    seat = state["turn"]
    base = seat * 6
    pits = [base + k for k in range(6) if state["pits"][base + k] > 0]
    resp = post("/api/room/move", players[seat], {"pit": pits[0]})
    ok(resp.status_code == 200, "move %d by seat %d is accepted" % (plies + 1, seat))
    state = resp.get_json()["state"]
    plies += 1

ok(state["over"], "the game finishes")
eq(sum(state["stores"]), 48, "every seed ends up in a store")
ok(state["winner"] in (0, 1, "tie"), "the winner is one of the players or a tie")
eq(sum(state["pits"]), 0, "no seed is left in a pit")

finished = post("/api/room/move", "alice", {"pit": 0})
eq(finished.status_code, 409, "no move is accepted after the game ended")
eq(finished.get_json()["code"], "game_over", "and the room says the game is over")

# ---------------------------------------------------------------- seats again
print("# leaving a seat")
left = post("/api/room/leave", "bob").get_json()
eq([s["seat"] for s in left["seats"]], [0], "a player can give up their seat")
joined = post("/api/room/join", "carol", {"name": "친구"}).get_json()
eq(joined["you"]["seat"], 1, "someone else can take the free seat")

# ---------------------------------------------------------------- summary
print()
print("✓ %d passed, %d failed" % (len(PASSED), len(FAILED)))
if FAILED:
    print("failed checks:")
    for name in FAILED:
        print(" - " + name)
sys.exit(1 if FAILED else 0)
