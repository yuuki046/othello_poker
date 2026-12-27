"""1回の遊び。オセロ（Othello）とポーカー（Poker）。画面や通信のことは、何も知らない。

server.py が使うのは、次のものだけ。
  make(conf, people)  conf=部屋で決めたこと people=[(id, name)…]
  heroes              部屋の人（見ている人もふくむ）。away=通信が切れている
  remove(id) rename(old, new)
  act(id, 名前, 値)    ボタンが押された
  step(dt)            時間を進める
  ver                 ようすが変わるたびに増える番号（変わったら、すぐ送る）
  snapshot()          みんなに送る「いまのようす」
  secret(id)          その人にだけ送る物。ほかの人の手札は、ここ以外に絶対に入れない
  events              起きたこと。送ったあと、server.py が空にする
  over                終わったら True      result()  結果
"""
import random
import time

import data
from cards import best5, equity, hand
from othello import START, Think, bits, count, flips, moves


def whole(v, default=-1):
    """人から届いた値を整数にする"""
    return v if isinstance(v, int) and not isinstance(v, bool) and abs(v) < 10 ** 9 else default


class Hero:
    def __init__(self, pid, name):
        self.id, self.name, self.away, self.say = pid, name, False, -9.0


class Seat:
    """オセロの黒と白、ポーカーの席。cpu=コンピューター"""
    def __init__(self, pid, name, cpu=False):
        self.id, self.name, self.cpu = pid, name, cpu
        # ここから下は、ポーカーだけ
        self.chips, self.best, self.place = data.CHIPS, 0, 0      # best=この回で出した一番の役 place=ぬけた順番
        self.out = self.gone = False                              # out=チップがなくなった gone=部屋を出た
        self.fresh()

    def fresh(self):
        self.cards, self.bet, self.put = [], 0, 0                 # bet=この場面で出した数 put=この回で出した合計
        self.fold = self.allin = self.acted = False
        self.last, self.won = '', 0


class Base:
    def __init__(self, people, seed=None):
        self.rnd = random.Random(seed)
        self.heroes = {i: Hero(i, n) for i, n in people}
        self.seats, self.events = [], []
        self.over, self.ver, self.tn = False, 0, 0                # tn=番の番号。古いボタンが、次の番で効かないように使う
        self.left, self.time = 0.0, 0                             # 番の残り秒数
        self.t = 0.0

    def set_clock(self, limit):
        """人が2人以上で遊ぶときだけ、時間を数える"""
        self.time = limit if sum(not s.cpu for s in self.seats) > 1 else 0

    def new_turn(self):
        self.tn += 1
        self.ver += 1
        self.left = self.time

    def away(self, seat):
        h = self.heroes.get(seat.id)
        return bool(h and h.away)

    def rename(self, old, new):
        """つなぎ直した人は、番号（id）が変わる"""
        h = self.heroes.pop(old)
        h.id, h.away = new, False
        self.heroes[new] = h
        for s in self.seats:
            if s.id == old:
                s.id = new
        self.ver += 1

    def stamp(self, pid, v):
        h = self.heroes.get(pid)
        if h and 0 <= whole(v) < len(data.STAMPS) and self.t - h.say >= 1:
            h.say = self.t
            self.events.append(['say', pid, h.name, v])
            self.ver += 1


# ====================================================================== オセロ
class Othello(Base):
    def __init__(self, conf, people, seed=None):
        super().__init__(people, seed)
        names, self.lv = dict(people), conf['lv']
        for i, who in enumerate((conf['b'], conf['w'])):
            self.seats.append(Seat(who, names[who]) if who in names else Seat(f'cpu{i}', f'CPU（{data.LEVELS[self.lv]}）', True))
        self.set_clock(data.OTHELLO_TIME)
        self.st, self.turn, self.last = list(START), 0, -1        # st=[黒, 白]
        self.end, self.win, self.why = None, -1, ''               # end=終わりを見せる残り秒数
        self.think = None
        self.new_turn()

    def can(self):
        return moves(self.st[self.turn], self.st[1 - self.turn]) if self.end is None else 0

    def put(self, sq):
        x, me = 1 << sq, self.turn
        if not self.can() & x:
            return
        f = flips(self.st[me], self.st[1 - me], x)
        self.st[me] |= f | x
        self.st[1 - me] ^= f
        self.last, self.think = sq, None
        self.events.append(['put', me, sq, count(f)])
        self.turn = 1 - me
        if not self.can():
            self.turn = me
            if not self.can():
                b, w = map(count, self.st)
                return self.finish(0 if b > w else 1 if w > b else -1, '')
            self.events.append(['pass', 1 - me])
        self.new_turn()

    def finish(self, win, why):
        self.end, self.win, self.why, self.think = 3.0, win, why, None
        self.events.append(['fin', win])
        self.ver += 1

    def remove(self, pid):
        h = self.heroes.pop(pid, None)
        for i, s in enumerate(self.seats):
            if h and s.id == pid and self.end is None:
                self.finish(1 - i, f'{s.name}が部屋を出た')

    def act(self, pid, what, v):
        if what == 'say':
            return self.stamp(pid, v)
        me = next((i for i, s in enumerate(self.seats) if s.id == pid), None)
        if me is None or self.end is not None:
            return
        if what == 'giveup':
            self.finish(1 - me, f'{self.seats[me].name}が降参した')
        elif what == 'put' and me == self.turn and isinstance(v, list) and len(v) == 2 and v[0] == self.tn and 0 <= whole(v[1]) < 64:
            self.put(v[1])

    def step(self, dt):
        if self.over:
            return
        self.t += dt
        if self.end is not None:
            self.end -= dt
            self.over = self.end <= 0
            return
        s = self.seats[self.turn]
        if s.cpu:
            if not self.think:
                t = Think(self.st[self.turn], self.st[1 - self.turn], self.lv, self.rnd)
                self.think = [t, t.run(), self.t + self.rnd.uniform(.7, 1.1)]
            t, run, when = self.think
            begin = time.perf_counter()
            while run and time.perf_counter() - begin < .008:     # 少しずつ考える
                if next(run, self) is self:
                    self.think[1] = run = None
            if not run and self.t >= when:
                self.put(t.best)
        elif self.time and not s.cpu and not self.away(s):        # 切れている間は、時計を止める
            self.left -= dt
            if self.left <= 0:
                t = Think(self.st[self.turn], self.st[1 - self.turn], 1, self.rnd)
                for _ in t.run():
                    pass
                self.events.append(['late', self.turn])
                self.put(t.best)

    def snapshot(self):
        b, w = self.st
        return {'g': 'othello', 'tn': self.tn, 'bd': ''.join('b' if b >> i & 1 else 'w' if w >> i & 1 else '.' for i in range(64)),
                'turn': self.turn if self.end is None else -1, 'ok': [x.bit_length() - 1 for x in bits(self.can())], 'last': self.last,
                'n': [count(b), count(w)], 'win': self.win if self.end is not None else None, 'why': self.why,
                'left': round(self.left, 1) if self.time else None,
                'who': [[s.id, s.name, int(s.cpu), int(self.away(s))] for s in self.seats]}

    def secret(self, pid):
        return {}

    def result(self):
        return {'g': 'othello', 'n': [count(x) for x in self.st], 'win': self.win, 'why': self.why, 'lv': self.lv,
                'who': [[s.id, s.name, int(s.cpu)] for s in self.seats]}


# ====================================================================== ポーカー
class Poker(Base):
    """テキサスホールデム。ph：bet=だれかの番 next=次のカードを待つ show=勝ち負けを見せる"""
    def __init__(self, conf, people, seed=None):
        super().__init__(people, seed)
        self.seats = [Seat(i, n) for i, n in people]
        for i in range(min(conf['cpu'], data.MAX_ROOM - len(people))):
            self.seats.append(Seat(f'cpu{i}', f'CPU {data.CPU_NAMES[i]}', True))
        self.set_clock(data.POKER_TIME)
        self.max, self.no, self.outs = conf['len'], 0, 0
        self.btn = self.rnd.randrange(len(self.seats))
        self.deal()

    # ---------- 順番 ----------
    def after(self, i):
        """i の次の人から、ひと回り（最後が i）"""
        n = len(self.seats)
        return [self.seats[(i + k) % n] for k in range(1, n + 1)]

    def inn(self):
        """まだ降りていない人"""
        return [s for s in self.seats if not s.out and not s.fold]

    def free(self):
        """まだチップを出せる人"""
        return [s for s in self.inn() if not s.allin]

    # ---------- 1回の始まり ----------
    def deal(self):
        self.no += 1
        for s in self.seats:
            s.fresh()
        live = [s for s in self.after(self.btn) if not s.out]
        self.btn = self.seats.index(live[0])
        self.sb, self.bb = data.BLINDS[min((self.no - 1) // data.BLIND_UP, len(data.BLINDS) - 1)]
        order = live if len(live) == 2 else live[1:] + live[:1]    # 2人のときは、親（D）が小さいほうを出す
        self.deck = list(range(52))
        self.rnd.shuffle(self.deck)
        for s in order * 2:
            s.cards.append(self.deck.pop())
        self.board, self.show, self.win5 = [], False, []
        self.pay(order[0], self.sb)
        self.pay(order[1], self.bb)
        self.cur, self.minr, self.raises, self.ready = self.bb, self.bb, 0, set()
        self.events.append(['deal', self.no])
        self.ph, self.turn, self.wait = 'bet', -1, 0
        self.go_on(self.seats.index(order[1]))

    def pay(self, s, n):
        n = min(n, s.chips)
        s.chips -= n
        s.bet += n
        s.put += n
        s.allin = s.chips == 0
        return n

    # ---------- 番 ----------
    def need(self, s):
        """この人は、まだ決めることがあるか"""
        if s.out or s.fold or s.allin:
            return False
        if s.bet < self.cur:
            return True
        return not s.acted and len(self.free()) > 1

    def go_on(self, i):
        """i の次の人へ。だれも残っていなければ、次の場面へ"""
        if len(self.inn()) == 1:
            return self.settle()
        for s in self.after(i):
            if self.need(s):
                self.turn = self.seats.index(s)
                self.wait = self.rnd.uniform(.9, 1.8)              # CPUが考えているように見せる
                return self.new_turn()
        self.turn = -1
        self.ph = 'next'
        self.show = self.show or len(self.free()) <= 1            # もう勝負が決まっているので、手札を見せる
        self.wait = 1.6 if self.show else .9
        self.new_turn()

    def street(self):
        """場のカードを開く（3まい → 1まい → 1まい → 勝負）"""
        for s in self.seats:
            s.bet, s.acted = 0, False
            if not (s.fold or s.allin or s.out):
                s.last = ''
        if len(self.board) == 5:
            return self.settle()
        self.board += [self.deck.pop() for _ in range(1 if self.board else 3)]
        self.events.append(['open', len(self.board)])
        self.cur, self.minr, self.raises, self.ph = 0, self.bb, 0, 'bet'
        self.go_on(self.btn)

    def legal(self, s):
        """いまできること。to=コールに足りない数 min max=レイズした後の合計（0なら、できない）"""
        to, top = min(self.cur - s.bet, s.chips), s.bet + s.chips
        can = not s.acted and s.chips > to and len(self.free()) > 1
        return {'to': to, 'min': min(self.cur + self.minr, top) if can else 0, 'max': top if can else 0}

    def play(self, i, what, total=0):
        s = self.seats[i]
        a = self.legal(s)
        if what == 'raise' and not a['max']:
            what = 'call'
        if what == 'fold' and a['to'] == 0:                       # ただで続けられるときは、降りない
            what = 'call'
        if what == 'fold':
            s.fold, s.last = True, '降りた'
            self.events.append(['fold', s.id])
        elif what == 'call':
            n = self.pay(s, a['to'])
            s.last = 'オールイン' if s.allin else 'コール' if n else 'チェック'
            self.events.append(['bet' if n else 'check', s.id, n])
        else:
            total = max(a['min'], min(a['max'], total))
            up, first = total - self.cur, self.cur == 0
            n = self.pay(s, total - s.bet)
            if up >= self.minr:                                   # 足りないオールインでは、もう決めた人はレイズし直せない
                self.minr = up
                for o in self.seats:
                    o.acted = False
            self.cur = total
            self.raises += 1
            s.last = 'オールイン' if s.allin else ('ベット' if first else 'レイズ') + f' {total}'
            self.events.append(['bet', s.id, n])
        s.acted = True
        self.go_on(i)

    # ---------- 勝ち負け ----------
    def settle(self):
        inn = self.inn()
        top = sorted((s.put for s in self.seats), reverse=True)
        for s in inn:                                             # だれも受けなかった分は、返す
            if s.put == top[0] > top[1]:
                s.chips += top[0] - top[1]
                s.put = top[1]
        five = len(inn) > 1
        rank = {s: hand(s.cards + self.board) if five else (0,) for s in inn}
        pots, low = [], 0                                         # 出した数がちがうと、取り合える分もちがう
        for lv in sorted({s.put for s in inn}):
            pots.append([sum(min(s.put, lv) - min(s.put, low) for s in self.seats), [s for s in inn if s.put >= lv]])
            low = lv
        pots[-1][0] += sum(max(0, s.put - low) for s in self.seats)
        order = self.after(self.btn)
        for n, who in pots:
            high = max(rank[s] for s in who)
            who = [s for s in order if s in who and rank[s] == high]
            for k, s in enumerate(who):
                s.won += n // len(who) + (k < n % len(who))
        for s in inn:
            s.chips += s.won
            if five:
                s.best = max(s.best, rank[s][0])
                s.last = data.HANDS[rank[s][0]]
        if five:
            self.show = True
            self.win5 = sorted({c for s in inn if rank[s] == max(rank.values()) for c in best5(s.cards + self.board)})
        self.ph, self.turn, self.wait = 'show', -1, 9 if five else 4
        self.events.append(['win', [s.id for s in inn if s.won]])
        self.new_turn()

    def next_hand(self):
        lost = sorted((s for s in self.seats if not s.out and (s.chips == 0 or s.gone)), key=lambda s: s.put)
        for s in lost:
            self.outs += 1
            s.out, s.place, s.chips = True, self.outs, 0
        live = [s for s in self.seats if not s.out]
        if len(live) < 2 or all(s.cpu for s in live) or self.no >= self.max:
            self.over = True
            self.ver += 1
        else:
            self.deal()

    # ---------- 人 ----------
    def remove(self, pid):
        if not self.heroes.pop(pid, None):
            return
        i, s = next((i, s) for i, s in enumerate(self.seats) if s.id == pid)
        s.gone = True
        self.ver += 1
        if s.out or self.ph == 'show' or s.fold:
            return
        s.fold, s.last = True, '部屋を出た'
        if self.turn == i or len(self.inn()) == 1:
            self.go_on(i)

    def act(self, pid, what, v):
        if what == 'say':
            return self.stamp(pid, v)
        i = next((i for i, s in enumerate(self.seats) if s.id == pid), None)
        if i is None or not isinstance(v, list) or len(v) != 2 or v[0] != self.tn:
            return
        if what == 'next' and self.ph == 'show':
            self.ready.add(self.seats[i].id)
            if all(h.away or h.id in self.ready for h in self.heroes.values()):
                self.wait = 0
        elif self.ph == 'bet' and i == self.turn and what in ('fold', 'call', 'raise'):
            self.play(i, what, whole(v[1], 0))

    def step(self, dt):
        if self.over:
            return
        self.t += dt
        if self.ph != 'bet':
            self.wait -= dt
            if self.wait <= 0:
                self.street() if self.ph == 'next' else self.next_hand()
            return
        s = self.seats[self.turn]
        if s.cpu:
            self.wait -= dt
            if self.wait <= 0:
                self.play(self.turn, *self.choose(s))
        elif self.time:
            self.left -= dt                                       # ほかの人を待たせないように、切れている人の時計も進める
            if self.left <= 0:
                self.events.append(['late', s.id])
                self.play(self.turn, 'fold')

    def choose(self, s):
        """CPUの決め方。自分の手札と、場のカードだけを見る"""
        n, a, r = len(self.inn()) - 1, self.legal(s), self.rnd.random
        eq = equity(s.cards, self.board, n, self.rnd)
        power, pot, to = eq * (n + 1), sum(o.put for o in self.seats), a['to']      # power=1 で、ふつうの強さ
        bet = self.cur + int(max(self.minr, pot * self.rnd.uniform(.4, .9))) // 10 * 10
        if to == 0:
            return ('raise', bet) if power > 1.35 and r() < .75 or r() < .08 else ('call', 0)
        if power > 1.65 and r() < .6 and self.raises < 3:
            return 'raise', bet
        odds = to / (pot + to)
        fear = .04 + .12 * min(1, to / max(1, s.chips + to))      # 大きくかけられるほど、相手は強いと考える
        if eq > odds + fear or (to <= self.bb and power > .75):
            return 'call', 0
        return ('raise', bet) if r() < .03 and self.raises < 2 else ('fold', 0)

    # ---------- 送るもの ----------
    def snapshot(self):
        def seen(s):
            """みんなに見せてよい手札だけ"""
            return s.cards if self.show and not s.fold and not s.out else len(s.cards) if not s.fold else 0
        return {'g': 'poker', 'tn': self.tn, 'no': self.no, 'max': self.max, 'ph': self.ph, 'bd': self.board, 'bl': [self.sb, self.bb],
                'pot': sum(s.put for s in self.seats), 'turn': self.turn, 'btn': self.btn, 'w5': self.win5,
                'left': round(self.left, 1) if self.time and self.ph == 'bet' else None,
                's': [[s.id, s.name, s.chips, s.bet, s.last, seen(s), int(s.fold), int(s.out or s.gone), int(self.away(s)), s.won, int(s.cpu)] for s in self.seats]}

    def secret(self, pid):
        s = next((s for s in self.seats if s.id == pid), None)
        if not s or s.out:
            return {}
        o = {'hc': s.cards, 'hn': hand(s.cards + self.board)[0]}
        if self.ph == 'bet' and self.seats[self.turn] is s:
            o['ac'] = self.legal(s)
        return o

    def result(self):
        order = sorted(self.seats, key=lambda s: (-s.chips, -s.place))
        return {'g': 'poker', 'who': [[s.id, s.name, int(s.cpu), s.chips, s.best] for s in order]}


def make(conf, people, seed=None):
    return (Poker if conf['g'] == 'poker' else Othello)(conf, people, seed)
