# デジタル社会の実現に向けた重点計画 2026

[pp2026.sorane.dev](https://pp2026.sorane.dev) は、2026年7月21日閣議決定のデジタル重点計画を読むためのサイトです。2026年版の内容を用い、次年度の公開様式を試作しています。

## 原稿と生成

- `manuscript/policies.json` は施策IDで管理する全381施策の構造化原稿です。各施策に主担当と関係府省庁、概要、目標と取組期限、備考を持ちます。WebとWord、配布JSON、WebMCPはここから生成されます。
- `manuscript/pages/` の本文・整備改善計画を、公開時に章と主題で編成します。`manuscript/figures/` には整備改善計画の図版、`manuscript/diagrams/` には手順の図解があります。施策1-14の工程図はWebの本文とsoraneDocsで開く全文でデータを共用し、計画の全体像は全文のMermaid図と概要スライドに収録します。全文には図をMermaidソースとして収録します。
- 2026年版から再取り込みする場合は、`tools/import_plan.py` で固定版PDFを取得し、`tools/import_policies.py` でその重点政策一覧PDFを列ごとに抽出します。いずれも対象原稿を上書きします。通常の公開ビルドではチェックイン済みの原稿を読みます。

Node.js 26、Rust 1.96.0、Python 3.9 以降が必要です。原典の再取得・抽出には Poppler の `pdftotext` と `pdfimages` も使用します。

```sh
rustup toolchain install 1.96.0 --profile minimal
tools/setup.sh
python3 tools/build.py
python3 tools/verify.py
```

`tools/versions.env` で Mark と Sites のリビジョンを固定しています。開発中の検証には `SORANE_MARKUP_BIN` と `SORANE_SITES_CLI` で各実行ファイルを指定できます。

| 成果物 | 生成方法 |
| --- | --- |
| Web | 本文は章単位、施策は施策ID単位、整備改善計画は主題単位で閲覧 |
| Word | soraneDocsのWasm版で全文Markdownを直接開く。文書の指定は `design_system: dads` と `doc_template: report` |
| PowerPoint | `manuscript/overview.md` の `slides` 版をsoraneDocsのWasm版で直接開く。`theme: dads` を指定した概要10枚。カード・工程・関係図・グラフをsoraneDocsで編集可能な部品に展開 |
| データ | `media/data/{policies,plan,registry}.json` として配布 |
| AI検索 | Markが生成する段落をSitesの `find_passages` に配線し、`list_policies` と `read_policy` で施策レコードを取得 |

[データの利用](https://pp2026.sorane.dev/data.html)では、配布用の施策JSONから柱別・年度別の分布と絞り込み結果をブラウザーで生成します。

目標文に現れる時期表現は、記載された語句と西暦の年・年度の組を保持します。明示的な年度ラベルに続く工程だけを工程データとして扱います。PDFからの抽出に伴い、ルビ・脚注、折り返しや表組みに差異があります。

soraneDocsのリンクはプレビュー表示（`md=visual`）とメニューバーのブランド表示（`brand=デジタル庁`・`brandUrl=https://pp2026.sorane.dev/`）を指定して開き、上部バーから分割ビューへ切り替えてMarkdown原稿と表示を見比べられます。soraneDocsが取得する2つのMarkdown URLに、`https://docs.sorane.dev` からのCORSを許可しています。

## Webのデザインシステム

[デジタル庁デザインシステムβ版](https://design.digital.go.jp/dads/)を使っています。`static/dads/` に [公式HTML版のコミット `65cf9bb`](https://github.com/digital-go-jp/design-system-example-components-html/tree/65cf9bb6dfd1e0df0a974f7b32e7f89b87bc0645) の対象CSSとMITライセンスを置いています。共通スタイルと配色をすべてのHTMLページで読み込み、生成時に見出し・ボタン・検索フォーム・開閉・表を公式コンポーネントの構造に接続します。Noto Sans JP と Noto Sans Mono は、バージョンを固定した Fontsource パッケージから同一オリジンで配信します。

## 公開

`main` ブランチへのプッシュ（および手動 `workflow_dispatch`）で [`.github/workflows/build.yml`](.github/workflows/build.yml) が検証済み `dist/` のビルド・SBOM/CBOM/マニフェスト生成・SLSA Build Level 3 署名と検証・Cloudflare Workers Static Assets（`pp2026.sorane.dev`）へのデプロイ・公開アセット照合を実行します（リポジトリシークレット `CLOUDFLARE_API_TOKEN`、必要に応じ変数 `CLOUDFLARE_ACCOUNT_ID` を使用）。

ローカルから手動配置する場合:

```sh
.work/toolchain/sites/node_modules/.bin/wrangler deploy --dry-run
.work/toolchain/sites/node_modules/.bin/wrangler deploy
```

## 出典

[デジタル庁「デジタル社会の実現に向けた重点計画」](https://www.digital.go.jp/policies/priority-policy-program)の公開PDFを Sorane が抽出・整形しています。[デジタル庁のコピーライトポリシー](https://www.digital.go.jp/copyright-policy)があります。
