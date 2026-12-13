#!/usr/bin/env python3
"""トクバイ記事7365を取得し、内容が前回版から変わっていれば
data/daiso-7365-versions.json に新しい版を追加し、index.html の埋め込みデータを更新する。

使い方:
  python scripts/update.py            # 記事を取得して更新
  python scripts/update.py page.html  # 保存済みHTMLから更新（テスト用）
終了コード: 0=処理完了（GITHUB_OUTPUT に changed=true/false を書く） 1=取得・解析失敗
"""
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request

URL = "https://tokubai.co.jp/news/articles/7365"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "daiso-7365-versions.json")
INDEX = os.path.join(ROOT, "index.html")
RAW_DIR = os.path.join(ROOT, "raw")
JST = dt.timezone(dt.timedelta(hours=9))
TOP_KEYS = ("収納", "季節", "掃除")


def fetch():
    req = urllib.request.Request(URL, headers={
        "User-Agent": "Mozilla/5.0 (compatible; daiso-category-map; +https://github.com/RimgO/daiso-category-map)",
        "Accept-Language": "ja",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def text(s):
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    return re.sub(r"[ \t\r\n]+", " ", s).strip(" \t\r\n")


def parse(page):
    m = re.search(r"<title>(.*?)</title>", page, re.S)
    title = text(m.group(1)) if m else ""
    lm = re.search(r"(\d{4})年(\d{1,2})月", title)
    if not lm:
        raise ValueError(f"版（年月）がタイトルから読めません: {title!r}")
    label = f"{lm.group(1)}年{int(lm.group(2))}月"

    top, cat = {}, {}
    cur_kind, cur_name = None, None  # kind: "top" | "cat"
    for m in re.finditer(r"<(h[23])[^>]*>(.*?)</\1>", page, re.S):
        tag, t = m.group(1), text(m.group(2))
        if tag == "h2":
            cur_kind = cur_name = None
            cm = re.match(r"【(.+?)】のダイソーおすすめ商品", t)
            if cm:
                cur_kind, cur_name = "cat", cm.group(1)
                cat.setdefault(cur_name, [])
            elif "TOP5" in t:
                key = next((k for k in TOP_KEYS if k in t), None)
                if key:
                    cur_kind, cur_name = "top", key
                    top[key] = []
        elif tag == "h3" and cur_kind:
            if cur_kind == "top":
                t = re.sub(r"^\d+[.．、]\s*", "", t)
                top[cur_name].append(t)
            else:
                cat[cur_name].append(t)
    total = sum(len(v) for v in cat.values())
    if len(cat) < 8 or total < 50:
        raise ValueError(f"解析結果が少なすぎます（カテゴリ{len(cat)}・商品{total}）。記事の構造が変わった可能性があります")
    m = re.search(r"人気商品(\d+)選", title)
    n = int(m.group(1)) if m else total
    return label, n, top, cat


def main():
    page = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else fetch()
    label, n, top, cat = parse(page)

    with open(DATA, encoding="utf-8") as f:
        data = json.load(f)
    names = data["names"]
    idx = {nm: i for i, nm in enumerate(names)}

    def ids(lst):
        out = []
        for nm in lst:
            if nm not in idx:
                idx[nm] = len(names)
                names.append(nm)
            out.append(idx[nm])
        return out

    new_top = {k: ids(v) for k, v in top.items()}
    new_cat = {k: ids(v) for k, v in cat.items()}
    last = data["v"][-1]
    changed = (new_top, new_cat) != (last[3], last[4])
    today = dt.datetime.now(JST).strftime("%Y%m%d")

    if changed:
        if any(v[1] == label for v in data["v"]):
            label = f"{label}({int(today[4:6])}/{int(today[6:])})"
        data["v"].append([today, label, n, new_top, new_cat])
        js = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        with open(DATA, "w", encoding="utf-8") as f:
            f.write(js)
        with open(INDEX, encoding="utf-8") as f:
            h = f.read()
        h2, k = re.subn(r"^const RAW=.*;$", lambda _: f"const RAW={js};", h, count=1, flags=re.M)
        if k != 1:
            raise ValueError("index.html の埋め込みデータ行（const RAW=...）が見つかりません")
        with open(INDEX, "w", encoding="utf-8") as f:
            f.write(h2)
        os.makedirs(RAW_DIR, exist_ok=True)
        with open(os.path.join(RAW_DIR, f"{today}.html"), "w", encoding="utf-8") as f:
            f.write(page)
        print(f"新しい版を追加: {label} 掲載{n}件 / カテゴリ{len(new_cat)}")
    else:
        print(f"変更なし（記事は {label} 版のまま）")

    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"changed={'true' if changed else 'false'}\nlabel={label}\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"::error::{e}")
        sys.exit(1)
