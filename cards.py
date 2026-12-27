"""トランプと、ポーカーの役。

カードは 0〜51 の整数。 c // 4 = 数字（0=2 … 8=10 9=J 10=Q 11=K 12=A）、 c % 4 = マーク（0=♠ 1=♥ 2=♦ 3=♣）
役の番号は data.HANDS の順（0=役なし … 9=ロイヤルフラッシュ）。
"""
from itertools import combinations


def straight(mask):
    """5つ続く数字の、いちばん上。なければ -1。A は 5-4-3-2-A の 1 としても使う"""
    m = (mask << 1) | (mask >> 12 & 1)
    for top in range(12, 2, -1):
        if (m >> (top - 3)) & 31 == 31:
            return top
    return -1


def hand(cards):
    """いちばん強い役を (役の番号, 比べる数字…) で返す。大きいほうが勝ち。1〜7まいで使える"""
    num, suit, mask = [0] * 13, [0, 0, 0, 0], 0
    for c in cards:
        num[c >> 2] += 1
        suit[c & 3] |= 1 << (c >> 2)
        mask |= 1 << (c >> 2)
    for m in suit:
        if bin(m).count('1') >= 5:
            top = straight(m)
            if top >= 0:
                return (9 if top == 12 else 8, top)
            flush = tuple(r for r in range(12, -1, -1) if m >> r & 1)[:5]
            break
    else:
        flush = None
    groups = sorted(((n, r) for r, n in enumerate(num) if n), reverse=True)
    n, r = groups[0]
    if n == 4:
        return (7, r, max((g[1] for g in groups[1:]), default=-1))
    if n == 3 and len(groups) > 1 and groups[1][0] >= 2:
        return (6, r, groups[1][1])
    if flush:
        return (5,) + flush
    top = straight(mask)
    if top >= 0:
        return (4, top)
    rest = [g[1] for g in groups]
    if n == 3:
        return (3, r) + tuple(rest[1:3])
    if n == 2:
        if len(groups) > 1 and groups[1][0] == 2:
            return (2, r, rest[1], max(rest[2:], default=-1))
        return (1, r) + tuple(rest[1:4])
    return (0,) + tuple(rest[:5])


def best5(cards):
    """役に使った5まい（画面で光らせる）"""
    return list(max(combinations(cards, 5), key=hand)) if len(cards) > 5 else list(cards)


def equity(mine, board, others, rnd, tries=120):
    """自分のカードと場のカードだけから、勝つ見こみ（0〜1）を計算する。相手のカードは見ない"""
    known = set(mine) | set(board)
    deck = [c for c in range(52) if c not in known]
    need, got = 5 - len(board), 0.0
    for _ in range(tries):
        d = rnd.sample(deck, need + others * 2)
        b = list(board) + d[:need]
        me, same = hand(mine + b), 1
        for i in range(others):
            h = hand(d[need + i * 2:need + i * 2 + 2] + b)
            if h > me:
                break
            same += h == me
        else:
            got += 1 / same
    return got / tries
