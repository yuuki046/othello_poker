"""サーバー。部屋・通信・配信を受け持つ。ゲームの中身は game.py にある。

起動： python server.py          → http://localhost:8000
      python server.py --port 9000

新しいゲームでも、このファイルはほとんど変えなくてよい。
変えるのは、Room の「ゲームとのつなぎ目」と書いた所だけ。
"""
import argparse
import asyncio
import json
import logging
import re
import secrets
import socket
import sys
import time
from pathlib import Path

from aiohttp import WSMsgType, web

import data
import save
from game import make

STATIC = Path(__file__).parent / 'static'
STEP = 1 / 20            # 計算の間隔（秒）
BEAT = .5                # 何も変わらないときに、ようすを送る間隔（秒）。変わったときは、すぐ送る
MAX_PLAYERS = 40         # サーバー全体の人数
MAX_BYTES = 6000         # 1回に受け取る大きさ
MAX_PER_SEC = 90         # 1人が1秒に送れる回数
WINDOW = 6               # 「届いた」の返事を待たずに送る、ようすの数
ROOM_NAME = re.compile(r'^rm-[a-z0-9]{1,12}$')
SHARED = {'n', 'lk'}     # ほかの人に、そのまま見せてよい項目（n=名前 lk=階級・称号・石の紋・カードの裏）
log = logging.getLogger('game')


# ---------- 受け取った値を安全な範囲に直す ----------
def clean_name(v):
    s = re.sub(r'[\x00-\x1f\u200b-\u200f\u202a-\u202e]', '', str(v or ''))[:8]
    return s or 'ゲスト'


# ---------- 人 ----------
class Player:
    def __init__(self, ws):
        self.id, self.ws = secrets.token_hex(6), ws
        self.profile, self.room, self.key = {}, None, ''      # key=もどるときの合い言葉（本人だけが知っている）
        self.off = None                   # 切れて待っているときのタイマー
        self.queue = asyncio.Queue(200)   # 送る順番待ち
        self.second, self.count = 0, 0
        self.wait_st, self.sent, self.ack, self.echo = None, 0, None, None

    @property
    def name(self):
        return clean_name(self.profile.get('n'))

    def send(self, msg):
        """順番待ちに入れる。回線が遅すぎてあふれた人は切る"""
        if self.off:
            return
        try:
            self.queue.put_nowait(msg)
        except asyncio.QueueFull:
            asyncio.ensure_future(self.ws.close())

    def state(self, room, st):
        """ようすを送る。遅い人には、古いようすをためずに、新しいものだけを送る。
        出来事（ev）は消さずに、次のようすにまとめる"""
        if self.wait_st:
            st['ev'] = (self.wait_st['ev'] + st['ev'])[-100:]
        self.wait_st = st
        if self.queue.qsize() > 2 or (self.ack is not None and self.sent - self.ack >= WINDOW):
            return
        self.wait_st = None
        self.sent += 1
        st['sq'] = self.sent
        if self.echo is not None:
            st['pt'], self.echo = self.echo, None
        self.send({'k': 'p', 'r': room.name, 'id': 'server', 'd': {'st': st}})

    async def writer(self):
        while True:
            await self.ws.send_str(json.dumps(await self.queue.get(), ensure_ascii=False, separators=(',', ':')))

    def too_fast(self):
        now = int(time.monotonic())
        if now != self.second:
            self.second, self.count = now, 0
        self.count += 1
        return self.count > MAX_PER_SEC


# ---------- 部屋 ----------
class Room:
    def __init__(self, name):
        self.name, self.players, self.game = name, [], None      # 先頭の人がリーダー
        # みんなに見せるようす。ph=場面（lobby・play・end）ld=リーダー gid=1回ごとに変わる番号 res=結果
        self.state = {'ph': 'lobby', 'ld': '', 'n': '', 'gid': '', 'res': None, 'nt': None, 'cf': None, 'tl': []}
        self.notes = 0
        # g=ゲーム cpu=CPUの数（オセロのほか） len=回数かまい数（ゲームごと）
        # b w=黒と白の人（id か 'cpu'。空なら、いる人から決める）lv=CPUの強さ sw=黒と白を入れかえる ex=大富豪に足すルール
        self.conf = {'g': 'othello', 'b': '', 'w': '', 'lv': 1, 'sw': 0, 'cpu': 1, 'ex': 0}
        self.tally = {}                                          # この部屋の成績。id → [1位の数, 遊んだ数]
        self.lens = {g: a['lens'][0] for g, a in data.GAMES.items()}

    def tell(self, p, **o):
        """1人にだけ知らせる"""
        p.send({'k': 'p', 'r': self.name, 'id': 'server', 'd': o})

    def update(self, **o):
        """部屋のようすを変えて、全員に知らせる"""
        self.state.update(o)
        for p in self.players:
            self.tell(p, **o)

    def note(self, text):
        self.notes += 1
        self.update(nt=[self.notes, text])

    def set_leader(self):
        self.players.sort(key=lambda p: bool(p.off))      # つながっている人を前に
        if self.players:
            self.update(ld=self.players[0].id, n=self.players[0].name, cf=self.setting())
        hub.show_rooms()

    # ---------- ここから、ゲームとのつなぎ目 ----------
    def setting(self):
        """いまの設定。黒と白が決まっていなければ、部屋の人、いなければ CPU にする"""
        ids, c = [p.id for p in self.players if not p.off], self.conf
        seat = [c['b'], c['w']]
        for i in (0, 1):
            if seat[i] != 'cpu' and (seat[i] not in ids or (i and seat[1] == seat[0])):
                seat[i] = ''
        rest = [i for i in ids if i not in seat]
        for i in ((1, 0) if c['sw'] else (0, 1)):
            if not seat[i]:
                seat[i] = rest.pop(0) if rest else 'cpu'
        n = len(ids)
        return {'g': c['g'], 'b': seat[0], 'w': seat[1], 'lv': c['lv'], 'ex': c['ex'], 'len': self.lens[c['g']],
                'cpu': max(data.GAMES[c['g']]['min'] - n, min(data.MAX_ROOM - n, c['cpu']))}

    def set_conf(self, d):
        """リーダーが、設定を変えた"""
        c, now = self.conf, self.setting()
        for k, good in (('g', list(data.GAMES)), ('lv', range(len(data.LEVELS))), ('cpu', range(data.MAX_ROOM)), ('ex', range(len(data.EXTRA)))):
            if type(d.get(k)) in (int, str) and d[k] in good:
                c[k] = d[k]
        if type(d.get('len')) is int and d['len'] in data.GAMES[c['g']]['lens']:
            self.lens[c['g']] = d['len']
        for a, o in (('b', 'w'), ('w', 'b')):
            who = d.get(a)
            if who == 'cpu' or who in [p.id for p in self.players]:
                if who != 'cpu' and now[o] == who:       # 反対がわにいた人を選んだら、入れかえる
                    c[o] = now[a]
                else:
                    c[o] = now[o]
                c[a] = who
                break
        if d.get('swap'):
            self.swap()
        self.update(cf=self.setting())

    def swap(self):
        c = self.conf
        c['b'], c['w'], c['sw'] = c['w'], c['b'], 1 - c['sw']

    def start(self):
        for p in self.players:
            p.wait_st = None
        g = self.game = make(self.setting(), [(p.id, p.name) for p in self.players if not p.off])
        self.update(ph='play', gid=secrets.token_hex(4), res=None)
        asyncio.ensure_future(self.run(g))
        hub.show_rooms()
        log.info('%s: 開始（%d人）', self.name, len(g.heroes))

    async def run(self, g):
        """計算を進める。マイコンの loop() にあたるところ"""
        clock, ver, sent = time.monotonic(), -1, 0
        try:
            while self.game is g and not g.over:
                if any(not h.away for h in g.heroes.values()):      # 全員が切れている間は、時間を止める
                    g.step(STEP)
                if g.ver != ver or clock - sent >= BEAT or g.over:
                    ver, sent = g.ver, clock
                    st, ev = g.snapshot(), g.events
                    g.events = []
                    st['ms'] = int(time.monotonic() * 1000)
                    for p in self.players:
                        p.state(self, {**st, **g.secret(p.id), 'ev': list(ev)})      # 手札は、本人にだけ送る
                clock += STEP
                wait = clock - time.monotonic()
                if wait < -.5:            # 計算が追いつかないときは、あきらめて今に合わせる
                    clock, wait = time.monotonic(), 0
                await asyncio.sleep(max(0, wait))
        except Exception:
            log.exception('ゲームの計算で問題が起きた')
            self.note('問題が起きたので、部屋にもどった')
        if self.game is g:
            self.game = None
            for p in self.players:
                p.wait_st = None
            if self.conf['g'] == 'othello':
                self.swap()                     # 次は、黒と白を入れかえる
            res = g.result()
            self.count(res)
            self.update(ph='end', res=res, cf=self.setting(), tl=self.scores())
            hub.show_rooms()

    def count(self, res):
        """この部屋の成績に足す。オセロは win が勝った席、ポーカーは先頭の人、ほかは最後の数が順位"""
        for i, w in enumerate(res['who']):
            if w[0] in [p.id for p in self.players]:
                won = i == res['win'] if res['g'] == 'othello' else i == 0 if res['g'] == 'poker' else w[4] == 1
                t = self.tally.setdefault(w[0], [0, 0])
                t[0] += won
                t[1] += 1

    def scores(self):
        return [[i, *t] for i, t in self.tally.items()]

    def control(self, p, d):
        """届いたという返事（ak）と、遅れを測る時刻（pt）"""
        if isinstance(d.get('ak'), int) and 0 <= d['ak'] <= p.sent:
            p.ack = d['ak']
        if isinstance(d.get('pt'), int):
            p.echo = d['pt'] % 10 ** 10
            if self.game:
                self.game.ver += 1              # すぐに返す（待つと、遅れが大きく見える）

    def order(self, p, t, d):
        """ボタンの操作。start と set はリーダーだけ"""
        if t == 'start' and self.players[0] is p and not self.game:
            self.start()
        elif t == 'set' and self.players[0] is p and not self.game:
            self.set_conf(d)
        elif t == 'act' and self.game:
            self.game.act(p.id, str(d.get('w'))[:12], d.get('v'))
    # ---------- つなぎ目は、ここまで ----------

    def lost(self, p):
        """通信が切れた。すぐにはぬけさせず、もどるのを待つ"""
        p.off = asyncio.get_running_loop().call_later(data.WAIT_BACK, hub.leave, p)
        self.game.heroes[p.id].away = True
        for o in self.players:
            o.send({'k': 'x', 'r': self.name, 'id': p.id})
        self.note(f'{p.name}の通信が切れた。もどるのを待っている')
        self.set_leader()

    def back(self, old, p):
        """もどってきた人 p が、old の続きを遊ぶ"""
        if old.off:
            old.off.cancel()
        p.room, p.profile, p.key, old.room = self, old.profile, old.key, None
        self.players[self.players.index(old)] = p
        if self.game and old.id in self.game.heroes:
            self.game.rename(old.id, p.id)
        self.conf = {k: p.id if v == old.id else v for k, v in self.conf.items()}
        for w in (self.state['res'] or {}).get('who', []):       # 切れている間に終わった対局も、本人の結果だと分かるように
            if w[0] == old.id:
                w[0] = p.id
        if old.id in self.tally:
            self.tally[p.id] = self.tally.pop(old.id)
            self.update(tl=self.scores())
        self.greet(p, gone=None if old.off else old.id)
        self.note(f'{p.name}がもどってきた')
        self.set_leader()

    def greet(self, p, gone=None):
        """入った人に部屋のようすを、ほかの人に入った人を知らせる"""
        p.send({'k': 's', 'r': self.name, 'peers': [['server', self.state]] + [[o.id, o.profile] for o in self.players if not o.off]})
        for o in self.players:
            if o is not p:
                if gone:
                    o.send({'k': 'x', 'r': self.name, 'id': gone})
                o.send({'k': 'p', 'r': self.name, 'id': p.id, 'd': p.profile})


# ---------- 全体 ----------
class Hub:
    def __init__(self):
        self.players, self.rooms = {}, {}

    def room_list(self):
        return [{'id': r.name, 'n': r.state['n'], 'c': len(r.players), 'play': int(bool(r.game))} for r in self.rooms.values()]

    def show_rooms(self):
        for p in self.players.values():
            p.send({'k': 'p', 'r': 'lobby', 'id': 'server', 'd': {'rooms': self.room_list()}})

    def join(self, p, name, new, key, back):
        room, no = self.rooms.get(str(name)), lambda why: p.send({'k': 'no', 'r': name, 'why': why})
        if p.room:
            return no('busy')
        if back:
            old = next((o for o in room.players if key and secrets.compare_digest(o.key.encode(), key.encode())), None) if room else None
            if not old:
                return no('not_found')
            asyncio.ensure_future(old.ws.close())
            return room.back(old, p)
        if not ROOM_NAME.match(str(name)) or bool(room) == new:
            return no('not_found')
        if room and len(room.players) >= data.MAX_ROOM:
            return no('full')
        if room and room.game:
            return no('playing')
        room = room or self.rooms.setdefault(name, Room(name))
        p.room, p.profile, p.key = room, {}, key
        room.players.append(p)
        room.greet(p)
        room.set_leader()

    def leave(self, p):
        room, p.room = p.room, None
        if not room:
            return
        if p.off:
            p.off.cancel()
        if room.game:
            room.game.remove(p.id)
        room.players.remove(p)
        room.tally.pop(p.id, None)
        for o in room.players:
            o.send({'k': 'x', 'r': room.name, 'id': p.id})
        if not room.players:
            room.game = None
            self.rooms.pop(room.name, None)
        room.set_leader()

    def receive(self, p, m):
        k, r, d = m.get('k'), m.get('r'), m.get('d')
        if k == 'join':
            self.join(p, r, m.get('new') is True, str(m.get('key') or '')[:40], m.get('back') is True)
        elif not p.room or p.room.name != r:
            return
        elif k == 'leave':
            self.leave(p)
        elif k == 'p' and isinstance(d, dict):
            p.room.control(p, d)
            shared = {a: str(v)[:20] for a, v in d.items() if a in SHARED}
            if shared:
                p.profile.update(shared)
                for o in p.room.players:
                    if o is not p:
                        o.send({'k': 'p', 'r': r, 'id': p.id, 'd': shared})
                if p.room.players[0] is p:
                    p.room.set_leader()
        elif k == 'e':
            p.room.order(p, m.get('t'), d if isinstance(d, dict) else {})


hub = Hub()


# ---------- ページと通信 ----------
async def index(_):
    return web.FileResponse(STATIC / 'index.html', headers={'Cache-Control': 'no-cache'})


async def data_js(_):
    """data.py の大文字の名前を、全部ブラウザに渡す"""
    text = json.dumps({k: v for k, v in vars(data).items() if k.isupper()}, ensure_ascii=False)
    return web.Response(text='window.DATA=' + text, content_type='text/javascript', charset='utf-8', headers={'Cache-Control': 'no-cache'})


def is_this_pc(request):
    """サーバーを動かしているPC自身から、localhost で開いたときだけ True。この確認は、ゆるめない。

    cloudflared を通った友だちも 127.0.0.1 から来たように見えるので、アドレスの名前も調べる。
    """
    host = request.host.rsplit(':', 1)[0]
    if request.remote not in ('127.0.0.1', '::1') or host not in ('localhost', '127.0.0.1', '[::1]'):
        return False
    if any(h in request.headers for h in ('Cf-Connecting-Ip', 'X-Forwarded-For', 'Cf-Ray')):
        return False
    origin = request.headers.get('Origin')      # ほかのサイトからの書きこみを断る
    return origin is None or origin == f'http://{request.host}'


async def get_save(request):
    if not is_this_pc(request):
        return web.json_response({'here': False})
    return web.json_response({'here': True, 'path': str(save.FILE), **save.load()}, headers={'Cache-Control': 'no-store'})


async def put_save(request):
    if not is_this_pc(request) or request.content_type != 'application/json':
        raise web.HTTPForbidden()
    try:
        body = await request.json()
        rev = save.store(body['data'], int(body['rev']))
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest()
    if rev is None:                             # 別の画面が、先に保存している
        raise web.HTTPConflict()
    return web.json_response({'rev': rev})


async def websocket(request):
    ws = web.WebSocketResponse(heartbeat=20, max_msg_size=MAX_BYTES)
    await ws.prepare(request)
    if len(hub.players) >= MAX_PLAYERS:
        await ws.close(message='満員です'.encode())
        return ws
    p = Player(ws)
    p.send({'k': 'hi', 'id': p.id, 'v': data.PROTOCOL, 'g': data.GAME_ID, 'peers': [['server', {'rooms': hub.room_list()}]]})
    hub.players[p.id] = p
    writer = asyncio.ensure_future(p.writer())
    log.info('参加（いま%d人）', len(hub.players))
    try:
        async for m in ws:
            if m.type != WSMsgType.TEXT:
                break
            if p.too_fast():
                continue
            try:
                msg = json.loads(m.data)
            except ValueError:
                continue
            if isinstance(msg, dict):
                hub.receive(p, msg)
    finally:
        writer.cancel()
        hub.players.pop(p.id, None)
        if p.room and p.key and p.room.game and p.id in p.room.game.heroes:
            p.room.lost(p)
        else:
            hub.leave(p)
        log.info('退出（いま%d人）', len(hub.players))
    return ws


async def close_all(_):
    """止めるときに、つながっている人を先に切る（すぐに終われるように）"""
    for p in list(hub.players.values()):
        await p.ws.close()


def make_app():
    app = web.Application(client_max_size=100_000)
    app.on_shutdown.append(close_all)
    app.add_routes([web.get('/', index), web.get('/data.js', data_js), web.get('/ws', websocket),
                    web.get('/save', get_save), web.post('/save', put_save), web.static('/static', STATIC)])
    return app


def lan_address():
    """同じWi-Fiの人に教えるアドレス"""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(('192.0.2.1', 9))
            return s.getsockname()[0]
        except OSError:
            return None


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=data.TITLE)
    a.add_argument('--port', type=int, default=8000)
    port = a.parse_args().port
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s', datefmt='%H:%M:%S')
    logging.getLogger('aiohttp.access').setLevel(logging.WARNING)
    print(f'\n  自分のPCで遊ぶ      http://localhost:{port}')
    if lan_address():
        print(f'  同じWi-Fiの人       http://{lan_address()}:{port}')
    print(f'  セーブデータ        {save.FILE}')
    print('  インターネットの人   online.bat を動かす（くわしくは README.md）\n  終わるときは Ctrl+C\n')
    web.run_app(make_app(), port=port, print=None)
