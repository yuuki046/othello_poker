"""大富豪・七並べ・神経衰弱を、本物のブラウザで試す。 python test_trump.py [net か local]   （用意は test_browser.py と同じ）

net  ：パソコンとスマホの2画面＋CPU で、3つとも最後まで
local：1つのPCで2人。仮のコントローラー2台で動かす
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
PART = sys.argv[1] if len(sys.argv) > 1 else ''
PORT = 8251 + len(PART)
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


def shot(g, no):
    g.wait_for_timeout(350)
    g.screenshot(path=str(HERE / f'test_{no}.png'))
    w = g.evaluate("""()=>[...document.querySelectorAll('#table *,#top *,#box *')].filter(e=>{const r=e.getBoundingClientRect();
return r.width&&!e.closest('.disc')&&!e.closest('.la')&&(r.right>innerWidth+1||r.left<-1||(r.bottom>innerHeight+1&&!e.closest('#box')))}).map(e=>e.id||e.className||e.tagName)""")
    ok(f'はみ出さない（写真{no}）', not w, w[:5])


# 自分の番なら1つ進める。大富豪は、出せるカードを押して「出す」。出せなければパス
STEP = """()=>{const $=i=>document.getElementById(i),on=i=>$(i)&&!$(i).disabled;if(TEST.srv.ph!=='play')return TEST.srv.ph;if(!TEST.srv.st)return;
if(on('b-next')){$('b-next').click();return 'show'}if(on('b-open')){$('b-open').click();return}
if(TEST.srv.st.g==='memory'){const B=TEST.srv.st.bd,M=window.M||={};B.forEach((c,i)=>{if(c>=0)M[i]=c>>2});
const m=[...document.querySelectorAll('#mid button.can')].map(e=>+e.dataset.k),u=B.findIndex(c=>c>=0),k=u>=0?m.find(i=>M[i]===M[u]):m.find(i=>i in M&&m.some(j=>j!==i&&M[j]===M[i]));
if(m.length)document.querySelector(`#mid [data-k="${k??m.find(i=>!(i in M))??m[0]}"]`).click();return}
const give=TEST.srv.st.give,c=[...document.querySelectorAll('#hand .can')];if(!c.length){if(on('b-pass'))$('b-pass').click();return}
if(give){for(let i=0;i<give;i++)document.querySelectorAll('#hand .can:not(.up)')[0].click()}else c[0].click();
if(on('b-put'))$('b-put').click();else if($('b-put')&&on('b-pass'))$('b-pass').click()}"""


def page(br, w, h, host='localhost', touch=False):
    g = br.new_context(viewport={'width': w, 'height': h}, has_touch=touch).new_page()
    g.set_default_timeout(10000)
    g.on('pageerror', lambda e: bad.append(str(e)) or print('ERR', e))
    g.add_init_script(FAKE)
    g.goto(f'http://{host}:{PORT}/')
    g.wait_for_selector('#new')
    return g


def net(br):
    a, b = page(br, 1280, 620), page(br, 390, 700, 'tomo.localhost', True)
    a.fill('#name', 'あお')
    a.click('#new')
    a.wait_for_selector('#go')
    b.fill('#name', '<i>あか')
    b.click('[data-room]')
    b.wait_for_selector('#out')
    a.wait_for_function("document.querySelector('.who').children.length===2")
    for k, (kind, size, cpu) in enumerate((('daifugo', '1', '2'), ('sevens', '1', '1'), ('memory', '24', '0'))):
        a.click(f'#g-{kind}')
        a.wait_for_function('k=>TEST.srv.cf.g===k', arg=kind)
        a.select_option('#c-len', size)
        a.select_option('#c-cpu', cpu)
        if kind == 'daifugo':
            a.select_option('#c-ex', '3')
            b.wait_for_function("document.getElementById('box').innerText.includes('しばりと都落ち')")
        a.wait_for_function('([l,c])=>TEST.srv.cf.len===+l&&TEST.srv.cf.cpu===+c', arg=[size, cpu])
        if not k:
            shot(a, 41)
        a.click('#go')
        for g in (a, b):
            g.wait_for_function("k=>TEST.srv.ph==='play'&&document.querySelectorAll('.trump.'+k+' .seat').length>1", arg=kind)
        if kind != 'memory':
            ok(f'{kind}：自分の手札だけが届く', all(g.locator('#hand .card').count() == g.evaluate('TEST.srv.st.hc.length') > 0 and g.evaluate("TEST.srv.st.s.every(s=>typeof s[4]==='number')") for g in (a, b)))
        else:
            ok('memory：ふせたカードの中身は届かない', all(g.evaluate('TEST.srv.st.bd.filter(c=>c>=0).length') <= 2 for g in (a, b)))
        n, end, old, marks = 0, time.time() + 50, None, []
        while time.time() < end:
            r = [g.evaluate(STEP) for g in (a, b)]
            n += 1
            marks.append(a.title().startswith('★'))
            if n == 60:
                shot(a, 42 + k * 2)
                shot(b, 43 + k * 2)
            if n == 75:                              # 途中で切れても、もどる
                old = b.evaluate('const i=TEST.me.id;TEST.net().cut();i')
            if r[0] == 'end':
                break
            a.wait_for_timeout(45)
        ok(f'{kind}：番がページの名前に出る', any(marks))
        for g in (a, b):
            g.wait_for_function("TEST.srv.ph==='end'")
        ok(f'{kind}：終わると名前がもどる', a.title() == 'オセロ＆ポーカー', a.title())
        res = a.evaluate('TEST.srv.res.who')
        ok(f'{kind}：最後まで遊べる', res[0][4] == 1, [w[1:] for w in res])
        if old:
            ok(f'{kind}：切れても、もどれた', b.evaluate('TEST.me.id') != old and any(w[0] == b.evaluate('TEST.me.id') for w in res))
        ok(f'{kind}：2人とも記録が残る', all(g.evaluate('k=>TEST.S.c[k][0]', kind) == 1 for g in (a, b)), [g.evaluate('TEST.S.pt') for g in (a, b)])
    ok('部屋の成績が出る', all(g.inner_text('#tally').count('3回') == 2 for g in (a, b)), a.inner_text('#tally'))
    shot(b, 48)
    a.click('#rule')
    a.click('#r-daifugo')
    ok('遊び方が読める', '革命' in a.inner_text('#box'))
    shot(a, 49)


def local(br):
    g = page(br, 1280, 640)
    tap = lambda i, *b: g.evaluate('([i,b])=>tap(i,...b)', [i, b])
    g.fill('#name', 'あお')
    g.evaluate('plug(0);plug(1)')
    g.wait_for_timeout(150)
    tap(0, 0, 0)
    g.wait_for_selector('#go')
    tap(1, 0)
    g.wait_for_function('TEST.players().length===2&&TEST.players()[1].room')
    turn = lambda: g.evaluate("(()=>{const s=TEST.actor.cur?.st;return s&&s.turn>=0&&s.s[s.turn][0]===TEST.actor.id?TEST.actor.no:0})()")

    def begin(kind, size):
        g.click(f'#g-{kind}')
        g.wait_for_function('k=>TEST.srv.cf.g===k', arg=kind)
        g.select_option('#c-len', size)
        g.wait_for_function('l=>TEST.srv.cf.len===+l', arg=size)
        g.click('#go')
        g.wait_for_selector(f'.trump.{kind} .seat')

    def wait_turn(sec=25):
        end = time.time() + sec
        while time.time() < end and not turn():
            g.wait_for_timeout(40)
        g.wait_for_timeout(120)
        return turn()
    begin('daifugo', '1')
    p = wait_turn()
    ok('番になっても、手札はふせてある', p and g.locator('#hand .card').count() == 0 and g.locator('#b-open.sel').count() == 1)
    shot(g, 51)
    tap(2 - p, 0)                                    # もう1人のコントローラー
    ok('ほかの人のコントローラーでは、開けない', g.locator('#hand .card').count() == 0)
    tap(p - 1, 0)
    n = g.locator('#hand .card').count()
    ok('本人が押すと、開く', n > 0)
    if g.locator('#hand .can').count():
        tap(p - 1, 5)                                # R で出せるカードへ → 決定で選ぶ → 下で「出す」へ
        g.wait_for_selector('#hand .can.cur')
        tap(p - 1, 0)
        ok('選ぶと、「出す」が押せる', g.is_enabled('#b-put') and g.locator('#hand .up').count() >= 1)
        shot(g, 52)
        tap(p - 1, 13, 0)
    else:
        tap(p - 1, 13, 0)
    g.wait_for_function('n=>document.querySelectorAll("#hand .card").length===0', arg=n)
    ok('決めると、手札がふせられる', True)
    did, end = set(), time.time() + 45
    while g.evaluate('TEST.srv.ph') == 'play' and time.time() < end:
        q = turn()
        if q:
            did.add(q)
        g.evaluate(STEP)
        g.wait_for_timeout(50)
    g.wait_for_selector('#go')
    ok('2人とも番がきて、最後まで遊べる', did == {1, 2} and g.evaluate('[TEST.S.c.daifugo[0],TEST.S.sub[0].c.daifugo[0]]') == [1, 1], did)

    begin('sevens', '1')
    p = wait_turn()
    tap(p - 1, 0)
    shot(g, 53)
    before = g.evaluate('TEST.srv.st.line.length')
    if g.locator('#hand .can').count():
        tap(p - 1, 5, 0)
        g.wait_for_function('n=>TEST.srv.st.line.length>n', arg=before)
        ok('七並べ：コントローラーで置ける', True)
    g.click('#t-menu')
    g.click('#out')
    g.wait_for_selector('#new')
    g.click('#new')
    g.wait_for_selector('#go')
    tap(1, 0)
    g.wait_for_function('TEST.players().length===2&&TEST.players()[1].room')
    begin('memory', '52')
    p = wait_turn()
    a = g.evaluate("[...document.querySelectorAll('#mid button')].findIndex(e=>e.classList.contains('cur'))")
    tap(p - 1, 15, 13)
    b = g.evaluate("[...document.querySelectorAll('#mid button')].findIndex(e=>e.classList.contains('cur'))")
    ok('神経衰弱：十字キーで右と下へ動く', a == 0 and b > 4, [a, b])
    tap(p - 1, 0)
    g.wait_for_function("document.querySelectorAll('#mid .face').length===1")
    tap(p - 1, 14, 0)
    g.wait_for_function("document.querySelectorAll('#mid .face').length===2")
    ok('神経衰弱：2まいめくれる', True)
    shot(g, 54)


RUN = 'import sys,data;data.SHOW_PAIR=.4;data.THINK=[.1,.2]\nimport server;server.web.run_app(server.make_app(),port=int(sys.argv[1]),print=None)'      # 見せる時間と、CPUが考える時間だけ短くする
sv = subprocess.Popen([sys.executable, '-c', RUN, str(PORT)], cwd=HERE, env={**os.environ, 'GAME_SAVE': tempfile.mkdtemp()}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)
try:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for part in (net, local):
            if PART in ('', part.__name__):
                part(browser)
finally:
    sv.terminate()
print('失敗', bad) if bad else print('全部成功')
sys.exit(bool(bad))
