/* 画面・音・操作。通信は net.js、卓の絵は table.js、階級は rank.js、数字は data.py（DATA）。
   コントローラーの読み取りは pad.js。
   見出し：道具／記録／音／通信／このPCの人／メニュー／コントローラー */
'use strict';
{
const $ = i => document.getElementById(i), D = DATA, cl = (v, a, b) => Math.max(a, Math.min(b, v));
/* 名前など、人から届いた文字を画面に出すときは、必ず esc を通す */
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const rand = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), b => (b % 36).toString(36)).join('');
document.title = D.TITLE;

/* ---------- 記録 ---------- 読み書きは save.js。ここには、記録の中身だけを書く
   pt=階級の点 o=オセロ[勝ち,負け,引き分け] lv=CPUに勝った数（強さごと） hu=人に勝った数 p=ポーカー[回数,1位の数] bh=一番の役 bc=一番のチップ c=ほかのゲーム[回数,1位の数]
   title・mark・back=えらんだ称号・石の紋・カードの裏 host=前につないだ友だちのアドレス */
const person = () => ({ name: '', pt: 0, o: [0, 0, 0], lv: [0, 0, 0], hu: 0, p: [0, 0], bh: 0, bc: 0, c: { daifugo: [0, 0], sevens: [0, 0], memory: [0, 0] }, title: 0, mark: 0, back: 0 });
const fresh = () => ({ v: D.SAVE_V, ...person(), host: '', mute: false, turn: false, sub: [person(), person(), person()] });      // sub=同じPCで遊ぶ 2P〜4P の記録 turn=決定ともどるのボタンを逆にする
/* 読んだ記録を調べて直す。形を変えたときは、ここに「古い形→新しい形」を足す（1→2 は sub、2→3 は c がふえただけなので、ないときは空でよい） */
const num = (v, top = 999999) => Number.isFinite(v) ? cl(Math.round(v), 0, top) : 0, list = (v, k) => Array.from({ length: k }, (_, i) => num(v?.[i]));
function fixOne(o) {
  o = o && typeof o === 'object' ? o : {}; const s = { ...person(), name: String(o.name || '').slice(0, 8), pt: num(o.pt), o: list(o.o, 3), lv: list(o.lv, 3), hu: num(o.hu), p: list(o.p, 2), bh: num(o.bh, 9), bc: num(o.bc) }; for (const g in s.c) s.c[g] = list(o.c?.[g], 2);
  for (const k of ['title', 'mark', 'back']) if (Rank.open[k](s, num(o[k]))) s[k] = num(o[k]);      // まだ使えない物は、もとにもどす
  return s;
}
const fix = o => { const f = fresh(); if (!o || typeof o !== 'object') return f; return { ...f, ...fixOne(o), host: String(o.host || '').slice(0, 200), mute: o.mute === true, turn: o.turn === true, sub: f.sub.map((_, i) => fixOne(o.sub?.[i])) }; };
let S = fresh(); const store = Save.store;

/* ---------- 音 ---------- 音のファイルは使わず、その場で作る */
let ac = null;
function tone(f, t = .15, type = 'sine', v = .15, to = f, wait = 0) {
  if (!ac || S.mute) return; const o = ac.createOscillator(), g = ac.createGain(), n = ac.currentTime + wait;
  o.type = type; o.frequency.setValueAtTime(f, n); o.frequency.exponentialRampToValueAtTime(to, n + t); g.gain.setValueAtTime(v, n); g.gain.exponentialRampToValueAtTime(.001, n + t); o.connect(g).connect(ac.destination); o.start(n); o.stop(n + t);
}
const SFX = {
  put: (_, i, n) => { tone(420, .07, 'triangle', .3, 180); for (let k = 0; k < Math.min(n, 6); k++) tone(520 + k * 60, .05, 'triangle', .1, 300, .1 + k * .055); },
  deal: () => { for (let k = 0; k < 4; k++) tone(1600, .04, 'square', .03, 500, k * .09); }, open: () => tone(1400, .06, 'square', .04, 500),
  bet: () => { tone(2100, .05, 'triangle', .12); tone(2600, .06, 'triangle', .1, 2600, .06); }, check: () => tone(300, .06, 'triangle', .2, 200), fold: () => tone(500, .12, 'triangle', .08, 200),
  win: () => [660, 880].forEach((f, i) => tone(f, .25, 'sine', .12, f, i * .12)), turn: () => tone(990, .22, 'sine', .1), say: () => tone(760, .08, 'sine', .08, 1100),
  card: () => tone(1500, .05, 'square', .05, 600), flip: () => tone(1300, .05, 'square', .04, 700), skip: () => tone(420, .1, 'triangle', .1, 260), cut: () => tone(900, .2, 'triangle', .14, 200), dead: () => tone(260, .35, 'triangle', .16, 90),
  lock: () => tone(700, .12, 'square', .05, 900), fall: () => tone(260, .35, 'triangle', .16, 90),
  rev: () => [330, 440, 660].forEach((f, i) => tone(f, .2, 'square', .05, f, i * .1)), pair: () => [880, 1175].forEach((f, i) => tone(f, .18, 'sine', .12, f, i * .1)),
  end: () => [523, 659, 784].forEach((f, i) => tone(f, .3, 'sine', .15, f, i * .13)),
};
addEventListener('pointerdown', () => { try { ac ||= new (window.AudioContext || window.webkitAudioContext)(); ac.resume(); } catch (e) { } });      // 音は、1回さわったあとでないと鳴らせない

/* ---------- 通信 ---------- */
let lobby = null, room = null, srv = {}, rooms = [], myKey = '', leaving = false, retry = false;
let gid = '', seen = 0, rtt = 0, echo = 0, turn = 0, prize = null, sure = false;      // turn=音を鳴らした番 prize=もらった点と階級 sure=降参を、もう一度たずねている
const me = { id: '' };
let noteNo = 0, busy = false;
let host = '', netMsg = '', view = 'home', swap = null;      // host=友だちのサーバー（空なら自分の） view=メニューのページ swap=入れかえる前の、予備の記録
const say = t => { $('msg').textContent = t; clearTimeout(say.t); say.t = setTimeout(() => { $('msg').textContent = ''; }, 3500); };
const WHY = { full: 'その部屋は満員', playing: 'その部屋は、いま遊んでいる', not_found: '部屋が見つからない', timeout: '返事がない', closed: '通信が切れた' };

async function online() {
  const to = host, l = await Net.connect(to); if (!l || to !== host) return null;
  const why = l.game && l.game !== D.GAME_ID ? 'ちがうゲームのサーバー' : l.version !== D.PROTOCOL ? 'ゲームの版がちがう' : '';
  if (why) { Net.cut(); throw { code: 'other', why: why + (to ? '。友だちと同じ版を使って' : '。ページを開き直して') }; }
  if (lobby !== l) { lobby = l; l.onPeers(c => { const s = c.peers.find(p => p.peer === 'server'); rooms = s?.presence.rooms || []; if (!room && view === 'home') menu(); }, () => { lobby = null; if (!room && !retry) { rooms = []; menu(); } }); }
  return l;
}
/* つなぐ相手を変える。記録はこのページの物なので、どこにつないでも同じ記録を使う。a が空なら、自分のサーバーにもどる */
async function go(a) {
  host = a; lobby = null; rooms = []; view = 'home'; netMsg = a ? '友だちのサーバーにつないでいる…' : ''; Net.cut(); menu();
  let why = '友だちのサーバーにつながらなかった。アドレスと、友だちのサーバーが動いているかを確かめて';
  for (let i = 0; i < 3 && host === a; i++) {
    try { if (await online()) { netMsg = ''; return menu(); } } catch (e) { why = e.why; break; }
    if (host === a) await new Promise(r => setTimeout(r, 1500));
  }
  if (host !== a) return;
  if (!a) { netMsg = ''; return menu(); }
  await go(''); netMsg = why; menu();
}
async function enter(name, make, back) {
  const to = host, l = await online(); if (!l) throw { code: 'closed' };
  if (!back) myKey = rand() + rand();
  const r = await l.join(name, back ? { key: myKey, back: true } : { new: make, key: myKey });
  if (to !== host) { r.leave(); throw { code: 'closed' }; }
  room = r; leaving = false; view = 'home'; gid = back ? gid : ''; seen = 0; P1.cur = null;
  me.id = r.peers().find(p => p.sameTab).peer;
  r.presence({ n: S.name, lk: Rank.pack(S) });
  r.onPeers(c => { if (room === r) got(c.peers); }, () => { if (room === r && !leaving) lost(name); });
}
async function lost(name) {          // 切れたら、自分でつなぎ直す
  room = null; retry = true; menu();
  for (let i = 0; i < 10 && retry; i++) {
    try { await enter(name, false, true); retry = false; say('つながった'); menu(); return; } catch (e) { if (e.code === 'not_found') break; }
    await new Promise(r => setTimeout(r, 3000));
  }
  retry = false; srv = {}; gid = ''; dropAll(); say('部屋にもどれなかった'); menu();
}
function got(peers) {
  const p = peers.find(p => p.peer === 'server')?.presence; if (!p) return;
  const old = srv; srv = p;
  if (p.nt && p.nt[0] !== noteNo) { noteNo = p.nt[0]; say(p.nt[1]); }
  if (p.gid !== gid) { gid = p.gid; turn = 0; if (p.ph === 'play') { view = 'home'; sure = false; prize = null; Table.clear(); } }
  if (p.st && p.st.sq !== seen && p.ph === 'play') { seen = p.st.sq; snap(p.st); }
  if (p.ph === 'end' && old.ph === 'play' && p.res) { SFX.end(); view = 'home'; prize = players().map(q => ({ q, r: Rank.count(q.rec, p.res, q.id) })).filter(a => a.r); if (prize.length) { store(); for (const { q } of prize) q.room?.presence({ lk: Rank.pack(q.rec) }); } }
  if (old.ph !== p.ph || p.ph !== 'play') menu();
}
/* 届いたようすを描いて、「届いた」と返事をする */
function snap(st) {
  if (st.pt) rtt = performance.now() - st.pt;
  P1.cur = { gid, st }; $('net').textContent = rtt ? `通信の遅れ ${Math.round(rtt)}ms` : '';
  const o = { ak: st.sq }, now = performance.now(); if (now - echo > 1000) { echo = now; o.pt = Math.round(now); } room.presence(o);
  draw();
  for (const [k, a, b, c] of st.ev) {
    if (k === 'say') { if (D.STAMPS[c] && !Table.bubble(a, c)) say(`${b}：${D.STAMPS[c]}`); SFX.say(); } else SFX[k]?.(a, b, c);
    if (k === 'pass') say(`${st.who[a][1]}は打てる所がないので、パス`);
    if (k === 'cut') say(`${a}：場を流して、もう一度出せる`);
    if (k === 'rev') say(a ? '革命！ 強さが逆になった' : '革命返し！ 強さがもとにもどった');
    if (k === 'lock') say(`しばり：${a.map(m => '♠♥♦♣'[m]).join('')}だけ出せる`);
    if (k === 'fall') say(`${a}は都落ち。1位になれなかったので、最下位`);
    if (k === 'dead') say(`${a}は失格。手札は、場にならべた`);
    if (k === 'late') say('時間切れなので、かわりに進めた');
  }
}

/* ---------- このPCの人 ---------- 1P はこのページの通信（Net）を使う。2P〜4P は、1人に1本ずつ通信をつなぐ。
   サーバーからは別々の人に見えるので、ネットの友だちとまざっても、そのまま遊べる。
   pad=使うコントローラーの index（null は、マウスとキーボード） cur=いちばん新しいようす { gid, st } */
const P1 = { no: 1, pad: null, cur: null, get id() { return me.id; }, get room() { return room; }, get rec() { return S; } };
let subs = [], adding = false; const peek = new Set();
const players = () => [P1, ...subs], multi = () => subs.length > 0, tagOf = q => `${q.no}P`;
async function add(pad = null) {
  if (!room || srv.ph === 'play' || adding) return;
  if (room.peers().length - 1 >= D.MAX_ROOM) return say('部屋は満員');
  const no = [2, 3, 4].find(n => !subs.some(q => q.no === n)); if (!no) return;
  const q = { no, pad, cur: null, id: '', room: null, name: room.name, key: rand() + rand(), net: makeNet(), get rec() { return S.sub[no - 2]; } };
  if (!q.rec.name) { q.rec.name = no + 'P'; store(); }
  adding = true; subs = [...subs, q].sort((a, b) => a.no - b.no);
  try { await enterSub(q, false); if (pad !== null) Pad.shake(pad); } catch (e) { drop(q); say(WHY[e.code] || '入れなかった'); }
  adding = false; menu();
}
async function enterSub(q, back) {
  const l = await q.net.connect(host); if (!l) throw { code: 'closed' };
  const r = await l.join(q.name, { new: false, key: q.key, back }); if (!subs.includes(q)) { r.leave(); q.net.cut(); return; }
  q.room = r; q.id = r.peers().find(p => p.sameTab).peer; q.seen = 0; q.cur = null; r.presence({ n: q.rec.name, lk: Rank.pack(q.rec) });
  r.onPeers(c => {
    const p = c.peers.find(p => p.peer === 'server')?.presence; if (q.room !== r || !p?.st || p.st.sq === q.seen || p.ph !== 'play') return;
    q.seen = p.st.sq; q.cur = { gid: p.gid, st: p.st }; r.presence({ ak: p.st.sq }); draw();
  }, () => { if (q.room === r && subs.includes(q)) lostSub(q); });
}
async function lostSub(q) {
  q.room = null;
  for (let i = 0; i < 10 && subs.includes(q); i++) { try { await enterSub(q, true); return menu(); } catch (e) { if (e.code === 'not_found') break; } await new Promise(r => setTimeout(r, 3000)); }
  if (subs.includes(q)) { drop(q); say(`${tagOf(q)}は、部屋にもどれなかった`); menu(); }
}
function drop(q) { subs = subs.filter(o => o !== q); peek.delete(q.id); const r = q.room; q.room = null; r?.leave(); q.net.cut(); }
function dropAll() { for (const q of subs) drop(q); }
/* コントローラーを人に割り当てる。ほかの人が使っていたら、入れかえる */
function give(q, pad) { const o = pad === null ? null : players().find(o => o.pad === pad && o !== q); if (o) o.pad = q.pad; q.pad = pad; if (pad !== null) { Pad.shake(pad); say(`コントローラー${pad + 1} → ${tagOf(q)}`); } menu(); draw(); }

const title = on => { const t = (on ? '★あなたの番 ' : '') + D.TITLE; if (document.title !== t) document.title = t; };      // ほかのページを見ていても、番に気づけるように
const turnId = st => (st.s || st.who)[st.turn]?.[0];
let actor = P1;      // いま操作する人。このPCの人の番でないときは、前の人のまま
/* 届いた中で、いちばん新しいようすを描く。手札とボタンは、本人の通信に届いた物だけを使う */
function draw() {
  if (!room || srv.ph !== 'play') return;
  const all = players().filter(q => q.cur?.gid === gid); if (!all.length) return;
  const st = all.reduce((a, q) => q.cur.st.ms > a.ms ? q.cur.st : a, all[0].cur.st);
  actor = players().find(q => q.id === turnId(st)) || (players().includes(actor) ? actor : P1);
  const mine = all.includes(actor) ? actor.cur.st : {}, same = mine.tn === st.tn;
  Table.draw({ ...st, hc: mine.hc, hn: mine.hn, ac: same ? mine.ac : undefined, ok: same ? mine.ok : st.g === 'othello' ? st.ok : undefined }, TABLE);
  title(Table.turn());
  if (Table.turn() && st.tn !== turn) { turn = st.tn; SFX.turn(); if (multi() && actor.pad !== null) Pad.shake(actor.pad); }
}
const TABLE = {
  peek, get id() { return actor.id; }, get no() { return new Map(players().map(q => [q.id, q.no])); }, get multi() { return multi(); }, get pad() { return actor.pad !== null; },
  look: id => { const q = players().find(q => q.id === id); return Rank.look(q ? Rank.pack(q.rec) : room?.peers().find(p => p.peer === id)?.presence.lk); },
  send: (w, v) => actor.room?.emit('act', { w, v }), next: v => { for (const q of players()) q.room?.emit('act', { w: 'next', v }); },
  hand: id => { const q = players().find(q => q.id === id); return q?.cur?.gid === gid ? q.cur.st : null; }, hold(id, on) { if (on) peek.add(id); else peek.delete(id); draw(); },
};

/* ---------- メニュー ---------- */
const tell = t => t ? `<p class="tell" role="status">${esc(t)}</p>` : '';
const name = i => D.RANKS[i][1];
const what = o => `名前「${esc(o.name || 'なし')}」、階級${name(Rank.rank(o.pt))}（${o.pt}点）、オセロ${o.o[0]}勝${o.o[1]}敗、ポーカー1位${o.p[1]}回、ほかの1位${Object.values(o.c).reduce((a, x) => a + x[1], 0)}回`;      // 記録を短く言う
const badge = l => `<span class="rk">${esc(l.rank)}</span>${l.title ? `<small>${esc(l.title)}</small> ` : ''}`;
function rankHtml(S) { const r = Rank.rank(S.pt), n = D.RANKS[r + 1], a = D.RANKS[r][0]; return `<p>${badge(Rank.look(Rank.pack(S)))}　${S.pt}点${n ? `<small>　「${n[1]}」まで、あと${n[0] - S.pt}点</small>` : ''}</p><div class="bar"><i style="width:${n ? (S.pt - a) / (n[0] - a) * 100 : 100}%"></i></div>`; }
let lookNo = 1;      // 階級と個性のページで見ている人
function lookHtml() {
  const q = players().find(q => q.no === lookNo) || P1, S = q.rec, tabs = multi() ? `<div class="seg">${players().map(o => `<button id="who-${o.no}" data-who="${o.no}" class="${o === q ? 'on' : ''}">${tagOf(o)}</button>`).join('')}</div>` : '';
  const grid = (k, list, show, need) => `<div class="grid">${list.map((x, i) => { const ok = Rank.open[k](S, i); return `<button id="p-${k}-${i}" data-pick="${k}" data-i="${i}" class="${S[k] === i ? 'on' : ''}" aria-pressed="${S[k] === i}" ${ok ? '' : 'disabled'}>${show(x)}${ok ? x[0] : `${x[0]}<br><small>${need(x)}</small>`}</button>`; }).join('')}</div>`;
  const by = x => name(x[2]) + 'から';
  return `<h1>階級と個性</h1>${tabs}${rankHtml(S)}<p><small>勝つほど点がたまる。友だちに勝つと${D.POINT.human}点。点はへらない。見た目だけで、強さは変わらない。</small></p>
    <h2>称号</h2>${grid('title', D.TITLES, () => '', x => x[1])}<h2>石の紋（オセロ）</h2>${grid('mark', D.MARKS, x => `<b>${x[1] || '○'}</b>`, by)}<h2>カードの裏（ポーカー）</h2>${grid('back', D.BACKS, x => `<i style="background:${x[1]}"></i>`, by)}
    <h2>これまで</h2><p>オセロ　${S.o[0]}勝 ${S.o[1]}敗 ${S.o[2]}引き分け<br>ポーカー　${S.p[0]}回のうち、1位${S.p[1]}回<br>${Object.entries(S.c).map(([g, x]) => `${D.GAMES[g].name}　${x[0]}回のうち、1位${x[1]}回<br>`).join('')}一番の役（ポーカー）　${D.HANDS[S.bh]}<br>友だちに勝った数　${S.hu}</p><button class="sub" id="home">もどる</button>`;
}
const RULE = {
  othello: '<p>相手の石をはさむと、自分の色になる。光っている点が、打てる所。最後に石が多いほうの勝ち。</p>',
  poker: `<p>テキサスホールデム。自分だけの2まいと、場の5まい。合わせた7まいから、いちばん強い5まいで勝負する。</p>
  <p><b>チェック</b>：何も出さずに続ける<br><b>コール</b>：ほかの人と同じ数を出す<br><b>レイズ</b>：もっと多く出す<br><b>降りる</b>：この回はあきらめる。出した分はもどらない</p><p><small>チップはゲームの中だけの点。</small></p>`,
  daifugo: `<p>前の人より強いカードを、同じまい数だけ出す。先に手札をなくした人の勝ち。</p><p><b>強さ</b>：3がいちばん弱く、4、5…K、A、2 の順に強い。ジョーカーは1まいならいちばん強く、ほかのカードの代わりにもなる。<br><b>同じ数字</b>は、2〜4まいまとめて出せる。<br><b>パス</b>すると、場が流れるまで出せない。<br><b>8切り</b>：8を出すと場が流れ、続けて出せる。<br><b>革命</b>：4まい以上まとめて出すと、強さが逆になる。<br><b>スペードの3</b>：1まいのジョーカーに勝てる。<br><b>カード交換</b>：2回目からは、大貧民が強いカードを、大富豪がいらないカードをわたす。</p><p>部屋で、次のルールも足せる。<br><b>しばり</b>：前の人と同じマークで出すと、場が流れるまで、そのマークしか出せない。<br><b>都落ち</b>：2回目から。前の大富豪が1位になれなかったら、すぐに最下位になる。</p><p><small>階段はなし。3人より少ないときは、CPUが入る。</small></p>`,
  sevens: `<p>7のとなりから、同じマークの数字を順にならべる。先に手札をなくした人の勝ち。</p><p>明るいカードが、いま出せるカード。<br><b>パス</b>は${D.PASS}回まで。出せるときにパスして、ほかの人を止めてもよい。<br>${D.PASS + 1}回目のパスで<b>失格</b>になり、手札は全部、場にならぶ。<br>Aの先とKの先は、つながらない。</p><p><small>3人より少ないときは、CPUが入る。</small></p>`,
  memory: '<p>カードを2まいめくる。同じ数字なら自分の物になり、もう1回めくれる。ちがったら、次の人の番。たくさん取った人の勝ち。</p>',
};
let ruleNo = '';      // 遊び方のページで見ているゲーム
function ruleHtml() {
  const g = ruleNo || srv.cf?.g || 'othello';
  return `<h1>遊び方</h1>${games('r', g)}${RULE[g]}${g === 'poker' ? `<h2>役（上ほど強い）</h2><ol class="hands">${D.HANDS.map((h, i) => [h, i]).reverse().map(([h, i]) => `<li class="${HAND() === i ? 'now' : ''}">${h}${HAND() === i ? '（いま）' : ''}</li>`).join('')}</ol>` : ''}
  <h2>コントローラー</h2><p>十字キーかスティックで選び、下のボタンで決める。L・R で、選べる所へとぶ。スタートボタンでメニュー、右のボタンでもどる。${{ poker: '<br>上下でレイズの数を変える。1つのPCで何人も遊ぶときは、上のボタンを押している間だけ手札が見える。', daifugo: '<br>左のボタンで、選んだカードを出す。下を押すと「出す」「パス」へ動く。', sevens: '<br>下を押すと「パス」へ動く。' }[g] || ''}</p><button class="sub" id="home">もどる</button>`;
}
/* ゲームを選ぶボタン。k=r は遊び方のページ、g は部屋の設定 */
const games = (k, now) => `<div class="seg five">${Object.entries(D.GAMES).map(([g, a]) => `<button id="${k}-${g}" data-${k}="${g}" class="${g === now ? 'on' : ''}" aria-pressed="${g === now}">${a.name}</button>`).join('')}</div>`;
const HAND = () => room && srv.ph === 'play' && srv.st?.hc ? srv.st.hn : -1;
function saveHtml() {
  if (swap) return `<h1>記録を入れかえる？</h1><p>いま：${what(S)}</p><p>予備：${what(swap)}</p><p>入れかえると、いまの記録は消える。</p><button id="s-yes">予備に入れかえる</button><button class="sub" id="s-no">やめる</button>`;
  const f = Save.file && esc(Save.file.name);
  const where = Save.here ? `<p>このPCの1つのファイルに、自動で上書きしている。何もしなくてよい。<br><small>${esc(Save.path)}</small></p>`
    : Save.linked ? `<p>「<b>${f}</b>」に、自動で上書きしている。</p><button class="sub" id="s-new">保存先を変える</button>`
    : f ? `<p>前の保存先「<b>${f}</b>」と、つながっていない。いまは、このブラウザにだけ保存している。</p><button id="s-link">つなぎ直す</button><button class="sub" id="s-new">別の保存先にする</button><button class="sub" id="s-open">前のファイルの続きから遊ぶ</button>`
    : Save.canFile ? '<p>いまは、このブラウザに保存している。保存先のファイルを1回決めると、同じファイルに自動で上書きする。</p><button id="s-new">保存先のファイルを決める</button><button class="sub" id="s-open">前のファイルの続きから遊ぶ</button><p><small>ページのアドレスが変わったときは「前のファイルの続きから遊ぶ」で、同じファイルを選ぶ。</small></p>'
    : '<p>このブラウザに保存している。ページのアドレスが変わると続きから遊べないので、予備を書き出しておこう。<br><small>保存先のファイルを決められるのは、パソコンの Chrome と Edge だけ。</small></p>';
  return `<h1>記録（セーブデータ）</h1>${tell(Save.msg)}<p>${what(S)}</p>${where}<details${Save.here || Save.canFile ? '' : ' open'}><summary>予備（バックアップ）</summary><p><small>PCをかえるときや、念のために残すとき用。書き出すたびに、新しいファイルが1つできる。</small></p>
    <button class="sub" id="s-out">新しいファイルに書き出す</button><button class="sub" id="s-in">ファイルから読みこむ</button></details><button class="sub" id="home">もどる</button>`;
}
$('file').addEventListener('change', async e => { const f = e.target.files[0]; e.target.value = ''; if (f) { swap = await Save.look(f); menu(); } });
const ACT = {                          // 記録のページのボタン
  's-new': Save.choose, 's-open': Save.open, 's-link': Save.relink, 's-out': Save.backup, 's-in': () => $('file').click(),
  's-yes': () => { const o = swap; swap = null; Save.restore(o); }, 's-no': () => { swap = null; menu(); },
};
/* 部屋の設定。リーダーは選び、ほかの人は見るだけ */
function confHtml(lead, who) {
  const c = srv.cf; if (!c) return ''; const nm = id => id === 'cpu' ? 'コンピューター' : esc(who.find(p => p.peer === id)?.presence.n || 'ゲスト'), cpu = c.b === 'cpu' || c.w === 'cpu';
  const pick = (k, label, list, now) => `<label class="row"><span>${label}</span><select id="c-${k}" data-set="${k}">${list.map(([v, t]) => `<option value="${esc(v)}" ${v === now ? 'selected' : ''}>${t}</option>`).join('')}</select></label>`;
  const G = D.GAMES[c.g], count = v => v + G.unit, lv = c.g === 'memory' ? c.cpu > 0 : c.g === 'othello' && cpu;
  if (!lead) return `<p><b>${G.name}</b><br>${c.g === 'othello' ? `黒：${nm(c.b)}　白：${nm(c.w)}` : `${count(c.len)}　コンピューター${c.cpu}人`}${c.g === 'daifugo' ? `<br>ルール：${D.EXTRA[c.ex]}` : ''}${lv ? `<br>コンピューターの強さ：${D.LEVELS[c.lv]}` : ''}</p>`;
  const seat = [...who.map(p => [p.peer, nm(p.peer)]), ['cpu', 'コンピューター']], n = who.length, level = lv ? pick('lv', 'CPUの強さ', D.LEVELS.map((t, i) => [i, t]), c.lv) : '';
  return games('g', c.g) + (c.g === 'othello' ? pick('b', '黒（先）', seat, c.b) + pick('w', '白', seat, c.w) + level + '<button class="sub" id="swap">黒と白を入れかえる</button>' + (n > 2 ? '<p><small>オセロは2人で打つ。ほかの人は見る。</small></p>' : '')
    : pick('len', c.g === 'memory' ? 'まい数' : '回数', [...G.lens].sort((a, b) => a - b).map(v => [v, count(v)]), c.len) + pick('cpu', 'CPUの数', Array.from({ length: D.MAX_ROOM - n + 1 }, (_, i) => [i, i + '人']).filter(a => a[0] + n >= G.min), c.cpu) + (c.g === 'daifugo' ? pick('ex', 'ルール', D.EXTRA.map((t, i) => [i, t]), c.ex) : '') + level);
}
const boss = () => players().find(q => q.id && q.id === srv.ld);      // このPCの人がリーダーなら、その人
const quitter = () => { const w = P1.cur?.st.who; return w && (w.some(x => x[0] === actor.id) ? actor : players().find(q => w.some(x => x[0] === q.id))); };
function resHtml() {
  const r = srv.res; if (!r) return '<h1>部屋</h1>'; const at = r.who.findIndex(w => w[0] === me.id);
  const got = prize?.length ? `<p class="tell">${prize.map(({ q, r }) => `${prize.length > 1 ? `${tagOf(q)} ${esc(q.rec.name)}　` : ''}＋${r.pt}点${r.up ? `　階級が「${r.up}」に上がった！` : ''}${r.news.map(t => `<br>新しい称号「${t}」`).join('')}`).join('<br>')}</p>` : '', many = multi();
  if (r.g === 'othello') return `<h1>${r.win < 0 ? '引き分け' : at < 0 || many ? `${esc(r.who[r.win][1])}の勝ち` : at === r.win ? 'あなたの勝ち' : 'あなたの負け'}</h1><p>黒 ${esc(r.who[0][1])}　<b>${+r.n[0]}</b><br>白 ${esc(r.who[1][1])}　<b>${+r.n[1]}</b>${r.why ? `<br><small>${esc(r.why)}</small>` : ''}</p>${got}`;
  if (r.g !== 'poker') { const top = r.who.filter(w => w[4] === 1), p = at < 0 ? 0 : r.who[at][4]; return `<h1>${top.length > 1 && (p === 1 || many) ? '引き分け' : p > 1 && !many ? `あなたは${p}位` : p === 1 && !many ? 'あなたの優勝' : `${esc(top[0][1])}の優勝`}</h1><p>${r.who.map(w => `${+w[4]}位　${esc(w[1])}　<b>${+w[3]}${D.GAMES[r.g].point}</b>`).join('<br>')}</p>${got}`; }
  return `<h1>${at < 0 || many ? `${esc(r.who[0][1])}の優勝` : at ? `あなたは${at + 1}位` : 'あなたの優勝'}</h1><p>${r.who.map((w, i) => `${i + 1}位　${esc(w[1])}　<b>${+w[3]}</b>`).join('<br>')}</p>${got}`;
}
/* この部屋で続けて遊んだ成績。2回目から出す */
function tallyHtml(who) {
  const t = (srv.tl || []).map(([id, w, n]) => [who.find(p => p.peer === id)?.presence.n, w, n]).filter(x => x[0]).sort((a, b) => b[1] - a[1]);
  return t.some(x => x[2] > 1) ? `<h2>この部屋の成績</h2><p id="tally">${t.map(([n, w, c]) => `${esc(n)}　<b>${+w}勝</b> <small>（${+c}回）</small>`).join('<br>')}</p>` : '';
}
const COVER = '<p class="tell">同じ画面で遊ぶので、番になるたびに手札をふせる。本人が「手札を見る」を押すと開く。</p>';
/* このPCで遊ぶ人と、コントローラーの割り当て */
function localHtml(count) {
  const pads = Pad.list(), dev = q => `<select id="d-${q.no}" data-dev="${q.no}" aria-label="${tagOf(q)}が使う物">${[[-1, 'マウス・キーボード'], ...[...new Set([...pads, ...(q.pad === null ? [] : [q.pad])])].sort().map(i => [i, `コントローラー${i + 1}${pads.includes(i) ? '' : '（外れている）'}`])].map(([v, t]) => `<option value="${v}" ${v === (q.pad ?? -1) ? 'selected' : ''}>${t}</option>`).join('')}</select>`;
  const room = subs.length < 3 && count < D.MAX_ROOM, next = [2, 3, 4].find(n => !subs.some(q => q.no === n));
  return `<h2>このPCで遊ぶ人</h2>${players().map(q => `<div class="loc"><span class="pno" style="background:${D.PLAYER[q.no - 1]}">${tagOf(q)}</span>${q === P1 ? `<b>${esc(S.name)}</b>` : `<input id="n-${q.no}" data-nm="${q.no}" maxlength="8" value="${esc(q.rec.name)}" aria-label="${tagOf(q)}の名前">`}${dev(q)}${q === P1 ? '' : `<button class="sub" id="x-${q.no}" data-drop="${q.no}" aria-label="${tagOf(q)}を外す">外す</button>`}</div>`).join('')}
    ${room ? `<button class="sub" id="add">${next}P を足す（このPCでいっしょに遊ぶ）</button>` : ''}<p><small>${!Pad.can ? 'このブラウザやアドレスでは、コントローラーを使えない。http://localhost:8000 か https:// のアドレスで開いて。' : `コントローラーは、つないでから何かボタンを押すと見つかる（いま${pads.length}台）。${P1.pad === null ? '下のボタンで 1P、左のボタンで新しい人' : '下のボタンで、新しい人'}として入る。`}</small></p>`;
}
function menu() {
  const b = $('box'), play = !!room && srv.ph === 'play', on = play && view === 'home'; if (!play) title(false); $('menu').hidden = on; $('top').hidden = !play; $('table').hidden = !(room && (play || srv.res)); if (!play) $('stamps').hidden = true; if (on) return;
  const typed = $('name')?.value, addr = $('addr')?.value, act = document.activeElement, focus = act?.id, half = act?.dataset?.nm ? act.value : null; let h;
  if (retry) h = '<h1>つなぎ直している</h1><p>そのまま待ってください。</p><button class="sub" id="stop">やめる</button>';
  else if (view === 'look') h = lookHtml();
  else if (view === 'rule') h = ruleHtml();
  else if (play) h = `<h1>メニュー</h1><button id="on">続ける</button><button class="sub" id="rule">遊び方と役</button><button class="sub" id="turn">コントローラーの決定：${S.turn ? '右のボタン' : '下のボタン'}</button><button class="sub" id="mute">音：${S.mute ? 'なし' : 'あり'}</button>${quitter() ? `<button class="sub" id="giveup">${multi() ? `${tagOf(quitter())}が` : ''}${sure ? '本当に降参する' : '降参する'}</button>` : ''}<button class="sub" id="out">部屋を出る</button>`;
  else if (room) {
    const lead = !!boss(), who = room.peers().filter(p => p.kind !== 'server');
    h = resHtml() + tallyHtml(who) + confHtml(lead, who) + `<button id="go" ${lead ? '' : 'disabled'}>${lead ? (srv.res ? 'もう一度' : '始める') : 'リーダーが始めるのを待っている'}</button>
      <h2>いる人（${who.length}/${D.MAX_ROOM}）</h2><ul class="who">${who.map(p => `<li>${badge(Rank.look(p.peer === me.id ? Rank.pack(S) : p.presence.lk))}${esc(p.presence.n || 'ゲスト')}${players().some(q => q.id === p.peer) ? '<small>（このPC）</small>' : ''}</li>`).join('')}</ul>${localHtml(who.length)}${multi() ? ({ poker: '<p class="tell">同じ画面で遊ぶので、手札はふせておく。押している間だけ見える。</p>', daifugo: COVER, sevens: COVER }[srv.cf?.g] || '') : ''}<button class="sub" id="look">階級と個性</button><button class="sub" id="rule">遊び方と役</button><button class="sub" id="out">部屋を出る</button>`;
  } else if (view === 'host') h = `<h1>友だちのサーバーにつなぐ</h1><p>友だちから送られたアドレスを入れると、自分の記録のまま、いっしょに遊べる。</p>${tell(netMsg)}
    <input id="addr" autocomplete="off" spellcheck="false" placeholder="https://～.trycloudflare.com" aria-label="友だちのアドレス"><button id="link">つなぐ</button><button class="sub" id="home">もどる</button>`;
  else if (view === 'save') h = saveHtml();
  else h = `<h1>${esc(D.TITLE)}</h1>${tell(netMsg)}${host ? `<p>つないでいる所：友だちのサーバー<br><small>${esc(host)}</small></p>` : ''}${rankHtml(S)}<input id="name" maxlength="8" placeholder="名前" aria-label="名前"><button id="new">部屋を作る（1人でもできる）</button>` +
    rooms.map(r => `<button class="sub" data-room="${esc(r.id)}" ${r.play || r.c >= D.MAX_ROOM ? 'disabled' : ''}>${esc(r.n)}の部屋（${+r.c}/${D.MAX_ROOM}）${r.play ? '遊んでいる' : 'に入る'}</button>`).join('') + (lobby ? '' : '<button class="sub" id="again">サーバーにつなぎ直す</button>') +
    (host ? '<button class="sub" id="back">自分のサーバーにもどる</button>' : Save.here ? '<button class="sub" id="host">友だちのサーバーにつなぐ</button>' : '') + `<button class="sub" id="look">階級と個性</button><button class="sub" id="rule">遊び方と役</button><button class="sub" id="save">記録（セーブデータ）${Save.file && !Save.linked ? '：つながっていない' : ''}</button>`;
  if (b.now === h) return; b.now = h; b.innerHTML = h;      // 同じ中身なら、書きかえない（選んでいる途中で閉じないように）
  if ($('name')) $('name').value = typed ?? S.name;
  if ($('addr')) $('addr').value = addr ?? S.host;
  if (focus && $(focus)) { $(focus).focus(); if (half !== null) $(focus).value = half; }
}
$('box').addEventListener('change', e => { const t = e.target, k = t.dataset.set, of = no => players().find(q => q.no === +no);
  if (t.dataset.dev) { const q = of(t.dataset.dev); if (q) give(q, +t.value < 0 ? null : +t.value); }
  if (t.dataset.nm) { const q = of(t.dataset.nm); if (q) { q.rec.name = t.value.trim().slice(0, 8) || tagOf(q); store(); q.room?.presence({ n: q.rec.name }); menu(); } }
  if (k) boss()?.room?.emit('set', { [k]: k === 'b' || k === 'w' ? e.target.value : +e.target.value }); });
$('box').addEventListener('click', async e => {
  const t = e.target.closest('button'); if (!t || t.disabled || busy) return;
  if (t.id === 'go') return void boss()?.room?.emit('start', {});
  if (t.dataset.g) return void boss()?.room?.emit('set', { g: t.dataset.g });
  if (t.dataset.r) { ruleNo = t.dataset.r; return menu(); }
  if (t.id === 'swap') return void boss()?.room?.emit('set', { swap: 1 });
  if (t.id === 'add') return void add();
  if (t.dataset.drop) { const q = players().find(q => q.no === +t.dataset.drop); if (q) drop(q); return menu(); }
  if (t.dataset.who) { lookNo = +t.dataset.who; return menu(); }
  if (t.id === 'turn') { S.turn = !S.turn; store(); return menu(); }
  if (t.id === 'on') { view = 'home'; return menu(); }
  if (t.id === 'mute') { S.mute = !S.mute; store(); return menu(); }
  if (t.id === 'giveup') { if (sure) { sure = false; view = 'home'; quitter()?.room?.emit('act', { w: 'giveup' }); } else sure = true; return menu(); }
  if (t.dataset.pick) { const q = players().find(q => q.no === lookNo) || P1; q.rec[t.dataset.pick] = +t.dataset.i; store(); q.room?.presence({ lk: Rank.pack(q.rec) }); return menu(); }
  if (t.id === 'out') { leaving = true; const r = room; room = null; srv = {}; gid = ''; dropAll(); r.leave(); view = 'home'; Table.clear(); return menu(); }
  if (t.id === 'stop') { retry = false; srv = {}; gid = ''; dropAll(); Table.clear(); return menu(); }
  if (t.id === 'again') { busy = true; await go(host); busy = false; return; }
  if (ACT[t.id]) return void ACT[t.id]();
  /* 名前より先に、前のファイルとつなぎ直す（あとにすると、このブラウザの記録が新しいことになってしまう） */
  const n = $('name')?.value.trim().slice(0, 8), old = S.name, named = () => { if (n && n !== old) { S.name = n; store(); } };
  if (t.id === 'new' || t.dataset.room) { busy = true; await Save.resume(); busy = false; if (Save.file && !Save.linked && Save.msg) { view = 'save'; return menu(); } }
  named();
  if (t.id === 'home' || t.id === 'host' || t.id === 'save' || t.id === 'look' || t.id === 'rule') { view = t.id; ruleNo = ''; netMsg = ''; if (!Save.stop) Save.msg = ''; swap = null; return menu(); }
  if (t.id === 'back') return void go('');
  if (t.id === 'link') {
    const a = Net.address($('addr').value); if (!a) { netMsg = 'アドレスの形が正しくない。https:// から始まるアドレスを、そのまま入れて'; return menu(); }
    S.host = $('addr').value.trim().slice(0, 200); store(); return void go(a);
  }
  busy = true; netMsg = '';
  try { if (!S.name) { S.name = 'ゲスト'; store(); } await enter(t.id === 'new' ? 'rm-' + rand() : t.dataset.room, t.id === 'new'); } catch (err) { say(err.why || WHY[err.code] || '入れなかった'); }
  busy = false; menu();
});

$('t-menu').addEventListener('click', () => { view = view === 'home' ? 'pause' : 'home'; sure = false; menu(); });
$('stamps').innerHTML = D.STAMPS.map((s, i) => `<button data-s="${i}">${s}</button>`).join('');
$('t-say').addEventListener('click', () => { $('stamps').hidden = !$('stamps').hidden; });
$('stamps').addEventListener('click', e => { const i = e.target.dataset.s; if (i) { TABLE.send('say', +i); $('stamps').hidden = true; } });

/* ---------- コントローラー ---------- 読み取りは pad.js。ここでは、だれの物かと、何をするかを決める */
/* メニューの中を動く。押した向きで、いちばん近い物を選ぶ */
function nav(k) {
  const all = [...$('box').querySelectorAll('button,input,select,summary')].filter(e => !e.disabled && e.offsetParent), now = all.includes(document.activeElement) ? document.activeElement : null;
  document.body.classList.add('pad');
  if (k === 'back') return void ($('s-no') || $('home') || $('on'))?.click();
  if (!now) return void ($('go')?.disabled === false ? $('go') : $('new') || $('on') || all[0])?.focus();
  if (k === 'ok') { if (now.tagName !== 'SELECT' && now.tagName !== 'INPUT') return now.click(); k = now.tagName === 'INPUT' ? 'down' : 'right'; }      // 文字を入れる所では、次へ進む
  const side = k === 'left' ? -1 : k === 'right' ? 1 : 0;
  if (side && now.tagName === 'SELECT') { const n = now.options.length; now.selectedIndex = (now.selectedIndex + side + n) % n; return void now.dispatchEvent(new Event('change', { bubbles: true })); }
  const v = k === 'up' ? -1 : k === 'down' ? 1 : 0; if (!side && !v) return;
  const a = now.getBoundingClientRect(), mid = r => [(r.left + r.right) / 2, (r.top + r.bottom) / 2], [x, y] = mid(a); let best = null, far = Infinity;
  for (const e of all) {
    const r = e.getBoundingClientRect(), [ex, ey] = mid(r); if (e === now || (side ? (ex - x) * side <= 2 || r.bottom <= a.top || r.top >= a.bottom : v > 0 ? r.top < a.bottom - 2 : r.bottom > a.top + 2)) continue;
    const d = side ? Math.abs(ex - x) : Math.abs(ey - y) * 4 + Math.max(0, r.left - x, x - r.right); if (d < far) { far = d; best = e; }
  }
  if (best) { best.focus(); best.scrollIntoView({ block: 'nearest' }); }
}
const flip = k => S.turn ? { ok: 'back', back: 'ok' }[k] || k : k;
function press(i, k) {
  k = flip(k); const q = players().find(q => q.pad === i), play = room && srv.ph === 'play', open = !$('menu').hidden;
  if (!q) {                          // まだ、だれの物でもないコントローラー
    const free = players().find(q => q.pad !== null && !Pad.has(q.pad)) || (P1.pad === null && k !== 'x' ? P1 : play ? players().find(q => q.pad === null) : null);      // 外れたコントローラーの人が先
    if (free && (!room || k === 'ok' || play)) { give(free, i); if (room) return; }
    else if (room && !play && (k === 'ok' || k === 'x')) return void add(i);
    else if (room) return;
  }
  if (play && k === 'start') { view = view === 'home' ? 'pause' : 'home'; sure = false; return menu(); }
  if (open) { if (!room || play || q === P1 || P1.pad === null || !Pad.has(P1.pad)) nav(k); return; }      // 部屋では、1P が選ぶ
  if (play && (actor === q && Table.turn() || k === 'ok' && P1.cur?.st.ph === 'show')) Table.press(k);
}
Pad.init({
  press, changed: () => { const lost = players().filter(q => q.pad !== null && !Pad.has(q.pad)); if (lost.length && room) say(`${lost.map(tagOf).join('・')}のコントローラーが外れた。つなぎ直して、ボタンを押して`); menu(); },
  hold(i, k, on) { const q = players().find(q => q.pad === i); if (k === 'y' && q?.id && (!on || multi())) TABLE.hold(q.id, on); },
});
addEventListener('pointerdown', () => document.body.classList.remove('pad'));

window.TEST = { me, players, get actor() { return actor; }, net: () => Net, get room() { return room; }, get srv() { return srv; }, get S() { return S; }, get host() { return host; }, get rtt() { return rtt; } };      // 自動の試験が使う
Save.init({ get: () => S, set: o => { S = o; }, fix, changed: () => { if (Save.msg && (room || view !== 'save')) say(Save.msg); if (!room) menu(); } })
  .then(online).catch(e => { netMsg = e.why || ''; }).then(menu);
}
