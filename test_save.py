"""記録の引きつぎを、本物のブラウザで試す。 python test_save.py   （1分ほど。用意は test_browser.py と同じ）

own ：1人で遊ぶ → 記録がPCのファイルに残る → 別のサーバー（友だち役）につないで遊ぶ → 同じファイルに上書きされる
file：アドレスを開いただけの人が、保存先のファイルを1回えらぶ → 同じファイルに上書きされる
本物のファイル選びの画面は自動で開けないので、file ではブラウザの中の仮のファイルを使う。
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
bad = []
# 1手で黒が勝つ所から始める（時間がかからないように）。game をわたすと、ちがうゲームのふりをする
RUN = "import sys,data;data.GAME_ID=sys.argv[2] or data.GAME_ID\nimport game,server;game.START=(1,2);server.web.run_app(server.make_app(),port=int(sys.argv[1]),print=None)"


def ok(name, cond, extra=''):
    print('OK' if cond else 'NG', name, extra, flush=True)
    if not cond:
        bad.append(name)


def serve(port, folder, game=''):
    p = subprocess.Popen([sys.executable, '-c', RUN, str(port), game], cwd=HERE, env={**os.environ, 'GAME_SAVE': folder})
    for _ in range(50):
        try:
            urllib.request.urlopen(f'http://127.0.0.1:{port}/data.js')
            return p
        except OSError:
            time.sleep(.1)
    raise RuntimeError('サーバーが動かない')


def saved(folder):
    return json.loads((Path(folder) / 'save.json').read_text(encoding='utf-8'))['data']


def until(f, t=8):
    end = time.time() + t
    while time.time() < end:
        try:
            if f():
                return True
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(.1)
    return False


def page(context, url):
    g = context.new_page()
    g.set_default_timeout(12000)
    g.on('pageerror', lambda e: bad.append(str(e)) or print('ERR', e))
    g.goto(url)
    g.wait_for_selector('#new')
    return g


def play(g):
    """オセロを始める。g が黒"""
    g.click('#go')
    g.wait_for_selector('.sq.can')


def end(g, put=True):
    if put:
        g.click('.sq.can')
    g.wait_for_function("TEST.srv.ph==='end'", timeout=30000)


def own(br):
    A, B, C = (tempfile.mkdtemp() for _ in range(3))
    # 前からの記録がある人
    (Path(A) / 'save.json').write_text(json.dumps({'rev': 7, 'data': {'v': 1, 'name': 'あお', 'pt': 9, 'o': [4, 1, 0], 'mark': 7}}), encoding='utf-8')
    sv = [serve(8131, A), serve(8132, B), serve(8133, C, game='othergame')]
    try:
        a = page(br.new_context(viewport={'width': 900, 'height': 640}), 'http://localhost:8131/')
        ok('前の記録を読める。まだ使えない紋は、はずす', a.evaluate('[TEST.S.name,TEST.S.pt,TEST.S.mark]') == ['あお', 9, 0])
        a.click('#new')
        play(a)
        end(a)
        one = a.evaluate('TEST.S.pt')
        ok('1人で遊んだ記録が、PCのファイルに残る', until(lambda: saved(A)['o'] == [5, 1, 0] and saved(A)['pt'] == one), f'{one}点')
        ok('点がたまり、階級が上がる', one == 11 and '木札' in a.inner_text('#box'))
        a.click('#look')
        a.click('[data-pick=mark][data-i="1"]')
        a.click('#home')
        a.click('#out')

        a.click('#host')
        a.fill('#addr', 'だめなアドレス')
        a.click('#link')
        ok('おかしなアドレスは断る', '形が正しくない' in a.inner_text('#box'))
        a.fill('#addr', 'http://127.0.0.1:8139')
        a.click('#link')
        a.wait_for_function("document.body.innerText.includes('つながらなかった')&&!TEST.host", timeout=15000)
        ok('動いていないサーバーなら、自分のサーバーにもどる', a.is_visible('#new'))
        a.click('#host')
        a.fill('#addr', 'http://127.0.0.1:8133')
        a.click('#link')
        a.wait_for_function("document.body.innerText.includes('ちがうゲーム')&&!TEST.host")
        ok('ちがうゲームのサーバーは断る', True)

        b = page(br.new_context(viewport={'width': 900, 'height': 640}), 'http://localhost:8132/')
        b.fill('#name', 'とも')
        b.click('#new')
        b.wait_for_selector('#go')
        a.click('#host')
        a.screenshot(path=str(HERE / 'test_21.png'))
        a.fill('#addr', 'http://127.0.0.1:8132')
        a.click('#link')
        a.wait_for_selector('[data-room]')
        ok('友だちのサーバーでも、自分の記録が見える', f'{one}点' in a.inner_text('#box') and '友だちのサーバー' in a.inner_text('#box'))
        a.screenshot(path=str(HERE / 'test_22.png'))
        a.click('[data-room]')
        a.wait_for_selector('#out')
        b.wait_for_function("document.body.innerText.includes('あお')")
        ok('1人で上げた階級が、友だちにも見える', '木札' in b.inner_text('.who'))
        play(b)
        a.wait_for_function("document.querySelector('.disc').lastChild.textContent==='☾'")
        b.screenshot(path=str(HERE / 'test_20.png'))
        ok('えらんだ石の紋が、友だちの画面にも出る', b.evaluate("document.querySelector('.disc').lastChild.textContent") == '☾')
        was = a.evaluate('const i=TEST.me.id;TEST.net().cut();i')      # つなぎ直すと、番号が変わる
        a.wait_for_function("i=>TEST.me.id!==i&&TEST.room&&TEST.srv.ph==='play'", arg=was)
        ok('遊びの途中で切れても、友だちのサーバーにもどる', a.evaluate('TEST.host') == 'http://127.0.0.1:8132')
        end(b)
        end(a, put=False)
        two = a.evaluate('TEST.S.pt')
        ok('友だちのサーバーで遊んだ記録も、自分のファイルに上書き', until(lambda: saved(A)['o'] == [5, 2, 0] and saved(A)['pt'] == two == one + 1 and saved(A)['mark'] == 1), f'{two}点')
        ok('友だちの記録とまざらない', until(lambda: saved(B)['o'] == [1, 0, 0] and saved(B)['name'] == 'とも'))
        ok('保存のファイルは1つと、控えと、前の形（v1）の写しだけ', sorted(f.name for f in Path(A).iterdir()) == ['save.json', 'save_backup.json', 'save_old_v1.json'])

        a.reload()
        a.wait_for_selector('#new')
        ok('開き直しても続きから', a.evaluate('[TEST.S.pt,TEST.S.mark]') == [two, 1])
        a.click('#host')
        ok('前のアドレスを覚えている', a.input_value('#addr') == 'http://127.0.0.1:8132')
        a.click('#link')
        a.wait_for_selector('#back')
        a.click('#back')
        a.wait_for_selector('#host')
        a.click('#new')
        a.wait_for_selector('#go')
        ok('自分のサーバーにもどって遊べる', a.evaluate("TEST.host===''"))
        a.click('#out')
        a.click('#save')
        ok('PCのファイルの場所が見える', 'save.json' in a.inner_text('#box') and a.locator('#s-new').count() == 0)
        a.screenshot(path=str(HERE / 'test_23.png'))

        # 同じPCで2つの画面：古い画面は、新しい記録を消さない
        c = page(a.context, 'http://localhost:8131/')
        c.fill('#name', 'みどり')
        c.click('#save')
        until(lambda: saved(A)['name'] == 'みどり')
        a.click('#home')
        a.fill('#name', 'ふるい')
        a.click('#save')
        a.wait_for_function("document.body.innerText.includes('保存を止めた')")
        ok('古い画面は、新しい記録を消さない', saved(A)['name'] == 'みどり')
    finally:
        for p in sv:
            p.terminate()


# 仮のファイル。ブラウザの中の場所（OPFS）を、えらんだファイルの代わりに使う
FAKE = """window.PK=async n=>(await navigator.storage.getDirectory()).getFileHandle(n,{create:true});window.nS=0;
window.showSaveFilePicker=async()=>{nS++;return PK(window.FN||'a.json')};window.showOpenFilePicker=async()=>[await PK('a.json')];
window.rd=async(n='a.json')=>(await(await PK(n)).getFile()).text();window.wr=async t=>{const w=await(await PK('a.json')).createWritable();await w.write(t);await w.close()};
FileSystemHandle.prototype.queryPermission=async()=>localStorage.PM||'granted';FileSystemHandle.prototype.requestPermission=async()=>{localStorage.removeItem('PM');return 'granted'}"""


def file(br):
    sv = serve(8134, tempfile.mkdtemp())
    try:
        cx = br.new_context(viewport={'width': 900, 'height': 640})
        cx.add_init_script(FAKE)
        g = page(cx, 'http://tomo.localhost:8134/')           # 友だちのアドレスを開いた人
        read = lambda: json.loads(g.evaluate('rd()'))['data']

        def back():
            """開き直す"""
            g.reload()
            g.wait_for_selector('#new')
        ok('ホストの記録は見えない', g.evaluate('!Save.here') and g.locator('#host').count() == 0)
        g.fill('#name', 'きいろ')
        g.click('#save')
        g.screenshot(path=str(HERE / 'test_24.png'))
        g.click('#s-new')
        g.wait_for_function('Save.linked')
        ok('保存先を1回決める', read()['name'] == 'きいろ')
        g.click('#home')
        g.click('#new')
        play(g)
        end(g)
        ok('遊ぶと、同じファイルに上書き', until(lambda: read()['o'] == [1, 0, 0]) and g.evaluate('nS') == 1, g.evaluate('rd()'))
        back()
        g.fill('#name', 'きいろ2')
        g.click('#save')
        ok('開き直しても、同じファイルに上書き', until(lambda: read()['name'] == 'きいろ2') and g.evaluate('nS') == 0)

        g.evaluate("localStorage.PM='prompt'")                # ブラウザが、もう一度許可を求めるとき
        back()
        ok('許可がないうちは、つながっていないと出す', 'つながっていない' in g.inner_text('#save'))
        g.click('#new')
        g.wait_for_selector('#go')
        ok('部屋を作るときに、つなぎ直す', g.evaluate('Save.linked'))
        g.click('#out')

        def ahead(name, plus):
            """別の画面がファイルを進めた、のまね"""
            o = json.loads(g.evaluate('rd()'))
            o['at'] += plus
            o['data']['name'] = name
            g.evaluate('t=>wr(t)', json.dumps(o))
        ahead('よそ', 5000)
        g.fill('#name', 'ふるい')
        g.click('#save')
        g.wait_for_function('Save.stop')
        ok('別の画面が先に書いたら、消さない', read()['name'] == 'よそ')
        back()                                               # 両方で進んでいる
        ok('両方で進んだら、どちらも消さずに知らせる', read()['name'] == 'よそ' and g.evaluate('TEST.S.name') == 'ふるい' and not g.evaluate('Save.linked'))
        g.click('#new')
        g.wait_for_selector('#s-open')
        ok('遊ぶ前に、どちらを使うか選べる', '両方で' in g.inner_text('#box'))
        g.screenshot(path=str(HERE / 'test_25.png'))
        g.click('#s-open')
        g.wait_for_function("TEST.S.name==='よそ'&&Save.linked")
        ahead('よそ2', 5000)
        back()
        ok('ファイルだけ進んだら、ファイルの続きから', g.evaluate('TEST.S.name') == 'よそ2' and g.evaluate('Save.linked'))

        text = g.evaluate('rd()')                            # ページのアドレスが変わった
        n = page(cx, 'http://atarashii.localhost:8134/')
        ok('新しいアドレスでは、最初から', n.evaluate('TEST.S.pt') == 0)
        n.evaluate('t=>wr(t)', text)
        n.click('#save')
        n.click('#s-open')
        n.wait_for_function('Save.linked')
        ok('前のファイルを選ぶと、続きから', n.evaluate('[TEST.S.name,TEST.S.o[0]]') == ['よそ2', 1])
        n.click('#home')
        n.fill('#name', 'つづき')
        n.click('#save')
        ok('新しいアドレスでも、同じファイルに上書き', until(lambda: json.loads(n.evaluate('rd()'))['data']['name'] == 'つづき') and n.evaluate('nS') == 0)

        for t in ('こわれた', '{"game":"othergame","at":1,"data":{"v":1}}', json.dumps({'game': 'othellopoker', 'data': {'v': 99}})):
            n.evaluate('t=>wr(t)', t)
            n.click('#s-open') if n.locator('#s-open').count() else n.evaluate('Save.open()')
            n.wait_for_function("Save.msg.includes('使えなかった')")
            n.reload()
            n.wait_for_selector('#new')
            ok('使えないファイルは、読まないし、消さない', n.evaluate('rd()') == t and n.evaluate('TEST.S.name') == 'つづき')
            n.click('#save')

        g.click('#save')
        g.click('summary')
        with g.expect_download() as d:
            g.click('#s-out')
        ok('予備は、別の名前の新しいファイル', d.value.suggested_filename == 'othellopoker_yobi.json')
        spare = Path(tempfile.mkdtemp()) / 'y.json'
        spare.write_text(json.dumps({'game': 'othellopoker', 'at': 1, 'data': {'v': 1, 'name': '<b>予備', 'pt': 99, 'o': [3, 0, 0]}}), encoding='utf-8')
        g.set_input_files('#file', str(spare))
        g.wait_for_selector('#s-yes')
        ok('入れかえる前に、たずねる', g.evaluate('TEST.S.name') == 'よそ2' and '<b>予備' in g.inner_text('#box'))
        g.click('#s-yes')
        ok('予備から読みこむと、同じファイルにも書く', until(lambda: read()['pt'] == 99))
        m = br.new_context(viewport={'width': 390, 'height': 700}, has_touch=True)
        m.add_init_script('delete window.showSaveFilePicker')
        s = page(m, 'http://tomo.localhost:8134/')
        s.click('#save')
        ok('ファイルをえらべないブラウザでは、予備をすすめる', s.is_visible('#s-out') and s.locator('#s-new').count() == 0)
        s.screenshot(path=str(HERE / 'test_26.png'))
    finally:
        sv.terminate()


if __name__ == '__main__':
    if len(sys.argv) < 2:                                    # 2つを同時に動かす
        jobs = [subprocess.Popen([sys.executable, __file__, k]) for k in ('own', 'file')]
        ng = sum(j.wait() != 0 for j in jobs)
        print('失敗あり' if ng else '全部成功')
        sys.exit(ng)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        globals()[sys.argv[1]](browser)
    print('失敗', bad) if bad else print(sys.argv[1], '成功')
    sys.exit(bool(bad))
