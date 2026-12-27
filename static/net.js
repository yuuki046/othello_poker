/* Pythonサーバーとの通信。
   ロビー（lobby）と部屋の人のようすを受け取り、ゲーム本体に知らせる。 */
/* 1つのPCで何人も遊ぶときは、1人に1本ずつ makeNet() で作る（サーバーからは、別々の人に見える） */
function makeNet() {
  const rooms = new Map();
  let ws = null, me = '', ready = null;

  function makeRoom(name, peers) {
    const P = new Map(), L = [], dead = [];
    let snap = [], patch = null, timer = 0;
    const peer = (id, presence) => ({ peer: id, sameTab: id === me, kind: id === 'server' ? 'server' : 'viewer', presence });
    for (const [id, p] of peers) P.set(id, peer(id, p));
    if (!P.has(me)) P.set(me, peer(me, {}));
    const fire = c => { snap = [...P.values()]; for (const f of L) f({ peers: snap, joined: [], left: [], updated: [], ...c }); };
    const merge = (old, d) => { const n = { ...old, ...d }; for (const k in n) if (n[k] === null) delete n[k]; return n; };
    const flush = () => { timer = 0; const d = patch; patch = null; if (d) send({ k: 'p', r: name, d }); };
    snap = [...P.values()];
    return {
      name,
      peers: () => snap,
      onPeers(f, err) { L.push(f); if (err) dead.push(err); queueMicrotask(() => f({ peers: snap, joined: snap, left: [], updated: [] })); },
      /* 自分のようすを変える。まとめて1秒に最大25回送る */
      presence(d) { patch = { ...patch, ...d }; P.set(me, peer(me, merge(P.get(me).presence, d))); snap = [...P.values()]; timer ||= setTimeout(flush, 40); return Promise.resolve(); },
      emit(t, d) { if (timer) { clearTimeout(timer); flush(); } send({ k: 'e', r: name, t, d }); return Promise.resolve(); },
      leave() { rooms.delete(name); send({ k: 'leave', r: name }); return Promise.resolve(); },
      got(id, d) { const o = P.get(id), n = peer(id, merge(o?.presence, d)); P.set(id, n); fire(o ? { updated: [n] } : { joined: [n] }); },
      gone(id) { const o = P.get(id); P.delete(id); if (o) fire({ left: [o] }); },
      end() { for (const f of dead) f({ code: 'closed' }); },
    };
  }
  const send = m => { if (ws?.readyState === 1) ws.send(JSON.stringify(m)); };
  const wait = new Map();

  /* 入力されたアドレスを wss://～/ws の形に直す。正しくなければ null */
  function address(text) {
    const t = String(text || '').trim();
    try {
      const u = new URL(/^[a-z]+:\/\//i.test(t) ? t : (/^(localhost|[\d.]+)(:|\/|$)/.test(t) ? 'http://' : 'https://') + t);
      if (!/^https?:$/.test(u.protocol) || !/\.|^localhost$/.test(u.hostname)) return null;
      return u.origin;
    } catch (e) { return null; }
  }

  /* server が空なら、このページを配っているサーバーにつなぐ */
  function connect(server) {
    return ready ??= new Promise(ok => {
      const mine = ws = new WebSocket((server || location.origin).replace(/^http/, 'ws') + '/ws');
      const late = setTimeout(() => mine.close(), 10000);
      ws.onmessage = e => {
        const m = JSON.parse(e.data);
        if (m.k === 'hi') { clearTimeout(late); me = m.id; const L = makeRoom('lobby', m.peers); L.join = join; L.version = m.v; L.game = m.g; rooms.set('lobby', L); ok(L); }
        if (m.k === 'p') rooms.get(m.r)?.got(m.id, m.d);
        if (m.k === 'x') rooms.get(m.r)?.gone(m.id);
        if (m.k === 's') { const r = makeRoom(m.r, m.peers); rooms.set(m.r, r); wait.get(m.r)?.ok(r); wait.delete(m.r); }
        if (m.k === 'no') { wait.get(m.r)?.no({ code: m.why }); wait.delete(m.r); }
      };
      ws.onclose = () => { clearTimeout(late); if (ws !== mine) return; const all = [...rooms.values()]; rooms.clear(); ready = null; ok(null); for (const w of wait.values()) w.no({ code: 'closed' }); wait.clear(); for (const r of all) r.end(); };
    });
  }
  const join = (name, o = {}) => new Promise((ok, no) => { wait.set(name, { ok, no }); send({ k: 'join', r: name, ...o }); setTimeout(() => { if (wait.delete(name)) no({ code: 'timeout' }); }, 8000); });
  /* 返事がこないとき：切れたことにして、すぐにつなぎ直せるようにする */
  function cut() { const old = ws; if (!old) return; old.onclose?.(); old.onclose = old.onmessage = null; if (ws === old) ws = null; old.close(); }
  return { connect, address, cut, close: () => ws?.close() };
}
window.Net = makeNet();
