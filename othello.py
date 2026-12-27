"""オセロのルールと、CPUの考え方。通信も画面も知らない。

盤は、64ビットの整数2つ（自分の石 p、相手の石 o）。
ます目の番号は 0〜63。左上が 0、右へ 1 ずつ、下へ 8 ずつ増える。
"""
import data

FULL = (1 << 64) - 1
SIDE = 0x7e7e7e7e7e7e7e7e                      # 左右のはしを除いた所。横とななめで、反対のはしへ回りこまないように
DIRS = ((1, SIDE), (8, FULL), (7, SIDE), (9, SIDE))
START = ((1 << 28) | (1 << 35), (1 << 27) | (1 << 36))      # 黒、白

try:
    count = int.bit_count
except AttributeError:                         # Python 3.9
    def count(n):
        return bin(n).count('1')


def moves(p, o):
    """p が打てる所"""
    can = 0
    for s, side in DIRS:
        m = o & side
        a, b = m & (p << s), m & (p >> s)
        for _ in range(5):
            a |= m & (a << s)
            b |= m & (b >> s)
        can |= (a << s) | (b >> s)
    return can & ~(p | o) & FULL


def flips(p, o, x):
    """x（1ビット）に打ったとき、ひっくり返る石"""
    out = 0
    for s, side in DIRS:
        m = o & side
        a, b = m & (x << s), m & (x >> s)
        for _ in range(5):
            a |= m & (a << s)
            b |= m & (b >> s)
        if (a << s) & p:
            out |= a
        if (b >> s) & p:
            out |= b
    return out


def bits(n):
    """1が立っている所を、1つずつ"""
    while n:
        x = n & -n
        yield x
        n ^= x


# ---------- CPU ----------
CORNER = 0x8100000000000081
# かど → そのまわりの3ます
NEAR = tuple((c, sum(1 << (y * 8 + x) for x in range(8) for y in range(8)
                     if max(abs(x - cx), abs(y - cy)) == 1)) for c, cx, cy in
             ((1 << 0, 0, 0), (1 << 7, 7, 0), (1 << 56, 0, 7), (1 << 63, 7, 7)))
WIN = 100000


def score(p, o, mp, mo):
    """局面のよさ。かど・打てる所の多さ・かどのとなりの危なさ"""
    v = 60 * (count(p & CORNER) - count(o & CORNER)) + 5 * (count(mp) - count(mo))
    for c, near in NEAR:
        if not (p | o) & c:
            v -= 14 * (count(p & near) - count(o & near))
    return v + count(o) - count(p) if count(p | o) < 45 else v


class Stop(Exception):
    pass


class Think:
    """1手を考える。少しずつ進められる（ほかの部屋の通信を止めないため）

    for _ in think.run(): で進め、終わったら think.best に答え（ます目の番号）が入る。
    """
    def __init__(self, p, o, level, rnd):
        self.p, self.o, self.level, self.rnd = p, o, level, rnd
        self.nodes, self.limit, self.best = 0, data.NODES, None

    def run(self):
        p, o, rnd = self.p, self.o, self.rnd
        can = list(bits(moves(p, o)))
        rnd.shuffle(can)
        if self.level < 2:
            wide = (90, 12)[self.level]              # 数字が大きいほど、まちがえる
            depth = (0, 1)[self.level]
            top = None
            for x in can:
                f = flips(p, o, x)
                v = -self.search(o ^ f, p | f | x, depth, -WIN * 100, WIN * 100) + rnd.uniform(-wide, wide)
                if top is None or v > top:
                    top, self.best = v, x.bit_length() - 1
                yield
            return
        self.best = can[0].bit_length() - 1
        empty = 64 - count(p | o)
        try:
            for depth in range(1, empty + 1):
                top, order = -WIN * 100, []
                for x in can:
                    f = flips(p, o, x)
                    v = -(yield from self.slow(o ^ f, p | f | x, depth - 1, -WIN * 100, -top))
                    order.append((v, x))
                    top = max(top, v)
                order.sort(key=lambda a: -a[0])      # よい手から調べると、次が早い
                can = [x for _, x in order]
                self.best = can[0].bit_length() - 1
        except Stop:
            pass

    def slow(self, p, o, depth, a, b):
        """search と同じ。1手ごとに、とちゅうで休める"""
        mp = moves(p, o)
        if depth <= 0 or not mp:
            return self.search(p, o, depth, a, b)
        for x in bits(mp):
            f = flips(p, o, x)
            if depth > 4:
                v = -(yield from self.slow(o ^ f, p | f | x, depth - 1, -b, -a))
            else:
                v = -self.search(o ^ f, p | f | x, depth - 1, -b, -a)
                yield
            if v >= b:
                return v
            a = max(a, v)
        return a

    def search(self, p, o, depth, a, b):
        self.nodes += 1
        if self.nodes > self.limit and self.level == 2:
            raise Stop
        mp = moves(p, o)
        if not mp:
            mo = moves(o, p)
            if not mo:
                return WIN * (count(p) - count(o))
            if depth <= 0:
                return score(p, o, mp, mo)
            return -self.search(o, p, depth, -b, -a)
        if depth <= 0:
            return score(p, o, mp, moves(o, p))
        first = mp & CORNER
        for part in (first, mp ^ first):             # かどから調べる
            for x in bits(part):
                f = flips(p, o, x)
                v = -self.search(o ^ f, p | f | x, depth - 1, -b, -a)
                if v >= b:
                    return v
                a = max(a, v)
        return a
