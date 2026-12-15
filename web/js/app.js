/* DraftDesk UI — rendering and interaction around the pure engine in engine.js. */
import {
  ROLES, SERIES_LENGTH, newSeries, applyChampion, undo, commitGame, isAvailable,
  currentStep, isComplete, teamForSide, lockedBefore, ourWinPercent, draftFeatures,
  contributions, resetGame,
} from './engine.js';

const $ = (sel) => document.querySelector(sel);
const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

let analysis = null;
let poolMap = {};
let state = null;
let roleFilter = 'ALL';
let searchTerm = '';
let lastProb = null;
let toastTimer = null;
let briefCache = {};

init();

async function init() {
  try {
    analysis = await (await fetch('data/analysis.json')).json();
  } catch (error) {
    $('#pool-grid').textContent = 'Could not load data/analysis.json — run `python -m draftdesk.cli build` first.';
    return;
  }
  poolMap = Object.fromEntries(analysis.pool.map((c) => [c.id, c]));

  const opponents = Object.keys(analysis.opponents);
  const select = $('#opponent');
  opponents.forEach((id) => {
    const option = el('option', null, teamName(id));
    option.value = id;
    select.appendChild(option);
  });

  select.addEventListener('change', () => resetSeries());
  $('#format').addEventListener('change', () => resetSeries());
  $('#mode').addEventListener('change', () => resetSeries());
  $('#side').addEventListener('change', () => resetSeries());
  $('#btn-reset').addEventListener('click', () => resetSeries(true));
  $('#btn-undo').addEventListener('click', () => {
    const removed = undo(state);
    if (removed) render();
  });
  $('#btn-commit').addEventListener('click', () => {
    if (!isComplete(state)) {
      toast('Finish all 20 steps of the draft before locking the game.');
      return;
    }
    const limit = SERIES_LENGTH[state.format];
    if (state.gameIndex >= limit) {
      toast(`That was game ${limit} — series complete. Start a new series to keep planning.`);
      return;
    }
    commitGame(state);
    render();
    toast(`Game ${state.gameIndex - 1} locked. ${lockedBefore(state).size} champions out for game ${state.gameIndex}.`);
  });
  $('#search').addEventListener('input', (event) => {
    searchTerm = event.target.value.trim().toLowerCase();
    renderPool();
  });

  document.querySelectorAll('.tabs button[data-tab]').forEach((button) => {
    button.addEventListener('click', () => switchTab(button.dataset.tab));
  });

  buildRoleFilters();
  restoreState();
  render();
}

function teamName(id) {
  const match = (analysis.meta.teams || []).find((t) => t.id === id);
  return match ? match.name : id;
}

function resetSeries(userInitiated = false) {
  state = newSeries({
    format: $('#format').value,
    mode: $('#mode').value,
    opponentId: $('#opponent').value,
    ourSide: $('#side').value,
    ourTeam: analysis.ourTeam,
  });
  lastProb = null;
  render();
  if (userInitiated) toast('New series. Pool is full again.');
}

function buildRoleFilters() {
  const wrap = $('#role-filters');
  const options = ['ALL', ...ROLES];
  options.forEach((role) => {
    const button = el('button', 'chip-btn' + (role === 'ALL' ? ' active' : ''), role === 'ALL' ? 'ALL' : role);
    button.addEventListener('click', () => {
      roleFilter = role;
      wrap.querySelectorAll('.chip-btn').forEach((b) => b.classList.remove('active'));
      button.classList.add('active');
      renderPool();
    });
    wrap.appendChild(button);
  });
}

function context() {
  return { pool: poolMap, comfort: analysis.comfort, model: analysis.model };
}

function render() {
  renderTeams();
  renderPool();
  renderProbability();
  renderRecommendations();
  renderSeriesNote();
  renderScouting();
  if (document.querySelector('#panel-brief').classList.contains('active')) renderBrief();
  saveState();
}

/* --------------------------------------------------------------- teams */
function renderTeams() {
  ['blue', 'red'].forEach((side) => {
    const column = side === 'blue' ? $('#team-blue') : $('#team-red');
    const teamId = teamForSide(state, side);
    const isUs = teamId === analysis.ourTeam;
    const step = currentStep(state);
    column.innerHTML = '';

    const card = el('div', 'team ' + (isUs ? 'us' : 'them') + (step && step.side === side ? ' acting' : ''));

    const head = el('div', 'team-head');
    const left = el('div');
    left.appendChild(el('div', 'team-name', teamName(teamId)));
    left.appendChild(el('div', 'team-sub', isUs ? 'our side' : 'opponent'));
    head.appendChild(left);
    head.appendChild(el('span', 'side-pill ' + side, side.toUpperCase()));
    card.appendChild(head);

    const bans = el('div', 'ban-row');
    const sideBans = state.bans.filter((b) => b.side === side).map((b) => b.champion);
    for (let i = 0; i < 5; i += 1) {
      const cid = sideBans[i];
      bans.appendChild(el('span', 'ban-chip' + (cid ? ' filled' : ''), cid ? poolMap[cid].name : 'ban'));
    }
    card.appendChild(bans);

    ROLES.forEach((role) => {
      const pick = state.picks.find((p) => p.side === side && p.role === role);
      const row = el('div', 'role-row');
      row.appendChild(el('span', 'role-label', role));
      const nameCell = el('div');
      if (pick) {
        const comfort = comfortOf(teamId, role, pick.champion);
        nameCell.appendChild(el('span', 'champ-name', poolMap[pick.champion].name));
        if (pick.flex) nameCell.appendChild(el('span', 'flex-tag', 'FLEX'));
        const meta = el('span', 'champ-meta');
        const dot = el('span', 'comfort-dot');
        dot.style.background = comfortColor(comfort);
        meta.appendChild(dot);
        meta.appendChild(document.createTextNode(` ${comfort.toFixed(2)}`));
        nameCell.appendChild(document.createTextNode(' '));
        nameCell.appendChild(meta);
      } else {
        nameCell.appendChild(el('span', 'champ-name empty', '—'));
      }
      row.appendChild(nameCell);
      row.appendChild(el('span', 'champ-meta', pick ? poolMap[pick.champion].archetype : ''));
      card.appendChild(row);
    });
    column.appendChild(card);

    // what is still on the board for this side
    const board = el('div', 'left-card');
    board.appendChild(el('h4', null, isUs ? 'Still on the board — best for us' : 'Still on the board — best for them'));
    const list = el('div', 'left-list');
    const options = analysis.pool
      .filter((c) => isAvailable(state, c.id))
      .map((c) => ({ c, value: comfortOf(teamId, c.role, c.id) * 0.75 + c.power * 0.25 }))
      .sort((a, b) => b.value - a.value)
      .slice(0, 6);
    if (!options.length) {
      list.appendChild(el('div', 'left-empty', 'Pool exhausted — start a new game.'));
    }
    options.forEach(({ c }) => {
      const row = el('div', 'left-item');
      row.appendChild(el('span', null, c.name));
      row.appendChild(el('span', 'cm', `${c.role[0]} ${comfortOf(teamId, c.role, c.id).toFixed(2)}`));
      list.appendChild(row);
    });
    board.appendChild(list);
    column.appendChild(board);
  });
}

function comfortOf(teamId, role, championId) {
  const table = analysis.comfort[`${teamId}-${role.toLowerCase()}`] || {};
  return table[championId] ?? 0.45;
}

function comfortColor(value) {
  if (value >= 0.8) return 'var(--us)';
  if (value >= 0.65) return 'var(--amber)';
  return 'var(--them)';
}

/* ---------------------------------------------------------------- pool */
function renderPool() {
  const grid = $('#pool-grid');
  grid.innerHTML = '';
  const step = currentStep(state);
  const locked = lockedBefore(state).size;
  const total = analysis.pool.length;
  const usedHere = state.bans.length + state.picks.length;

  $('#pool-stats').innerHTML = '';
  $('#pool-stats').append(
    el('span', null, `Game ${state.gameIndex} · ${usedHere}/20 steps · `),
  );
  const usedNow = usedThisGame().size;
  const poolNow = el('b', null, String(total - locked - usedNow));
  $('#pool-stats').append(poolNow, el('span', null, `/${total} champions available`));
  if (locked) {
    $('#pool-stats').append(document.createTextNode(' · '), el('b', null, String(locked)), el('span', null, ' locked by fearless'));
  }

  const status = el('div', 'note');
  status.style.marginBottom = '6px';
  status.textContent = step
    ? `Now: ${step.side === 'blue' ? 'blue' : 'red'} ${step.type.toUpperCase()} — ${teamName(teamForSide(state, step.side))}`
    : 'Draft complete.';
  grid.appendChild(status);

  const matches = analysis.pool
    .filter((c) => roleFilter === 'ALL' || c.role === roleFilter)
    .filter((c) => !searchTerm || c.name.toLowerCase().includes(searchTerm));

  matches.forEach((champ) => {
    const available = isAvailable(state, champ.id);
    const chip = el('button', 'champ-chip');
    chip.disabled = !available;
    chip.appendChild(el('span', 'role-letter', champ.role[0]));
    chip.appendChild(el('span', 'nm', champ.name));
    chip.title = `${champ.name} · ${champ.role} · ${champ.archetype} · power ${champ.power}`;
    if (available) {
      chip.addEventListener('click', () => act(champ.id));
    }
    grid.appendChild(chip);
  });
}

function usedThisGame() {
  return new Set([...state.bans.map((b) => b.champion), ...state.picks.map((p) => p.champion)]);
}

function softLockedCount() {
  const locked = new Set();
  for (const game of state.history) {
    if (game.gameIndex >= state.gameIndex) continue;
    for (const pick of game.picks) locked.add(pick.champion);
  }
  return locked.size;
}

function act(championId) {
  const step = currentStep(state);
  const before = ourWinPercent(state, context());
  const result = applyChampion(state, championId, poolMap);
  if (!result.ok) {
    toast(result.error);
    return;
  }
  const after = ourWinPercent(state, context());
  lastProb = before;
  render();
  lastProb = after;
  const verb = result.step.type === 'ban' ? 'banned' : `picked ${result.role}`;
  toast(`${poolMap[championId].name} ${verb} for ${teamName(teamForSide(state, result.step.side))}.`);
}

/* -------------------------------------------------------- probability */
function renderProbability() {
  const percent = ourWinPercent(state, context());
  const features = draftFeatures(state, context());
  $('#prob-num').textContent = percent.toFixed(1);
  $('#prob-fill').style.width = `${percent}%`;
  $('#prob-model').textContent = `· ${analysis.model.metrics.holdout ? `holdout acc ${(analysis.model.metrics.holdout.accuracy * 100).toFixed(0)}%` : ''}`;

  const delta = $('#prob-delta');
  if (lastProb === null) {
    delta.textContent = '';
  } else {
    const diff = percent - lastProb;
    delta.textContent = `${diff >= 0 ? '▲' : '▼'} ${Math.abs(diff).toFixed(1)}`;
    delta.className = 'prob-delta ' + (diff >= 0 ? 'up' : 'down');
  }

  const picks = state.picks.length;
  $('#prob-note').textContent = picks === 0
    ? 'No picks yet — this is the opponent baseline for this fearless position.'
    : `${picks} of 10 picks placed. Bans are not scored; the model reads compositions.`;

  const list = $('#contrib');
  list.innerHTML = '';
  contributions(features, analysis.model).slice(0, 5).forEach((row) => {
    const li = el('li');
    const label = { strength: 'champion strength', synergy: 'composition', counter: 'matchups',
      diversity: 'draft breadth', side: 'side' }[row.name] || row.name;
    li.appendChild(el('span', null, label));
    li.appendChild(el('span', null, `${row.value >= 0 ? '+' : ''}${row.value.toFixed(2)}`));
    list.appendChild(li);
  });
}

/* ----------------------------------------------------- recommendations */
function renderRecommendations() {
  const opponent = state.opponentId;
  const data = analysis.opponents[opponent];
  if (!data) return;
  const useLate = state.gameIndex >= 3;
  const ranks = useLate ? data.banRankGame3 : data.banRankGame1;
  $('#reco-title').textContent = `Ban value — game ${state.gameIndex}${useLate ? ' (pool pressure)' : ''}`;

  const host = $('#reco');
  host.innerHTML = '';
  const step = currentStep(state);

  ranks.slice(0, 4).forEach((row, index) => {
    const item = el('button', 'reco-item');
    const top = el('div', 'reco-top');
    top.appendChild(el('span', 'reco-name', `${index + 1}. ${row.name}`));
    const swing = el('span', 'reco-swing' + (row.series.seriesDeltaPct <= 0.05 ? ' dim' : ''),
      `${row.series.seriesDeltaPct >= 0 ? '+' : ''}${row.series.seriesDeltaPct}% series`);
    top.appendChild(swing);
    item.appendChild(top);
    item.appendChild(el('div', 'reco-detail',
      `${row.role} · G1 ${row.deltaPct >= 0 ? '+' : ''}${row.deltaPct}% · ${row.evidence.picks} picks / ${row.evidence.bansByOpponents} bans over ${row.evidence.gamesAnalyzed} games`));
    if (row.replacement) {
      item.appendChild(el('div', 'reco-detail',
        `if banned → ${row.replacement.name} (${row.replacement.comfortDelta >= 0 ? '+' : ''}${row.replacement.comfortDelta} comfort)`));
    }
    const canApply = step && step.type === 'ban' && teamForSide(state, step.side) === analysis.ourTeam && isAvailable(state, row.champion);
    item.dataset.champion = row.champion;
    if (!canApply) item.style.opacity = '.75';
    item.addEventListener('click', () => {
      if (!canApply) {
        toast(step ? 'A ban can be placed when it is our ban turn.' : 'Draft is complete.');
        return;
      }
      act(row.champion);
    });
    host.appendChild(item);
  });

  $('#reco-note').textContent = 'Series swing prices the ban across the whole series: in hard fearless a game-1 ban keeps the champion out of every later game. Negative = the ban helps them.';
}

/* ---------------------------------------------------------- series bar */
function renderSeriesNote() {
  $('#game-badge').textContent = `G${state.gameIndex}`;
  $('#next-game').textContent = String(Math.min(state.gameIndex + 1, SERIES_LENGTH[state.format]));
  const locked = state.mode === 'hard' ? lockedBefore(state).size : softLockedCount();
  $('#series-note').textContent = `${state.format} · ${state.mode} fearless · ${locked} champions locked from earlier games · ${state.history.length} game(s) committed.`;
}

/* ------------------------------------------------------------- scouting */
function renderScouting() {
  const report = analysis.teams[state.opponentId];
  if (!report) return;
  const { summary, firstRotation, poolPressure, macro, banResponse, champions } = report;

  $('#scout-name').textContent = summary.teamName;
  $('#scout-meta').textContent = `${summary.games} games · ${summary.series} series · patches ${summary.patches.join(', ')} · last game ${summary.lastGame}`;

  const stats = $('#scout-stats');
  stats.innerHTML = '';
  [
    ['Record', `${summary.wins}–${summary.games - summary.wins}`],
    ['Win rate', `${summary.winRate}%`],
    ['Games', String(summary.games)],
    ['Series', String(summary.series)],
  ].forEach(([k, v]) => {
    const box = el('div', 'stat');
    box.appendChild(el('div', 'k', k));
    box.appendChild(el('div', 'v', v));
    stats.appendChild(box);
  });

  const rotation = $('#scout-rotation');
  rotation.innerHTML = '';
  firstRotation.forEach((row) => {
    const tr = el('tr');
    tr.appendChild(el('td', null, row.name));
    const barCell = el('td');
    const bar = el('div', 'bar');
    const fill = el('span');
    fill.style.width = `${Math.min(100, row.share * 3)}%`;
    bar.appendChild(fill);
    barCell.appendChild(bar);
    tr.appendChild(barCell);
    const share = el('td', 'num', `${row.share}%`);
    tr.appendChild(share);
    rotation.appendChild(tr);
  });

  const pressure = $('#scout-pressure');
  pressure.innerHTML = '';
  Object.entries(poolPressure).forEach(([bucket, row]) => {
    const tr = el('tr');
    tr.appendChild(el('td', null, bucket));
    tr.appendChild(el('td', 'num', String(row.games)));
    tr.appendChild(el('td', 'num', `${row.winRate}%`));
    tr.appendChild(el('td', 'num', String(row.uniqueChampions)));
    tr.appendChild(el('td', 'num', row.avgComfort.toFixed(2)));
    pressure.appendChild(tr);
  });
  const g1 = poolPressure.G1 ? poolPressure.G1.avgComfort : null;
  const late = poolPressure['G3+'] ? poolPressure['G3+'].avgComfort : null;
  $('#scout-pressure-note').textContent = (g1 && late)
    ? `Comfort on their own picks falls ${((g1 - late) * 100).toFixed(1)} points from game 1 to game 3+ — that is the fearless tax to attack.`
    : '';

  const bans = $('#scout-bans');
  bans.innerHTML = '';
  banResponse.bans.forEach((row) => {
    const tr = el('tr');
    tr.appendChild(el('td', null, row.name));
    tr.appendChild(el('td', 'num', String(row.gamesBanned)));
    tr.appendChild(el('td', 'num', `${row.winRateWhenBanned}%`));
    tr.appendChild(el('td', 'num', `${row.winRateOtherwise}%`));
    tr.appendChild(el('td', 'num', `${row.delta >= 0 ? '+' : ''}${row.delta}%`));
    const ev = el('td');
    ev.appendChild(el('span', 'conf ' + row.confidence, row.confidence));
    tr.appendChild(ev);
    bans.appendChild(tr);
  });

  const champs = $('#scout-champs');
  champs.innerHTML = '';
  champions.slice(0, 14).forEach((row) => {
    const tr = el('tr');
    tr.appendChild(el('td', null, row.name));
    tr.appendChild(el('td', null, row.role[0]));
    tr.appendChild(el('td', 'num', String(row.picks)));
    tr.appendChild(el('td', 'num', `${row.pickRate}%`));
    tr.appendChild(el('td', 'num', String(row.bansAgainst)));
    tr.appendChild(el('td', 'num', row.comfort.toFixed(2)));
    champs.appendChild(tr);
  });

  const macroRow = $('#scout-macro');
  macroRow.innerHTML = '';
  [
    ['Blue', `${macro.blue.winRate}%`, `${macro.blue.games} games`],
    ['Red', `${macro.red.winRate}%`, `${macro.red.games} games`],
    ['First blood', `${macro.firstBloodPct}%`, 'of games'],
    ['First dragon', `${macro.firstDragonPct}%`, 'of games'],
    ['Avg length', `${macro.avgLengthMin}m`, `G3+ ${macro.avgLengthLateSeries}m`],
  ].forEach(([k, v, sub]) => {
    const box = el('div', 'stat');
    box.appendChild(el('div', 'k', k));
    box.appendChild(el('div', 'v', v));
    box.appendChild(el('div', 'k', sub));
    macroRow.appendChild(box);
  });
}

/* --------------------------------------------------------------- brief */
async function renderBrief() {
  const opponent = state.opponentId;
  const host = $('#brief-body');
  if (!briefCache[opponent]) {
    try {
      const text = await (await fetch(`data/briefs/${opponent}.md`)).text();
      briefCache[opponent] = text;
    } catch (error) {
      host.textContent = 'No brief generated for this opponent yet.';
      return;
    }
  }
  host.innerHTML = markdown(briefCache[opponent]);
  wireBriefButtons();
}

function wireBriefButtons() {
  const copy = $('#btn-copy');
  const print = $('#btn-print');
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(briefCache[state.opponentId] || '');
      toast('Brief copied as markdown.');
    } catch (error) {
      toast('Copy blocked by the browser — select the text instead.');
    }
  };
  print.onclick = () => window.print();
}

/* Tiny markdown renderer: headings, tables, bold, italics, lists, rules. */
function markdown(text) {
  const escape = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const inline = (s) => escape(s)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|\s)_([^_]+)_/g, '$1<em>$2</em>');

  const lines = text.split('\n');
  const out = [];
  let listKind = null;
  let table = null;

  const flushTable = () => {
    if (!table) return;
    const [head, ...rows] = table;
    out.push('<table><thead><tr>' + head.map((c) => `<th>${inline(c)}</th>`).join('') + '</tr></thead><tbody>'
      + rows.map((r) => '<tr>' + r.map((c) => `<td>${inline(c)}</td>`).join('') + '</tr>').join('')
      + '</tbody></table>');
    table = null;
  };
  const flushList = () => {
    if (listKind) { out.push(listKind === 'ol' ? '</ol>' : '</ul>'); listKind = null; }
  };

  for (const raw of lines) {
    const line = raw.trimEnd();
    if (/^\|/.test(line)) {
      const cells = line.split('|').slice(1, -1).map((c) => c.trim());
      if (cells.every((c) => /^-{3,}$/.test(c))) continue;
      if (!table) table = [];
      table.push(cells);
      continue;
    }
    flushTable();
    if (!line.trim()) { flushList(); continue; }
    if (/^###\s/.test(line)) { flushList(); out.push(`<h3>${inline(line.slice(4))}</h3>`); continue; }
    if (/^##\s/.test(line)) { flushList(); out.push(`<h2>${inline(line.slice(3))}</h2>`); continue; }
    if (/^#\s/.test(line)) { flushList(); out.push(`<h1>${inline(line.slice(2))}</h1>`); continue; }
    if (/^---+$/.test(line)) { flushList(); out.push('<hr />'); continue; }
    if (/^[-*]\s/.test(line)) {
      if (listKind !== 'ul') { flushList(); out.push('<ul>'); listKind = 'ul'; }
      out.push(`<li>${inline(line.slice(2))}</li>`);
      continue;
    }
    if (/^\d+\.\s/.test(line)) {
      if (listKind !== 'ol') { flushList(); out.push('<ol>'); listKind = 'ol'; }
      out.push(`<li>${inline(line.replace(/^\d+\.\s/, ''))}</li>`);
      continue;
    }
    flushList();
    out.push(`<p>${inline(line)}</p>`);
  }
  flushTable();
  flushList();
  return out.join('\n');
}

/* ---------------------------------------------------------------- misc */
function switchTab(tab) {
  window.scrollTo({ top: 0, behavior: 'instant' });
  document.querySelectorAll('.tabs button[data-tab]').forEach((b) => b.classList.toggle('active', b.dataset.tab === tab));
  document.querySelectorAll('.panel').forEach((p) => p.classList.toggle('active', p.id === `panel-${tab}`));
  if (tab === 'brief') renderBrief();
  if (tab === 'scouting') renderScouting();
}

function toast(message) {
  const node = $('#toast');
  node.textContent = message;
  node.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.remove('show'), 2600);
}

function saveState() {
  if (!state) return;
  try {
    sessionStorage.setItem('draftdesk.state', JSON.stringify(state));
  } catch (error) { /* private mode */ }
}

function restoreState() {
  try {
    const raw = sessionStorage.getItem('draftdesk.state');
    if (!raw) { state = newSeries({ opponentId: $('#opponent').value, ourTeam: analysis.ourTeam }); return; }
    const saved = JSON.parse(raw);
    if (saved && saved.opponentId && analysis.opponents[saved.opponentId]) {
      state = saved;
      $('#format').value = saved.format;
      $('#mode').value = saved.mode;
      $('#side').value = saved.ourSide;
      $('#opponent').value = saved.opponentId;
      return;
    }
  } catch (error) { /* fall through */ }
  state = newSeries({ opponentId: $('#opponent').value, ourTeam: analysis.ourTeam });
}

export { markdown };
