/* 大富豪・七並べ・神経衰弱の絵と操作。Table.add で table.js に足す。
   手札のあるゲームを1つのPCで何人も遊ぶときは、番になるたびに手札をふせ、本人が「手札を見る」を押すと開く */
'use strict';
{
const { D, $, esc, set, cl, pno, turnOf, tag, clock, card, back } = Table.kit;
let st = null, my = null, pick = new Set(), cur = 0, zone = 'hand', btn = 'b-put', key = '', seen = '', sent = '', none = '', hand = [];      // pick=えらんだカード cur=コントローラーで選んでいる場所 seen=手札を開いた番 sent=もう決めた番
const now = () => my.id + ':' + st.tn, mine = () => st.turn >= 0 && my.no.has(st.s[st.turn][0]), ok = c => st.ok?.includes(c), can = () => mine() && !!st.ok && sent !== now();
const open = () => !my.multi || seen === now(), stuck = () => can() && open() && !st.ok.length, STUCK = '（出せるカードがない）';

/* ---------- 同じところ ---------- */
function build(t) { t.innerHTML = '<div id="foes"></div><div id="mid"></div><div id="hand"></div><div id="btns"></div>'; pick.clear(); cur = 0; key = seen = sent = none = ''; }
function seats(low) {
  const f = $('foes'); while (f.children.length < st.s.length) f.append(document.createElement('div')); while (f.children.length > st.s.length) f.lastChild.remove();
  st.s.forEach(([id, name, cpu, away, n, last, place, score], i) => {
    const e = f.children[i], on = st.turn === i; e.dataset.id = id; e.className = `seat${on ? ' on' : ''}${st.ph === 'play' && (place || st.out?.[i]) ? ' off' : ''}`;
    set(e, `<div class="nm">${pno(id)}<b>${esc(name)}</b></div><small>${!my.multi && my.no.has(id) ? '自分' : cpu ? 'コンピューター' : tag(my.look(id))}${st.cl?.[i] ? '・' + esc(st.cl[i]) : ''}</small>${low(i, n, score)}
      <div class="la">${st.ph === 'show' ? `<span class="won">${place}位</span>` : away ? '切断中' : on ? (cpu ? '考えている…' : '番 ' + clock(true)) : esc(last)}</div>`);
  });
}
const who = () => st.ph === 'show' ? st.s.filter(s => s[6] === 1).map(s => s[1]).join('と') + 'が1位' : st.turn < 0 ? '' : turnOf(st.s[st.turn][0], st.s[st.turn][1]);
const round = () => st.max > 1 ? `${+st.no}/${+st.max}回目　` : '';
function buttons(list) {               // [id, 文字, 使えるか, 種類]
  if (st.ph === 'show') list = [['b-next', sent === now() ? 'ほかの人を待っている' : '次へ', sent !== now(), '']];
  set($('btns'), list.map(([id, t, on, c]) => `<button id="${id}" class="${c || ''}" ${on ? '' : 'disabled'}>${t}</button>`).join(''));
}
/* 手札。list=自分のカード。番でないときも、1人なら見える */
function cards() {
  const h = $('hand'), k = now(); if (key !== k) { key = k; pick.clear(); zone = 'hand'; btn = 'b-put'; }
  if (st.ok && !st.ok.length && none !== k) { none = k; zone = 'btn'; btn = 'b-pass'; }      // 出せるカードがなければ、はじめから「パス」を選んでおく
  const hide = my.multi && (!mine() || !open()); hand = hide || !st.hc ? [] : st.hc; cur = cl(cur, 0, Math.max(0, hand.length - 1)); for (const c of pick) if (!hand.includes(c)) pick.delete(c);
  h.style.setProperty('--n', Math.max(8, hand.length));
  if (hide) return set(h, mine() ? `<p>${pno(my.id)}<b>${esc(st.s[st.turn][1])}</b>の番。ほかの人は、画面を見ないで。</p>` : '<p><small>番になったら、手札を開ける</small></p>');
  const html = hand.map(c => card(c).replace('<div class="card', `<button data-c="${c}" class="card${can() && ok(c) ? ' can' : ' no'}${pick.has(c) ? ' up' : ''}`).replace(/<\/div>$/, '</button>')).join('');
  if (h.html !== html) { const f = document.activeElement?.dataset?.c; set(h, html); if (f) h.querySelector(`[data-c="${f}"]`)?.focus(); }
}
function mark() {
  for (const e of document.querySelectorAll('#hand .cur,#btns .sel,#mid .cur')) e.classList.remove('cur', 'sel'); if (!my.pad) return;
  if (st.ph === 'show') return $('b-next')?.classList.add('sel'); if (!mine()) return;
  if (st.g === 'memory') return $('mid').children[cur]?.classList.add('cur');
  if ($('b-open')) return $('b-open').classList.add('sel');
  if (zone === 'hand' && hand.length) $('hand').children[cur]?.classList.add('cur'); else $(btn)?.classList.add('sel');
}
function send(w, v) { sent = now(); my.send(w, [st.tn, v]); again(); }
const again = () => { GAME[st.g].draw(st, my); };
const cover = list => my.multi && mine() && !open() ? [['b-open', '手札を見る', true, 'go']] : list;

/* ---------- 大富豪 ---------- */
const num = c => c === 52 ? -1 : c >> 2;
function good() {                      // 出せるカードかは server の ok、ここでは組み合わせだけを見る
  const p = [...pick], n = st.give || st.f.length; if (!p.length || !p.every(ok)) return false;
  return st.give ? p.length === n : (!n || p.length === n) && new Set(p.map(num).filter(x => x >= 0)).size <= 1;
}
/* 1まい押すと、同じ数字をまとめて選ぶ。もう一度押すと外れる */
function choose(c) {
  if (!can() || !ok(c)) return; const n = st.f.length;
  if (pick.has(c)) pick.delete(c);
  else if (st.give) { if (pick.size >= st.give) pick.delete([...pick][0]); pick.add(c); }
  else {
    const have = [...pick], same = have.length && (c === 52 || have.every(x => x === 52 || num(x) === num(c)));
    if (same && (!n || have.length < n)) pick.add(c);
    else if (same && c !== 52) { pick.delete(have.find(x => x !== 52)); pick.add(c); }
    else {
      const all = c === 52 ? [52] : hand.filter(x => num(x) === num(c) && ok(x)); pick = new Set([c, ...all.filter(x => x !== c)].slice(0, n || 4));
      if (n > pick.size && c !== 52 && hand.includes(52)) pick.add(52);
    }
  }
  again();
}
/* カードの強さの順。場のカードに勝てない数字は、うすくする */
const ORDER = [3, 4, 5, 6, 7, 8, 9, 10, 'J', 'Q', 'K', 'A', 2];
function order() {
  const o = st.rev ? [...ORDER].reverse() : ORDER, c = st.f.find(c => c !== 52), at = c === undefined ? st.f.length ? 13 : -1 : o.indexOf(ORDER[((c >> 2) + 12) % 13]);
  return `<p class="order${st.rev ? ' back' : ''}"><small>弱い</small>${o.map((t, i) => `<i class="${i > at ? 'on' : ''}">${t}</i>`).join('')}<small>強い</small></p>`;
}
const daifugo = {
  build, draw(s, m) {
    st = s; my = m; seats((i, n, score) => `<span class="ch">${+n}まい</span><small>${+score}点</small>`); cards();
    const f = st.f, last = st.who >= 0 && f.length ? st.s[st.who][1] : '';
    set($('mid'), `<div class="cs">${f.length ? f.map(card).join('') : '<div class="card slot"></div>'}</div><p>${st.give ? (can() && open() ? `いらないカードを${st.give}まい選んで、わたす` : 'カードの交換中') : last ? `${esc(last)}が出した` : '何を出してもよい'}</p>${order()}${st.rev || st.lock.length ? `<p>${st.rev ? '<b class="rev">革命中</b> ' : ''}${st.lock.length ? `<b class="rev lock">しばり：${st.lock.map(m => '♠♥♦♣'[m]).join('')}だけ</b>` : ''}</p>` : ''}`);
    const on = can(); buttons(cover([['b-put', st.give ? 'わたす' : pick.size > 1 ? `${pick.size}まい出す` : '出す', on && good(), 'go'], ['b-pass', 'パス', on && !!f.length && !st.give, stuck() ? 'hot' : '']])); mark();
    return round() + who() + (stuck() ? STUCK : '');
  }, press,
};

/* ---------- 七並べ ---------- */
const cardOf = (n, m) => ((n + 11) % 13) * 4 + m, NUM = ['A', 2, 3, 4, 5, 6, 7, 8, 9, 10, 'J', 'Q', 'K'];
const sevens = {
  build, draw(s, m) {
    st = s; my = m; seats((i, n, score) => `<span class="ch">${+n}まい</span><small>パス ${+st.ps[i]}/${D.PASS}${st.max > 1 ? `　${+score}点` : ''}</small>`); cards();
    const line = new Set(st.line);
    set($('mid'), `<div class="line">${['♠', '♥', '♦', '♣'].map((x, m) => NUM.map((t, i) => { const c = cardOf(i + 1, m), on = line.has(c); return `<i class="${on ? 'on' : ''}${m === 1 || m === 2 ? ' r' : ''}${c === st.new ? ' new' : ''}">${t}<small>${x}</small></i>`; }).join('')).join('')}</div>`);
    const on = can(), me = st.s.findIndex(x => x[0] === my.id), left = D.PASS - (st.ps[me] ?? 0); buttons(cover([['b-pass', left > 0 ? `パス（あと${left}回）` : 'パスすると失格', on, left <= 0 ? 'bad' : stuck() ? 'hot' : '']])); if (btn === 'b-put') btn = 'b-pass'; mark();
    return round() + who() + (stuck() ? STUCK : '');
  }, press,
};

/* ---------- 神経衰弱 ---------- */
let cols = 9;
function fit() {                       // 画面の形に合わせて、いちばん大きくなる列の数にする
  const m = $('mid'), n = st?.bd?.length; if (!m || !n) return; const W = m.clientWidth - 8, H = m.clientHeight - 8; let best = 0;
  for (let c = 4; c <= 13; c++) { const w = Math.min((W - (c - 1) * 6) / c, (H - (Math.ceil(n / c) - 1) * 6) / Math.ceil(n / c) / 1.4); if (w > best) { best = w; cols = c; } }
  m.style.setProperty('--w', Math.floor(Math.min(best, 92)) + 'px'); m.style.gridTemplateColumns = `repeat(${cols},var(--w))`;
}
addEventListener('resize', () => { if (st?.g === 'memory') fit(); });
const memory = {
  build(t) { build(t); $('btns').hidden = $('hand').hidden = true; cur = 0; },
  draw(s, m) {
    st = s; my = m; seats((i, n, score) => `<span class="ch">${+score}組</span>`); const g = $('mid'), n = st.bd.length;
    if (g.children.length !== n) { g.innerHTML = ''; for (let i = 0; i < n; i++) { const b = document.createElement('button'); b.dataset.k = i; g.append(b); } }
    fit(); const on = mine() && sent !== now();
    st.bd.forEach((c, i) => { const b = g.children[i], w = c >= 0 ? card(c) : c < -1 ? '' : back({ back: D.BACKS[0][1] }, 0); if (b.html !== w) set(b, w); b.className = c < -1 ? 'gone' : c >= 0 ? (st.hit ? 'face hit' : 'face') : on ? 'can' : ''; b.setAttribute('aria-label', c >= 0 ? b.textContent : c < -1 ? '取ったあと' : `${i + 1}番目のカード`); });
    $('btns').hidden = st.ph !== 'show'; buttons([]); mark();
    return who();
  }, press,
};
const flip = k => { if (mine() && sent !== now() && st.bd[k] === -1) { cur = k; send('flip', k); } };

/* ---------- 操作 ---------- */
addEventListener('click', e => {
  const t = e.target.closest?.('#hand [data-c],#btns button,#mid [data-k]'); if (!t || t.disabled || !st || !GAME[st.g]) return;
  if (t.dataset.k) return flip(+t.dataset.k);
  if (t.dataset.c) { const c = +t.dataset.c; cur = hand.indexOf(c); zone = 'hand'; if (st.g === 'daifugo') choose(c); else if (can() && ok(c)) send('card', c); return; }
  if (t.id === 'b-open') { seen = now(); again(); }
  if (t.id === 'b-put' && good()) send('card', [...pick]);
  if (t.id === 'b-pass') send('pass', 0);
  if (t.id === 'b-next') { sent = now(); my.next([st.tn, 0]); again(); }
});
function press(k) {
  if (st.ph === 'show') return void (k === 'ok' && $('b-next')?.click()); if (!mine()) return;
  if (st.g === 'memory') {
    const n = st.bd.length, d = { left: -1, right: 1, up: -cols, down: cols }[k];
    if (d) { let c = cur + d; while (c >= 0 && c < n && st.bd[c] < -1) c += d; if (c >= 0 && c < n) cur = c; }      // 取ったあとの場所は、とばす
    else if (k === 'ok') return flip(cur);
    else if (k === 'r' || k === 'l') { const l = st.bd.map((c, i) => c === -1 ? i : -1).filter(i => i >= 0); cur = (k === 'r' ? l.find(i => i > cur) ?? l[0] : l.findLast(i => i < cur) ?? l[l.length - 1]) ?? cur; }
    return mark();
  }
  if ($('b-open')) return void ((k === 'ok' || k === 'y') && $('b-open').click());
  if (k === 'y' && my.multi) { seen = ''; return again(); }
  if (k === 'x') return $('b-put')?.click();
  const list = [...document.querySelectorAll('#btns button:not(:disabled)')].map(b => b.id), oks = hand.map((c, i) => ok(c) ? i : -1).filter(i => i >= 0);
  if (k === 'up') zone = 'hand'; else if (k === 'down') { if (list.length) { zone = 'btn'; if (!list.includes(btn)) btn = list[0]; } }
  else if (k === 'left' || k === 'right') { const d = k === 'left' ? -1 : 1; if (zone === 'hand') cur = cl(cur + d, 0, hand.length - 1); else btn = list[cl(list.indexOf(btn) + d, 0, list.length - 1)] || btn; }
  else if ((k === 'l' || k === 'r') && oks.length) { zone = 'hand'; cur = k === 'r' ? oks.find(i => i > cur) ?? oks[0] : oks.findLast(i => i < cur) ?? oks[oks.length - 1]; }
  else if (k === 'ok') return void (zone === 'hand' ? $('hand').children[cur] : $(btn))?.click();
  mark();
}
const GAME = { daifugo, sevens, memory };
for (const g in GAME) Table.add(g, GAME[g]);
}
