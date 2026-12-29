"""大富豪（Daifugo）・七並べ（Sevens）・神経衰弱（Memory）。画面や通信のことは、何も知らない。

カードの番号は cards.py と同じ（c // 4 = 数字、c % 4 = マーク）。52 はジョーカー。
どれも、番の人が1つ決めると次へ進む。人がぬけたら、CPUが続きを受け持つ。
"""
import data
from base import Base, Seat, whole

JOKER = 52


class Trump(Base):
    """3つのゲームの、同じところ。 ph：play=だれかの番 show=1回の終わりを見せている"""
    kind = ''

    def __init__(self, conf, people, seed=None):
        super().__init__(people, seed)
        self.seats = [Seat(i, n) for i, n in people]
        for i in range(min(conf['cpu'], data.MAX_ROOM - len(people))):
            self.seats.append(Seat(f'cpu{i}', f'CPU {data.CPU_NAMES[i]}', True))
        self.rnd.shuffle(self.seats)
        for s in self.seats:
            s.hand, s.score, s.last, s.place = [], 0, '', 0
        self.set_clock(data.TRUMP_TIME)
        self.max, self.lv, self.no = conf['len'], conf['lv'], 0
        self.turn, self.wait, self.pause, self.then = 0, 0, 0, None      # pause=見せるために止める秒数 then=そのあとにすること
        self.ph, self.ready = 'play', set()
        self.deal()

    # ---------- 番 ----------
    def after(self, i):
        """i の次の席から、ひと回り（最後が i）"""
        n = len(self.seats)
        return [(i + k) % n for k in range(1, n + 1)]

    def go(self, i):
        self.turn = i
        ends = self.kind != 'memory' and not any(s.hand for s in self.seats if not s.cpu)
        self.wait = .25 if ends else self.rnd.uniform(*data.THINK)         # CPUが考えているように見せる。人が全員あがったら、早く進める
        self.new_turn()

    def stop(self, sec, then):
        """sec 秒見せてから、then をする。その間は、だれも動かせない"""
        self.pause, self.then = sec, then
        self.tn += 1
        self.ver += 1

    def step(self, dt):
        if self.over:
            return
        self.t += dt
        if self.then:
            self.pause -= dt
            if self.pause <= 0:
                f, self.then = self.then, None
                f()
            return
        s = self.seats[self.turn]
        if s.cpu:
            self.wait -= dt
            if self.wait <= 0:
                self.auto(s)
        elif self.time:
            self.left -= dt
            if self.left <= 0:
                self.events.append(['late', s.id])
                self.auto(s)

    def act(self, pid, what, v):
        if what == 'say':
            return self.stamp(pid, v)
        i = next((i for i, s in enumerate(self.seats) if s.id == pid), None)
        if i is None or not isinstance(v, list) or len(v) != 2 or v[0] != self.tn:
            return
        if what == 'next' and self.ph == 'show':
            self.ready.add(pid)
            if all(h.away or h.id in self.ready for h in self.heroes.values()):
                self.pause = 0
        elif self.ph == 'play' and not self.then and i == self.turn:
            self.press(self.seats[i], what, v[1])

    def remove(self, pid):
        """ぬけた人の席は、CPUが続ける"""
        if not self.heroes.pop(pid, None):
            return
        i, s = next((i, s) for i, s in enumerate(self.seats) if s.id == pid)
        s.id, s.name, s.cpu = f'out{i}', f'{s.name}（CPU）', True
        self.wait = 1
        self.ver += 1
        if all(s.cpu for s in self.seats):
            self.over = True

    # ---------- 1回の終わり ----------
    def finish(self):
        """place（順位）が決まった。点を足して、見せる。1位は人数-1点、最下位は0点"""
        for s in self.seats:
            s.won = len(self.seats) - s.place
            s.score += s.won
        self.events.append(['win', [s.id for s in self.seats if s.place == 1]])
        self.ph, self.ready = 'show', set()
        self.stop(12, self.next_round)

    def next_round(self):
        if self.no >= self.max:
            self.over = True
            self.ver += 1
        else:
            self.ph = 'play'
            self.deal()

    # ---------- 送るもの ----------
    def snapshot(self):
        return {'g': self.kind, 'tn': self.tn, 'no': self.no, 'max': self.max, 'ph': self.ph, 'turn': -1 if self.then else self.turn,
                'left': round(self.left, 1) if self.time and not self.then else None,
                's': [[s.id, s.name, int(s.cpu), int(self.away(s)), len(s.hand), s.last, s.place, s.score] for s in self.seats], **self.table()}

    def mine(self, pid):
        return next((s for s in self.seats if s.id == pid), None)

    def result(self):
        """who の最後は順位。同じ点なら、同じ順位"""
        who = sorted(self.seats, key=lambda s: -s.score)
        return {'g': self.kind, 'who': [[s.id, s.name, int(s.cpu), s.score, 1 + sum(o.score > s.score for o in who)] for s in who]}


# ====================================================================== 大富豪
def power(c, rev=False):
    """強さ。3 が 0、2 が 12。革命（rev）で逆になる。ジョーカーは、いつも一番"""
    if c == JOKER:
        return 13
    p = ((c >> 2) - 1) % 13
    return 12 - p if rev else p


SPADE3, DIA3, EIGHT = 4, 6, 6         # ♠3、♦3 の番号と、8 の数字の番号


class Daifugo(Trump):
    """同じ数字を1〜4まい出す。8切り・革命・ジョーカーにスペードの3・2回目からのカード交換あり。
    conf の ex で、しばり（1）と都落ち（2）を足せる"""
    kind = 'daifugo'

    def __init__(self, conf, people, seed=None):
        ex = conf.get('ex', 0)
        self.bind, self.drop = bool(ex & 1), bool(ex & 2)
        super().__init__(conf, people, seed)

    def deal(self):
        self.no += 1
        deck = list(range(53))
        self.rnd.shuffle(deck)
        old = sorted(self.seats, key=lambda s: s.place)       # 前の順位
        self.king = old[0] if self.no > 1 else None           # 前の大富豪（都落ちで使う）
        self.lock = set()                                     # しばり中の、出せるマーク
        for i, s in enumerate(self.seats):
            s.hand = deck[i::len(self.seats)]
            s.passed, s.fell, s.last, s.won = False, False, '', 0
            s.name_ = data.CLASS[len(self.seats)][s.place - 1] if s.place else ''
        self.field, self.who, self.rev, self.top, self.gives = [], -1, False, 0, []
        self.events.append(['deal', self.no])
        if self.no > 1:
            n = len(old)
            for k in range(n // 2):                           # 大富豪と大貧民、富豪と貧民。下の人は、強いカードから自動でわたす
                self.gives.append([old[k], old[-1 - k], (n // 2 - k)])
            for rich, poor, k in self.gives:
                best = sorted(poor.hand, key=power)[-k:]
                self.move_cards(poor, rich, best)
        self.lead = self.seats.index(old[-1]) if self.no > 1 else next(i for i, s in enumerate(self.seats) if DIA3 in s.hand)
        for s in self.seats:
            s.place = 0
        self.start()

    def start(self):
        """交換が残っていれば、わたす人の番。なければ、始める"""
        if self.gives:
            return self.go(self.seats.index(self.gives[0][0]))
        for s in self.seats:
            s.last = ''
        self.go(self.lead)

    def move_cards(self, a, b, cards):
        a.hand = [c for c in a.hand if c not in cards]
        b.hand = b.hand + list(cards)

    # ---------- 出せるか ----------
    def usable(self, s):
        """いま出せる組に入る、手札のカード"""
        n, fits = len(self.field), lambda c: not self.lock or c & 3 in self.lock
        if self.gives or not n:
            return set(s.hand)
        top = max(power(c, self.rev) for c in self.field if c != JOKER or n == 1)
        if self.field == [JOKER]:
            return {SPADE3} & set(s.hand)
        if n == 1:
            return {c for c in s.hand if power(c, self.rev) > top and (c == JOKER or fits(c))}
        same = {}
        for c in s.hand:
            if c != JOKER and fits(c):
                same.setdefault(c >> 2, []).append(c)
        j = JOKER in s.hand
        ok = {c for g in same.values() if len(g) + j >= n and power(g[0], self.rev) > top for c in g}
        return ok | {JOKER} if j and ok else ok

    def legal(self, s, cards):
        if not isinstance(cards, list) or not cards or any(whole(c) < 0 for c in cards) or len(set(cards)) != len(cards) or not set(cards) <= self.usable(s):
            return False
        if self.gives:
            return len(cards) == self.gives[0][2]
        return len({c >> 2 for c in cards if c != JOKER}) <= 1 and (not self.field or len(cards) == len(self.field))

    # ---------- 進める ----------
    def press(self, s, what, v):
        if what == 'pass' and self.field and not self.gives:
            self.skip(s)
        elif what == 'card' and self.legal(s, v):
            self.give(s, v) if self.gives else self.put(s, v)

    def give(self, s, cards):
        _, poor, _ = self.gives.pop(0)
        self.move_cards(s, poor, cards)
        s.last = 'カードをわたした'
        self.events.append(['card', s.id, len(cards)])
        self.start()

    def alive(self):
        return [s for s in self.seats if s.hand]

    def put(self, s, cards):
        i, cut = self.turn, self.field == [JOKER] or any(c >> 2 == EIGHT for c in cards)      # ジョーカーの上に出せるのは ♠3 だけ
        s.hand = [c for c in s.hand if c not in cards]
        suits = lambda cs: sorted(c & 3 for c in cs)
        if self.bind and self.field and not self.lock and not cut and JOKER not in self.field + cards and suits(self.field) == suits(cards):
            self.lock = set(suits(cards))
            self.events.append(['lock', suits(cards)])
        self.field, self.who = sorted(cards), i
        s.last = f'{len(cards)}まい' if len(cards) > 1 else ''
        self.events.append(['card', s.id, len(cards)])
        if len(cards) >= 4:
            self.rev = not self.rev
            self.events.append(['rev', int(self.rev)])
        if not s.hand:
            self.top += 1
            s.place, s.last = self.top, 'あがり'
            k = self.king
            if self.drop and self.top == 1 and k and k is not s:                  # 前の大富豪が1位になれなかったら、すぐに最下位
                k.hand, k.place, k.fell, k.last = [], len(self.seats), True, '都落ち'
                self.events.append(['fall', k.name])
            rest = self.alive()
            if len(rest) == 1:
                rest[0].place, rest[0].last = self.top + 1, ''
                return self.finish()
        if cut:
            self.events.append(['cut', '8切り' if cards[0] >> 2 == EIGHT or cards[-1] >> 2 == EIGHT else 'スペードの3'])
            return self.stop(1.1, self.clear)
        self.pass_on(i)

    def skip(self, s):
        s.passed, s.last = True, 'パス'
        self.events.append(['skip', s.id])
        self.pass_on(self.turn)

    def pass_on(self, i):
        for k in self.after(i):
            s = self.seats[k]
            if s.hand and not s.passed and k != self.who:
                return self.go(k)
        self.stop(.9, self.clear)                             # だれも出せない。場を流す

    def clear(self):
        """場を流す。最後に出した人から（あがっていたら、次の人から）"""
        self.field, self.lock = [], set()
        for s in self.seats:
            s.passed = False
            s.last = '都落ち' if s.fell else 'あがり' if s.place else ''
        lead = self.who if self.seats[self.who].hand else next(k for k in self.after(self.who) if self.seats[k].hand)
        self.go(lead)

    # ---------- CPU ----------
    def auto(self, s):
        if self.gives:
            return self.give(s, sorted(s.hand, key=power)[:self.gives[0][2]])
        cards = self.choose(s)
        self.put(s, cards) if cards else self.skip(s)

    def choose(self, s):
        """自分の手札と場だけを見て決める"""
        n, ok, same = len(self.field), self.usable(s), {}
        for c in s.hand:
            if c != JOKER:
                same.setdefault(c >> 2, []).append(c)
        p, few = lambda c: power(c, self.rev), min(len(o.hand) for o in self.alive() if o is not s)
        if not n:
            if len(same) <= 1:                                # 全部いっしょに出せる
                return list(s.hand)
            groups = sorted(same.values(), key=lambda g: p(g[0]) - 1.5 * len(g) + (4 if g[0] >> 2 == EIGHT else 0) + (9 if len(g) == 4 and not self.rev and p(g[0]) > 6 else 0))
            if few == 1:                                      # あと1まいの人がいたら、2まい以上か、強いカードから
                groups.sort(key=lambda g: (len(g) == 1, -p(g[0])))
            return groups[0]
        plans = []
        for g in same.values():
            use = [c for c in g if c in ok]
            if not use:
                continue
            if len(use) >= n:
                plans.append((p(g[0]) + 3 * (len(g) > n) - 3 * (g[0] >> 2 == EIGHT and len(s.hand) < 7), use[:n]))
            elif JOKER in ok and len(use) == n - 1:
                plans.append((p(g[0]) + 7, use + [JOKER]))
        if n == 1 and JOKER in ok:
            plans.append((14, [JOKER]))
        if not plans:
            return None
        cost, cards = min(plans, key=lambda a: a[0])
        if len(cards) == len(s.hand) or few <= 3 or len(s.hand) <= 4 or cost <= 9:
            return cards
        return cards if self.rnd.random() < .3 else None

    def table(self):
        return {'f': self.field, 'who': self.who, 'rev': int(self.rev), 'lock': sorted(self.lock), 'give': self.gives[0][2] if self.gives else 0,
                'cl': [s.name_ for s in self.seats], 'out': [int(s.passed) for s in self.seats]}

    def secret(self, pid):
        s = self.mine(pid)
        if not s:
            return {}
        o = {'hc': sorted(s.hand, key=lambda c: (power(c), c))}
        if self.ph == 'play' and not self.then and self.seats[self.turn] is s:
            o['ok'] = sorted(self.usable(s))
        return o


# ====================================================================== 七並べ
def step_of(c):
    """A=1 〜 K=13"""
    return (c >> 2) + 2 if c >> 2 < 12 else 1


def card_of(n, suit):
    return ((n - 2) % 13) * 4 + suit


class Sevens(Trump):
    """7 のとなりから、同じマークを順にならべる。パスは data.PASS 回まで。それより多いと失格"""
    kind = 'sevens'

    def deal(self):
        self.no += 1
        deck = list(range(52))
        self.rnd.shuffle(deck)
        first = 0
        for i, s in enumerate(self.seats):
            s.hand, s.last, s.place, s.passes, s.won = deck[i::len(self.seats)], '', 0, 0, 0
            if card_of(7, 2) in s.hand:
                first = i                                     # ♦7 を持っていた人から
            s.hand = [c for c in s.hand if step_of(c) != 7]
        self.line = {card_of(7, m) for m in range(4)}
        self.new = -1                                         # いちばん新しく置いたカード
        self.top, self.low = 0, len(self.seats) + 1
        self.events.append(['deal', self.no])
        self.go(first)

    def ends(self):
        """いま置ける所。7 から続いている列の、両どなり"""
        out = set()
        for m in range(4):
            for d in (-1, 1):
                n = 7
                while 1 <= n <= 13 and card_of(n, m) in self.line:
                    n += d
                if 1 <= n <= 13:
                    out.add(card_of(n, m))
        return out

    def press(self, s, what, v):
        if what == 'card' and whole(v) in s.hand and v in self.ends():
            self.put(s, v)
        elif what == 'pass':
            self.skip(s)

    def put(self, s, c):
        s.hand.remove(c)
        self.line.add(c)
        self.new, s.last = c, ''
        self.events.append(['card', s.id, 1])
        if not s.hand:
            self.top += 1
            s.place, s.last = self.top, 'あがり'
        self.follow()

    def skip(self, s):
        s.passes += 1
        s.last = f'パス{s.passes}回目'
        self.events.append(['skip', s.id])
        if s.passes > data.PASS:                              # 失格。手札は全部、場にならべる
            self.line |= set(s.hand)
            self.low -= 1
            s.hand, s.place, s.last = [], self.low, '失格'
            self.events.append(['dead', s.name])
        self.follow()

    def follow(self):
        rest = [k for k in self.after(self.turn) if not self.seats[k].place]
        if len(rest) == 1:
            self.seats[rest[0]].place = self.top + 1
        if len(rest) <= 1:
            return self.finish()
        self.go(rest[0])

    def auto(self, s):
        ends, best = self.ends(), None
        for c in s.hand:
            if c not in ends:
                continue
            n, m = step_of(c), c & 3
            d = 1 if n > 7 else -1
            far = [k for k in range(n + d, 14 if d > 0 else 0, d) if card_of(k, m) in s.hand]
            v = 2 * len(far) + (3 if n in (1, 13) else 0) + abs(n - 7) * .3 - (0 if far or n in (1, 13) else 2) + self.rnd.random()
            if best is None or v > best[0]:
                best = v, c, bool(far) or n in (1, 13)
        if not best or (not best[2] and s.passes < data.PASS - 1 and len(s.hand) > 3 and self.rnd.random() < .3):      # 次の人を助けるだけなら、たまに止める
            return self.skip(s)
        self.put(s, best[1])

    def table(self):
        return {'line': sorted(self.line), 'new': self.new, 'ps': [s.passes for s in self.seats]}

    def secret(self, pid):
        s = self.mine(pid)
        if not s:
            return {}
        o = {'hc': sorted(s.hand, key=lambda c: (c & 3, step_of(c)))}
        if self.ph == 'play' and not self.then and self.seats[self.turn] is s:
            o['ok'] = sorted(self.ends() & set(s.hand))
        return o


# ====================================================================== 神経衰弱
class Memory(Trump):
    """2まいめくって、同じ数字なら取って、もう1回。conf の len は、まい数"""
    kind = 'memory'

    def deal(self):
        self.no += 1
        nums = self.rnd.sample(range(13), self.max // 4)
        self.cards = [n * 4 + m for n in nums for m in range(4)]
        self.rnd.shuffle(self.cards)
        self.got = [-1] * len(self.cards)                     # 取った人の席
        self.up, self.hit = [], False                         # up=いま表の場所 hit=そろった
        self.know = {s.id: {} for s in self.seats if s.cpu}   # CPUが覚えている 場所→数字
        self.events.append(['deal', self.no])
        self.go(self.rnd.randrange(len(self.seats)))

    def press(self, s, what, v):
        if what == 'flip' and 0 <= whole(v) < len(self.cards) and self.got[v] < 0 and v not in self.up:
            self.flip(v)

    def flip(self, k):
        self.up.append(k)
        self.events.append(['flip', k])
        for know in self.know.values():
            if self.rnd.random() < data.KEEP[self.lv]:
                know[k] = self.cards[k] >> 2
        if len(self.up) < 2:
            self.tn += 1                                      # 時計は、そのまま続ける
            self.ver += 1
            self.wait = self.rnd.uniform(.7, 1.1)
            return
        a, b = self.up
        self.hit = self.cards[a] >> 2 == self.cards[b] >> 2
        if self.hit:
            self.events.append(['pair', self.seats[self.turn].id])
            self.seats[self.turn].score += 1
        self.stop(.9 if self.hit else data.SHOW_PAIR, self.close)

    def close(self):
        i = self.turn
        if self.hit:
            for k in self.up:
                self.got[k] = i
        self.up, hit, self.hit = [], self.hit, False
        if all(g >= 0 for g in self.got):
            for s in self.seats:
                s.place = 1 + sum(o.score > s.score for o in self.seats)
            self.events.append(['win', [s.id for s in self.seats if s.place == 1]])
            self.ph = 'show'
            return self.stop(4, self.end)
        self.go(i if hit else self.after(i)[0])

    def end(self):
        self.over = True
        self.ver += 1

    def auto(self, s):
        """見たことのあるカードだけを使う。人の時間切れのときは、でたらめにめくる"""
        rest = [k for k, g in enumerate(self.got) if g < 0 and k not in self.up]
        know = {k: n for k, n in self.know.get(s.id, {}).items() if self.got[k] < 0}
        if self.up:
            n = self.cards[self.up[0]] >> 2
            pair = [k for k in rest if know.get(k) == n]
        else:
            nums = list(know.values())
            pair = [k for k in rest if nums.count(know.get(k)) >= 2]
        new = [k for k in rest if k not in know] or rest
        self.flip(pair[0] if pair else self.rnd.choice(new))

    def remove(self, pid):
        super().remove(pid)
        for s in self.seats:
            if s.cpu:
                self.know.setdefault(s.id, {})

    def table(self):
        return {'bd': [-2 - g if g >= 0 else self.cards[k] if k in self.up else -1 for k, g in enumerate(self.got)], 'hit': int(self.hit)}

    def secret(self, pid):
        return {}
