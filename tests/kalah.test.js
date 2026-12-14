/**
 * 만칼라 rules tests — plain JS, no framework.
 *
 *   node tests/kalah.test.js        (needs src/kalah.js, see tools/extract_engine.py)
 *   python3 tests/run_tests.py      (picks node, or the quickjs Python module)
 *
 * The engine under test is the exact block that ships inside index.html.
 */

const K = (typeof globalThis !== 'undefined' && globalThis.Kalah) ||
  (typeof require === 'function' ? require('../src/kalah.js') : null);
if (!K) throw new Error('Kalah engine was not loaded');

const log = (function () {
  const lines = [];
  const toConsole = (typeof console !== 'undefined' && console.log) ? console.log : null;
  const fn = function (msg) {
    lines.push(String(msg));
    if (toConsole) toConsole(msg);
  };
  fn.lines = lines;
  return fn;
})();

let passed = 0;
const failures = [];

function ok(cond, name) {
  if (cond) { passed++; return; }
  failures.push(name);
  log('  FAIL  ' + name);
}

function eq(actual, expected, name) {
  const same = JSON.stringify(actual) === JSON.stringify(expected);
  if (!same) log('        expected ' + JSON.stringify(expected) + ', got ' + JSON.stringify(actual));
  ok(same, name);
}

/** build a position by hand: pits, stores, whose turn */
function st(pits, stores, turn) {
  return {
    pits: pits.slice(),
    stores: (stores || [0, 0]).slice(),
    turn: turn || 0,
    over: false,
    winner: null,
    plies: 0
  };
}

function totalSeeds(s) {
  return s.pits.reduce(function (a, b) { return a + b; }, 0) + s.stores[0] + s.stores[1];
}

/* ---------------------------------------------------------------- setup */
log('# setup');
const g0 = K.create();
eq(g0.pits.length, 12, 'the board has twelve pits');
eq(g0.pits.every(function (n) { return n === 4; }), true, 'every pit starts with four seeds');
eq(g0.stores, [0, 0], 'both stores start empty');
eq(K.totals(g0).remaining, 48, '48 seeds are in play');
eq(g0.turn, 0, 'the bottom player starts');

/* ---------------------------------------------------------------- geometry */
log('# the ring');
let roundTrip = true;
for (let i = 0; i < 12; i++) if (K.pitOfSlot(K.slotOfPit(i)) !== i) roundTrip = false;
ok(roundTrip, 'every pit maps to a slot and back');
eq(K.slotOfPit(5), 5, 'the bottom row keeps its numbering');
eq(K.slotOfPit(6), 7, 'a store slot sits between the two rows');
eq(K.ownerOf(0), 0, 'pit 0 belongs to the bottom player');
eq(K.ownerOf(5), 0, 'pit 5 belongs to the bottom player');
eq(K.ownerOf(6), 1, 'pit 6 belongs to the top player');
eq(K.ownerOf(11), 1, 'pit 11 belongs to the top player');
eq([K.opposite(0), K.opposite(1), K.opposite(5)], [11, 10, 6], 'pit 0 faces pit 11');
eq([K.opposite(6), K.opposite(8), K.opposite(11)], [5, 3, 0], 'the opposite map is symmetric');

/* ---------------------------------------------------------------- sowing */
log('# sowing');
const r1 = K.step(K.create(), 0);
eq(r1.steps, [1, 2, 3, 4], 'four seeds drop one by one into the next four pits');
eq(r1.state.pits[0], 0, 'the chosen pit is emptied');
eq([r1.state.pits[1], r1.state.pits[4], r1.state.pits[5]], [5, 5, 4], 'each pit gained one seed');
eq(r1.bonus, false, 'no bonus when the last seed lands in a pit');
eq(r1.capture, null, 'no capture on a crowded board');
eq(r1.state.turn, 1, 'the turn passes to the other player');
eq(r1.state.plies, 1, 'the move counter advances');

const skip = K.step(st([1, 0, 0, 0, 0, 7, 0, 0, 0, 0, 0, 0]), 5);
eq(skip.steps, [6, 7, 8, 9, 10, 11, 12], 'sowing runs across the top row');
eq(skip.steps.indexOf(K.STORE_SLOT[1]), -1, 'the opponent store is never filled');
eq(skip.state.stores[0], 1, 'one seed reached the player store');
eq(skip.state.pits[11], 1, 'the last seed stopped in the far pit');
eq(skip.state.turn, 1, 'no bonus, so the turn passes');

const skip1 = K.step(st([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 7], [0, 0], 1), 11);
eq(skip1.steps, [13, 0, 1, 2, 3, 4, 5], 'the top player sows into their store first');
eq(skip1.steps.indexOf(K.STORE_SLOT[0]), -1, 'the top player skips the bottom store');
eq(skip1.state.stores[1], 1, 'their own store gets the seed');

let threw = false;
try { K.step(K.create(), 7); } catch (e) { threw = true; }
ok(threw, 'a pit that is not the mover\'s cannot be played');

let threwEmpty = false;
try { K.step(st([0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4]), 0); } catch (e) { threwEmpty = true; }
ok(threwEmpty, 'an empty pit cannot be picked up');

/* ---------------------------------------------------------------- bonus */
log('# 한 번 더 (bonus turn)');
const bonus = K.step(st([6, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4]), 0);
eq(bonus.steps.length, 6, 'six seeds were sown');
eq(bonus.steps[5], K.STORE_SLOT[0], 'the last seed landed in the player store');
eq(bonus.bonus, true, 'landing in your own store grants a bonus');
eq(bonus.state.turn, 0, 'the same player moves again');
eq(bonus.state.stores[0], 1, 'the store received the seed');

/* ---------------------------------------------------------------- capture */
log('# 가로채기 (capture)');
const cap = K.step(st([1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 3, 0]), 0);
eq(cap.capture, { pit: 1, opposite: 10, count: 4 }, 'an empty own pit facing a full pit captures both');
eq(cap.state.stores[0], 4, 'both piles go to the mover store');
eq([cap.state.pits[1], cap.state.pits[10]], [0, 0], 'the captured pits are emptied');
eq(cap.bonus, false, 'a capture does not also give a bonus turn');

const capTop = K.step(st([0, 3, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0], [0, 0], 1), 9);
eq(capTop.capture, { pit: 10, opposite: 1, count: 4 }, 'the top player captures the same way');

const noCap = K.step(st([1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]), 0);
eq(noCap.capture, null, 'an empty pit facing an empty pit captures nothing');

const ownFull = K.step(st([1, 5, 0, 0, 0, 0, 0, 0, 0, 0, 3, 0]), 0);
eq(ownFull.capture, null, 'landing on a pit that already had seeds captures nothing');

const oppPit = K.step(st([0, 0, 0, 0, 3, 2, 0, 0, 0, 0, 0, 0]), 4);
eq(oppPit.capture, null, 'landing in the opponent\'s row captures nothing');
eq([oppPit.state.pits[5], oppPit.state.pits[6]], [3, 1], 'the seeds stay where they fell');

/* ---------------------------------------------------------------- game end */
log('# 판이 끝날 때 (end of game)');
const end = K.step(st([0, 0, 0, 0, 0, 1, 2, 2, 2, 2, 2, 2]), 5);
eq(end.bonus, true, 'the last seed went into the store');
eq(end.over, true, 'an empty side ends the game even on a bonus turn');
eq(end.state.stores[0], 1, 'the mover kept their seed');
eq(end.state.stores[1], 12, 'the other player sweeps their own side');
eq(end.winner, 1, 'the bigger store wins');
eq(K.totals(end.state).remaining, 0, 'no seed is left outside a store');
eq(totalSeeds(end.state), 13, 'every seed of that position ends up in a store');

const finishedBoard = st([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], [24, 24], 0);
let threwDone = false;
try { K.step(finishedBoard, 0); } catch (e) { threwDone = true; }
ok(threwDone, 'a finished position cannot be played');
eq(K.legalMoves(st([0, 0, 0, 0, 0, 0, 2, 2, 2, 2, 2, 2], [0, 0], 0)), [], 'a player with no seeds has no move');
eq(K.legalMoves(st([0, 0, 0, 0, 0, 0, 2, 2, 2, 2, 2, 2], [0, 0], 1)).length, 6, 'the other player may still move');

/* ---------------------------------------------------------------- random play */
log('# random games (invariants)');
let games = 0;
let plies = 0;
let conservation = true;
let alwaysMove = true;
let alwaysEnds = true;
let bonusKeepsTurn = true;
let noBonusSwitches = true;
for (let n = 0; n < 200; n++) {
  let s = K.create();
  let guard = 0;
  while (!s.over && guard++ < 400) {
    if (totalSeeds(s) !== 48) conservation = false;
    const moves = K.legalMoves(s);
    if (!moves.length) { alwaysMove = false; break; }
    const before = s.turn;
    const r = K.step(s, moves[(Math.random() * moves.length) | 0]);
    if (r.bonus && r.state.turn !== before) bonusKeepsTurn = false;
    if (!r.bonus && r.state.turn === before && !r.over) noBonusSwitches = false;
    if (totalSeeds(r.state) !== 48) conservation = false;
    // every sown seed landed somewhere legal
    for (let k = 0; k < r.steps.length; k++) {
      const slot = r.steps[k];
      if (slot === K.STORE_SLOT[1 - before]) conservation = false;
    }
    s = r.state;
    plies++;
  }
  if (!s.over) alwaysEnds = false;
  else if (s.stores[0] + s.stores[1] !== 48) conservation = false;
  games++;
}
ok(conservation, 'the 48 seeds are never lost or duplicated over ' + plies + ' moves');
ok(alwaysMove, 'a live position always offers a move');
ok(alwaysEnds, games + ' random games always finish');
ok(bonusKeepsTurn, 'a bonus always leaves the turn with the same player');
ok(noBonusSwitches, 'a normal move always hands the turn over');

/* ---------------------------------------------------------------- AI */
log('# 피클 AI');
const opening = K.create();
for (let n = 0; n < 12; n++) {
  const m = K.aiMove(opening, n % 2 ? 'easy' : 'normal');
  ok(K.legalMoves(opening).indexOf(m) >= 0, 'the AI only picks legal pits (' + m + ')');
}

// a free capture sits at pit 0 (four seeds), while pits 2 and 3 are quiet moves
const takeIt = st([1, 0, 2, 4, 4, 4, 4, 4, 4, 4, 3, 4]);
eq(K.aiMove(takeIt, 'normal'), 0, 'the normal AI takes a free capture');

// one seed away from the store: a bonus move it should notice
const bonusSeat = st([1, 1, 1, 1, 1, 5, 2, 2, 2, 2, 2, 2]);
const bm = K.aiMove(bonusSeat, 'normal');
ok(K.legalMoves(bonusSeat).indexOf(bm) >= 0, 'the AI answers with a legal pit');

const finished = st([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], [24, 24], 0);
finished.over = true;
eq(K.aiMove(finished, 'normal'), -1, 'the AI has no move on a finished board');

/* ---------------------------------------------------------------- summary */
const summary = passed + ' passed, ' + failures.length + ' failed';
log('');
log(failures.length ? '✗ ' + summary : '✓ ' + summary);
if (failures.length) {
  log('failed checks:');
  failures.forEach(function (f) { log(' - ' + f); });
}

if (typeof globalThis !== 'undefined') {
  globalThis.__TEST_FAILED__ = failures.length;
  globalThis.__TEST_PASSED__ = passed;
  globalThis.__TEST_SUMMARY__ = summary;
  globalThis.__TEST_REPORT__ = log.lines.join('\n');
}
if (typeof process !== 'undefined' && process.exitCode !== undefined) {
  process.exitCode = failures.length ? 1 : 0;
}
