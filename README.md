# デジタル社会の実現に向けた重点計画 2026

[pp2026.sorane.dev](https://pp2026.sorane.dev) は、2026年7月21日閣議決定の本文・重点政策一覧・公的基礎情報データベース整備改善計画を読むためのサイトです。PDF 189ページと全381施策を、編集可能な soraneMark 原稿にしました。

## 原稿と生成

- `manuscript/pages/` に原典順の原稿があります。1ファイルが1 PDFページに対応します。元のページ番号と出典はフロントマターに保持します。
- `manuscript/figures/` に整備改善計画から抽出した5点の図を置きます。
- `manuscript/diagrams/` に本文閲覧用の図解を置きます。Markの `chart` と `mermaid` からSVGを生成し、本文の該当段落に図と根拠へのリンクを添えます。
- `tools/import_plan.py` で原典から原稿を再生成できます。2026年7月21日版の3つのPDFを SHA-256 で確認します。このコマンドは原稿を上書きします。通常の公開ビルドではチェックインした原稿を読みます。

Node.js 26、Rust 1.96.0、Python 3.9 以降、Pandoc 3.14 以降が必要です。原典の再取得・抽出には Poppler の `pdftotext` と `pdfimages` も使用します。

```sh
rustup toolchain install 1.96.0 --profile minimal
tools/setup.sh
python3 tools/build.py
python3 tools/verify.py
```

`tools/versions.env` で Mark と Sites のリビジョンを固定しています。開発中の検証には `SORANE_MARKUP_BIN` と `SORANE_SITES_CLI` で各実行ファイルを指定できます。

| 成果物 | 生成方法 |
| --- | --- |
| Web | 本文は章ナビゲーション付きの連続閲覧版。出典の開閉には HTML の `details` を使用 |
| Word | Mark の `doc` 版を Pandoc で目次付き DOCX に変換 |
| PowerPoint | `manuscript/overview.md` を Mark の `slides` 版として解決し、Pandoc で9枚の概要スライドに変換 |
| AI 検索 | Mark の `rag` 版を段落分割し、Sites が公開済みページの段落を `find_passages` に配線 |

WebMCP 対応アシスタントは、現在のページ・見出しに基づいて段落を探し、閲覧版と原典PDFの両方を引用できます。原典の印刷用目次は本文の巻末リンクとWordに収録し、段落検索では本文を検索します。レイアウトの複雑な表は固定幅のテキストとし、PDF中の画像は図版として収録しています。PDF抽出に伴うルビ・脚注の参照位置、折り返しや表組みの差異があります。

## Webのデザインシステム

[デジタル庁デザインシステムβ版](https://design.digital.go.jp/dads/)を使っています。`static/dads/` に [公式HTML版のコミット `65cf9bb`](https://github.com/digital-go-jp/design-system-example-components-html/tree/65cf9bb6dfd1e0df0a974f7b32e7f89b87bc0645) の対象CSSとMITライセンスを置いています。共通スタイルと配色をすべてのHTMLページで読み込み、生成時に見出し・ボタン・検索フォーム・開閉・表を公式コンポーネントの構造に接続します。Noto Sans JP と Noto Sans Mono は、バージョンを固定した Fontsource パッケージから同一オリジンで配信します。

## 公開

検証済みの `dist/` を Cloudflare Workers Static Assets に配置します。

```sh
.work/toolchain/sites/node_modules/.bin/wrangler deploy --dry-run
.work/toolchain/sites/node_modules/.bin/wrangler deploy
```

## 出典

[デジタル庁「デジタル社会の実現に向けた重点計画」](https://www.digital.go.jp/policies/priority-policy-program)の公開PDFを Sorane が抽出・整形しています。[デジタル庁のコピーライトポリシー](https://www.digital.go.jp/copyright-policy)があります。
