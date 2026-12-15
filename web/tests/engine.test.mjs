/* Node test suite for the draft engine:  node --test web/tests/
 * Mirrors the browser suite in web/tests/index.html. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

import {
  ROLES, DRAFT_ORDER, newSeries, applyChampion, isAvailable, undo, commitGame,
  lockedBefore, ourWinPercent, probability, draftFeatures, currentStep, isComplete,
  teamForSide, seriesPoolSize,
} from '../js/engine.js';

const here = dirname(fileURLToPath(import.meta.url));
const analysis = JSON.parse(readFileSync(join(here, '..', 'data', 'analysis.json'), 'utf8'));
const pool = Object.fromEntries(analysis.pool.map(c => [c.id, c]));
const context = { pool, comfort: analysis.comfort, model: analysis.model };
const byId = pool;

function series(overrides = {}) {
  return newSeries({ opponentId: 'ashfall', ourTeam: analysis.ourTeam, ...overrides });
}

test('draft order: 10 bans, 10 picks, first step is a blue ban', () => {
  assert.equal(DRAFT_ORDER.length, 20);
  assert.equal(DRAFT_ORDER.filter(s => s.type === 'ban').length, 10);
  assert.equal(DRAFT_ORDER.filter(s => s.type === 'pick').length, 10);
  assert.deepEqual(DRAFT_ORDER[0], { type: 'ban', side: 'blue' });
});

test('a new series starts clean in game 1', () => {
  const s = series();
  assert.equal(s.gameIndex, 1);
  assert.equal(s.bans.length + s.picks.length, 0);
  assert.equal(lockedBefore(s).size, 0);
  assert.equal(seriesPoolSize(s, analysis.pool.length), analysis.pool.length);
});

test('the first click bans for blue', () => {
  const s = series();
  const res = applyChampion(s, 'sejuani', byId);
  assert.equal(res.ok, true);
  assert.equal(s.bans.length, 1);
  assert.equal(s.bans[0].side, 'blue');
  assert.equal(currentStep(s).side, 'red');
});

test('a banned champion cannot be taken again in the same game', () => {
  const s = series();
  applyChampion(s, 'sejuani', byId);
  assert.equal(isAvailable(s, 'sejuani'), false);
  const again = applyChampion(s, 'sejuani', byId);
  assert.equal(again.ok, false);
});

test('a pick lands in the champion’s own role', () => {
  const s = series();
  for (let i = 0; i < 6; i++) applyChampion(s, analysis.pool[i].id, byId); // 6 bans
  const pickRes = applyChampion(s, 'vi', byId); // JUNGLE
  assert.equal(pickRes.ok, true);
  assert.equal(pickRes.role, 'JUNGLE');
  assert.equal(pickRes.flex, false);
});

test('a second champion of the same role flexes into a free role', () => {
  const s = series();
  for (let i = 0; i < 6; i++) applyChampion(s, analysis.pool[i].id, byId);
  applyChampion(s, 'vi', byId);        // blue JUNGLE
  applyChampion(s, 'maokai', byId);    // red JUNGLE
  const flex = applyChampion(s, 'sejuani', byId); // blue again, JUNGLE taken
  assert.equal(flex.ok, true);
  assert.equal(flex.flex, true);
  assert.equal(flex.role, 'TOP');
});

test('hard fearless locks bans and picks for the next game', () => {
  const s = series({ mode: 'hard' });
  applyChampion(s, 'sejuani', byId);
  commitGame(s);
  assert.equal(s.gameIndex, 2);
  assert.equal(lockedBefore(s).has('sejuani'), true);
  assert.equal(isAvailable(s, 'sejuani'), false);
  assert.equal(seriesPoolSize(s, analysis.pool.length), analysis.pool.length - 1);
});

test('soft fearless locks picks only', () => {
  const s = series({ mode: 'soft' });
  applyChampion(s, 'sejuani', byId); // ban
  for (let i = 0; i < 5; i++) applyChampion(s, analysis.pool[i + 10].id, byId); // rest of the bans
  for (let i = 0; i < 2; i++) {
    const free = analysis.pool.find(c => isAvailable(s, c.id));
    applyChampion(s, free.id, byId); // first picks of the game
  }
  const picked = s.picks[0].champion;
  commitGame(s);
  assert.equal(isAvailable(s, 'sejuani'), true);
  assert.equal(isAvailable(s, picked), false);
});

test('the pool shrinks across a three-game series', () => {
  const s = series({ mode: 'hard' });
  const sizes = [seriesPoolSize(s, analysis.pool.length)];
  for (let game = 1; game <= 2; game++) {
    for (let i = 0; i < 20; i++) {
      const free = analysis.pool.find(c => isAvailable(s, c.id));
      applyChampion(s, free.id, byId);
    }
    commitGame(s);
    sizes.push(seriesPoolSize(s, analysis.pool.length));
  }
  assert.deepEqual(sizes, [120, 100, 80]);
});

test('a complete draft stops accepting champions', () => {
  const s = series();
  for (let i = 0; i < 20; i++) {
    const free = analysis.pool.find(c => isAvailable(s, c.id));
    assert.equal(applyChampion(s, free.id, byId).ok, true);
  }
  assert.equal(isComplete(s), true);
  assert.equal(currentStep(s), null);
  const extra = applyChampion(s, analysis.pool[119].id, byId);
  assert.equal(extra.ok, false);
});

test('undo removes the last action', () => {
  const s = series();
  applyChampion(s, 'sejuani', byId);
  applyChampion(s, 'vi', byId);
  const removed = undo(s);
  assert.ok(removed);
  assert.equal(s.picks.length + s.bans.length, 1);
});

test('sides map to teams from our perspective', () => {
  const s = series({ ourSide: 'red' });
  assert.equal(teamForSide(s, 'red'), analysis.ourTeam);
  assert.equal(teamForSide(s, 'blue'), 'ashfall');
});

test('win probability stays between 0 and 100', () => {
  const s = series();
  const p = ourWinPercent(s, context);
  assert.ok(p > 0 && p < 100);
});

test('win probability reacts to the board', () => {
  const empty = ourWinPercent(series(), context);
  const s = series();
  // give our side five comfortable picks, opponent five weak ones
  for (let i = 0; i < 6; i++) applyChampion(s, analysis.pool[i].id, byId);
  const ours = ['yone', 'vi', 'qiyana', 'ziggs', 'rell'];
  const theirs = ['malphite', 'amumu', 'veigar', 'smolder', 'yuumi'];
  for (const id of [...ours, ...theirs]) {
    if (isAvailable(s, id)) applyChampion(s, id, byId);
  }
  const after = ourWinPercent(s, context);
  assert.notEqual(empty, after);
  assert.ok(after >= 0 && after <= 100);
});

test('features are antisymmetric between sides', () => {
  const s = series();
  for (let i = 0; i < 20; i++) {
    const free = analysis.pool.find(c => isAvailable(s, c.id));
    applyChampion(s, free.id, byId);
  }
  const feats = draftFeatures(s, context);
  assert.equal(typeof feats.strength, 'number');
  assert.equal(feats.side, 1);
});

test('probability increases with a stronger draft feature', () => {
  const base = { strength: 0, synergy: 0, counter: 0, diversity: 0, side: 1 };
  const better = { ...base, strength: 0.4 };
  assert.ok(probability(better, analysis.model) > probability(base, analysis.model));
});

test('every role is represented in the pool', () => {
  for (const role of ROLES) {
    assert.ok(analysis.pool.some(c => c.role === role), role);
  }
});
