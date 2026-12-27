/* 記録（セーブデータ）の読み書き。新しいゲームでも、このファイルはそのまま使う。
   ・サーバーのPCで localhost を開いた人：PCの1つのファイル（save.py）に、自動で上書きする
   ・アドレスを開いただけの人：ブラウザに残す。パソコンの Chrome・Edge では、
     保存先のファイルを1回えらぶと、同じファイルに自動で上書きする
   記録の中身は知らない。main.js が init に渡す get・set・fix を通して読み書きする */
'use strict';
{
const KEY = DATA.GAME_ID + '-save', AT = DATA.GAME_ID + '-at', SYNC = DATA.GAME_ID + '-sync', NAME = DATA.GAME_ID + '_save.json';
const TYPE = { types: [{ description: DATA.TITLE + 'の記録', accept: { 'application/json': ['.json'] } }] };
let M = null;                       // main.js から渡された物（get set fix changed）
const R = {
  here: false, path: '',            // here=サーバーのPCで開いている path=保存している場所
  canFile: !!window.showSaveFilePicker && isSecureContext, file: null, linked: false,      // file=えらんだファイル linked=いま書きこめる
  at: 0, msg: '', stop: false,      // at=ファイルに書いた記録の時刻 stop=別の画面が先に進んだので、保存を止めた
};
let rev = 0, dirty = false, busy = false, timer = 0, asked = false;
/* このブラウザに置く時刻：AT=記録が最後に変わった時  SYNC=ファイルと最後にそろえた時 */
const local = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { } return null; };
const note = t => { R.msg = t; M.changed(); };
const STOP = '別の画面で記録が進んだので、この画面では保存を止めた。ページを開き直して';

/* ---------- 読む ---------- */
const pack = at => JSON.stringify({ game: DATA.GAME_ID, at, data: M.get() });
/* ファイルの文字を調べる。ほかのゲームや、新しすぎる形の記録は使わない */
function unpack(text) {
  const o = JSON.parse(text), d = o?.data;
  if (o?.game !== DATA.GAME_ID || !d || typeof d !== 'object' || !(d.v >= 1 && d.v <= DATA.SAVE_V)) throw Error('bad');
  return { data: d, at: Number.isFinite(o.at) ? o.at : 0 };
}
async function init(main) {
  M = main;
  try { const o = await (await fetch('/save', { cache: 'no-store' })).json(); if (o.here) { R.here = true; R.path = o.path || ''; rev = o.rev; M.set(M.fix(o.data)); return; } } catch (e) { }
  try { M.set(M.fix(JSON.parse(local(KEY)))); } catch (e) { M.set(M.fix(null)); }
  if (R.canFile) { try { R.file = await db('readonly', s => s.get('h')) || null; } catch (e) { } await link(false); }
}

/* ---------- 書く ---------- */
function store() {
  if (R.stop) return;
  dirty = true;
  if (!R.here) { local(KEY, JSON.stringify(M.get())); local(AT, Date.now()); if (!R.linked) return; }
  timer ||= setTimeout(flush, 300);
}
/* last=ページを閉じるとき。閉じたあとも送り終わるようにする */
async function flush(last) {
  clearTimeout(timer); timer = 0;
  if (busy || !dirty || R.stop || !(R.here || R.linked)) return;
  busy = true; dirty = false; let wait = 0;
  try {
    if (R.here) {
      const r = await fetch('/save', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ rev, data: M.get() }), keepalive: last === true });
      if (r.ok) rev = (await r.json()).rev; else if (r.status === 409) { R.stop = true; note(STOP); } else throw Error('ng');
    } else await write();
  } catch (e) {
    dirty = true;
    if (R.here) { wait = 3000; note('記録を保存できなかった。もう一度ためしている'); } else { R.linked = false; note('保存先のファイルに書けなかった。つなぎ直して'); }
  }
  busy = false;
  if (dirty && !R.stop && (R.here || R.linked)) timer ||= setTimeout(flush, wait);
}
addEventListener('pagehide', () => flush(true));
async function write(force) {
  if (!force) { let f = null; try { f = unpack(await (await R.file.getFile()).text()); } catch (e) { if (e.name === 'NotFoundError') throw e; } if (f && f.at > R.at) { R.stop = true; return note(STOP); } }      // 別の画面が、先に書いている
  const at = +local(AT) || Date.now(), text = pack(at), w = await R.file.createWritable();      // 書き終わるまで、元のファイルは変わらない
  await w.write(text); await w.close(); R.at = at; local(SYNC, at);
}

/* ---------- 保存先のファイル ---------- えらんだファイルは IndexedDB に覚えておく（ページのアドレスごと） */
const db = (mode, f) => new Promise((ok, no) => {
  const o = indexedDB.open(DATA.GAME_ID + '-fs', 1); o.onupgradeneeded = () => o.result.createObjectStore('k'); o.onerror = () => no(o.error);
  o.onsuccess = () => { const t = o.result.transaction('k', mode), q = f(t.objectStore('k')); t.oncomplete = () => { o.result.close(); ok(q.result); }; t.onerror = () => { o.result.close(); no(t.error); }; };
});
async function keep(h) { R.file = h; try { await db('readwrite', s => s.put(h, 'h')); } catch (e) { } }
/* ファイルの記録を、いまの記録にする */
function take(f) { M.set(M.fix(f.data)); R.at = f.at; local(KEY, JSON.stringify(M.get())); local(AT, f.at); local(SYNC, f.at); }
/* 前にえらんだファイルとつなぎ直す。新しいほうの記録を使う。ask=書いてよいかを人にたずねる（ボタンを押したときだけできる） */
async function link(ask) {
  if (!R.file) return false;
  try {
    let p = await R.file.queryPermission({ mode: 'readwrite' }); if (p !== 'granted' && ask) p = await R.file.requestPermission({ mode: 'readwrite' }); if (p !== 'granted') return false;
    const text = await (await R.file.getFile()).text(), mine = +local(AT) || 0, sync = +local(SYNC) || 0;
    if (text.trim()) {
      const f = unpack(text);
      if (f.at !== mine && f.at !== sync && mine !== sync) throw Error('both');       // 両方で進んでいる。かってに消さず、人に選んでもらう
      R.at = f.at; if (f.at > mine) take(f); else local(SYNC, f.at);
    }
    if (!text.trim() || mine > R.at) await write(true);
    return R.linked = true;
  } catch (e) { R.linked = false; R.msg = e.message === 'both' ? 'ファイルとこのブラウザの、両方で記録が進んでいる。ファイルのほうを使うなら「前のファイルの続きから遊ぶ」を、このブラウザのほうを残すなら「別の保存先にする」を押して' : e.message === 'bad' ? 'このゲームの記録ではないファイルなので、書かなかった' : '保存先のファイルが見つからないか、使えない'; return false; }
}
/* 遊び始める前に1回だけ、前のファイルとつなぎ直す */
async function resume() { if (R.file && !R.linked && !asked) { asked = true; await link(true); M.changed(); } }
async function relink() { R.msg = ''; if (await link(true)) R.msg = 'つなぎ直した'; M.changed(); }
async function choose() {
  try { const h = await showSaveFilePicker({ suggestedName: NAME, ...TYPE }); if (!local(AT)) { local(KEY, JSON.stringify(M.get())); local(AT, Date.now()); } await keep(h); await write(true); R.linked = true; R.stop = false; note('保存先を決めた。これからは、このファイルに上書きする'); }
  catch (e) { if (e.name !== 'AbortError') note('保存先を決められなかった'); }
}
async function open() {
  try {
    const [h] = await showOpenFilePicker(TYPE), f = unpack(await (await h.getFile()).text());
    if (await h.requestPermission({ mode: 'readwrite' }) !== 'granted') throw Error('no');
    take(f); await keep(h); R.linked = true; R.stop = false; dirty = false; note('記録を読みこんだ。これからは、このファイルに上書きする');
  } catch (e) { if (e.name !== 'AbortError') note('このファイルは使えなかった'); }
}

/* ---------- 予備 ---------- 書き出すたびに、新しいファイルが1つできる */
function backup() { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([pack(+local(AT) || Date.now())], { type: 'application/json' })); a.download = DATA.GAME_ID + '_yobi.json'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); }
/* 予備を調べて、直した記録を返す。使えないファイルなら null。まだ入れかえない */
async function look(file) { try { return M.fix(unpack(await file.text()).data); } catch (e) { note('このファイルは読みこめなかった'); return null; } }
function restore(data) { M.set(data); store(); note('予備から読みこんだ'); }

window.Save = Object.assign(R, { init, store, flush, resume, relink, choose, open, backup, look, restore });
}
