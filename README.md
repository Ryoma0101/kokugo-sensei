# kokugo-sensei

塾講師のアルバイトで使っている、現代文の授業準備を生成AI（Claude）で効率化するスキルです。
問題の写真やPDFを渡すと、AIが毎回同じ手順で問題を解き、次の教材を作ります。

- 図解（文章の全体像）＋指導者用解説PDF
- 指導案（授業の流れ）
- 印付き本文PDF（生徒向け読み方ガイド付き）
- 縦書きの板書案

| 図解 | 板書案（縦書き） |
|---|---|
| <img src="docs/images/sample_zukai.png" width="360"> | <img src="docs/images/sample_bansho.png" width="480"> |

※ サンプルは自作の例文から作成しています。

## 背景：AIの出力を人がどう確認するか
生成AIで教材を作ると作成時間は短くなりますが、わかりにくい表現やハルシネーションが残ります。
すべてを人が読み直すと、時間短縮の効果が薄れてしまいます。
そこでこのスキルは、**AIの誤りを人が短時間で見つけられること**を中心に設計しました。

```mermaid
flowchart LR
  A[問題の写真・PDF] --> B[文字起こし<br>判読不能は明記]
  B --> C[本文に印付け<br>型の定義に沿う]
  C --> D[設問を解く<br>型・根拠の行・理由を記録]
  D --> E{模範解答と照合}
  E -- 一致 --> F[出力を生成<br>スクリプトで体裁を固定]
  E -- 不一致 --> G[分岐点を記録<br>人が重点確認]
  G --> F
  F --> H[画像で目視確認]
```

| 仕組み | ねらい |
|---|---|
| 設問ごとに「型・根拠の行・理由」を書かせる | 人が本文をたどって検証できる |
| 模範解答を見ずに解き、あとで照合する | 不一致の設問だけを重点的に確認すればよい |
| 不一致なら、解き方の分岐点を書かせる | AIの誤りか別解かを切り分けられる |
| 読めない文字は【判読不能】と書く | 推測による埋め合わせを防ぐ |
| どの型にも当てはまらなければ「適用外」と表示する | 無理な当てはめを防ぐ |
| レイアウトをPythonで固定し、A4超過を警告する | 確認作業を内容に集中させる |

## 構成
```
SKILL.md                      手順と品質管理のルール（Claudeのスキル定義）
references/patterns.example.md 解き方の型の書式サンプル
scripts/render.py             図解PNG＋指導者用PDF（指導案を含む）
scripts/overlay.py            問題PDFに印を重ね、読み方ガイドを付ける
scripts/board.py              縦書き板書案（A4横1枚）
examples/                     入力データのサンプル
```

## 使い方
Claudeのスキルとして登録し、問題の写真やPDFを渡して使います。
スクリプトは単体でも動きます。

```bash
pip install playwright pymupdf
playwright install chromium
# 手書き風フォント（任意。なければ Noto Sans CJK JP で表示）
for f in kleeone/KleeOne-SemiBold.ttf yomogi/Yomogi-Regular.ttf; do
  curl -sSL -o "scripts/$(basename $f)" "https://raw.githubusercontent.com/google/fonts/main/ofl/$f"; done

python3 scripts/render.py examples/sample_ronsetsu.json out/
python3 scripts/board.py  examples/sample_board.json    out/
```

## 公開範囲
実運用版では、市販参考書の解法と塾の指導メソッドをもとにした「解き方の型」を使っています。
著作権と勤務先のノウハウに配慮し、公開版ではその定義（`references/patterns.md`）を除き、書式サンプルに置き換えました。
手順・品質管理のルール・スクリプトは実運用版と同じです。

## 今後の課題
- 最終チェックは人の目視に頼っている。別のAIに検証させる工程を加えたい
- 生徒の正答率をもとに、教材の質を評価する仕組みを作りたい
- 画像だけのPDFでも印付き本文を作れるようにしたい（現在はテキスト層が必要）
