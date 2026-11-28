#!/usr/bin/env python3
"""kokugo-sensei renderer: JSON -> 図解PNG(A4縦) + 指導者用PDF
usage: python3 render.py data.json OUTDIR
(拡張: guide.lesson で授業の流れ（指導案）を出力)
"""
import json, sys, html, os
from playwright.sync_api import sync_playwright

E = lambda s: html.escape(str(s or ""))

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Noto Sans CJK JP','Noto Sans JP',sans-serif;color:#222;background:#fff}
.pink{color:#d6336c}.blue{color:#1c5fb8}
h1{font-size:30px;line-height:1.3}
.sub{font-size:15px;color:#666;margin-top:4px}
.box{border:2.5px solid #333;border-radius:10px;padding:12px 16px;margin-top:14px}
.lbl{display:inline-block;font-weight:700;font-size:14px;color:#fff;background:#333;border-radius:4px;padding:2px 8px;margin-bottom:6px}
.plus{border-color:#d6336c}.plus .lbl{background:#d6336c}
.minus{border-color:#1c5fb8}.minus .lbl{background:#1c5fb8}
.theme{font-size:22px;font-weight:700}
.vs{display:grid;grid-template-columns:1fr 54px 1fr;align-items:stretch;margin-top:14px}
.vs .box{margin-top:0}
.vsmark{display:flex;align-items:center;justify-content:center;font-size:30px;font-weight:900}
.big{font-size:19px;font-weight:700;line-height:1.5}
.small{font-size:14px;line-height:1.55;margin-top:4px}
.flow{margin-top:14px}
.para{display:grid;grid-template-columns:70px 120px 1fr;gap:8px;align-items:start;border-left:5px solid #ccc;padding:7px 10px;margin-bottom:6px;background:#fafafa}
.para.key{border-left-color:#d6336c;background:#fff0f5}
.pno{font-weight:900;font-size:17px}
.role{font-size:13px;font-weight:700;background:#eee;border-radius:4px;padding:2px 6px;text-align:center}
.ptxt{font-size:15px;line-height:1.5}
.arrow{text-align:center;font-size:16px;color:#999;line-height:1}
.kw{display:flex;flex-wrap:wrap;gap:8px;margin-top:6px}
.kw span{border:2px solid #d6336c;border-radius:999px;padding:3px 12px;font-size:15px;font-weight:700}
.kw span.m{border-color:#1c5fb8}
.kw span.n{border-color:#888}
.concl{background:#fff4d6;border-color:#e0a800}.concl .lbl{background:#e0a800}
.timeline{display:flex;flex-direction:column;gap:6px;margin-top:6px}
.ev{display:grid;grid-template-columns:1fr 30px 1fr;align-items:center;gap:6px}
.ev .e{border:2px dashed #888;border-radius:8px;padding:6px 10px;font-size:15px}
.ev .f{border:2px solid #d6336c;border-radius:8px;padding:6px 10px;font-size:15px;font-weight:700}
.ev .a{text-align:center;font-weight:900;color:#d6336c}
.foot{position:absolute;bottom:22px;left:40px;right:40px;font-size:12px;color:#888;display:flex;justify-content:space-between}
"""

def sheet_html(d):
    s = d.get("summary", {})
    genre = d.get("genre", "論説文")
    parts = [f"<div style='position:relative;width:1240px;height:1754px;padding:40px'>",
             f"<h1>{E(d.get('title','文章のまとめ'))}</h1>",
             f"<div class='sub'>{E(d.get('source',''))}　｜　{E(genre)}　｜　対象：{E(d.get('level',''))}</div>",
             f"<div class='box'><div class='lbl'>テーマ（話題）</div><div class='theme'>{E(s.get('theme',''))}</div></div>"]
    if s.get("timeline"):
        if s.get("characters"):
            parts.append("<div class='box'><div class='lbl'>登場人物</div>" + "".join(
                f"<div class='small'><b>{E(c.get('name'))}</b>：{E(c.get('note'))}</div>" for c in s["characters"]) + "</div>")
        parts.append("<div class='box'><div class='lbl'>出来事 → 心情の変化</div><div class='timeline'>" + "".join(
            f"<div class='ev'><div class='e'>{E(t.get('event'))}</div><div class='a'>→</div><div class='f'>{E(t.get('feeling'))}</div></div>"
            for t in s.get("timeline", [])) + "</div></div>")
    else:
        p, m = s.get("plus", {}), s.get("minus", {})
        parts.append(f"""<div class='vs'>
<div class='box plus'><div class='lbl'>⊕ 筆者の主張</div><div class='big'>{E(p.get('head'))}</div><div class='small'>{E(p.get('detail'))}</div></div>
<div class='vsmark'>⧗</div>
<div class='box minus'><div class='lbl'>⊖ 否定される考え（一般論）</div><div class='big'>{E(m.get('head'))}</div><div class='small'>{E(m.get('detail'))}</div></div></div>""")
    paras = s.get("paragraphs", [])
    if paras:
        rows = []
        for i, pr in enumerate(paras):
            rows.append(f"<div class='para{' key' if pr.get('key') else ''}'><div class='pno'>{E(pr.get('no'))}</div><div class='role'>{E(pr.get('role'))}</div><div class='ptxt'>{E(pr.get('text'))}</div></div>")
            if i < len(paras) - 1:
                rows.append("<div class='arrow'>▼</div>")
        parts.append("<div class='box'><div class='lbl'>文章の組み立て（★＝解答に絡む段落）</div><div class='flow'>" + "".join(rows) + "</div></div>")
    kws = s.get("keywords", [])
    if kws:
        cls = {"+": "", "-": "m"}
        parts.append("<div class='box'><div class='lbl'>キーワード（ピンク＝⊕／青＝⊖）</div><div class='kw'>" + "".join(
            f"<span class='{cls.get(k.get('sign'),'n')}'>{E(k.get('word'))}</span>" for k in kws) + "</div></div>")
    qm = s.get("qmap", [])
    if qm:
        parts.append("<div class='box'><div class='lbl'>設問マップ（どの型で・どこを見る）</div>" + "".join(
            f"<div class='para'><div class='pno'>{E(q.get('no'))}</div><div class='role'>{E(q.get('pattern'))}</div><div class='ptxt'>{E(q.get('where'))}</div></div>" for q in qm) + "</div>")
    parts.append(f"<div class='box concl'><div class='lbl'>ひとことで言うと</div><div class='big'>{E(s.get('conclusion'))}</div></div>")
    parts.append(f"<div class='foot'><span>kokugo-sensei</span><span>{E(d.get('date',''))}</span></div></div>")
    return f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{''.join(parts)}</body></html>"

GCSS = """
@page{size:A4;margin:16mm 14mm}
body{font-family:'Noto Sans CJK JP',sans-serif;font-size:10.5pt;line-height:1.65;color:#222}
h1{font-size:18pt;border-bottom:3px solid #d6336c;padding-bottom:4px;margin-bottom:8px}
h2{font-size:13.5pt;background:#333;color:#fff;padding:4px 10px;border-radius:4px;margin:16px 0 8px;break-after:avoid}
h3{font-size:11.5pt;color:#d6336c;margin:10px 0 4px;break-after:avoid}
.q{border:1.5px solid #999;border-radius:6px;padding:8px 12px;margin:10px 0;break-inside:avoid}
.tag{display:inline-block;font-size:9pt;font-weight:700;border-radius:3px;padding:1px 6px;margin-right:4px;color:#fff;background:#d6336c}
.tag.g{background:#1c5fb8}.tag.x{background:#888}
.ans{font-size:12.5pt;font-weight:700;background:#fff4d6;padding:4px 10px;border-radius:4px;display:inline-block;margin:4px 0}
.mismatch{border-left:4px solid #e03131;background:#fff5f5;padding:6px 10px;margin:6px 0}
ol,ul{padding-left:1.4em}li{margin:2px 0}
table{border-collapse:collapse;width:100%;margin:6px 0}td,th{border:1px solid #bbb;padding:4px 6px;font-size:9.5pt;vertical-align:top}th{background:#f1f1f1}
img.sheet{width:100%;break-after:page}
.phase{border:2px solid #1c5fb8;border-radius:6px;padding:8px 12px;margin:10px 0}
.phase h3{color:#1c5fb8}
.ptime{display:inline-block;background:#1c5fb8;color:#fff;font-weight:700;font-size:9.5pt;border-radius:3px;padding:1px 8px;margin-left:6px}
.goal{font-weight:700;margin:2px 0 4px}
.talk{background:#f3f7ff;border-left:4px solid #1c5fb8;padding:4px 10px;margin:4px 0}
.board{border:2px solid #2b8a3e;background:#f4fbf5;border-radius:6px;padding:6px 12px;margin:8px 0;white-space:pre-wrap;font-size:10pt}
.lead{background:#f8f8f8;border-radius:6px;padding:6px 12px;margin:6px 0}
"""

def lesson_html(L):
    out = ["<h2>⓪ 授業の流れ（指導案）</h2>"]
    if L.get("overview"):
        out.append("<div class='lead'>" + "".join(f"<div>{E(x)}</div>" for x in L["overview"]) + "</div>")
    for ph in L.get("phases", []):
        out.append(f"<div class='phase'><h3>{E(ph.get('name'))}<span class='ptime'>{E(ph.get('time'))}</span></h3>")
        if ph.get("goal"):
            out.append(f"<div class='goal'>ねらい：{E(ph.get('goal'))}</div>")
        if ph.get("steps"):
            out.append("<table><tr><th style='width:16%'>時間</th><th style='width:42%'>活動</th><th>指導上のポイント</th></tr>" + "".join(
                f"<tr><td>{E(s.get('t'))}</td><td>{E(s.get('do'))}</td><td>{E(s.get('point'))}</td></tr>" for s in ph["steps"]) + "</table>")
        for t in ph.get("talk", []):
            out.append(f"<div class='talk'>🗣 {E(t)}</div>")
        out.append("</div>")
    if L.get("board"):
        out.append("<h3>板書計画</h3><div class='board'>" + E(L["board"]) + "</div>")
    return "".join(out)

def guide_html(d, sheet_png):
    g = d.get("guide", {})
    out = [f"<html><head><meta charset='utf-8'><style>{GCSS}</style></head><body>",
           f"<img class='sheet' src='file://{sheet_png}'>",
           f"<h1>指導者用解説：{E(d.get('title'))}</h1>",
           f"<p>{E(d.get('source'))}　｜　{E(d.get('genre'))}　｜　対象：{E(d.get('level'))}</p>"]
    if g.get("lesson"):
        out.append(lesson_html(g["lesson"]))
    if g.get("marking"):
        out.append("<h2>① 本文マーキング（攻略アイテム）</h2><table><tr><th>箇所</th><th>記号</th><th>理由</th></tr>" + "".join(
            f"<tr><td>{E(m.get('where'))}</td><td>{E(m.get('mark'))}</td><td>{E(m.get('why'))}</td></tr>" for m in g["marking"]) + "</table>")
    out.append("<h2>② 設問ごとの解き方</h2>")
    for q in g.get("questions", []):
        tags = "".join(f"<span class='tag'>{E(t)}</span>" for t in q.get("patterns", []))
        if q.get("fallback"):
            tags += "<span class='tag x'>型の適用外→代替手順</span>"
        out.append(f"<div class='q'><h3>{E(q.get('no'))}　{E(q.get('type'))}</h3><div>{tags}</div>")
        out.append("<ol>" + "".join(f"<li>{E(s)}</li>" for s in q.get("steps", [])) + "</ol>")
        if q.get("choices"):
            out.append("<table><tr><th>選択肢</th><th>判定</th><th>根拠</th></tr>" + "".join(
                f"<tr><td>{E(c.get('id'))}</td><td>{E(c.get('mark'))}</td><td>{E(c.get('why'))}</td></tr>" for c in q["choices"]) + "</table>")
        out.append(f"<div class='ans'>解答：{E(q.get('answer'))}</div>")
        if q.get("model_check"):
            out.append(f"<div class='mismatch'>模範解答との照合：{E(q.get('model_check'))}</div>")
        if q.get("student_talk"):
            out.append(f"<p><span class='tag g'>生徒への言い方（{E(d.get('level'))}）</span>{E(q.get('student_talk'))}</p>")
        out.append("</div>")
    for key, title in [("stumbles", "③ つまずきポイント"), ("prompts", "④ 発問例"), ("vocab", "⑤ 語彙・テーマ知識")]:
        items = g.get(key, [])
        if items:
            out.append(f"<h2>{title}</h2><ul>" + "".join(f"<li>{E(i)}</li>" for i in items) + "</ul>")
    out.append("</body></html>")
    return "".join(out)

def main():
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    outdir = os.path.abspath(sys.argv[2]); os.makedirs(outdir, exist_ok=True)
    base = data.get("slug", "kokugo")
    png, pdf = f"{outdir}/{base}_zukai.png", f"{outdir}/{base}_shidou.pdf"
    sh, gh = f"{outdir}/{base}_sheet.html", f"{outdir}/{base}_guide.html"
    open(sh, "w", encoding="utf-8").write(sheet_html(data))
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1240, "height": 1754})
        pg.goto(f"file://{sh}"); pg.wait_for_timeout(300)
        h = pg.evaluate("document.body.scrollHeight")
        if h > 1754:
            print(f"WARNING: sheet overflows A4 ({h}px > 1754px). Shorten text.")
        pg.screenshot(path=png, clip={"x": 0, "y": 0, "width": 1240, "height": 1754})
        open(gh, "w", encoding="utf-8").write(guide_html(data, png))
        pg.goto(f"file://{gh}"); pg.wait_for_timeout(300)
        pg.pdf(path=pdf, format="A4", print_background=True)
        b.close()
    print(png); print(pdf)

if __name__ == "__main__":
    main()
