/* 卓の絵。届いたようす（st）を、オセロの盤かポーカーの卓に描く。通信は知らない。ほかのゲームは trump.js が Table.add で足す。
   Table.draw(st, my) … my={ id=いま操作する人, no=Map（このPCの人の id → 1P なら 1）, multi=このPCに2人以上, pad=その人がコントローラーか,
     look(id)=階級と個性, send(名前, 値)=ボタンを送る, next(値)=このPCの全員で「次へ」, hand(id)=このPCの人の手札, peek=手札を見ている id の Set, hold(id, 見るか) }
   Table.press(名前) … コントローラーのボタン（いま操作する人の分だけ、main.js が渡す） */
'use strict';
{
const D = DATA, $ = i => document.getElementById(i), cl = (v, a, b) => Math.max(a, Math.min(b, v));
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
/* 中身が変わったときだけ書きかえる（軽くするためと、動きを何度もくり返さないため） */
const set = (e, html) => { if (e.html !== html) e.innerHTML = e.html = html; };
let kind = '', my = null, st = null, end = 0, cells = [], old = '', bar = '', sent = '', cur = 27, sel = 'a-call';      // cur=コントローラーで選んでいるます sel=選んでいるボタン sent=もう打った番（返事がくるまで、同じ番の印を出さない）

const more = {};      // 足したゲーム { build(卓), draw(st, my)→上に出す文字, press(名前) }
function build(g) {
  kind = g; const t = $('table'); t.className = g; old = bar = sent = '';
  if (more[g]) { t.className = 'trump ' + g; more[g].build(t); }
  else if (g === 'othello') {
    t.innerHTML = '<div class="plate" id="plate0"></div><div id="board" role="grid" aria-label="オセロの盤"></div><div class="plate" id="plate1"></div>';
    cells = Array.from({ length: 64 }, (_, i) => { const b = document.createElement('button'); b.className = 'sq'; b.dataset.i = i; b.tabIndex = i ? -1 : 0; b.innerHTML = '<span class="disc"><i></i><i></i></span>'; $('board').append(b); return b; });
  } else t.innerHTML = '<div id="foes"></div><div id="felt"><div class="cs" id="bd"></div><div id="pot"></div></div><div id="mine"></div><div id="acts"></div>';
}
const clock = on => on && st.left !== null ? '<span data-clock></span>' : '';
/* 1つのPCで何人も遊ぶときの、1P・2P の印 */
const pno = id => { const n = my.multi && my.no.get(id); return n ? `<span class="pno" style="background:${D.PLAYER[n - 1]}">${n}P</span>` : ''; };
const turnOf = (id, name) => my.multi && my.no.has(id) ? `${name === my.no.get(id) + 'P' ? '' : my.no.get(id) + 'P '}${name}の番` : id === my.id ? 'あなたの番' : `${name}の番`;
const tag = l => `${esc(l.rank)}${l.title ? '・' + esc(l.title) : ''}`;

/* ---------- オセロ ---------- */
const spot = i => 'ABCDEFGH'[i % 8] + ((i >> 3) + 1);
function othello() {
  const mine = my.no.has(st.who[st.turn]?.[0]), can = new Set(mine && sent !== my.id + st.tn ? st.ok : []);
  st.who.forEach(([id, name, cpu, away], i) => {
    const p = $('plate' + i), l = my.look(id); p.dataset.id = id; p.classList.toggle('on', st.turn === i);
    set(p, `<b>${pno(id)}${esc(name)}${!my.multi && id === my.id ? '（自分）' : ''}</b><small>${cpu ? 'コンピューター' : tag(l)}</small><span class="n"><i></i>${+st.n[i]}</span><small>${away ? '切断中。もどるのを待っている' : st.win === i ? '勝ち' : st.turn === i ? (cpu ? '考えている…' : '番 ' + clock(true)) : ''}</small>`);
  });
  const mark = st.who.map(w => my.look(w[0]).mark), [lx, ly] = [st.last % 8, st.last >> 3];
  cells.forEach((c, i) => {
    const s = st.bd[i], was = old[i], far = Math.max(Math.abs(i % 8 - lx), Math.abs((i >> 3) - ly));
    c.className = 'sq' + (s === '.' ? '' : ' ' + s) + (can.has(i) ? ' can' : '') + (i === st.last ? ' last' : '') + (mine && my.pad && i === cur ? ' cur' : '') + (old && was === '.' && s !== '.' ? ' new' : '');
    const d = c.firstChild; d.style.transitionDelay = old && was !== s && was !== '.' ? far * 55 + 'ms' : '0s';
    if (d.children[0].textContent !== mark[0]) d.children[0].textContent = mark[0]; if (d.children[1].textContent !== mark[1]) d.children[1].textContent = mark[1];
    c.setAttribute('aria-label', spot(i) + (s === 'b' ? ' 黒' : s === 'w' ? ' 白' : can.has(i) ? ' 打てる' : ''));
  });
  old = st.bd;
  return st.win !== null ? (st.why ? st.why : '終わり') + (st.win < 0 ? '：引き分け' : `：${'黒白'[st.win]}の勝ち`) : turnOf(st.who[st.turn][0], st.who[st.turn][1]) + (mine ? `（${'黒白'[st.turn]}）` : '');
}
addEventListener('click', e => { const c = e.target.closest?.('.sq'); if (c?.classList.contains('can')) { sent = my.id + st.tn; my.send('put', [st.tn, +c.dataset.i]); for (const o of cells) o.classList.remove('can'); } });
addEventListener('keydown', e => {      // 矢印で、ますを選ぶ
  const c = e.target.closest?.('.sq'), go = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.code]; if (!c || !go) return;
  e.preventDefault(); const i = +c.dataset.i, n = cl(i % 8 + go[0], 0, 7) + 8 * cl((i >> 3) + go[1], 0, 7); c.tabIndex = -1; cells[n].tabIndex = 0; cells[n].focus();
});

/* ---------- ポーカー ---------- */
const NUM = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A'], SUIT = ['♠', '♥', '♦', '♣'], SAY = ['スペード', 'ハート', 'ダイヤ', 'クラブ'];
const card = (c, i = 0) => c === 52 ? '<div class="card jk" role="img" aria-label="ジョーカー">★<span>JOKER</span></div>' : `<div class="card ${(c & 3) === 1 || (c & 3) === 2 ? 'r' : ''} ${st.w5?.includes(c) ? 'hit' : ''}" style="animation-delay:${i * 90}ms" role="img" aria-label="${SAY[c & 3]}の${NUM[c >> 2]}">${NUM[c >> 2]}<span>${SUIT[c & 3]}</span></div>`;
const back = (l, i) => `<div class="card bk" style="background-color:${l.back};animation-delay:${i * 90}ms" role="img" aria-label="ふせたカード"></div>`;
const small = (id, i) => my.peek.has(id) ? my.hand(id)?.hc?.[i] : undefined;
function seat(el, i, mine) {
  const [id, name, chips, bet, last, cards, fold, out, away, won, cpu] = st.s[i], l = my.look(id), on = st.turn === i;
  if (!el.firstChild) el.innerHTML = '<div class="inf"></div><div class="cs"></div>';
  el.dataset.id = id; el.className = `seat${on ? ' on' : ''}${fold || out ? ' off' : ''}`;
  set(el.firstChild, `<div class="nm">${st.btn === i ? '<span class="d" title="親">D</span>' : ''}${pno(id)}<b>${esc(name)}</b></div><small>${cpu ? 'コンピューター' : tag(l)}</small><span class="ch">${+chips}</span>${bet ? `<small>出した数 ${+bet}</small>` : ''}
    <div class="la">${out ? 'おしまい' : away ? '切断中' : won ? `<span class="won">＋${+won}　${esc(last)}</span>` : on ? (cpu ? '考えている…' : '番 ' + clock(true)) : esc(last)}</div>`);
  const h = mine ? '' : Array.isArray(cards) ? cards.map(card).join('') : Array.from({ length: +cards || 0 }, (_, k) => small(id, k) >= 0 ? card(small(id, k)) : back(l, k)).join(''), c = el.lastChild;
  c.hidden = mine; if (c.no !== st.no) { c.no = st.no; c.html = null; } set(c, h);
}
function poker() {
  const n = st.s.length, me = st.s.findIndex(s => s[0] === my.id), foes = $('foes'), order = Array.from({ length: n }, (_, k) => my.multi ? k : (Math.max(me, 0) + k) % n).filter(i => my.multi || i !== me);      // 1つのPCで何人も遊ぶときは、席を動かさず、全員を上にならべる
  while (foes.children.length < order.length) { const e = document.createElement('div'); foes.append(e); } while (foes.children.length > order.length) foes.lastChild.remove();
  order.forEach((i, k) => seat(foes.children[k], i, false));
  set($('bd'), Array.from({ length: 5 }, (_, i) => i < st.bd.length ? card(st.bd[i], i > 2 ? 0 : i) : '<div class="card slot"></div>').join(''));
  set($('pot'), `ポット ${+st.pot}<small>最初に出す数 ${+st.bl[0]}・${+st.bl[1]}</small>`);
  const m = $('mine'); if (!m.firstChild) m.innerHTML = '<div class="cs" id="hc"></div><div class="seat"></div><div id="hn"></div>';
  m.classList.toggle('multi', my.multi); if (my.multi) hidden(st.turn >= 0 && my.no.has(st.s[st.turn][0]) ? st.s[st.turn] : null);
  else if (me >= 0) { seat(m.children[1], me, true); const h = $('hc'); if (h.no !== st.no) { h.no = st.no; h.html = null; } set(h, (st.hc || []).map(card).join('')); set($('hn'), st.hc && !st.s[me][6] ? `<small>いまの役</small><br>${D.HANDS[st.hn] || ''}` : ''); }
  acts(me);
  const s = st.s[st.turn], no = `${+st.no}/${+st.max}回目　`;
  return no + (st.ph === 'show' ? st.s.filter(s => s[9]).map(s => s[1]).join('と') + 'の勝ち' : st.turn < 0 ? '' : turnOf(s[0], s[1]));
}
/* 同じ画面をみんなで見るとき：番の人の手札は、ふせておく。押している間だけ見える */
function hidden(s) {
  const h = $('hc'), see = s && my.peek.has(s[0]) && my.hand(s[0]); if (s) h.dataset.peek = s[0]; else delete h.dataset.peek;
  set(h, !s ? '' : see?.hc ? see.hc.map(card).join('') : back(my.look(s[0]), 0) + back(my.look(s[0]), 1));
  set($('hn'), !s ? '<small>自分の手札は、コントローラーの上のボタンを押している間だけ見える</small>' : `${pno(s[0])}${esc(s[1])}<br><small>${see?.hc ? 'いまの役：' + (D.HANDS[see.hn] || '') : my.pad ? '上のボタンを押している間だけ見える。<br>ほかの人は、画面を見ないで' : 'カードを押している間だけ見える（V キーでもよい）。<br>ほかの人は、画面を見ないで'}</small>`);
}
function acts(me) {
  const a = $('acts'), c = st.ac, key = my.id + st.tn + st.ph + !!c; if (bar === key) return mark(); bar = key;      // 番が変わったときだけ作り直す（つまみを動かしている途中でもどさない）
  if (st.ph === 'show') { a.innerHTML = me >= 0 ? '<button class="wide" id="a-next">次へ</button>' : ''; mark(); return; }
  if (!c) { a.innerHTML = ''; return; }
  const total = st.pot + c.to, on = st.s[me][3] + c.to, put = v => cl(Math.round(v / 10) * 10, c.min, c.max);
  const quick = [['最小', c.min], ['半分', put(on + total / 2)], ['ポット', put(on + total)], ['全部', c.max]];
  a.innerHTML = `<button id="a-fold" ${c.to ? '' : 'disabled'}>降りる</button><button id="a-call">${c.to ? `コール ${c.to}` : 'チェック'}</button>` + (c.max ? `<div id="rz"><div>${quick.map(([t, v]) => `<button data-v="${v}">${t}</button>`).join('')}<input type="range" id="a-n" min="${c.min}" max="${c.max}" step="1" value="${c.min}" aria-label="レイズする数"></div><button id="a-raise"></button></div>` : '<div></div>');
  if (c.max) label(); sel = 'a-call'; mark();
}
/* コントローラーで選んでいるボタンに印を付ける */
function mark() { for (const b of document.querySelectorAll('#acts button')) b.classList.toggle('sel', my.pad && (b.id === sel || b.id === 'a-next')); }
function label() { const n = $('a-n'), v = +n.value, b = $('a-raise'), all = v >= +n.max, r = all ? v : cl(Math.round(v / 10) * 10, +n.min, +n.max); b.dataset.n = r; b.className = all ? 'all' : ''; b.textContent = all ? `全部かける（オールイン ${r}）` : `${st.bd.length && !st.s.some(s => s[3]) ? 'ベット' : 'レイズ'} 合計${r}`; }
addEventListener('input', e => { if (e.target.id === 'a-n') label(); });
addEventListener('click', e => {
  const b = e.target.closest?.('#acts button'); if (!b || b.disabled) return;
  if (b.dataset.v) { $('a-n').value = b.dataset.v; return label(); }
  const n = b.dataset.n; if (b.id === 'a-next') my.next([st.tn, 0]); else my.send(b.id.slice(2), [st.tn, n ? +n : 0]); $('acts').innerHTML = b.id === 'a-next' && st.s.some(s => !s[10] && !s[8] && !my.no.has(s[0])) ? '<p class="wide">ほかの人を待っている</p>' : '';
});

/* 手札を、押している間だけ見る（マウス・指・V キー） */
let held = '';
const peek = id => { if (held && held !== id) my.hold(held, false); held = id; if (id) my.hold(id, true); };
addEventListener('pointerdown', e => { const h = e.target.closest?.('#hc'); if (h?.dataset.peek) { e.preventDefault(); peek(h.dataset.peek); } });
for (const n of ['pointerup', 'pointercancel', 'blur']) addEventListener(n, () => { if (held) peek(''); });
addEventListener('keydown', e => { if (e.code === 'KeyV' && !e.repeat && e.target.tagName !== 'INPUT' && $('hc')?.dataset.peek) peek($('hc').dataset.peek); });
addEventListener('keyup', e => { if (e.code === 'KeyV' && held) peek(''); });

/* ---------- コントローラー ---------- */
const GO = { left: [-1, 0], right: [1, 0], up: [0, -1], down: [0, 1] };
function press(k) {
  if (!st || !my) return; if (more[st.g]) return more[st.g].press(k);
  if (st.g === 'othello') {
    const ok = cells.map((c, i) => c.classList.contains('can') ? i : -1).filter(i => i >= 0); if (!ok.length) return;
    if (GO[k]) cur = cl(cur % 8 + GO[k][0], 0, 7) + 8 * cl((cur >> 3) + GO[k][1], 0, 7);
    else if (k === 'r') cur = ok.find(i => i > cur) ?? ok[0]; else if (k === 'l') cur = ok.findLast(i => i < cur) ?? ok[ok.length - 1];      // 打てる所だけを、順に選ぶ
    else if (k === 'ok') return void (cells[cur].classList.contains('can') && cells[cur].click());
    cells.forEach((c, i) => c.classList.toggle('cur', i === cur)); return;
  }
  if ($('a-next')) return void (k === 'ok' && $('a-next').click());
  const list = ['a-fold', 'a-call', 'a-raise'].filter(i => $(i) && !$(i).disabled), n = $('a-n'); if (!list.length) return;
  if (k === 'left' || k === 'right') sel = list[cl(list.indexOf(sel) + GO[k][0], 0, list.length - 1)];
  else if (k === 'ok') return $(sel)?.click();
  else if (n && (k === 'up' || k === 'down')) { sel = 'a-raise'; n.value = cl(+$('a-raise').dataset.n - GO[k][1] * st.bl[1], +n.min, +n.max); label(); }
  else if (n && (k === 'l' || k === 'r')) { const v = [...document.querySelectorAll('#rz [data-v]')].map(b => +b.dataset.v), x = +$('a-raise').dataset.n; sel = 'a-raise'; n.value = k === 'r' ? v.find(a => a > x) ?? v[v.length - 1] : v.findLast(a => a < x) ?? v[0]; label(); }
  mark();
}

/* ---------- 共通 ---------- */
function draw(s, m) { my = m; st = s; if (kind !== st.g) build(st.g); end = performance.now() + (st.left || 0) * 1000; const t = more[st.g] ? more[st.g].draw(st, my) : st.g === 'poker' ? poker() : othello(); if ($('info').textContent !== t) $('info').textContent = t; tick(); }
function tick() { for (const e of document.querySelectorAll('[data-clock]')) { const t = Math.max(0, Math.ceil((end - performance.now()) / 1000)) + '秒'; if (e.textContent !== t) e.textContent = t; } }
setInterval(tick, 250);
function bubble(id, i) { const p = document.querySelector(`#table [data-id="${CSS.escape(id)}"]`); if (!p || !D.STAMPS[i]) return false; p.querySelector('.bubble')?.remove(); const b = document.createElement('span'); b.className = 'bubble'; b.textContent = D.STAMPS[i]; p.append(b); setTimeout(() => b.remove(), 2600); return true; }
window.Table = { add(g, o) { more[g] = o; }, kit: { D, $, esc, set, cl, pno: id => pno(id), turnOf: (id, name) => turnOf(id, name), tag, clock, card, back }, draw, bubble, press, clear() { kind = ''; held = ''; $('table').innerHTML = ''; }, turn: () => st && (st.g === 'poker' ? !!st.ac : my.no.has((st.s || st.who)[st.turn]?.[0])) };
}
