let S = null;
let TAB = 'fleet';
let DOM_TAB = null;
var planDest = null, planGood = null, planQty = '0';

async function refresh() {
  try {
    const r = await fetch('/api/state');
    S = await r.json();
    if (!planDest) planDest = S.systems[0];
    if (!planGood) planGood = S.goods[0];
    draw();
  } catch (e) {}
}

async function act(action, extra) {
  const body = Object.assign({action: action}, extra || {});
  const r = await fetch('/api/action', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body)
  });
  const j = await r.json();
  if (j.state) S = j.state;
  if (j.error) alert(j.error);
  draw();
}

function setTab(t) { TAB = t; draw(); }
function menuGo(t) { document.getElementById('mainMenu').open = false; setTab(t); }
function menuAct(a, e) { document.getElementById('mainMenu').open = false; act(a, e); }

document.addEventListener('click', (ev) => {
  const m = document.getElementById('mainMenu');
  if (m && m.open && !m.contains(ev.target)) m.open = false;
});

async function openSlots(mode) {
  window.SLOT_MODE = mode;
  const r = await fetch('/api/slots');
  const slots = await r.json();
  document.getElementById('slotTitle').textContent =
    mode === 'save' ? 'Save game' : 'Load game';
  let h = '';
  for (const s of slots) {
    h += '<div class="rowline">Slot ' + s.n + ' — ' + s.desc + ' ' +
      '<button ' + ((mode === 'load' && !s.exists) ? 'disabled ' : '') +
      'onclick="pickSlot(' + s.n + ')">' + (mode === 'save' ? 'Save' : 'Load') + '</button></div>';
  }
  document.getElementById('slotList').innerHTML = h;
  document.getElementById('slotModal').style.display = 'block';
  document.getElementById('mainMenu').open = false;
}
function closeSlots() { document.getElementById('slotModal').style.display = 'none'; }
function pickSlot(n) { closeSlots(); act(window.SLOT_MODE, {slot: n}); }

function opt(values, cur) {
  return values.map(v => '<option ' + (v === cur ? 'selected' : '') + '>' + v + '</option>').join('');
}

function statusText() {
  return 'Day ' + S.day + '/' + S.days_total + '  ' + S.clock +
         '   $' + Math.round(S.cash).toLocaleString() +
         '   NW $' + Math.round(S.nw).toLocaleString() + '\n' +
         'Fleet ' + S.ships.filter(x => x.docked).length + '/' + S.ships.length +
         ' docked   Crew ' + S.crew +
         (S.paused ? '   PAUSED' : '') + '   x' + S.time_scale +
         (S.over ? '   — ' + S.reason : '');
}

function draw() {
  if (!S) return;
  document.getElementById('status').textContent = statusText();
  document.getElementById('btnPause').textContent = S.paused ? 'Resume' : 'Pause';
  document.getElementById('menuPause').textContent = S.paused ? 'Resume' : 'Pause';
  for (const t of ['fleet','cargo','market','contracts','map','shipyard','route'])
    document.getElementById('tab-' + t).className = (t === TAB ? 'on' : '');

  const content = document.getElementById('content');
  if (TAB === 'route') {
    if (DOM_TAB !== 'route') { content.innerHTML = routeSkeleton(); DOM_TAB = 'route'; }
    updateRoute();
  } else {
    DOM_TAB = TAB;
    if (TAB === 'fleet') content.innerHTML = renderFleet();
    else if (TAB === 'cargo') content.innerHTML = renderCargo();
    else if (TAB === 'market') content.innerHTML = renderMarket();
    else if (TAB === 'contracts') content.innerHTML = renderContracts();
    else if (TAB === 'map') content.innerHTML = renderMap();
    else if (TAB === 'shipyard') content.innerHTML = renderShipyard();
  }
  document.getElementById('log').textContent = (S.log || []).join('\n');
}

function focusShip(i) { act('focus', {index:i}); }
function refuel(i) { act('refuel', {index:i}); }
function jumpToShip(i) { act('focus', {index:i}); setTab('map'); }
function sendFocus(dest) { act('send', {index:S.focus, dest:dest}); }
function buy(g, q) { act('buy', {good:g, qty:q}); }
function sell(g, q) { act('sell', {good:g, qty:q}); }
function accept(i) { act('accept', {index:i}); }
function deliver(i) { act('deliver', {index:i}); }
function dropC(i) { act('drop', {index:i}); }
function unloadAll() { act('deliver_all'); }
function upg(k) { act('buy_upgrade', {key:k}); }
function buyClass(k) { act('buy_ship', {cls:k}); }
function planRemove(i) { act('plan_remove', {index:i}); }
function planAddGo(lanes) { act('plan_go', {dest:planDest, lanes:lanes}); }
function planAddTrade(kind) { act('plan_add', {kind:kind, arg:planGood, qty:Number(planQty)||0}); }
function planAddSimple(kind) { act('plan_add', {kind:kind, arg:'', qty:0}); }

function stockBar(st) {
  const n = Math.max(0, Math.min(8, Math.round(8 * st / (S.stock_target * 1.5))));
  return '▇'.repeat(n) + '▁'.repeat(8 - n);
}

function refineStart() {
  const max = S.refinery.max_out;
  if (max <= 0) { alert('Not enough ore aboard.'); return; }
  const q = prompt('Metal to make (max ' + max + ')', String(Math.min(10, max)));
  if (q === null) return;
  act('refine', {qty: Number(q) || 0});
}

function renderFleet() {
  return S.ships.map(s => {
    const where = s.travel ? ('-> ' + s.travel.dest + ' ' + s.travel.pct + '% (ETA ' + s.travel.eta + 's)') : ('@ ' + s.loc);
    const ups = Object.keys(s.upgrades).map(k => k + ' Lv' + s.upgrades[k]).join(', ') || 'none';
    return '<div class="card">' +
      '<div><b>' + s.name + '</b> (' + s.class_name + ')' + (s.focus ? ' ★' : '') + ' — ' + where + '</div>' +
      '<div>Fuel ' + s.fuel + '/' + s.tank + ' · Cargo ' + s.shipped + '/' + s.cap + ' · Speed x' + s.speed.toFixed(2) + '</div>' +
      '<div class="small">Upgrades: ' + ups + '</div>' +
      '<div><button ' + (s.focus ? 'disabled ' : '') + 'onclick="focusShip(' + s.i + ')">Select</button>' +
      '<button ' + (s.docked ? '' : 'disabled ') + 'onclick="refuel(' + s.i + ')">Refuel</button>' +
      '<button ' + (s.docked ? '' : 'disabled ') + 'onclick="jumpToShip(' + s.i + ')">Jump</button></div>' +
      '</div>';
  }).join('');
}

function renderCargo() {
  const f = S.focus_ship;
  const docked = f.docked;
  const manu = S.manufactured || [];
  let h = '<div><b>' + f.name + ' @ ' + f.loc + '</b>' + (docked ? '' : ' (in transit — no trading)') + '</div>';
  h += '<table><tr><th>Good</th><th>Buy</th><th>Sell</th><th>Aboard</th><th>Stock</th><th></th></tr>';
  for (const m of S.market) {
    const st = S.stock_grid[f.loc][m.good];
    h += '<tr><td>' + m.good + '</td><td>$' + m.buy + '</td><td>$' + m.sell + '</td><td>' + m.aboard + '</td>' +
      '<td>' + st + '<div class="small">' + stockBar(st) + '</div></td><td>' +
      (manu.includes(m.good)
        ? '<span class="small">refine only</span>'
        : '<button ' + (docked ? '' : 'disabled ') + 'onclick="buy(\'' + m.good + '\',1)">Buy1</button>' +
          '<button ' + (docked ? '' : 'disabled ') + 'onclick="buy(\'' + m.good + '\',null)">Max</button>') +
      '<button ' + (docked ? '' : 'disabled ') + 'onclick="sell(\'' + m.good + '\',1)">Sell1</button>' +
      '<button ' + (docked ? '' : 'disabled ') + 'onclick="sell(\'' + m.good + '\',null)">All</button>' +
      '</td></tr>';
  }
  h += '</table>';
  h += '<div class="small">Cargo ' + f.shipped + '/' + f.cap + ' · Space ' + (f.cap - f.shipped) + ' · Cash $' + Math.round(S.cash).toLocaleString() + '</div>';

  if (docked && S.refinery.rate) {
    h += '<div class="rowline"><b>Refinery — ' + f.loc + '</b> (' + S.refinery.rate +
         ' metal/day · $' + S.refinery.fee + '/batch) · 2 ore → 1 metal · max batch ' +
         S.refinery.max_out + '</div>';
    h += '<div class="rowline"><button onclick="refineStart()">Start batch</button>' +
         '<button onclick="act(\'collect_refined\')">Collect ' + S.refinery.warehouse + ' metal</button></div>';
    for (const j of S.refinery.jobs) {
      h += '<div class="small">Batch at ' + j.system + ': ' + j.out_qty + ' metal — ' + j.days + 'd left</div>';
    }
    if (S.refinery.busy) h += '<div class="small">Refinery busy here.</div>';
  }
  return h;
}

function renderMarket() {
  let h = '<div class="small">Green = cheapest, red = dearest, ? = uncharted. You sell at 90%.</div>';
  h += '<table><tr><th></th>';
  for (const s of S.systems) h += '<th>' + s + '</th>';
  h += '</tr>';
  for (const gd of S.goods) {
    const vals = S.systems.map(s => S.grid[s][gd]).filter(v => v !== null);
    const mn = Math.min(...vals), mx = Math.max(...vals);
    h += '<tr><td>' + gd + '</td>';
    for (const s of S.systems) {
      const v = S.grid[s][gd];
      if (v === null) h += '<td class="muted">?</td>';
      else h += '<td class="' + (v === mn ? 'cheap' : (v === mx ? 'dear' : '')) + '">$' + v +
                '<div class="small">' + stockBar(S.stock_grid[s][gd]) + ' ' + S.stock_grid[s][gd] + '</div></td>';
    }
    h += '</tr>';
  }
  return h + '</table>';
}

function renderContracts() {
  let h = '<div class="small">Reputation: ' +
    Object.entries(S.rep).map(([k, v]) => k + ' ' + (v >= 0 ? '+' : '') + v +
      (S.rep_tiers ? ' (' + S.rep_tiers[k] + ')' : '')).join('   ') + '</div>';
  h += '<h3>Offers here</h3>';
  if (!S.offers.length) h += '<div class="small">No offers posted (dock to view).</div>';
  for (const c of S.offers) {
    h += '<div class="rowline"><b>' + c.kind + (c.chain ? ' ↳' : '') + '</b> ' +
         c.qty + ' ' + c.good + ' -> ' + c.dest +
         ' · $' + c.pay.toLocaleString() + ' · bond $' + (c.deposit || 0).toLocaleString() +
         ' · ' + c.days + 'd ' +
         '<button onclick="accept(' + c.i + ')">Accept</button></div>';
  }
  h += '<h3>Active contracts</h3>';
  if (!S.active.length) h += '<div class="small">No active contracts yet.</div>';
  for (const c of S.active) {
    h += '<div class="rowline"><b>' + c.kind + (c.chain ? ' ↳' : '') + '</b> ' +
         c.good + ' x' + c.qty + ' -> ' + c.dest +
         ' · ' + c.delivered + '/' + c.qty + ' · $' + c.pay.toLocaleString() +
         ' · bond $' + (c.deposit || 0).toLocaleString() +
         ' · ' + c.days + 'd <b>' + (c.ready ? 'READY' : 'need cargo') + '</b> ' +
         '<button ' + (c.ready ? '' : 'disabled ') + 'onclick="deliver(' + c.i + ')">Deliver</button>' +
         '<button onclick="dropC(' + c.i + ')">Drop</button></div>';
  }
  h += '<button onclick="unloadAll()">Unload all here</button>';
  return h;
}

function mapXY(name) {
  const p = S.layout[name];
  return [6 + p[0] * 88, 6 + (1 - p[1]) * 88];
}
function _rgba(c) {
  return 'rgba(' + Math.round(c[0] * 255) + ',' + Math.round(c[1] * 255) + ',' +
         Math.round(c[2] * 255) + ',' + (c.length > 3 ? c[3] : 1) + ')';
}

function renderMap() {
  const f = S.focus_ship;
  const jmap = {};
  for (const j of S.jumps) jmap[j.dest] = j;

  let h = '<div class="small">Tap a system to send <b>' + f.name +
          '</b>. Lane jumps are cheaper.</div>';
  h += '<svg viewBox="0 0 100 100" class="starmap">';

  for (const [a, b] of S.lanes) {
    const [x1, y1] = mapXY(a), [x2, y2] = mapXY(b);
    h += '<line class="lane" x1="' + x1.toFixed(1) + '" y1="' + y1.toFixed(1) +
         '" x2="' + x2.toFixed(1) + '" y2="' + y2.toFixed(1) + '"/>';
  }
  for (const name of S.systems) {
    const [x, y] = mapXY(name);
    const known = S.explored.includes(name);
    const col = known ? _rgba(S.colors[name]) : '#5a6579';
    const j = jmap[name];
    const can = j && f.docked && !S.over;
    const ring = S.ships.some(s => s.docked && s.loc === name);
    h += '<g ' + (can ? 'onclick="sendFocus(\'' + name + '\')" ' : '') +
         'style="cursor:' + (can ? 'pointer' : 'default') + '">';
    if (ring) h += '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) +
                   '" r="5.5" fill="none" stroke="#5ce08a" stroke-width=".8"/>';
    h += '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="3" fill="' + col + '"/>';
    h += '<text x="' + x.toFixed(1) + '" y="' + (y - 4).toFixed(1) +
         '" text-anchor="middle">' + (known ? name : '?') + '</text>';
    if (j) h += '<text class="sub" x="' + x.toFixed(1) + '" y="' + (y + 6).toFixed(1) +
                '" text-anchor="middle">' + j.cost + 'f ~' + j.dur + 's</text>';
    h += '</g>';
  }
  for (let i = 0; i < S.ships.length; i++) {
    const s = S.ships[i];
    let [x, y] = mapXY(s.loc);
    if (s.travel) {
      const [ax, ay] = mapXY(s.loc), [bx, by] = mapXY(s.travel.dest);
      const t = s.travel.pct / 100;
      x = ax + (bx - ax) * t;
      y = ay + (by - ay) * t;
    }
    h += '<rect x="' + (x - 1.3).toFixed(1) + '" y="' + (y - 1.3).toFixed(1) +
         '" width="2.6" height="2.6" fill="#fff"/>';
    h += '<text class="sub" x="' + (x + 2).toFixed(1) + '" y="' + (y - 2).toFixed(1) +
         '">' + (i + 1) + '</text>';
  }
  h += '</svg>';
  return h;
}

function renderShipyard() {
  const f = S.focus_ship, sh = S.ships[S.focus];
  let h = '<div><b>' + sh.name + '</b> · ' + sh.class_name + ' — Cap ' + sh.cap +
          ' · Tank ' + sh.tank + ' · Speed x' + sh.speed.toFixed(2) + '</div>';
  h += '<h3>Upgrades (focused ship)</h3>';
  for (const u of S.upgrades) {
    h += '<button ' + (u.can ? '' : 'disabled ') + 'onclick="upg(\'' + u.key + '\')">' +
         u.name + ' Lv' + u.level + '/' + u.max + ' · $' + u.cost + '</button>';
  }
  h += '<h3>Buy ship</h3>';
  for (const c of S.classes) {
    h += '<button ' + (c.can ? '' : 'disabled ') + 'onclick="buyClass(\'' + c.key + '\')">' +
         c.name + ' · ' + c.cap + ' cap · x' + c.speed + ' · $' + c.cost.toLocaleString() + '</button>';
  }
  h += '<div class="small">New ships spawn at ' + f.loc + '. Cash $' + Math.round(S.cash).toLocaleString() + '.</div>';
  return h;
}

function routeSkeleton() {
  return '<div id="r-head"></div>' +
    '<div id="r-steps"></div>' +
    '<div class="rowline"><select id="r-dest" onchange="planDest=this.value">' +
      opt(S.systems, planDest) + '</select>' +
      '<button onclick="planAddGo(true)">Go lane</button>' +
      '<button onclick="planAddGo(false)">Go direct</button></div>' +
    '<div class="rowline"><select id="r-good" onchange="planGood=this.value">' +
      opt(S.goods, planGood) + '</select>' +
      '<input id="r-qty" type="number" min="0" style="width:64px" value="' + planQty +
      '" oninput="planQty=this.value">' +
      '<button onclick="planAddTrade(\'buy\')">Add buy</button>' +
      '<button onclick="planAddTrade(\'sell\')">Add sell</button></div>' +
    '<div class="rowline">' +
      '<button onclick="planAddSimple(\'deliver\')">Add deliver</button>' +
      '<button onclick="planAddSimple(\'refuel\')">Add refuel</button>' +
      '<button onclick="act(\'plan_remove_last\')">Remove last</button>' +
      '<button onclick="act(\'plan_clear\')">Clear</button>' +
      '<button onclick="act(\'plan_retry\')">Retry</button></div>' +
    '<div class="rowline">' +
      '<button onclick="act(\'plan_start\')">Enact route</button>' +
      '<button onclick="act(\'plan_stop\')">Stop route</button></div>' +
    '<div class="small" id="r-fuel"></div>' +
    '<div style="color:#ff9b5c" id="r-blocked"></div>';
}

function updateRoute() {
  const f = S.focus_ship;
  document.getElementById('r-head').innerHTML =
    '<b>Route for ' + f.name + ' @ ' + f.loc + '</b> — [' + S.plan_state + ']';
  let sh = '';
  if (!S.plan.length) sh = '<div class="small">No steps yet.</div>';
  for (const st of S.plan) {
    sh += '<div class="rowline">' + (st.i + 1) + '. ' + st.text +
          ' <span class="small">' + st.status + '</span> ' +
          '<button onclick="planRemove(' + st.i + ')">X</button></div>';
  }
  document.getElementById('r-steps').innerHTML = sh;
  document.getElementById('r-fuel').innerHTML =
    'Fuel ' + f.fuel + '/' + f.tank + ' · plan needs ' + S.est.total +
    ' · off-lane jumps: ' + S.est.offlane +
    (S.est.ok ? '' : ' · <b>NOT ENOUGH FUEL — add a refuel step</b>');
  document.getElementById('r-blocked').textContent =
    S.plan_blocked ? ('BLOCKED: ' + S.plan_blocked) : '';
}

setInterval(refresh, 300);
refresh();
