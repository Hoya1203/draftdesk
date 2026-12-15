/* DraftDesk engine — pure draft logic and win-probability scoring.
 *
 * Mirrors the Python pipeline (draftdesk/model.py, draftdesk/fearless.py):
 * same features, same composition tables, same fearless rules. Every function
 * here is pure so the browser test suite (tests/index.html) and the node suite
 * (tests/engine.test.mjs) can pin it.
 */

export const ROLES = ['TOP', 'JUNGLE', 'MID', 'BOT', 'SUPPORT'];

/* Professional draft order: 3 bans each, 3 picks each, 2 bans each, 2 picks each. */
export const DRAFT_ORDER = [
  { type: 'ban', side: 'blue' }, { type: 'ban', side: 'red' },
  { type: 'ban', side: 'blue' }, { type: 'ban', side: 'red' },
  { type: 'ban', side: 'blue' }, { type: 'ban', side: 'red' },
  { type: 'pick', side: 'blue' }, { type: 'pick', side: 'red' },
  { type: 'pick', side: 'red' }, { type: 'pick', side: 'blue' },
  { type: 'pick', side: 'blue' }, { type: 'pick', side: 'red' },
  { type: 'ban', side: 'red' }, { type: 'ban', side: 'blue' },
  { type: 'ban', side: 'red' }, { type: 'ban', side: 'blue' },
  { type: 'pick', side: 'red' }, { type: 'pick', side: 'blue' },
  { type: 'pick', side: 'blue' }, { type: 'pick', side: 'red' },
];

export const SERIES_LENGTH = { BO3: 3, BO5: 5 };

export const SYNERGY = {
  'frontline|engage': 0.05, 'frontline|scaling': 0.04, 'engage|dive': 0.03,
  'poke|peel': 0.03, 'pick|engage': 0.03, 'scaling|peel': 0.04,
  'split|pick': 0.02, 'engage|peel': 0.02,
};

export const COUNTER = {
  'engage|poke': 0.05, 'dive|poke': 0.05, 'poke|engage': -0.02,
  'scaling|engage': -0.03, 'peel|dive': 0.04, 'pick|scaling': 0.04,
  'split|frontline': 0.02, 'frontline|split': -0.01,
};

/* ------------------------------------------------------------ series state */

export function newSeries({ format = 'BO3', mode = 'hard', opponentId, ourSide = 'blue', ourTeam = 'c9' }) {
  return {
    format, mode, opponentId, ourSide, ourTeam,
    gameIndex: 1,
    // completed games carry the champions they consumed (fearless lock source)
    history: [],          // [{ gameIndex, bans:[championId], picks:[{champion, role}] }]
    bans: [],             // current game: [{ side, champion }]
    picks: [],            // current game: [{ side, champion, role, flex }]
  };
}

export function teamForSide(state, side) {
  const blueIsUs = state.ourSide === 'blue';
  const ourTeam = side === 'blue' ? (blueIsUs ? state.ourTeam : state.opponentId)
                                  : (blueIsUs ? state.opponentId : state.ourTeam);
  return ourTeam;
}

export function sideForTeam(state, teamId) {
  return teamForSide(state, 'blue') === teamId ? 'blue' : 'red';
}

/* Champions that fearless rules removed before this game of the series. */
export function lockedBefore(state) {
  const locked = new Set();
  for (const game of state.history) {
    if (game.gameIndex >= state.gameIndex) continue;
    for (const champion of game.bans) locked.add(champion);
    for (const pick of game.picks) locked.add(pick.champion);
  }
  return locked;
}

export function usedThisGame(state) {
  return new Set([...state.bans.map(b => b.champion), ...state.picks.map(p => p.champion)]);
}

export function takenChampions(state) {
  const set = new Set(usedThisGame(state));
  if (state.mode === 'hard') for (const c of lockedBefore(state)) set.add(c);
  return set;
}

export function isAvailable(state, championId) {
  if (state.mode === 'soft') {
    // soft fearless: only previous *picks* are locked
    for (const game of state.history) {
      if (game.gameIndex >= state.gameIndex) continue;
      for (const pick of game.picks) if (pick.champion === championId) return false;
    }
  } else if (lockedBefore(state).has(championId)) {
    return false;
  }
  return !usedThisGame(state).has(championId);
}

export function currentStep(state) {
  const index = state.bans.length + state.picks.length;
  return index >= DRAFT_ORDER.length ? null : DRAFT_ORDER[index];
}

export function isComplete(state) {
  return state.bans.length + state.picks.length >= DRAFT_ORDER.length;
}

function emptyRoleFor(state, side, preferred) {
  const filled = new Set(state.picks.filter(p => p.side === side).map(p => p.role));
  if (!filled.has(preferred)) return { role: preferred, flex: false };
  const free = ROLES.find(role => !filled.has(role));
  return free ? { role: free, flex: true } : null;
}

/* Apply the champion to the current step. Returns { ok, error, step, role }. */
export function applyChampion(state, championId, championsById) {
  const step = currentStep(state);
  if (!step) return { ok: false, error: 'Draft is complete.' };
  if (!isAvailable(state, championId)) return { ok: false, error: 'Champion is locked by fearless rules or already used.' };

  const champion = championsById[championId];
  if (!champion) return { ok: false, error: 'Unknown champion.' };

  if (step.type === 'ban') {
    state.bans.push({ side: step.side, champion: championId });
    return { ok: true, step, role: null, flex: false };
  }

  const slot = emptyRoleFor(state, step.side, champion.role);
  if (!slot) return { ok: false, error: 'Every role for that side is already filled.' };
  state.picks.push({ side: step.side, champion: championId, role: slot.role, flex: slot.flex });
  return { ok: true, step, role: slot.role, flex: slot.flex };
}

export function undo(state) {
  if (state.picks.length) {
    const last = state.picks[state.picks.length - 1];
    const lastIndex = DRAFT_ORDER.findLastIndex(s => s.type === 'pick');
    const stepAt = state.bans.length + state.picks.length - 1;
    if (stepAt >= lastIndex || DRAFT_ORDER[stepAt]?.type === 'pick') {
      state.picks.pop();
      return last;
    }
  }
  if (state.bans.length) {
    const last = state.bans[state.bans.length - 1];
    state.bans.pop();
    return last;
  }
  return null;
}

export function resetGame(state) {
  state.bans = [];
  state.picks = [];
}

/* Finish the current game; its champions become locked for the next one. */
export function commitGame(state) {
  state.history.push({
    gameIndex: state.gameIndex,
    bans: state.bans.map(b => b.champion),
    picks: state.picks.map(p => ({ champion: p.champion, role: p.role })),
  });
  state.gameIndex += 1;
  resetGame(state);
}

export function seriesPoolSize(state, totalChampions) {
  return totalChampions - (state.mode === 'hard' ? lockedBefore(state).size : softLocked(state).size);
}

function softLocked(state) {
  const locked = new Set();
  for (const game of state.history) {
    if (game.gameIndex >= state.gameIndex) continue;
    for (const pick of game.picks) locked.add(pick.champion);
  }
  return locked;
}

/* ------------------------------------------------------------- win model */

function comfortOf(comfort, teamId, role, championId) {
  const table = comfort[`${teamId}-${role.toLowerCase()}`] || {};
  return table[championId] ?? 0.45;
}

function strength(picks, pool, comfort, teamId) {
  return picks.reduce((total, pick) => {
    const champ = pool[pick.champion];
    if (!champ) return total;
    return total + champ.power * (0.55 + 0.9 * comfortOf(comfort, teamId, pick.role, pick.champion));
  }, 0);
}

function synergyScore(picks, pool) {
  const archetypes = picks.map(p => pool[p.champion]?.archetype).filter(Boolean);
  let total = 0;
  for (const [pair, bonus] of Object.entries(SYNERGY)) {
    const [a, b] = pair.split('|');
    if (archetypes.includes(a) && archetypes.includes(b)) total += bonus;
  }
  return total;
}

function counterScore(ours, theirs, pool) {
  const ourArch = ours.map(p => pool[p.champion]?.archetype).filter(Boolean);
  const theirArch = theirs.map(p => pool[p.champion]?.archetype).filter(Boolean);
  let total = 0;
  for (const a of ourArch) {
    for (const b of theirArch) total += COUNTER[`${a}|${b}`] || 0;
  }
  const denom = Math.max(1, ourArch.length * theirArch.length);
  return (total / denom) * 25;
}

function diversity(picks, pool) {
  const archetypes = new Set(picks.map(p => pool[p.champion]?.archetype).filter(Boolean));
  return archetypes.size / 5;
}

export function draftFeatures(state, { pool, comfort }) {
  const bluePicks = state.picks.filter(p => p.side === 'blue');
  const redPicks = state.picks.filter(p => p.side === 'red');
  const blueTeam = teamForSide(state, 'blue');
  const redTeam = teamForSide(state, 'red');
  return {
    strength: strength(bluePicks, pool, comfort, blueTeam) - strength(redPicks, pool, comfort, redTeam),
    synergy: synergyScore(bluePicks, pool) - synergyScore(redPicks, pool),
    counter: counterScore(bluePicks, redPicks, pool) - counterScore(redPicks, bluePicks, pool),
    diversity: diversity(bluePicks, pool) - diversity(redPicks, pool),
    side: 1,
  };
}

export function score(features, model) {
  let total = model.intercept;
  for (const [key, weight] of Object.entries(model.weights)) {
    total += weight * (features[key] ?? 0);
  }
  return total;
}

export function probability(features, model) {
  return 1 / (1 + Math.exp(-score(features, model)));
}

/* Win probability for our side, in percent. */
export function ourWinPercent(state, context) {
  const p = probability(draftFeatures(state, context), context.model);
  const pBlue = p;
  const ourIsBlue = state.ourSide === 'blue';
  return Math.round((ourIsBlue ? pBlue : 1 - pBlue) * 1000) / 10;
}

/* Contribution of each feature to the logit, for the "why" breakdown. */
export function contributions(features, model) {
  return Object.entries(model.weights)
    .map(([name, weight]) => ({ name, value: weight * (features[name] ?? 0) }))
    .filter(row => Math.abs(row.value) > 0.001)
    .sort((a, b) => Math.abs(b.value) - Math.abs(a.value));
}
