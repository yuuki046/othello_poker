"""1つのPCで何人も遊ぶモードと、コントローラーを試す。 python test_local.py   （30秒ほど。用意は test_browser.py と同じ）

本物のコントローラーの代わりに、ブラウザの中に仮の物（window.GP）を置く。
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE, PORT, SAVE = Path(__file__).parent, 8241, tempfile.mkdtemp()
bad = []
FAKE = """window.GP=[null,null,null,null];navigator.getGamepads=()=>GP;window.shook=[];
window.plug=i=>{GP[i]={index:i,id:'fake',connected:true,mapping:'standard',axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0})),vibrationActuator:{playEffect:async()=>{shook.push(i)}}};dispatchEvent(new Event('gamepadconnected'))};
window.unplug=i=>{GP[i]=null};
const fr=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
window.tap=async(i,...bs)=>{for(const b of bs){GP[i].buttons[b].pressed=true;await fr();GP[i].buttons[b].pressed=false;await fr()}};
window.btn=async(i,b,on)=>{GP[i].buttons[b].pressed=on;await fr()};window.lean=async(i,x,y)=>{GP[i].axes=[x,y,0,0];await fr();GP[i].axes=[0,0,0,0];await fr()}"""
A, B, X, Y, L, R, START, UP, DOWN, LEFT, RIGHT = 0, 1, 2, 3, 4, 5, 9, 12, 13, 14, 15


def ok(name, cond, extra=''):
    print('OK' if cond else 'NG', name, extra if not cond or extra else '', flush=True)
    if not cond:
        bad.append(name)


def until(f, t=8):
    end = time.time() + t
    while time.time() < end:
        if f():
            return True
        time.sleep(.05)
    return False


def shot(g, no):
    g.wait_for_timeout(500)
    g.screenshot(path=str(HERE / f'test_{no}.png'))
    w = g.evaluate("""()=>[...document.querySelectorAll('#table *,#top *,#box *')].filter(e=>{const r=e.getBoundingClientRect();
return r.width&&!e.closest('.disc')&&(r.right>innerWidth+1||r.left<-1||(r.bottom>innerHeight+1&&!e.closest('#box')))}).map(e=>e.id||e.className)""")
    ok(f'はみ出さない（写真{no}）', not w, w[:5])


sv = subprocess.Popen([sys.executable, 'server.py', '--port', str(PORT)], cwd=HERE, env={**os.environ, 'GAME_SAVE': SAVE}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)
try:
    with sync_playwright() as p:
        br = p.chromium.launch()

        def page(w=1280, h=640, host='localhost'):
            g = br.new_context(viewport={'width': w, 'height': h}).new_page()
            g.set_default_timeout(10000)
            g.on('pageerror', lambda e: bad.append(str(e)) or print('ERR', e))
            g.add_init_script(FAKE)
            g.goto(f'http://{host}:{PORT}/')
            g.wait_for_selector('#new')
            return g
        g = page()
        tap = lambda i, *b: g.evaluate('([i,b])=>tap(i,...b)', [i, b])
        pads = lambda: g.evaluate('TEST.players().map(q=>[q.no,q.pad])')
        turn = lambda: g.evaluate("(()=>{const s=TEST.actor.cur?.st;return s&&(s.g==='poker'?!!s.ac:s.turn>=0&&s.who[s.turn][0]===TEST.actor.id)?TEST.actor.no:0})()")

        # ---------- 割り当て ----------
        g.fill('#name', 'あお')
        g.evaluate('plug(0)')
        g.evaluate('plug(1)')
        g.wait_for_timeout(150)
        tap(0, A)
        ok('最初に押したコントローラーが 1P', pads() == [[1, 0]], pads())
        g.wait_for_function("document.activeElement.id==='new'")
        tap(0, A)
        g.wait_for_selector('#go')
        ok('コントローラーだけで部屋を作れる', True)
        tap(1, A)
        g.wait_for_function("TEST.players().length===2&&TEST.players()[1].room")
        ok('2台目を押すと、2P として入る', pads() == [[1, 0], [2, 1]] and 1 in g.evaluate('shook'), pads())
        g.fill('#n-2', 'あか')
        g.press('#n-2', 'Tab')
        g.wait_for_function("document.querySelector('#c-w').selectedOptions[0].text==='あか'")
        ok('2P が、白になる', True)
        shot(g, 31)
        g.select_option('#d-1', '1')
        ok('えらび直すと、入れかわる', pads() == [[1, 1], [2, 0]])
        g.select_option('#d-1', '0')
        g.evaluate('document.activeElement.blur()')
        was = g.evaluate('TEST.srv.cf.g')
        tap(1, A, DOWN, A)
        ok('部屋の設定を動かせるのは、1P のコントローラーだけ', g.evaluate('TEST.srv.ph') == 'lobby' and g.evaluate('TEST.srv.cf.g') == was and len(pads()) == 2)
        tap(0, A)
        g.wait_for_function("document.activeElement.id==='go'")
        tap(0, A)

        # ---------- オセロ ----------
        g.wait_for_selector('.sq.cur')
        n = g.evaluate("document.querySelectorAll('.sq.b,.sq.w').length")
        tap(1, R, A)
        g.wait_for_timeout(200)
        ok('番でない人のコントローラーは効かない', g.evaluate("document.querySelectorAll('.sq.b,.sq.w').length") == n == 4)
        c0 = g.evaluate("document.querySelector('.sq.cur').dataset.i*1")
        tap(0, UP, LEFT)
        g.evaluate('lean(0,.9,.1)')
        ok('十字キーとスティックで動く', g.evaluate("document.querySelector('.sq.cur').dataset.i*1") == c0 - 8)
        tap(0, R, A)
        ok('2P の番になる', until(lambda: turn() == 2) and '2P あか の番'.replace('か の', 'かの') in g.inner_text('#info'), g.inner_text('#info'))
        ok('番の人のコントローラーがふるえる', until(lambda: g.evaluate('shook.at(-1)') == 1))
        shot(g, 32)
        tap(1, R, A)
        ok('1P の番にもどる', until(lambda: turn() == 1))
        g.evaluate('unplug(1)')
        g.wait_for_function("document.getElementById('msg').textContent.includes('2Pのコントローラーが外れた')")
        g.evaluate('plug(2)')
        g.wait_for_timeout(100)
        tap(2, X)
        ok('外れたら、別のコントローラーで続けられる', pads() == [[1, 0], [2, 2]], pads())
        old = g.evaluate('const q=TEST.players()[1],i=q.id;q.net.cut();i')
        g.wait_for_function('i=>TEST.players()[1].room&&TEST.players()[1].id!==i&&TEST.players()[1].cur', arg=old)
        ok('2P の通信が切れても、もどる', True)
        old = g.evaluate('const i=TEST.me.id;TEST.net().cut();i')
        g.wait_for_function('i=>TEST.room&&TEST.me.id!==i&&TEST.players()[0].cur', arg=old)
        ok('1P の通信が切れても、もどる', until(lambda: turn() in (1, 2)))
        tap(0, START)
        ok('スタートボタンでメニュー', g.is_visible('#giveup'))
        tap(0, B)
        ok('もどるボタンで続き', not g.is_visible('#giveup'))
        end = time.time() + 40
        while g.evaluate('TEST.srv.ph') == 'play' and time.time() < end:
            t = turn()
            if t:
                tap({1: 0, 2: 2}[t], R, A)
            else:
                g.wait_for_timeout(40)
        g.wait_for_selector('#go')
        s = g.evaluate('[TEST.S.o,TEST.S.sub[0].o,TEST.S.pt+TEST.S.sub[0].pt]')
        ok('最後まで遊べて、2人とも記録が残る', sum(s[0]) == sum(s[1]) == 1 and s[2] in (6, 2), s)
        f = Path(SAVE) / 'save.json'
        ok('2P の記録も、同じファイルに残る', until(lambda: json.loads(f.read_text(encoding='utf-8'))['data']['sub'][0]['name'] == 'あか' and sum(json.loads(f.read_text(encoding='utf-8'))['data']['sub'][0]['o']) == 1))
        shot(g, 33)
        ok('通信が切れて順番が変わっても、始められる', g.is_enabled('#go'))

        # ---------- ポーカー。ネットの友だちもまざる ----------
        h = page(900, 640, 'tomo.localhost')
        h.fill('#name', 'とも')
        h.click('[data-room]')
        h.wait_for_selector('#out')
        g.click('#add')
        g.wait_for_function('TEST.players().length===3&&TEST.players()[2].room')
        ok('コントローラーのない人も足せる', pads() == [[1, 0], [2, 2], [3, None]] and g.locator('#add').count() == 0)
        g.click('#g-poker')
        g.wait_for_selector('#c-len')
        shot(g, 34)
        g.click('#go')
        g.wait_for_function("document.querySelectorAll('#foes .seat').length===4")
        h.wait_for_selector('#hc .card')
        face = lambda: g.locator('.card[aria-label]:not(.bk)').count()
        ok('同じ画面では、だれの手札も出ない', face() == 0 and h.locator('#hc .card:not(.bk)').count() == 2)
        shot(g, 35)
        g.evaluate(f'btn(2,{Y},true)')
        two = g.evaluate("TEST.players()[1].cur.st.hc.length")
        g.wait_for_function("document.querySelectorAll('#foes .card:not(.bk)').length===2")
        ok('上のボタンの間、その人の手札だけ見える', two == 2 and g.evaluate("[...document.querySelectorAll('#foes .seat')].find(e=>e.querySelector('.card:not(.bk)')).dataset.id===TEST.players()[1].id"))
        shot(g, 36)
        g.evaluate(f'btn(2,{Y},false)')
        ok('はなすと、かくれる', face() == 0)
        did, showed, mouse, end = set(), 0, False, time.time() + 45
        while time.time() < end and len(did) < 4:
            t = turn()
            if t == 3 and not mouse:                 # 3P は、マウスで手札を見て、マウスで決める
                b = g.locator('#hc').bounding_box()
                g.mouse.move(b['x'] + 20, b['y'] + 20)
                g.mouse.down()
                ok('マウスで押している間も見える', until(lambda: g.locator('#hc .card:not(.bk)').count() == 2, 2))
                g.mouse.up()
                ok('マウスをはなすと、かくれる', until(lambda: g.locator('#hc .card:not(.bk)').count() == 0, 2))
                mouse = True
            if t == 3 and g.locator('#a-call').count():
                g.click('#a-call')
                did.add('3P')
            elif t in (1, 2):
                i = {1: 0, 2: 2}[t]
                if f'{t}P' not in did and g.locator('#a-raise').count():
                    tap(i, RIGHT)
                    v = g.evaluate("+document.getElementById('a-raise').dataset.n")
                    tap(i, UP, UP)
                    w = g.evaluate("+document.getElementById('a-raise')?.dataset.n")
                    ok(f'{t}P：上でレイズの数がふえる', w > v and g.locator('#a-raise.sel').count() == 1, [v, w])
                    if t == 1:
                        shot(g, 37)
                    tap(i, LEFT)
                tap(i, A)
                did.add(f'{t}P')
            elif h.locator('#a-call').count():
                h.click('#a-call')
                did.add('とも')
            g.wait_for_timeout(60)
        ok('4人とも、自分の番に動かせる', len(did) == 4, did)
        g.click('#t-menu')
        g.click('#out')
        h.wait_for_function("document.querySelectorAll('.seat.off').length>=1||TEST.srv.ph==='end'")
        ok('部屋を出ると、このPCの全員がぬける', g.evaluate('TEST.players().length') == 1 and until(lambda: h.evaluate('TEST.room.peers().length') == 2))
        g.reload()
        g.wait_for_selector('#new')
        ok('開き直しても、2P の記録が残っている', g.evaluate('TEST.S.sub[0].name') == 'あか')
finally:
    sv.terminate()
print('失敗', bad) if bad else print('全部成功')
sys.exit(bool(bad))
