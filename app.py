"""만칼라 backend — a shared room for 🌐 원격 대전 (remote two-player).

The page plays the local modes (2인 마주보기 / 같은 방향, 1인 vs 피클 AI) entirely
on the phone. Remote mode keeps one board here so both phones see the same
position: each person joins, gets a seat (0 or 1), and only the person whose turn
it is may move. The rules below are the same Kalah 6x2 rules the page runs, so
the server can always answer for the board it hands out.

Everything that has to last lives in SQLite under DATA_DIR, because this process
is started fresh for every request.
"""

import json
import os
import sqlite3
import time
from contextlib import contextmanager

from flask import Flask, jsonify, request

app = Flask(__name__)

DATA_DIR = os.environ.get("DATA_DIR", ".")
DB_NAME = "mancala.sqlite3"

# ---------------------------------------------------------------- the rules
PITS_PER_SIDE = 6
PIT_COUNT = 12
SLOT_COUNT = PIT_COUNT + 2          # 12 pits + 2 stores around the ring
STORE_SLOT = (6, 13)                # slot of each player's store
SEEDS_PER_PIT = 4                   # 48 seeds in total
MAX_NAME = 16


def new_state():
    return {
        "pits": [SEEDS_PER_PIT] * PIT_COUNT,
        "stores": [0, 0],
        "turn": 0,
        "over": False,
        "winner": None,
        "plies": 0,
    }


def slot_of_pit(i):
    return i if i < PITS_PER_SIDE else i + 1


def pit_of_slot(j):
    return j if j < PITS_PER_SIDE else j - 1


def owner_of(i):
    return 0 if i < PITS_PER_SIDE else 1


def opposite(i):
    return PIT_COUNT - 1 - i


def side_total(state, p):
    base = p * PITS_PER_SIDE
    return sum(state["pits"][base:base + PITS_PER_SIDE])


def legal_moves(state):
    if state["over"]:
        return []
    base = state["turn"] * PITS_PER_SIDE
    return [base + k for k in range(PITS_PER_SIDE) if state["pits"][base + k] > 0]


def step(state, move):
    """Sow `move` and return {state, steps, bonus, capture, over, winner}."""
    if state["over"]:
        raise ValueError("판이 이미 끝났어요")
    if not (0 <= move < PIT_COUNT):
        raise ValueError("그런 칸은 없어요")
    p = state["turn"]
    if owner_of(move) != p:
        raise ValueError("내 쪽 칸이 아니에요")
    if state["pits"][move] <= 0:
        raise ValueError("빈 칸이에요")

    s = {
        "pits": list(state["pits"]),
        "stores": list(state["stores"]),
        "turn": p,
        "over": False,
        "winner": None,
        "plies": state["plies"],
    }
    opp = 1 - p
    own_store = STORE_SLOT[p]
    opp_store = STORE_SLOT[opp]

    seeds = s["pits"][move]
    s["pits"][move] = 0

    j = slot_of_pit(move)
    steps = []
    for _ in range(seeds):
        j = (j + 1) % SLOT_COUNT
        if j == opp_store:              # the opponent's store is skipped
            j = (j + 1) % SLOT_COUNT
        if j == own_store:
            s["stores"][p] += 1
        else:
            s["pits"][pit_of_slot(j)] += 1
        steps.append(j)

    last = steps[-1]
    bonus = False
    capture = None
    if last == own_store:
        bonus = True
    else:
        lp = pit_of_slot(last)
        if owner_of(lp) == p and s["pits"][lp] == 1:
            op = opposite(lp)
            if s["pits"][op] > 0:
                got = 1 + s["pits"][op]
                s["stores"][p] += got
                s["pits"][lp] = 0
                s["pits"][op] = 0
                capture = {"pit": lp, "opposite": op, "count": got}

    if not bonus:
        s["turn"] = opp
    s["plies"] += 1

    empty0 = side_total(s, 0) == 0
    empty1 = side_total(s, 1) == 0
    if empty0 or empty1:
        if empty0 and not empty1:
            _sweep(s, 1)
        elif empty1 and not empty0:
            _sweep(s, 0)
        s["over"] = True
        if s["stores"][0] > s["stores"][1]:
            s["winner"] = 0
        elif s["stores"][1] > s["stores"][0]:
            s["winner"] = 1
        else:
            s["winner"] = "tie"

    return {"state": s, "steps": steps, "bonus": bonus, "capture": capture,
            "over": s["over"], "winner": s["winner"]}


def _sweep(s, p):
    base = p * PITS_PER_SIDE
    for k in range(PITS_PER_SIDE):
        s["stores"][p] += s["pits"][base + k]
        s["pits"][base + k] = 0


# ---------------------------------------------------------------- storage
class ApiError(Exception):
    def __init__(self, code, message, status=409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def connect():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(os.path.join(DATA_DIR, DB_NAME), timeout=8, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=8000")
    return conn


def prepare(conn):
    conn.execute(
        """CREATE TABLE IF NOT EXISTS seats (
               user      TEXT PRIMARY KEY,
               seat      INTEGER NOT NULL UNIQUE,
               name      TEXT NOT NULL,
               role      TEXT,
               joined_at REAL NOT NULL,
               seen_at   REAL NOT NULL)"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS room (
               id         INTEGER PRIMARY KEY CHECK (id = 1),
               pits       TEXT NOT NULL,
               stores     TEXT NOT NULL,
               turn       INTEGER NOT NULL,
               over       INTEGER NOT NULL,
               winner     TEXT,
               plies      INTEGER NOT NULL,
               event_seq  INTEGER NOT NULL,
               last_event TEXT,
               last_move  TEXT,
               updated_at REAL NOT NULL)"""
    )


@contextmanager
def transaction(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise


def ensure_room(conn):
    row = conn.execute("SELECT * FROM room WHERE id = 1").fetchone()
    if row is not None:
        return row
    st = new_state()
    conn.execute(
        "INSERT INTO room (id, pits, stores, turn, over, winner, plies, event_seq,"
        " last_event, last_move, updated_at) VALUES (1, ?, ?, ?, 0, NULL, 0, 0, 'new', NULL, ?)",
        (json.dumps(st["pits"]), json.dumps(st["stores"]), 0, time.time()),
    )
    return conn.execute("SELECT * FROM room WHERE id = 1").fetchone()


def state_of(row):
    return {
        "pits": json.loads(row["pits"]),
        "stores": json.loads(row["stores"]),
        "turn": row["turn"],
        "over": bool(row["over"]),
        "winner": _winner(row["winner"]),
        "plies": row["plies"],
    }


def _winner(raw):
    if raw is None or raw == "":
        return None
    if raw == "tie":
        return "tie"
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def clean_name(raw):
    if not isinstance(raw, str):
        return None
    name = " ".join(raw.split())[:MAX_NAME]
    return name or None


def seat_of(conn, user):
    row = conn.execute("SELECT seat FROM seats WHERE user = ?", (user,)).fetchone()
    return None if row is None else int(row["seat"])


def payload(conn, user):
    row = ensure_room(conn)
    seats = [
        {"seat": int(r["seat"]), "name": r["name"]}
        for r in conn.execute("SELECT seat, name FROM seats ORDER BY seat")
    ]
    mine = seat_of(conn, user)
    state = state_of(row)
    last_move = json.loads(row["last_move"]) if row["last_move"] else None
    names = {s["seat"]: s["name"] for s in seats}
    return {
        "ok": True,
        "you": {"seat": mine, "name": names.get(mine, "")} if mine is not None else None,
        "seats": seats,
        "partner_here": len(seats) > 1,
        "waiting": mine is not None and len(seats) < 2,
        "state": state,
        "event_seq": int(row["event_seq"]),
        "last_event": row["last_event"],
        "last_move": last_move,
        "your_turn": mine is not None and not state["over"] and state["turn"] == mine,
        "updated_at": row["updated_at"],
    }


def caller():
    user = (request.headers.get("X-User") or "").strip()
    role = (request.headers.get("X-User-Role") or "member").strip()
    return user, role


def write_room(conn, state, event, last_move=None):
    conn.execute(
        "UPDATE room SET pits=?, stores=?, turn=?, over=?, winner=?, plies=?,"
        " event_seq=event_seq+1, last_event=?, last_move=?, updated_at=? WHERE id=1",
        (
            json.dumps(state["pits"]),
            json.dumps(state["stores"]),
            state["turn"],
            1 if state["over"] else 0,
            state["winner"] if isinstance(state["winner"], str) else (
                None if state["winner"] is None else str(state["winner"])),
            state["plies"],
            event,
            json.dumps(last_move) if last_move else None,
            time.time(),
        ),
    )


def run_write(user, action):
    """Open the database, run `action(conn)` inside one write transaction."""
    conn = connect()
    try:
        prepare(conn)
        try:
            with transaction(conn):
                ensure_room(conn)
                action(conn)
        except ApiError as err:
            return jsonify(ok=False, code=err.code, message=err.message), err.status
        return jsonify(payload(conn, user))
    finally:
        conn.close()


# ---------------------------------------------------------------- routes
@app.get("/api/load")
def api_load():
    """Handed to every opening of the page, so it stays the same between runs."""
    return jsonify(
        ok=True,
        supports_remote=True,
        board="kalah-6x2",
        seats=2,
        rules="Kalah 6 pits each, 4 seeds per pit, counter-clockwise",
        version=1,
    )


@app.get("/api/room")
def api_room():
    user, _role = caller()
    if not user:
        return jsonify(ok=False, code="no_user", message="사용자를 확인할 수 없어요."), 401
    conn = connect()
    try:
        prepare(conn)
        with transaction(conn):
            ensure_room(conn)
            conn.execute("UPDATE seats SET seen_at = ? WHERE user = ?", (time.time(), user))
        return jsonify(payload(conn, user))
    finally:
        conn.close()


@app.post("/api/room/join")
def api_join():
    user, role = caller()
    if not user:
        return jsonify(ok=False, code="no_user", message="사용자를 확인할 수 없어요."), 401
    body = request.get_json(silent=True) or {}
    name = clean_name(body.get("name"))

    def action(conn):
        row = conn.execute("SELECT * FROM seats WHERE user = ?", (user,)).fetchone()
        if row is not None:
            if name:
                conn.execute("UPDATE seats SET name = ?, seen_at = ? WHERE user = ?",
                             (name, time.time(), user))
            else:
                conn.execute("UPDATE seats SET seen_at = ? WHERE user = ?", (time.time(), user))
            return
        taken = {int(r["seat"]) for r in conn.execute("SELECT seat FROM seats")}
        free = [s for s in (0, 1) if s not in taken]
        if not free:
            raise ApiError("room_full", "이 방은 이미 두 명이 함께 쓰고 있어요.")
        seat = free[0]
        conn.execute(
            "INSERT INTO seats (user, seat, name, role, joined_at, seen_at) VALUES (?,?,?,?,?,?)",
            (user, seat, name or "플레이어 %d" % (seat + 1), role, time.time(), time.time()),
        )

    return run_write(user, action)


@app.post("/api/room/new")
def api_new():
    user, _role = caller()
    if not user:
        return jsonify(ok=False, code="no_user"), 401

    def action(conn):
        if seat_of(conn, user) is None:
            raise ApiError("not_seated", "원격 대전에 참가한 뒤에 시작할 수 있어요.")
        write_room(conn, new_state(), "new", None)

    return run_write(user, action)


@app.post("/api/room/move")
def api_move():
    user, _role = caller()
    if not user:
        return jsonify(ok=False, code="no_user"), 401
    body = request.get_json(silent=True) or {}
    pit = body.get("pit")
    if isinstance(pit, bool) or not isinstance(pit, int) or not (0 <= pit < PIT_COUNT):
        return jsonify(ok=False, code="bad_pit", message="그 칸은 고를 수 없어요."), 400

    def action(conn):
        seat = seat_of(conn, user)
        if seat is None:
            raise ApiError("not_seated", "원격 대전에 참가한 뒤에 둘 수 있어요.")
        st = state_of(ensure_room(conn))
        if st["over"]:
            raise ApiError("game_over", "판이 이미 끝났어요.")
        if st["turn"] != seat:
            raise ApiError("not_your_turn", "아직 내 차례가 아니에요.")
        try:
            result = step(st, pit)
        except ValueError as exc:
            raise ApiError("bad_move", str(exc))
        last_move = {
            "seat": seat,
            "pit": pit,
            "bonus": result["bonus"],
            "capture": result["capture"],
            "over": result["over"],
            "winner": result["state"]["winner"],
        }
        write_room(conn, result["state"], "move", last_move)

    return run_write(user, action)


@app.post("/api/room/leave")
def api_leave():
    """Give up the seat, so the other person can invite someone else."""
    user, _role = caller()
    if not user:
        return jsonify(ok=False, code="no_user"), 401

    def action(conn):
        conn.execute("DELETE FROM seats WHERE user = ?", (user,))

    return run_write(user, action)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000, debug=True)
