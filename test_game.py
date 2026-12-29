"""自動テスト。 python test_game.py   （ブラウザはいらない。10秒ほど）

本物の記録にさわらないように、保存先を別のフォルダにしてから読みこむ。
"""
import asyncio
import json
import os
import random
import tempfile

os.environ['GAME_SAVE'] = tempfile.mkdtemp()

from aiohttp.test_utils import TestClient, TestServer

import data
import save
import server
import game
from cards import equity, hand
from game import Othello, Poker
from othello import START, bits, flips, moves
from trump import Daifugo, Memory, Sevens




# ---------- オセロ ----------
def test_rule():
    """決まった手数で、進み方が何通りあるか（よく知られた数）と合う"""
    def ways(p, o, d):
        if d == 0:
            return 1
        m = moves(p, o)
        if not m:
            return ways(o, p, d - 1) if moves(o, p) else 1
        return sum(ways(o ^ f, p | f | x, d - 1) for x in bits(m) for f in [flips(p, o, x)])
    assert [ways(*START, d) for d in range(1, 7)] == [4, 12, 56, 244, 1396, 8200]


def conf(**o):
    return {'g': 'othello', 'b': 'a', 'w': 'cpu', 'lv': 0, 'cpu': 0, 'len': 5, **o}


def test_othello():
    for lv in (0, 1):                                # CPUと最後まで
        g = Othello(conf(lv=lv), [('a', 'あ')], lv)
        assert g.time == 0                           # 1人のときは、時間を数えない
        while not g.over:
            if g.turn == 0 and g.end is None:
                g.act('a', 'put', [g.tn, g.rnd.choice(g.snapshot()['ok'])])
            g.step(.5)
            json.dumps(g.snapshot())
        b, w = g.result()['n']
        assert g.win == (0 if b > w else 1 if w > b else -1)
    g = Othello(conf(w='b'), [('a', 'あ'), ('b', 'い'), ('c', 'う')], 1)
    g.act('b', 'put', [g.tn, 19])                    # 番でない人、見ている人、古い番、打てない所
    g.act('c', 'put', [g.tn, 19])
    g.act('a', 'put', [g.tn - 1, 19])
    for bad in (0, 64, -1, 2.5, None, True):
        g.act('a', 'put', [g.tn, bad])
    assert g.st == list(START)
    g.act('a', 'put', [g.tn, 19])
    assert g.turn == 1 and g.st != list(START)
    g.heroes['b'].away = True                        # 切れている間は、時計が止まる
    g.step(data.OTHELLO_TIME + 1)
    assert g.turn == 1
    g.rename('b', 'b2')
    g.step(data.OTHELLO_TIME + 1)                    # 時間切れは、かわりに1手
    assert g.turn == 0
    g.remove('b2')
    assert g.win == 0 and 'い' in g.why
    g = Othello(conf(w='b'), [('a', 'あ'), ('b', 'い')])
    # 白は打てる所がないのでパス。黒が続けて打つ
    g.st = [1 << 0 | 1 << 16, 1 << 1 | 1 << 17]
    g.put(2)
    assert g.turn == 0 and ['pass', 1] in g.events
    g.put(18)
    assert g.win == 0 and g.snapshot()['n'] == [6, 0]


# ---------- ポーカー ----------
def C(text):
    return ['23456789TJQKA'.index(x[0]) * 4 + 'shdc'.index(x[1]) for x in text.split()]


def test_hand():
    for text, no in (('As Ks Qs Js Ts 2h 3d', 9), ('5s 4s 3s 2s As Kh Kd', 8), ('9s 9h 9d 9c 2s', 7), ('9s 9h 9d 2c 2s 3s 3d', 6), ('As 9s 5s 3s 2s Kh Kd', 5),
                     ('As 2h 3d 4c 5s Kh Kd', 4), ('As Ah Ad 4c 5s', 3), ('As Ah 4d 4c 5s 5d Kc', 2), ('As Ah', 1), ('Ks Ah 2d 4c 9s Jd 7c', 0)):
        assert hand(C(text))[0] == no, text
    assert hand(C('As Ah 4d 4c 5s 5d Kc')) == (2, 12, 3, 11)
    assert hand(C('6s 5h 4d 3c 2s')) > hand(C('As 2h 3d 4c 5s'))          # A からの5まいは、いちばん弱いストレート
    assert .8 < equity(C('As Ah'), [], 1, random.Random(1), 2000) < .9    # A2まいは、だいたい85%


def table(chips, cards, board):
    """チップと手札を決めた卓。親は最後の人"""
    g = Poker(conf(g='poker'), [(str(i), str(i)) for i in range(len(chips))], 1)
    for s, c in zip(g.seats, chips):
        s.chips = c
    g.btn = len(chips) - 2
    g.deal()
    for s, c in zip(g.seats, cards):
        s.cards = C(c)
    g.deck[-5:] = C(board)[::-1]
    return g


def test_pots():
    # 0 が 100、1 が 300、2 が 1000。0 が一番、1 が二番に強い
    g = table([100, 300, 1000], ['As Ah', 'Ks Kh', 'Qs Qh'], '2c 7d 9h Jc 3d')
    assert g.turn == 2                               # 親は最後の人。3人なので、親から
    g.act('2', 'raise', [g.tn, 1000])
    g.act('0', 'call', [g.tn, 0])
    assert g.ph == 'bet'
    g.act('1', 'call', [g.tn, 0])
    while g.ph == 'next':
        g.step(1)
    assert [s.chips for s in g.seats] == [300, 400, 700], [s.chips for s in g.seats]
    assert [s.won for s in g.seats] == [300, 400, 0]
    # 引き分けは分ける
    g = table([200, 200], ['As Kh', 'Ad Kc'], '2c 7d 9h Jc 3d')
    g.act(g.seats[g.turn].id, 'raise', [g.tn, 200])
    g.act(g.seats[g.turn].id, 'call', [g.tn, 0])
    while g.ph == 'next':
        g.step(1)
    assert [s.chips for s in g.seats] == [200, 200]


def test_order():
    g = table([1000, 1000], ['As Kh', 'Ad Kc'], '2c 7d 9h Jc 3d')
    assert g.seats[g.btn].bet == 10 and g.turn == g.btn                   # 2人のときは、親が小さいほうを出し、先に決める
    old = g.tn
    g.act(str(g.turn), 'call', [g.tn, 0])
    assert g.ph == 'bet' and g.turn != g.btn                              # 大きいほうを出した人も、1回決められる
    g.act(str(g.turn), 'fold', [old, 0])                                  # 古いボタンは効かない
    assert not any(s.fold for s in g.seats)
    g.act(str(g.turn), 'fold', [g.tn, 0])                                 # ただで続けられるときは、降りない
    assert not any(s.fold for s in g.seats) and g.ph == 'next'
    g.step(1)
    assert len(g.board) == 3 and g.turn != g.btn
    # 足りないオールインでは、もう決めた人はレイズし直せない
    g = table([1000, 150, 1000], ['As Kh', 'Ad Kc', 'Qs Qh'], '2c 7d 9h Jc 3d')
    g.act('2', 'raise', [g.tn, 100])
    g.act('0', 'call', [g.tn, 0])
    g.act('1', 'raise', [g.tn, 150])
    assert g.turn == 2 and g.legal(g.seats[2]) == {'to': 50, 'min': 0, 'max': 0}


def test_secret():
    """ほかの人の手札は、勝負まで、どこにも入らない"""
    g = Poker(conf(g='poker', cpu=1), [('a', 'あ'), ('b', 'い')], 3)
    assert all(s[5] == 2 for s in g.snapshot()['s'])
    assert g.secret('a')['hc'] == g.seats[0].cards and g.secret('zz') == {}


def test_poker():
    """でたらめに遊んでも、チップの合計が合い、必ず終わる"""
    game.equity = lambda *a: equity(*a, tries=8)
    for seed in range(120):
        r = random.Random(seed)
        n = r.randint(1, 4)
        g = Poker(conf(g='poker', cpu=max(2 - n, r.randint(0, 4 - n)), len=20), [(str(i), '人') for i in range(n)], seed)
        total = len(g.seats) * data.CHIPS
        for _ in range(60000):
            g.step(.2)
            if g.over:
                break
            assert sum(s.chips + (s.put if g.ph != 'show' else 0) for s in g.seats) == total
            s = g.seats[g.turn]
            if g.ph == 'bet' and not s.cpu:
                g.act(s.id, r.choice(['fold', 'call', 'call', 'raise']), [g.tn, r.choice([r.randint(-5, 2000), None, 1.5])])
            if r.random() < .0005 and len(g.heroes) > 1:                  # 途中でぬける
                g.remove(r.choice(list(g.heroes)))
                total = -1
            if total == -1:
                break
        for _ in range(60000):                                           # ぬけた後は、時間切れだけで最後まで
            if g.over:
                break
            g.step(5)
        assert g.over and len(g.result()['who']) == len(g.seats)
        json.dumps(g.snapshot())
    game.equity = equity


# ---------- 大富豪・七並べ・神経衰弱 ----------
def daifugo(*hands, field='', rev=False, ex=0):
    """手札を決めた卓。0 の番から"""
    g = Daifugo(conf(g='daifugo', cpu=0, len=1, ex=ex), [(str(i), str(i)) for i in range(len(hands))], 1)
    g.seats.sort(key=lambda s: s.id)
    J = lambda t: [52 if x == 'JK' else C(x)[0] for x in t.split()]
    for s, h in zip(g.seats, hands):
        s.hand, s.last = J(h), ''
    g.field, g.who, g.rev = J(field), len(hands) - 1 if field else -1, rev
    g.go(0)
    g.do = lambda i, t: g.act(str(i), 'card' if t else 'pass', [g.tn, J(t)])
    return g


def test_daifugo():
    g = daifugo('4s 4h 9c JK', '5s 5h 8d', 'Ks 2s 3s', field='5c')
    g.do(0, '4s')                                    # 弱いカード、まい数ちがいは出せない
    g.do(0, '4s 4h')
    g.do(1, '8d')                                    # 番でない人
    assert g.turn == 0 and len(g.seats[0].hand) == 4
    g.do(0, '9c')
    assert g.turn == 1 and g.field == C('9c')
    g.do(1, '')
    g.do(2, '2s')
    g.do(0, 'JK')
    g.do(1, '')                                      # 一度パスしたら、場が流れるまで番がこない（1 は飛ばされる）
    assert g.turn == 2
    g.do(2, '3s')                                    # ジョーカーに勝てるのは、スペードの3だけ
    assert g.then and g.field == C('3s')
    g.step(2)
    assert g.field == [] and g.turn == 2
    g = daifugo('8s 4h 5h', '5s 6d', 'Ks 2s', field='7c')
    g.do(0, '8s')                                    # 8切り。同じ人から
    g.step(2)
    assert g.field == [] and g.turn == 0
    g = daifugo('6s 6h 6d JK 3c', '4s Ks', '5d 2s')
    g.do(0, '6s 6h 6d JK')                           # 革命（ジョーカー入り）
    assert g.rev
    g.do(1, '')
    g.do(2, '')
    g.step(2)
    g.do(0, '3c')                                    # 革命中の3は強い。あがり
    assert g.seats[0].place == 1 and g.usable(g.seats[1]) == set()
    g.do(1, '')
    g.do(2, '')                                      # 出した人があがっていたら、次の人から
    g.step(2)
    assert g.turn == 1 and g.field == []
    g = daifugo('6s 9h', '9s 9d', 'Ks 2s', field='5c 5d')
    assert g.usable(g.seats[0]) == set() and g.usable(g.seats[1]) == set(C('9s 9d'))
    # しばり
    g = daifugo('6s 9h 4d', '7s 7h 9d', '8h Ks Ah JK', field='5s', ex=1)
    g.do(0, '6s')
    assert g.lock == {C('6s')[0] & 3}
    g.do(1, '7h')                                    # ちがうマークは出せない
    assert g.turn == 1
    g.do(1, '7s')
    assert g.usable(g.seats[2]) == {C('Ks')[0], 52}
    g.do(2, 'Ks')
    g.do(0, '')
    g.do(1, '')
    g.step(2)
    assert not g.lock and g.usable(g.seats[2]) == set(g.seats[2].hand)
    g = daifugo('6s 6h 9h', '7s 7d 7h Kc', '8h Ks Kh Kd JK', field='5s 5h', ex=1)
    g.do(0, '6s 6h')
    g.do(1, '7s 7d')
    assert g.turn == 1
    g.do(1, '7s 7h')
    g.do(2, 'Kh JK')                                 # ジョーカーは、足りないマークの代わりになる
    assert g.turn == 0 and g.field == [C('Kh')[0], 52]
    g = daifugo('6s 9h', '7h', 'Ks 2s', field='5s')
    g.do(0, '6s')
    assert not g.lock                                # 選んでいなければ、しばりはない
    # 都落ち
    for ex in (0, 2):
        g = daifugo('9s', '6d 7d', 'Ks 2s', '4s 4h', field='5s', ex=ex)
        g.no, g.king = 2, g.seats[2]
        g.do(0, '9s')
        assert g.seats[0].place == 1 and (g.seats[2].place, len(g.seats[2].hand)) == ((4, 0) if ex else (0, 2))
    g.do(1, '')
    g.do(3, '')
    g.step(2)
    g.do(1, '6d')
    g.do(3, '')
    g.step(2)
    g.do(1, '7d')
    assert [s.place for s in g.seats] == [1, 2, 4, 3] and g.ph == 'show' and g.seats[2].won == 0
    # 2回目のカード交換
    g = Daifugo(conf(g='daifugo', cpu=0, len=2), [(str(i), str(i)) for i in range(4)], 5)
    for i, s in enumerate(g.seats):
        s.place = i + 1
    g.next_round()
    assert g.turn == 0 and len(g.gives) == 2 and len(g.seats[0].hand) + len(g.seats[3].hand) in (26, 27, 28)
    n = [len(s.hand) for s in g.seats]
    g.act('0' if g.seats[0].id == '0' else g.seats[0].id, 'card', [g.tn, g.seats[0].hand[:1]])      # 2まいでないと、わたせない
    assert g.turn == 0
    g.act(g.seats[0].id, 'card', [g.tn, g.seats[0].hand[:2]])
    assert g.turn == 1 and len(g.seats[0].hand) == n[0] - 2 and len(g.seats[3].hand) == n[3] + 2
    g.act(g.seats[1].id, 'card', [g.tn, g.seats[1].hand[:1]])
    assert not g.gives and g.turn == 3 and sum(len(s.hand) for s in g.seats) == 53      # 大貧民から始める


def test_sevens():
    g = Sevens(conf(g='sevens', cpu=0, len=1), [(str(i), str(i)) for i in range(3)], 1)
    a, b, c = g.seats
    assert sum(len(s.hand) for s in g.seats) == 48 and len(g.line) == 4
    a.hand, b.hand, c.hand = C('8s 9s Kd'), C('6s 5h 2c'), C('Ts As 3c')
    g.go(0)
    g.act(a.id, 'card', [g.tn, C('9s')[0]])          # となりでない
    assert g.turn == 0
    g.act(a.id, 'card', [g.tn, C('8s')[0]])
    assert g.turn == 1 and C('9s')[0] in g.ends() and C('6s')[0] in g.ends()
    for _ in range(data.PASS + 1):                   # 4回目のパスで失格。手札は場へ
        g.turn = 1
        g.act(b.id, 'pass', [g.tn, 0])
    assert b.place == 3 and not b.hand and set(C('6s 5h 2c')) <= g.line
    assert C('5s')[0] in g.ends() and C('4h')[0] not in g.ends()      # とびとびの所からは、つながらない
    g.go(0)
    g.act(a.id, 'card', [g.tn, C('9s')[0]])
    a.hand = C('6h')
    g.go(0)
    g.act(a.id, 'card', [g.tn, C('6h')[0]])
    assert a.place == 1 and c.place == 2 and g.ph == 'show'


def test_memory():
    g = Memory(conf(g='memory', cpu=0, len=24), [('a', 'a'), ('b', 'b')], 1)
    me = g.seats[g.turn]
    assert len(g.cards) == 24 and set(g.snapshot()['bd']) == {-1}     # ふせたカードの中身は送らない
    k = next(i for i in range(1, 24) if g.cards[i] >> 2 == g.cards[0] >> 2)
    g.act(me.id, 'flip', [g.tn, 0])
    assert g.snapshot()['bd'].count(-1) == 23
    g.act(me.id, 'flip', [g.tn, 0])                  # 同じカードは、めくれない
    assert len(g.up) == 1
    g.act(me.id, 'flip', [g.tn, k])
    g.step(1)
    assert me.score == 1 and g.seats[g.turn] is me and g.snapshot()['bd'].count(-1) == 22      # もう1回
    a = g.got.index(-1)
    b = next(i for i in range(24) if g.got[i] < 0 and g.cards[i] >> 2 != g.cards[a] >> 2)
    g.act(me.id, 'flip', [g.tn, a])
    g.act(me.id, 'flip', [g.tn, b])
    g.step(2)
    assert g.seats[g.turn] is not me and g.up == []


def test_tally():
    """この部屋の成績。CPUと、ぬけた人は数えない"""
    import server
    from types import SimpleNamespace as N
    r = server.Room('rm-test')
    r.players = [N(id='a'), N(id='b')]
    r.count({'g': 'othello', 'win': 1, 'who': [['a', ''], ['b', '']]})
    r.count({'g': 'othello', 'win': -1, 'who': [['a', ''], ['cpu', '']]})
    r.count({'g': 'poker', 'who': [['a', '', 0, 9], ['cpu0', '', 1, 8], ['b', '', 0, 0]]})
    r.count({'g': 'sevens', 'who': [['b', '', 0, 3, 1], ['a', '', 0, 3, 1], ['out1', '', 1, 0, 3]]})
    assert r.scores() == [['a', 2, 4], ['b', 2, 3]]


def test_trump():
    """でたらめに遊んでも、必ず終わる。ほかの人の手札は、どこにも入らない"""
    for kind in ('daifugo', 'sevens', 'memory'):
        for seed in range(60):
            r = random.Random(seed)
            n, a = r.randint(1, 4), data.GAMES[kind]
            g = game.make(conf(g=kind, ex=r.randint(0, 3), lv=r.randint(0, 2), cpu=max(a['min'] - n, r.randint(0, 4 - n)), len=r.choice(a['lens'])), [(str(i), '人') for i in range(n)], seed)
            for _ in range(50000):
                g.step(.3)
                if g.over:
                    break
                st, s = g.snapshot(), g.seats[g.turn]
                assert not {'hc', 'ok'} & set(st) and all(isinstance(x[4], int) for x in st['s'])
                if kind == 'memory':
                    assert sum(c >= 0 for c in st['bd']) <= 2
                if st['turn'] >= 0 and not s.cpu:
                    x = g.secret(s.id).get('ok') or [None]
                    what = 'flip' if kind == 'memory' else 'card' if r.random() < .85 else 'pass'
                    g.act(s.id, what, [g.tn, r.randint(-2, 60) if kind == 'memory' else r.choice(x) if kind == 'sevens' else r.sample(x, min(len(x), st['give'] or len(st['f']) or 1))])
                if r.random() < .0005 and len(g.heroes) > 1:
                    g.remove(r.choice(list(g.heroes)))
            who = g.result()['who']
            assert g.over and who[0][4] == 1 and len(who) == len(g.seats)


# ---------- 通信 ----------
class Bot:
    def __init__(self, ws):
        self.ws, self.srv, self.peers, self.id, self.no, self.rooms = ws, {}, set(), '', None, []

    async def until(self, f, t=5):
        async def go():
            while not f():
                m = json.loads((await self.ws.receive()).data)
                k = m['k']
                if k == 'hi':
                    self.id = m['id']
                    assert m['g'] == data.GAME_ID and m['v'] == data.PROTOCOL
                elif k == 's':
                    self.srv, self.peers = dict(m['peers'][0][1]), {p[0] for p in m['peers'][1:]}
                elif k == 'no':
                    self.no = m['why']
                elif k == 'x':
                    self.peers.discard(m['id'])
                elif k == 'p' and m['r'] == 'lobby':
                    self.rooms = m['d'].get('rooms', self.rooms)
                elif k == 'p' and m['id'] == 'server':
                    self.srv.update(m['d'])
                elif k == 'p':
                    self.peers.add(m['id'])
        await asyncio.wait_for(go(), t)

    def join(self, key, **o):
        return self.ws.send_json({'k': 'join', 'r': 'rm-test', 'key': key, **o})

    def say(self, **d):
        return self.ws.send_json({'k': 'p', 'r': 'rm-test', 'd': d})

    def press(self, t, **d):
        return self.ws.send_json({'k': 'e', 'r': 'rm-test', 't': t, 'd': d})

    def act(self, w, *v):
        return self.press('act', w=w, v=[self.srv['st']['tn'], *v] if w != 'say' else v[0])


async def net():
    async with TestClient(TestServer(server.make_app())) as c:
        async def bot():
            b = Bot(await c.ws_connect('/ws'))
            await b.until(lambda: b.id)
            return b
        a, b = await bot(), await bot()
        await b.join('kb')
        await b.until(lambda: b.no)
        assert b.no == 'not_found'
        await a.join('ka', new=True)
        await a.until(lambda: a.srv.get('ld') == a.id)
        await a.say(n='<b>あ\u202e', lk='0,0,0,0')
        assert a.srv['cf']['w'] == 'cpu'
        await b.join('kb')
        await b.until(lambda: len(b.peers) == 2)
        await a.until(lambda: a.srv['cf']['b'] == a.id and a.srv['cf']['w'] == b.id)      # 入った友だちが、相手になる
        await b.press('start')                       # リーダーでない人は、始めることも、変えることもできない
        await b.press('set', g='poker')
        await asyncio.sleep(.1)
        room = server.hub.rooms['rm-test']
        assert room.game is None and room.conf['g'] == 'othello'
        await a.press('set', b=b.id)                 # 相手を黒に選ぶと、入れかわる
        await a.until(lambda: a.srv['cf']['b'] == b.id and a.srv['cf']['w'] == a.id)
        await a.press('set', swap=1)
        await a.until(lambda: a.srv['cf']['b'] == a.id)
        for bad in ({'g': 3}, {'g': 'x'}, {'lv': 9}, {'lv': True}, {'cpu': [1]}, {'len': 7}, {'b': {}}, {'w': 'だれか'}):
            await a.press('set', **bad)
        await a.press('start')
        for q in (a, b):
            await q.until(lambda: q.srv.get('st'))
        assert room.conf['g'] == 'othello' and room.conf['lv'] == 1
        print('  OK 部屋を作る・入る・選ぶ・始める')

        for bad in ('x', '[]', '{"k":"p","r":"rm-test","d":{"ak":"z","pt":true}}', '{"k":"join","r":[]}', '{"k":"e","r":"rm-test","t":{},"d":3}', '{"k":"e","r":"rm-test","t":"act","d":{"w":"put","v":{"a":1}}}'):
            await b.ws.send_str(bad)                 # おかしなデータでも止まらない
        await b.act('put', 19)                       # 番でない人は打てない
        await a.act('put', 19)
        await b.until(lambda: b.srv['st']['turn'] == 1)
        assert b.srv['st']['n'] == [4, 1]
        await b.act('say', 2)
        await a.until(lambda: ['say', b.id, 'ゲスト', 2] in a.srv['st']['ev'])
        print('  OK 石が伝わる・番でない人は打てない・スタンプ')

        old = b.id                                   # 切れて、もどる
        await b.ws.close()
        await a.until(lambda: a.srv['st']['who'][1][3])
        n = await bot()
        await n.join('ちがう', back=True)
        await n.until(lambda: n.no)
        n.no = None
        await n.join('kb', back=True)
        await n.until(lambda: n.srv.get('st') and n.srv['st']['who'][1][0] == n.id and not n.srv['st']['who'][1][3])
        assert n.id != old
        await n.act('put', n.srv['st']['ok'][0])     # 続きを打てる
        await a.until(lambda: a.srv['st']['turn'] == 0)
        print('  OK 切れてから、もどって続ける')
        await n.press('act', w='giveup')
        await a.until(lambda: a.srv['ph'] == 'end')
        assert a.srv['res']['win'] == 0 and a.srv['cf']['b'] == n.id      # 次は、黒と白が入れかわる
        print('  OK 結果・次は黒と白が入れかわる')

        await a.press('set', g='poker', cpu=1, len=5)
        await a.press('start')
        for q in (a, n):
            await q.until(lambda: q.srv['ph'] == 'play' and q.srv['st'].get('hc') and q.srv['st']['g'] == 'poker')
        cards = {q.id: room.game.seats[i].cards for i, q in enumerate((a, n))}
        for q in (a, n):                             # 手札は、本人にだけ届く
            assert q.srv['st']['hc'] == cards[q.id] and all(s[5] == 2 for s in q.srv['st']['s'])
        for q in (a, n):
            await q.until(lambda: q.srv['st'].get('ac') or q.srv['st']['turn'] >= 0 and room.game.seats[q.srv['st']['turn']].id in (a.id, n.id), 10)
        print('  OK ポーカーの手札は、本人にだけ届く')

        await a.ws.send_json({'k': 'leave', 'r': 'rm-test'})      # リーダーがぬけると、次の人がリーダー
        await n.until(lambda: n.srv['ld'] == n.id)
        room.game.over = True
        await n.until(lambda: n.srv['ph'] == 'end')
        assert len(n.srv['res']['who']) == 3
        print('  OK リーダーの交代')

        # 記録：外から来た人は、書けない
        port = c.server.port
        me = {'Host': f'localhost:{port}'}
        o = await (await c.get('/save', headers=me)).json()
        assert o['here'] and o['path'] == str(save.FILE)
        assert (await c.post('/save', json={'rev': 0, 'data': {'v': 1}}, headers=me)).status == 200
        assert (await c.post('/save', json={'rev': 0, 'data': {'v': 1}}, headers=me)).status == 409
        for h in ({'Host': 'abc.trycloudflare.com'}, {**me, 'Cf-Ray': '1'}, {**me, 'Origin': 'https://example.com'}):
            assert (await c.post('/save', json={'rev': 1, 'data': {'v': 1}}, headers=h)).status == 403
            o = await (await c.get('/save', headers=h)).json()
            assert o == {'here': False}              # 記録も、ファイルの場所も見せない
        assert save.load()['rev'] == 1
        print('  OK 記録は、このPCからだけ書ける')


if __name__ == '__main__':
    for f in (test_rule, test_othello, test_hand, test_pots, test_order, test_secret, test_poker, test_daifugo, test_sevens, test_memory, test_tally, test_trump):
        f()
        print('OK', f.__name__)
    asyncio.run(net())
    print('全部成功')
