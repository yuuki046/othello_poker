"""どのゲームでも使う物。人・席・番の時計・スタンプ。"""
import random

import data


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
