"""このPCのセーブデータを、ファイルに保存する。

場所はユーザーのフォルダの中の（GAME_ID）_save/save.json 。
ゲームのフォルダの外なので、ゲームを新しくしても消えない。
"""
import json
import os
import shutil
from pathlib import Path

import data as table

FOLDER = Path(os.environ.get('GAME_SAVE', Path.home() / f'{table.GAME_ID}_save'))
FILE = FOLDER / 'save.json'
BACKUP = FOLDER / 'save_backup.json'


def _read(path):
    try:
        d = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(d['data'], dict) and isinstance(d['rev'], int):
            return d
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def load():
    """{'rev': 保存した回数, 'data': 中身}。こわれていたら、1つ前のデータを使う"""
    return _read(FILE) or _read(BACKUP) or {'rev': 0, 'data': None}


def store(data, rev):
    """保存して、新しい回数を返す。

    rev が今のファイルと違うときは、別の画面が先に保存している。
    古いデータで上書きしないように、保存しないで None を返す。
    """
    if not isinstance(data, dict):
        raise ValueError
    old = load()
    if old['rev'] != rev:
        return None
    FOLDER.mkdir(parents=True, exist_ok=True)
    if old['data'] and old['data'].get('v') != data.get('v'):      # 記録の形が変わるときは、古いものも残す
        shutil.copy(FILE if _read(FILE) else BACKUP, FOLDER / f"save_old_v{old['data'].get('v')}.json")
    if _read(FILE):
        os.replace(FILE, BACKUP)
    # とちゅうで電源が切れてもこわれないように、別の名前で書いてから入れかえる
    temp = FOLDER / 'save_new.json'
    temp.write_text(json.dumps({'rev': rev + 1, 'data': data}, ensure_ascii=False), encoding='utf-8')
    os.replace(temp, FILE)
    return rev + 1
