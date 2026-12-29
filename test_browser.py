"""本物のブラウザ2つで試す。 python test_browser.py [片道の遅れms] [ゆれms] [othello か poker]

用意： python -m pip install playwright  →  python -m playwright install chromium
オセロを最後まで、つづけてポーカーを5回。画面の写真が test_1.png～ にできる（奇数=パソコン 偶数=スマホ）。
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
LAG, JIT = (int(sys.argv[i]) if len(sys.argv) > i else 0 for i in (1, 2))
PART = sys.argv[3] if len(sys.argv) > 3 else ''
PORT = 8203 + bool(LAG) + len(PART) * 2      # いくつかを、同時に動かせるように
# 送る物も届く物も、順番を守って遅らせる（遠くの友だちのまね）
SLOW = """(()=>{const L=%d,J=%d;if(!L)return;const W=WebSocket;window.WebSocket=class extends W{
constructor(...a){super(...a);this.q=0;this.o=0}
send(m){const t=Math.max(this.o,performance.now()+L+Math.random()*J);this.o=t;setTimeout(()=>{try{super.send(m)}catch(e){}},t-performance.now())}
set onmessage(f){super.onmessage=f&&(e=>{const t=Math.max(this.q,performance.now()+L+Math.random()*J);this.q=t;setTimeout(()=>f(e),t-performance.now())})}
get onmessage(){return super.onmessage}}})()""" % (LAG, JIT)
bad = []


def ok(name, cond, extra=''):
    print('OK' if cond else 'NG', name, extra, flush=True)
    if not cond:
        bad.append(name)


# 自分の番なら、打てる所のどれかに打つ／ポーカーのボタンを押す。n=0 はチェックかコール、1 はたまにレイズ
PUT = "()=>{const c=[...document.querySelectorAll('.sq.can')];c[Math.random()*c.length|0]?.click();return TEST.srv.ph}"
BET = "n=>{const g=i=>document.getElementById(i);if(g('a-next'))g('a-next').click();else if(g('a-raise')&&n&&Math.random()<.3)g('a-raise').click();else g('a-call')?.click();return TEST.srv.ph}"


def shot(no):
    for i, g in enumerate(pages):
        g.wait_for_timeout(600)
        g.screenshot(path=str(HERE / f'test_{no + i}.png'))
        w = g.evaluate("""()=>[...document.querySelectorAll('#table *,#top *')].filter(e=>{const r=e.getBoundingClientRect();
return r.width&&!e.closest('.disc')&&!e.closest('.la')&&(r.right>innerWidth+1||r.left<-1||r.bottom>innerHeight+1)}).map(e=>e.id||e.className)""")
        ok(f'画面からはみ出さない（写真{no + i}）', not w, w[:5] if w else '')


def finish(js, arg=None, sec=150):
    end = time.time() + sec
    while time.time() < end:
        if [g.evaluate(js, arg) for g in pages] == ['end', 'end']:
            return True
        pages[0].wait_for_timeout(40)
    return False


sv = subprocess.Popen([sys.executable, 'server.py', '--port', str(PORT)], cwd=HERE, env={**os.environ, 'GAME_SAVE': tempfile.mkdtemp()}, stdout=subprocess.DEVNULL)
time.sleep(1.5)
try:
    with sync_playwright() as p:
        br = p.chromium.launch()
        pages = []
        for name, w, h, touch in (('あお', 1280, 640, False), ('<i>あか', 390, 700, True)):
            c = br.new_context(viewport={'width': w, 'height': h}, has_touch=touch)
            g = c.new_page()
            g.set_default_timeout(12000)
            g.on('pageerror', lambda e: bad.append(str(e)) or print('ERR', e))
            g.add_init_script(SLOW)
            g.goto(f'http://127.0.0.1:{PORT}/')
            g.fill('#name', name)
            pages.append(g)
        a, b = pages
        a.click('#new')
        a.wait_for_selector('#go')
        b.click('[data-room]')
        b.wait_for_selector('#go')
        a.wait_for_function("document.body.innerText.includes('<i>あか')")
        ok('2人が部屋に入る', b.is_disabled('#go'))
        a.wait_for_function("document.getElementById('c-w')?.selectedOptions[0].text==='<i>あか'")
        ok('入った友だちが、相手になる', True)
        shot(1)
        if PART != 'poker':
            a.click('#go')
            for g in pages:
                g.wait_for_function("TEST.srv.ph==='play'&&document.querySelectorAll('.disc').length===64&&TEST.srv.st")
            a.wait_for_selector('.sq.can')
            ok('打てる所は、番の人にだけ出る', b.locator('.sq.can').count() == 0 and a.locator('.sq.can').count() == 4)
            end = time.time() + 30
            while a.locator('.sq.b,.sq.w').count() < 20 and time.time() < end:      # とちゅうまで
                for g in pages:
                    g.evaluate(PUT)
                a.wait_for_timeout(40)
            for _ in range(40):                      # 遅い回線では、とどくまで少し待つ
                same = [g.evaluate("[...document.querySelectorAll('.sq')].map(c=>c.classList.contains('b')?'b':c.classList.contains('w')?'w':'.').join('')") for g in pages]
                if same[0] == same[1]:
                    break
                a.wait_for_timeout(100)
            ok('2人の盤が同じ', same[0] == same[1] and same[0].count('.') <= 44, same if same[0] != same[1] else '')
            b.click('#t-say')
            b.click('[data-s="0"]')
            a.wait_for_selector('.bubble')
            ok('スタンプが届く', True)
            shot(3)
            a.click('#t-menu')
            ok('途中でメニューを開ける', a.is_visible('#giveup'))
            a.click('#on')
            old = b.evaluate('const i=TEST.me.id;TEST.net().cut();i')      # 通信を切ると、自分でもどる
            b.wait_for_function("i=>TEST.room&&TEST.me.id!==i&&TEST.srv.st?.who.some(w=>w[0]===TEST.me.id&&!w[3])", arg=old, timeout=20000)
            ok('切れても、もどれる', True)
            ok('オセロが最後まで進む', finish(PUT))
            res = a.evaluate('TEST.srv.res')
            ok('石の数が合う', sum(res['n']) <= 64 and res['why'] == '', res['n'])
            pt = [g.evaluate('[TEST.S.o.reduce((x,y)=>x+y),TEST.S.pt]') for g in pages]
            ok('2人とも、記録と点が残る', all(x[0] == 1 and x[1] >= 1 for x in pt), pt)
            shot(5)
        if PART != 'othello':
            a.click('[data-g=poker]')
            a.wait_for_selector('#c-cpu')
            a.select_option('#c-cpu', '2')
            b.wait_for_function("document.body.innerText.includes('コンピューター2人')")
            ok('ポーカーを選べる', True)
            a.click('#go')
            for g in pages:
                g.wait_for_function("TEST.srv.ph==='play'&&document.querySelectorAll('#hc .card').length===2")
            for g in pages:                              # ほかの人の手札は、画面にもデータにもない
                ok('ほかの人の手札は見えない', g.locator('#foes .card:not(.bk)').count() == 0 and g.evaluate("TEST.srv.st.s.every(s=>typeof s[5]==='number')"))
            seen = set()
            end = time.time() + 120
            while time.time() < end and len(seen) < 2:   # 自分の番の画面と、勝負の画面を写す
                for i, g in enumerate(pages):
                    if 'turn' not in seen and i == 1 and g.locator('#a-raise').count() and g.evaluate('TEST.srv.st.bd.length') >= 3:
                        shot(7)
                        seen.add('turn')
                    elif 'show' not in seen and g.evaluate("TEST.srv.st.w5?.length>0"):
                        shot(9)
                        seen.add('show')
                    else:
                        g.evaluate(BET, 0)
                if a.evaluate('TEST.srv.ph') == 'end':
                    break
                a.wait_for_timeout(40)
            ok('番と勝負の画面', len(seen) == 2, seen)
            ok('ポーカーが最後まで進む', finish(BET, 1))
            who = a.evaluate('TEST.srv.res.who')
            ok('チップの合計が合う', sum(w[3] for w in who) == 4000, [w[3] for w in who])
            ok('2人とも、ポーカーの記録が残る', all(g.evaluate('TEST.S.p[0]') == 1 for g in pages))
            shot(11)
            a.click('#look')
            a.click('[data-pick=title][data-i="0"]')
            shot(13)
finally:
    sv.terminate()
print('失敗', bad) if bad else print('全部成功')
sys.exit(bool(bad))
