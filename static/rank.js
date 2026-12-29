/* 階級と個性。記録（S）から計算するだけで、強さやルールには関係しない。表は data.py */
'use strict';
{
const D = DATA, pick = (list, i) => list[i] || list[0];
const rank = pt => { let i = 0; while (D.RANKS[i + 1] && pt >= D.RANKS[i + 1][0]) i++; return i; };
/* 称号を使えるか。順番は data.py の TITLES と同じ */
const GOT = [() => true, s => s.o[0] >= 1, s => s.o[0] >= 20, s => s.lv[2] >= 1, s => s.p[1] >= 5, s => s.bh >= 6, s => s.hu >= 10, ...['daifugo', 'sevens', 'memory'].map(g => s => s.c[g][1] >= 5)];
const open = { title: (s, i) => GOT[i]?.(s), mark: (s, i) => rank(s.pt) >= D.MARKS[i]?.[2], back: (s, i) => rank(s.pt) >= D.BACKS[i]?.[2] };
/* 部屋の人に見せる形（文字）と、その読み方。人から届くので、表にない番号は 0 にする */
const pack = s => [rank(s.pt), s.title, s.mark, s.back].join();
function look(text) { const [r, t, m, b] = String(text || '').split(',').map(Number); return { rank: pick(D.RANKS, r)[1], title: D.TITLES[t]?.[1] ? D.TITLES[t][0] : '', mark: pick(D.MARKS, m)[1], back: pick(D.BACKS, b)[1] }; }
/* 終わった対局を記録に足す。返すのは { pt=もらった点, up=上がった階級の名前, news=新しい称号 }。出ていなければ null */
function count(s, res, id) {
  const P = D.POINT, was = rank(s.pt), had = GOT.map(f => f(s)), at = res.who.findIndex(w => w[0] === id); if (at < 0) return null;
  let pt = 0; const foe = res.who.some(w => w[0] !== id && !w[2]);      // foe=人の相手がいる
  if (res.g === 'othello') {
    const r = res.win < 0 ? 2 : res.win === at ? 0 : 1; s.o[r]++;
    pt = r === 2 ? P.draw : r === 1 ? (foe ? P.lose : 0) : foe ? P.human : P.cpu[res.lv];
    if (!r) { if (foe) s.hu++; else s.lv[res.lv]++; }
  } else if (s.c[res.g]) {               // 大富豪・七並べ・神経衰弱。同じ点なら、同じ順位
    const n = res.who[at][4] - 1; s.c[res.g][0]++; if (!n) { s.c[res.g][1]++; if (foe) s.hu++; }
    pt = P.poker[n] + (!n && foe ? P.poker_human : 0);
  } else {
    const w = res.who[at]; s.p[0]++; if (!at) { s.p[1]++; if (foe) s.hu++; }
    s.bh = Math.max(s.bh, w[4]); s.bc = Math.max(s.bc, w[3]); pt = P.poker[at] + (!at && foe ? P.poker_human : 0);
  }
  s.pt += pt; const now = rank(s.pt);
  return { pt, up: now > was ? D.RANKS[now][1] : '', news: GOT.map((f, i) => f(s) && !had[i] ? D.TITLES[i][0] : '').filter(Boolean) };
}
window.Rank = { rank, open, pack, look, count };
}
