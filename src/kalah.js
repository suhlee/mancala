/* == KALAH_ENGINE_START == */
/**
 * Kalah / Mancala (6 x 2) rules engine.
 *
 * Pure data in, pure data out: nothing here touches the DOM, so the same code
 * runs in the page, in tests and in any other JS host.
 *
 * Board layout — pit index i (0..11) and slot j (0..13) around the ring:
 *
 *        j:  12  11  10   9   8   7          <- top row, sowed right to left
 *            [11][10] [9] [8] [7] [6]  store1 (j=13, top-left / their own store)
 *   store0   [ 5][ 4] [3] [2] [1] [0]        <- bottom row, sowed left to right
 *   (j=6, right end)
 *
 * Pit i belongs to player 0 for i<=5 and to player 1 for i>=6, and the pit
 * opposite pit i is always (11 - i).
 */
const Kalah = (function () {
  'use strict';

  const PITS_PER_SIDE = 6;
  const PIT_COUNT = 12;
  const SLOT_COUNT = PIT_COUNT + 2;      // 12 pits + 2 stores
  const STORE_SLOT = [6, 13];            // slot index of each player's store
  const SEEDS_PER_PIT = 4;               // 48 seeds in total

  /** slot index on the ring for pit i */
  function slotOfPit(i) { return i < PITS_PER_SIDE ? i : i + 1; }
  /** pit index for a pit slot (never call with a store slot) */
  function pitOfSlot(j) { return j < PITS_PER_SIDE ? j : j - 1; }
  /** which player owns pit i */
  function ownerOf(i) { return i < PITS_PER_SIDE ? 0 : 1; }
  /** the pit facing pit i */
  function opposite(i) { return PIT_COUNT - 1 - i; }

  function create(opts) {
    const seeds = (opts && opts.seedsPerPit) || SEEDS_PER_PIT;
    const pits = [];
    for (let i = 0; i < PIT_COUNT; i++) pits.push(seeds);
    return { pits: pits, stores: [0, 0], turn: 0, over: false, winner: null, plies: 0 };
  }

  function clone(state) {
    return {
      pits: state.pits.slice(),
      stores: [state.stores[0], state.stores[1]],
      turn: state.turn,
      over: state.over,
      winner: state.winner,
      plies: state.plies
    };
  }

  /** seeds still sitting in a player's six pits */
  function sideTotal(state, p) {
    const base = p * PITS_PER_SIDE;
    let n = 0;
    for (let k = 0; k < PITS_PER_SIDE; k++) n += state.pits[base + k];
    return n;
  }

  /** every pit the player to move may pick up */
  function legalMoves(state) {
    const moves = [];
    if (state.over) return moves;
    const base = state.turn * PITS_PER_SIDE;
    for (let k = 0; k < PITS_PER_SIDE; k++) {
      if (state.pits[base + k] > 0) moves.push(base + k);
    }
    return moves;
  }

  /**
   * Play `move` and report everything the UI needs to animate it.
   * @returns {{
   *   state: object,          // the position after the move
   *   steps: number[],        // slot visited by each seed, in order
   *   bonus: boolean,         // last seed landed in the mover's store
   *   capture: null|{pit:number, opposite:number, count:number},
   *   over: boolean,
   *   winner: 0|1|'tie'|null
   * }}
   */
  function step(state, move) {
    const s = clone(state);
    const p = s.turn;
    const opp = 1 - p;
    const ownStore = STORE_SLOT[p];
    const oppStore = STORE_SLOT[opp];

    if (ownerOf(move) !== p) throw new Error('pit ' + move + ' is not player ' + p + "'s");
    if (s.pits[move] <= 0) throw new Error('pit ' + move + ' is empty');

    let seeds = s.pits[move];
    s.pits[move] = 0;

    let j = slotOfPit(move);
    const steps = [];
    for (let n = 0; n < seeds; n++) {
      j = (j + 1) % SLOT_COUNT;
      if (j === oppStore) j = (j + 1) % SLOT_COUNT;   // skip the opponent's store
      if (j === ownStore) s.stores[p] += 1;
      else s.pits[pitOfSlot(j)] += 1;
      steps.push(j);
    }

    const last = steps[steps.length - 1];
    let bonus = false;
    let capture = null;

    if (last === ownStore) {
      bonus = true;                                   // 한 번 더
    } else {
      const lp = pitOfSlot(last);
      if (ownerOf(lp) === p && s.pits[lp] === 1) {    // landed in an empty pit of your own
        const op = opposite(lp);
        if (s.pits[op] > 0) {
          const count = 1 + s.pits[op];
          s.stores[p] += count;
          s.pits[lp] = 0;
          s.pits[op] = 0;
          capture = { pit: lp, opposite: op, count: count };
        }
      }
    }

    if (!bonus) s.turn = opp;
    s.plies += 1;

    const empty0 = sideTotal(s, 0) === 0;
    const empty1 = sideTotal(s, 1) === 0;
    if (empty0 || empty1) {
      if (empty0 && !empty1) sweep(s, 1);
      else if (empty1 && !empty0) sweep(s, 0);
      s.over = true;
      s.winner = s.stores[0] > s.stores[1] ? 0 : s.stores[1] > s.stores[0] ? 1 : 'tie';
    }

    return { state: s, steps: steps, bonus: bonus, capture: capture, over: s.over, winner: s.winner };
  }

  /** move whatever is left on player p's side into their store */
  function sweep(s, p) {
    const base = p * PITS_PER_SIDE;
    for (let k = 0; k < PITS_PER_SIDE; k++) {
      s.stores[p] += s.pits[base + k];
      s.pits[base + k] = 0;
    }
  }

  function apply(state, move) { return step(state, move).state; }

  function totals(state) {
    return {
      stores: [state.stores[0], state.stores[1]],
      pits: [sideTotal(state, 0), sideTotal(state, 1)],
      remaining: sideTotal(state, 0) + sideTotal(state, 1)
    };
  }

  // ------------------------------------------------------------ AI
  const WIN = 1000;

  function evaluate(s, me) {
    return (s.stores[me] - s.stores[1 - me]) * 10;
  }

  function minimax(s, depth, alpha, beta, me) {
    if (s.over) {
      const diff = s.stores[me] - s.stores[1 - me];
      if (s.winner === me) return WIN + diff;
      if (s.winner === 'tie') return 1;
      return -WIN + diff;
    }
    if (depth <= 0) return evaluate(s, me);

    const moves = legalMoves(s);
    const maxing = s.turn === me;
    let best = maxing ? -Infinity : Infinity;

    for (let k = 0; k < moves.length; k++) {
      const v = minimax(step(s, moves[k]).state, depth - 1, alpha, beta, me);
      if (maxing) {
        if (v > best) best = v;
        if (best > alpha) alpha = best;
      } else {
        if (v < best) best = v;
        if (best < beta) beta = best;
      }
      if (beta <= alpha) break;   // this branch cannot change the answer
    }
    return best;
  }

  function bestMove(state, me, depth) {
    const moves = legalMoves(state);
    let best = -Infinity;
    let chosen = moves[0];
    for (let k = 0; k < moves.length; k++) {
      const r = step(state, moves[k]);
      const v = minimax(r.state, depth - 1, -Infinity, Infinity, me);
      if (v > best) { best = v; chosen = moves[k]; }
    }
    return chosen;
  }

  /**
   * Pick a move for the player to move.
   * 'easy'  — mostly a random pit (a wobbly opponent for a 7 year old),
   * 'normal'— alpha-beta minimax, five plies deep.
   */
  function aiMove(state, level) {
    const moves = legalMoves(state);
    if (!moves.length) return -1;
    if (level === 'easy') {
      if (Math.random() < 0.7) return moves[(Math.random() * moves.length) | 0];
      return bestMove(state, state.turn, 2);
    }
    return bestMove(state, state.turn, 5);
  }

  return {
    PITS_PER_SIDE: PITS_PER_SIDE,
    PIT_COUNT: PIT_COUNT,
    SLOT_COUNT: SLOT_COUNT,
    STORE_SLOT: STORE_SLOT,
    SEEDS_PER_PIT: SEEDS_PER_PIT,
    slotOfPit: slotOfPit,
    pitOfSlot: pitOfSlot,
    ownerOf: ownerOf,
    opposite: opposite,
    create: create,
    clone: clone,
    sideTotal: sideTotal,
    legalMoves: legalMoves,
    step: step,
    apply: apply,
    totals: totals,
    evaluate: evaluate,
    aiMove: aiMove
  };
})();

if (typeof module === 'object' && module.exports) module.exports = Kalah;
if (typeof globalThis !== 'undefined') globalThis.Kalah = Kalah;
/* == KALAH_ENGINE_END == */
