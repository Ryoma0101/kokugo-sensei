#!/usr/bin/env python3
"""kokugo-sensei overlay: 問題PDF（縦書き・テキスト層あり）に赤ペン風の印を加筆し、読み方ガイド表紙を付ける
usage: python3 overlay.py marks.json OUT.pdf
"""
import json, sys, os, math, html, collections
import fitz
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
COL = {"red": (0.86, 0.12, 0.15), "blue": (0.10, 0.36, 0.78), "orange": (0.90, 0.50, 0.10), "green": (0.10, 0.55, 0.25)}
HAND = os.path.join(HERE, "Yomogi-Regular.ttf")
KLEE = os.path.join(HERE, "KleeOne-SemiBold.ttf")

def chars(page):
    out = []
    for b in page.get_text("rawdict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                for c in s["chars"]:
                    out.append((c["c"], fitz.Rect(c["bbox"]), s["size"]))
    return out

def body_seq(page, clip=None, ymid=None):
    cs = [c for c in chars(page) if c[0].strip()]
    if clip:
        R = fitz.Rect(clip); cs = [c for c in cs if R.contains(c[1])]
    body = collections.Counter(round(c[2]) for c in cs).most_common(1)[0][0]
    cs = [c for c in cs if abs(c[2] - body) <= 1.5 and c[0] not in "①②③④⑤⑥⑦⑧⑨⑩"]
    if ymid is None:  # 二段組の自動判定：ページ中央付近の最大の空白
        ys = sorted({round((c[1].y0 + c[1].y1) / 2) for c in cs})
        H = page.rect.height; best = (0, None)
        for a, b in zip(ys, ys[1:]):
            if 0.3 * H < a < 0.7 * H and b - a > best[0]:
                best = (b - a, (a + b) / 2)
        ymid = best[1] if best[0] > 6 else 1e9
    seq = []
    for upper in (True, False):
        hs = [c for c in cs if ((c[1].y0 + c[1].y1) / 2 < ymid) == upper]
        cols = {}
        for c in hs:
            cols.setdefault(round((c[1].x0 + c[1].x1) / 8), []).append(c)
        merged = []
        for k in sorted(cols, reverse=True):
            if merged and abs(merged[-1][0] - k) <= 1:
                merged[-1][1].extend(cols[k])
            else:
                merged.append([k, cols[k]])
        for _, col in merged:
            col.sort(key=lambda c: c[1].y0); seq.extend(col)
    return seq

class Marker:
    def __init__(self, doc, cfg):
        self.doc = doc; self.seq = {}; self.txt = {}
        for i in range(len(doc)):
            pc = cfg.get("pages", {}).get(str(i + 1), {})
            s = body_seq(doc[i], pc.get("clip"), pc.get("ymid"))
            self.seq[i] = s; self.txt[i] = "".join(c[0] for c in s)
        self.missing = []

    def find(self, p, phrase, nth=1):
        t = self.txt[p]; i = -1
        for _ in range(nth):
            i = t.find(phrase, i + 1)
            if i < 0:
                self.missing.append(f"p{p+1}:{phrase}(#{nth})"); return None
        segs = []
        for c in self.seq[p][i:i + len(phrase)]:
            r = c[1]
            if segs and abs((segs[-1].x0 + segs[-1].x1) / 2 - (r.x0 + r.x1) / 2) < 4 and r.y0 > segs[-1].y0 - 1:
                segs[-1] |= r
            else:
                segs.append(fitz.Rect(r))
        return segs

    def sh(self, p): return self.doc[p].new_shape()

    def side(self, p, segs, c, double=False):
        s = self.sh(p)
        for r in segs:
            x = r.x1 + 1.6
            s.draw_line((x, r.y0 + .5), (x, r.y1 - .5))
            if double: s.draw_line((x + 2, r.y0 + .5), (x + 2, r.y1 - .5))
        s.finish(color=c, width=1.1, lineCap=1); s.commit()

    def wavy(self, p, segs, c):
        s = self.sh(p)
        for r in segs:
            x = r.x1 + 2.4; y = r.y0 + .5; pts = []
            while y <= r.y1 - .5:
                pts.append((x + 1.3 * math.sin((y - r.y0) / 2.2 * math.pi), y)); y += .5
            if len(pts) > 1: s.draw_polyline(pts)
        s.finish(color=c, width=.9, lineCap=1, lineJoin=1); s.commit()

    def hl(self, p, segs):
        s = self.sh(p)
        for r in segs: s.draw_rect(fitz.Rect(r.x0 - .8, r.y0, r.x1 + .8, r.y1))
        s.finish(fill=(1, .92, .35), color=None, fill_opacity=.38); s.commit()

    def circle(self, p, segs, c):
        s = self.sh(p)
        for r in segs: s.draw_oval(fitz.Rect(r.x0 - 1.8, r.y0 - 1.6, r.x1 + 1.8, r.y1 + 1.6))
        s.finish(color=c, width=1.0); s.commit()

    def box(self, p, segs, c):
        s = self.sh(p)
        for r in segs: s.draw_rect(fitz.Rect(r.x0 - 1.2, r.y0 - .8, r.x1 + 1.2, r.y1 + .8))
        s.finish(color=c, width=1.0); s.commit()

    def tri(self, p, segs, c, up):
        self.box(p, segs, c)
        r = segs[0]; x = r.x1 + 5.2; y = r.y0 + 1.5; a = 3.0
        pts = [(x - a, y + 2.4), (x + a, y + 2.4), (x, y - 2.8)] if up else [(x - a, y - 2.4), (x + a, y - 2.4), (x, y + 2.8)]
        s = self.sh(p); s.draw_polyline(pts + [pts[0]]); s.finish(color=c, fill=(1, 1, 1), width=.9, closePath=True); s.commit()

    def bracket(self, p, a, b, c):
        s = self.sh(p)
        x0, x1, y = a.x0 - 2, a.x1 + 2, a.y0 - .5
        s.draw_bezier((x0, y + 2.5), (x0 + 1, y - 2.5), (x1 - 1, y - 2.5), (x1, y + 2.5))
        x0, x1, y = b.x0 - 2, b.x1 + 2, b.y1 + .5
        s.draw_bezier((x0, y - 2.5), (x0 + 1, y + 2.5), (x1 - 1, y + 2.5), (x1, y - 2.5))
        s.finish(color=c, width=1.4, lineCap=1); s.commit()

    def sign(self, p, segs, plus):
        r = segs[0]; c = COL["red"] if plus else COL["blue"]
        pt = fitz.Point(r.x1 + 6.2, r.y0 - 3.8)
        s = self.sh(p); s.draw_circle(pt, 3.4); s.draw_line((pt.x - 2.1, pt.y), (pt.x + 2.1, pt.y))
        if plus: s.draw_line((pt.x, pt.y - 2.1), (pt.x, pt.y + 2.1))
        s.finish(color=c, width=.9, fill=(1, 1, 1)); s.commit()

    def badge(self, p, segs, n):
        r = segs[0]; pt = fitz.Point(r.x0 - 4.6, r.y0 + 1.5)
        s = self.sh(p); s.draw_circle(pt, 4.6); s.finish(fill=COL["red"], color=(1, 1, 1), width=.6); s.commit()
        t = str(n); fs = 6.4 if n < 10 else 5.2
        w = fitz.get_text_length(t, fontname="helv", fontsize=fs)
        self.doc[p].insert_text((pt.x - w / 2, pt.y + fs * .36), t, fontname="hebo", fontsize=fs, color=(1, 1, 1))

    def tag(self, p, segs, label, y=None):
        r = segs[0]; pg = self.doc[p]; c = COL["red"]
        ff = HAND if os.path.exists(HAND) else None
        if ff: pg.insert_font(fontname="yom", fontfile=ff)
        font = fitz.Font(fontfile=ff) if ff else fitz.Font("japan")
        fs = 8.6; w = font.text_length(label, fontsize=fs) + 7
        y = y if y is not None else r.y0 - 9
        rr = fitz.Rect(r.x1 + 4 - w, y - 6.8, r.x1 + 4, y + 5.2)
        s = pg.new_shape(); s.draw_rect(rr, radius=.35); s.finish(fill=(1, 1, 1), color=c, width=1.0); s.commit()
        pg.insert_text((rr.x0 + 3.5, y + 2.6), label, fontname="yom" if ff else "japan", fontsize=fs, color=c)

    def apply(self, m):
        p = m["page"] - 1; c = COL.get(m.get("color", "red"), COL["red"])
        types = m["type"] if isinstance(m["type"], list) else [m["type"]]
        if "bracket" in types:
            a = self.find(p, m["text"], m.get("nth", 1)); b = self.find(p, m["end"], m.get("end_nth", m.get("nth", 1)))
            if a and b: self.bracket(p, a[0], b[-1], COL["green"])
            return
        segs = self.find(p, m["text"], m.get("nth", 1))
        if not segs: return
        for t in types:
            if t == "hl": self.hl(p, segs)
        for t in types:
            {"side": lambda: self.side(p, segs, c), "double": lambda: self.side(p, segs, c, True),
             "wavy": lambda: self.wavy(p, segs, c), "circle": lambda: self.circle(p, segs, c),
             "box": lambda: self.box(p, segs, c), "tri_down": lambda: self.tri(p, segs, c, False),
             "tri_up": lambda: self.tri(p, segs, c, True), "plus": lambda: self.sign(p, segs, True),
             "minus": lambda: self.sign(p, segs, False), "hl": lambda: None}[t]()
        if m.get("badge"): self.badge(p, segs, m["badge"])

GUIDE_CSS = """
@font-face{font-family:Klee;src:url('file://%s')}
@font-face{font-family:Yomogi;src:url('file://%s')}
@page{size:A4;margin:0}*{box-sizing:border-box;margin:0;padding:0}
body{font-family:Klee,'Noto Sans CJK JP',sans-serif;color:#222;width:210mm;height:297mm;padding:11mm 12mm 9mm;position:relative}
.top{display:flex;align-items:flex-end;justify-content:space-between;border-bottom:3px solid #db1f26;padding-bottom:5px}
h1{font-size:23pt}h1 small{font-size:12pt;font-weight:normal;margin-left:8px;color:#555}
.name{font-size:11pt;border-bottom:1px solid #333;width:58mm}
.lead{font-size:10pt;margin:6px 0 2px;color:#444}
h2{font-size:12.5pt;margin:9px 0 5px;display:flex;align-items:center;gap:6px}h2 span{background:#db1f26;color:#fff;border-radius:4px;padding:1px 8px;font-size:10.5pt}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:4px 14px}
.lg{display:grid;grid-template-columns:62px 1fr;align-items:center;gap:6px;font-size:9.6pt;line-height:1.35;border-bottom:1px dashed #ddd;padding:2.5px 0}.lg svg{width:58px;height:24px}
.steps{display:grid;grid-template-columns:repeat(5,1fr);gap:6px}.st{border:2px solid #333;border-radius:8px;padding:5px 7px;font-size:9.4pt;line-height:1.45}.st b{display:block;font-size:10.5pt;color:#db1f26;margin-bottom:2px}
.pts{columns:2;column-gap:14px}.pt{break-inside:avoid;display:grid;grid-template-columns:20px 1fr;gap:5px;font-size:9.5pt;line-height:1.45;margin-bottom:4px}
.bd{width:17px;height:17px;border-radius:50%%;background:#db1f26;color:#fff;font:bold 9.5pt/17px sans-serif;text-align:center;margin-top:1px}
.flow{display:flex;gap:4px}.fl{flex:1;border:2px solid #db1f26;border-radius:6px;padding:4px 6px;font-size:9.2pt;line-height:1.35}.fl b{color:#db1f26}.ar{display:flex;align-items:center;color:#999}
.sum{margin-top:8px;border:2.5px solid #e0a800;background:#fff7d9;border-radius:8px;padding:6px 12px;font-size:12pt;font-weight:bold}.sum small{display:block;font-size:9pt;font-weight:normal;color:#666}
.foot{position:absolute;bottom:6mm;left:12mm;right:12mm;font-size:8pt;color:#999;display:flex;justify-content:space-between}
"""
LEGEND = """
<div class="lg"><svg viewBox="0 0 58 24"><line x1="4" y1="18" x2="54" y2="18" stroke="#db1f26" stroke-width="2"/><circle cx="8" cy="8" r="5" fill="#fff" stroke="#db1f26"/><path d="M5 8h6M8 5v6" stroke="#db1f26"/></svg><div><b>赤い線＋⊕</b>　筆者の言いたいこと（主張）</div></div>
<div class="lg"><svg viewBox="0 0 58 24"><rect x="4" y="6" width="50" height="12" fill="#ffeb59" opacity=".55"/><line x1="4" y1="20" x2="54" y2="20" stroke="#db1f26" stroke-width="2"/></svg><div><b>黄色マーカー</b>　いちばん大事な主張</div></div>
<div class="lg"><svg viewBox="0 0 58 24"><line x1="4" y1="18" x2="54" y2="18" stroke="#1a5cc7" stroke-width="2"/><circle cx="8" cy="8" r="5" fill="#fff" stroke="#1a5cc7"/><path d="M5 8h6" stroke="#1a5cc7"/></svg><div><b>青い線＋⊖</b>　筆者が「よくない」と思っていること</div></div>
<div class="lg"><svg viewBox="0 0 58 24"><line x1="4" y1="14" x2="54" y2="14" stroke="#e08a00" stroke-width="2"/></svg><div><b>オレンジの線</b>　問題提起（話題）</div></div>
<div class="lg"><svg viewBox="0 0 58 24"><path d="M4 14 q3 -4 6 0 t6 0 t6 0 t6 0 t6 0 t6 0 t6 0 t6 0" fill="none" stroke="#db1f26" stroke-width="1.6"/></svg><div><b>波線</b>　合図のことば（ではなく／むしろ／だけでなく／たとえば）</div></div>
<div class="lg"><svg viewBox="0 0 58 24"><ellipse cx="18" cy="12" rx="14" ry="8" fill="none" stroke="#db1f26" stroke-width="1.6"/><ellipse cx="44" cy="12" rx="11" ry="8" fill="none" stroke="#1a5cc7" stroke-width="1.6"/></svg><div><b>丸</b>　キーワード（赤＝⊕側／青＝⊖側）</div></div>
<div class="lg"><svg viewBox="0 0 58 24"><rect x="6" y="4" width="30" height="16" fill="none" stroke="#db1f26" stroke-width="1.6"/><path d="M42 8h10l-5 8z" fill="#fff" stroke="#db1f26" stroke-width="1.4"/></svg><div><b>四角</b>　つなぎことば・比べる合図<br>▽＝順接（だから）　△＝逆接（しかし）</div></div>
<div class="lg"><svg viewBox="0 0 58 24"><line x1="4" y1="10" x2="54" y2="10" stroke="#db1f26" stroke-width="1.4"/><line x1="4" y1="15" x2="54" y2="15" stroke="#db1f26" stroke-width="1.4"/></svg><div><b>二重線</b>　指示語→何を指すか前から探す</div></div>
<div class="lg"><svg viewBox="0 0 58 24"><path d="M10 4 q-7 8 0 16" fill="none" stroke="#1a8c40" stroke-width="2"/><path d="M48 4 q7 8 0 16" fill="none" stroke="#1a8c40" stroke-width="2"/><text x="23" y="16" font-size="9" fill="#1a8c40" font-family="Yomogi">例</text></svg><div><b>緑の（　）</b>　具体例。さっと読む</div></div>
<div class="lg"><svg viewBox="0 0 58 24"><rect x="3" y="5" width="52" height="14" rx="4" fill="#fff" stroke="#db1f26"/><text x="6" y="15.5" font-size="8" fill="#db1f26" font-family="Yomogi">Ⅰ問題提起</text></svg><div><b>Ⅰ〜Ⅴのタグ</b>　意味のまとまり（意味段落）</div></div>
"""
STEPS = [("① 話題をつかむ", "最初の段落で「何について考える文章？」をおさえる。"),
         ("② 合図に印", "「ではなく」「むしろ」「つまり」「しかし」に印をつける。"),
         ("③ 例は（　）", "「たとえば」から始まる例は（　）でくくり、さっと読む。"),
         ("④ 主張に線", "「〜ではないか」「〜べきだ」は筆者の言いたいこと。赤線！"),
         ("⑤ まとめる", "意味段落をつなげて、文章全体をひとことで言ってみる。")]

def guide_html(g):
    E = lambda s: html.escape(str(s or ""))
    flow = '<div class="ar">▶</div>'.join(f'<div class="fl"><b>{E(f["label"])}</b><br>{E(f["text"])}</div>' for f in g.get("flow", []))
    pts = "".join(f'<div class="pt"><div class="bd">{i}</div><div>{E(t)}</div></div>' for i, t in enumerate(g.get("points", []), 1))
    steps = "".join(f'<div class="st"><b>{E(a)}</b>{E(b)}</div>' for a, b in g.get("steps", STEPS))
    return f"""<html><head><meta charset="utf-8"><style>{GUIDE_CSS % (KLEE, HAND)}</style></head><body>
<div class="top"><h1>読み方ガイド<small>{E(g.get('subtitle'))}</small></h1><div class="name">名前</div></div>
<p class="lead">次のページから、先生が本文に印をつけています。印の意味と、赤い番号のポイントを見ながら読み直してみよう。</p>
<h2><span>1</span>印の意味</h2><div class="grid">{LEGEND}</div>
<h2><span>2</span>説明文の読み方（5つの手順）</h2><div class="steps">{steps}</div>
<h2><span>3</span>文章の組み立て</h2><div class="flow">{flow}</div>
<h2><span>4</span>赤い番号のポイント</h2><div class="pts">{pts}</div>
<div class="sum"><small>ひとことで言うと</small>{E(g.get('summary'))}</div>
<div class="foot"><span>{E(g.get('subtitle'))}　読み方ガイド</span><span>{E(g.get('source'))}</span></div></body></html>"""

def main():
    cfg = json.load(open(sys.argv[1], encoding="utf-8")); out = sys.argv[2]
    src = fitz.open(cfg["src"]); doc = fitz.open()
    for pno in cfg["src_pages"]:
        doc.insert_pdf(src, from_page=pno - 1, to_page=pno - 1)
    mk = Marker(doc, cfg)
    for m in cfg.get("marks", []): mk.apply(m)
    for t in cfg.get("tags", []):
        segs = mk.find(t["page"] - 1, t["text"], t.get("nth", 1))
        if segs: mk.tag(t["page"] - 1, segs, t["label"], t.get("y"))
    final = fitz.open()
    if cfg.get("guide"):
        gh = os.path.splitext(out)[0] + "_guide.html"; gp = os.path.splitext(out)[0] + "_guide.pdf"
        open(gh, "w", encoding="utf-8").write(guide_html(cfg["guide"]))
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            pg.goto(f"file://{os.path.abspath(gh)}"); pg.wait_for_timeout(800)
            if pg.evaluate("document.body.scrollHeight") > 1125: print("WARNING: guide overflows A4. Shorten points.")
            pg.pdf(path=gp, format="A4", print_background=True, prefer_css_page_size=True, page_ranges="1"); b.close()
        final.insert_pdf(fitz.open(gp))
    final.insert_pdf(doc)
    final.save(out, garbage=3, deflate=True)
    if mk.missing: print("NOT FOUND:", " / ".join(mk.missing))
    print(out)

if __name__ == "__main__":
    main()
