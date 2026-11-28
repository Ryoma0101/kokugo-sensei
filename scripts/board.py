#!/usr/bin/env python3
"""kokugo-sensei board: 縦書きの板書案（A4横1枚）をPDF/PNGで出力
usage: python3 board.py board.json OUTDIR
行内記法: [赤:語] 赤の傍線 / [青:語] 青の傍線 / [波:語] 赤の波線 / [黄:語] 黄マーカー＋赤線
          [囲:語] 赤四角 / [青囲:語] 青四角 / [丸:語] 赤丸 / [青丸:語] 青丸
          [注:語] 赤の手書きメモ / [青注:語] 青の手書きメモ / [ポ:語] オレンジの解き方メモ
          [答:語] 赤枠の答え / [強:語] 赤太字 / [灰:語] 灰色の小さい字（選択肢の×理由など）
          記法は入れ子にしない。矢印は縦書きで「→」が下向き、「←」が上向きになる。
"""
import json, sys, os, re, html
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
KLEE = os.path.join(HERE, "KleeOne-SemiBold.ttf"); HAND = os.path.join(HERE, "Yomogi-Regular.ttf")
CLS = {"赤": "red", "青": "blue", "波": "wavy", "黄": "red yel", "囲": "box", "青囲": "boxb", "丸": "cr", "青丸": "cb",
       "注": "nr", "青注": "nb", "ポ": "pt", "答": "ans", "強": "fl", "灰": "x"}

CSS = """
@font-face{font-family:Klee;src:url('file://%s')}@font-face{font-family:Yomogi;src:url('file://%s')}
@page{size:A4 landscape;margin:0}*{box-sizing:border-box;margin:0;padding:0}
html,body{width:297mm;height:210mm;overflow:hidden}
body{font-family:Klee,'Noto Sans CJK JP',serif;color:#1d1d1d;padding:8mm 9mm;background:#fff}
.board{width:100%%;height:100%%;border:2.5px solid #6b6b6b;border-radius:6px;padding:5mm 4mm;writing-mode:vertical-rl;font-size:FSpx;line-height:1.7}
.sec{padding:0 2.6mm;border-left:1.6px dashed #9a9a9a;height:100%%}.sec:last-child{border-left:none}
.l{display:block;white-space:nowrap}.i1{padding-top:1em}.i2{padding-top:2em}
.q{font-size:1.2em;font-weight:bold;letter-spacing:.06em}.q b{background:#222;color:#fff;border-radius:3px;padding:2px 1px;margin-bottom:4px;display:inline-block}
.title{font-size:1.55em;font-weight:bold;letter-spacing:.12em}.sub{font-size:.86em;color:#555}.legend{font-size:.82em;color:#444;padding-top:9em}
.red{border-right:2.4px solid #d62828;padding-right:1px}.blue{border-right:2.4px solid #1f5fc4;padding-right:1px}
.wavy{text-decoration:underline wavy #d62828;text-decoration-thickness:1.6px;text-underline-position:right;text-underline-offset:2px}
.box{border:1.8px solid #d62828;padding:1px 0}.boxb{border:1.8px solid #1f5fc4;padding:1px 0}
.cr{border:1.8px solid #d62828;border-radius:999px;padding:3px 0}.cb{border:1.8px solid #1f5fc4;border-radius:999px;padding:3px 0}
.yel{background:linear-gradient(to left,transparent 18%%,#ffe45c 18%%,#ffe45c 82%%,transparent 82%%)}
.nr{font-family:Yomogi;color:#d62828;font-size:.9em}.nb{font-family:Yomogi;color:#1f5fc4;font-size:.9em}
.pt{font-family:Yomogi;color:#b25b00;font-size:.93em}.x{color:#666;font-size:.88em}.fl{color:#d62828;font-weight:bold}
.ans{display:inline-block;border:2.4px double #d62828;padding:5px 1px;font-weight:bold;color:#d62828;font-size:1.07em;letter-spacing:.08em}
.small{font-size:.86em}
"""

def md(s):
    out, pos = [], 0
    for m in re.finditer(r"\[([^\[\]:]+):([^\[\]]*)\]", s):
        out.append(html.escape(s[pos:m.start()]))
        out.append(f'<span class="{CLS.get(m.group(1), "")}">{html.escape(m.group(2))}</span>'); pos = m.end()
    out.append(html.escape(s[pos:]))
    return "".join(out)

def line(l):
    if isinstance(l, str): l = {"t": l}
    cls = "l " + {0: "", 1: "i1", 2: "i2"}.get(l.get("indent", 1), "i1") + (" " + l["cls"] if l.get("cls") else "")
    return f'<span class="{cls}">{md(l["t"])}</span>'

def page(b, fs):
    secs = ['<div class="sec">' + f'<span class="l title">{html.escape(b["title"])}</span>'
            + "".join(line(x) for x in b.get("head", []))
            + '<span class="l i2 legend"><span class="red">赤線</span>＝根拠・筆者の言いたいこと</span>'
            + '<span class="l i2 legend"><span class="blue">青線</span>＝くらべる相手　<span class="box">□</span>＝合図</span></div>']
    for s in b["sections"]:
        secs.append('<div class="sec">' + f'<span class="l q"><b>{html.escape(s["q"])}</b>{md(s.get("head", ""))}</span>'
                    + "".join(line(x) for x in s["lines"]) + "</div>")
    return f'<html><head><meta charset="utf-8"><style>{(CSS % (KLEE, HAND)).replace("FS", str(fs))}</style></head><body><div class="board">{"".join(secs)}</div></body></html>'

def main():
    b = json.load(open(sys.argv[1], encoding="utf-8")); outdir = os.path.abspath(sys.argv[2]); os.makedirs(outdir, exist_ok=True)
    base = b.get("slug", "bansho"); hp = f"{outdir}/{base}_bansho.html"
    with sync_playwright() as p:
        br = p.chromium.launch(); pg = br.new_page(viewport={"width": 1123, "height": 794})
        fs = b.get("font_px", 15.0)
        while True:
            open(hp, "w", encoding="utf-8").write(page(b, fs)); pg.goto(f"file://{hp}"); pg.wait_for_timeout(500)
            sw, cw = pg.evaluate("[document.querySelector('.board').scrollWidth, document.querySelector('.board').clientWidth]")
            if sw <= cw or fs <= 11.5: break
            fs = round(fs - 0.5, 1)
        if sw > cw: print("WARNING: 1枚に収まりません。抜粋や行を削ってください。")
        print(f"font={fs}px")
        pg.screenshot(path=f"{outdir}/{base}_bansho.png")
        pg.pdf(path=f"{outdir}/{base}_bansho.pdf", width="297mm", height="210mm", print_background=True, prefer_css_page_size=True, page_ranges="1")
        br.close()
    print(f"{outdir}/{base}_bansho.pdf"); print(f"{outdir}/{base}_bansho.png")

if __name__ == "__main__":
    main()
