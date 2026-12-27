/* コントローラーの読み取り。ブラウザの Gamepad API を使う。どのコントローラーかは index（0〜3）で見分ける。
   だれのコントローラーかは知らない（main.js が決める）。
   Pad.init({ press(index, 名前), hold(index, 名前, 押しているか), changed() })
   名前：up down left right ok（下のボタン）back（右）x（左）y（上）l r start */
'use strict';
{
const NAME = ['ok', 'back', 'x', 'y', 'l', 'r', 'l', 'r', '', 'start', '', '', 'up', 'down', 'left', 'right'], ARROW = ['up', 'down', 'left', 'right'];
const FIRST = 380, NEXT = 120;      // 押しっぱなしで、くり返すまでの時間（ミリ秒）
let on = null, live = false; const was = new Map();      // was=前に見たときのようす（index → { 名前: 次にくり返す時刻 }）
const pads = () => { try { return [...navigator.getGamepads?.() || []].filter(p => p && p.connected); } catch (e) { return []; } };
function down(p) {
  const s = new Set(); p.buttons.forEach((b, i) => { if (NAME[i] && (b.pressed || b.value > .5)) s.add(NAME[i]); });
  const [x = 0, y = 0] = p.axes; if (Math.max(Math.abs(x), Math.abs(y)) > .55) s.add(Math.abs(x) > Math.abs(y) ? (x < 0 ? 'left' : 'right') : y < 0 ? 'up' : 'down');      // ななめは、大きいほうだけ
  const h = p.axes[9]; if (p.mapping !== 'standard' && h >= -1.05 && h <= 1.05) { const d = Math.round((h + 1) * 3.5); if (d % 2 === 0 && d < 8) s.add(['up', 'right', 'down', 'left'][d / 2]); }      // 古い形の十字キー
  return s;
}
function read(now) {
  const list = pads(), ids = new Set(list.map(p => p.index)); let change = false;
  for (const i of was.keys()) if (!ids.has(i)) { for (const k in was.get(i)) on.hold(i, k, false); was.delete(i); change = true; }
  for (const p of list) {
    const s = down(p); let o = was.get(p.index);
    if (!o) { o = {}; for (const k of s) o[k] = Infinity; was.set(p.index, o); change = true; continue; }      // つながった瞬間の1回は、数えない
    for (const k in o) if (!s.has(k)) { delete o[k]; on.hold(p.index, k, false); }
    for (const k of s) {
      if (!(k in o)) { o[k] = now + FIRST; on.hold(p.index, k, true); on.press(p.index, k); }
      else if (now > o[k] && ARROW.includes(k)) { o[k] = now + NEXT; on.press(p.index, k); }
    }
  }
  if (change) on.changed();
  return list.length;
}
function loop(now) { live = read(now) > 0; if (live) requestAnimationFrame(loop); }
const wake = () => { if (on && !live) { live = true; requestAnimationFrame(loop); } };
addEventListener('gamepadconnected', wake); setInterval(() => { if (!live && pads().length) wake(); }, 1000);      // つながっていない間は、ほとんど何もしない
window.Pad = {
  can: !!navigator.getGamepads, init(o) { on = o; }, list: () => pads().map(p => p.index), has: i => pads().some(p => p.index === i),
  shake(i, ms = 160) { try { pads().find(p => p.index === i)?.vibrationActuator?.playEffect('dual-rumble', { duration: ms, strongMagnitude: .5, weakMagnitude: .5 })?.catch(() => { }); } catch (e) { } },
};
}
