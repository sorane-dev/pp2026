---
type: reference
title: AIに質問する
description: ChromeでWebMCPを有効にし、重点計画をAIに質問する方法
webmcp_passages: false
---
[トップページ](index.md)を開くだけで、WebMCP対応のAIアシスタントから、本文、重点政策一覧、整備改善計画を横断して調べられます。回答の根拠になった段落はサイト上で読み、資料へのリンクもたどれます。施策IDが分かる場合は、構造化した目標や担当府省庁を直接取得できます。

## Chromeで使う

1. パソコンのChromeで、アドレスバーに `chrome://flags/#enable-webmcp-testing` と入力して開きます。
2. 「WebMCP for testing」を「Enabled」に変更し、「Relaunch」でChromeを再起動します。これはChromeの試験用設定です。項目が見当たらない場合は、Chromeを更新して再度確認してください。
3. このサイトの[トップページ](index.md)を開き、そのタブでWebMCPを利用できるAIアシスタントを起動します。質問はアシスタントの入力欄に入れます。
4. 質問に「根拠の段落へのリンクも付けて」と添えると、回答を本文と照らし合わせやすくなります。

対応アシスタントが手元にないときは、[サイト内検索](search.md)で本文を調べられます。Chromeの設定については[公式のWebMCPガイド](https://developer.chrome.com/docs/ai/webmcp)も参照できます。

## 質問の例

- 「施策1-14の主担当府省庁と、令和8年度と令和9年度以降の取組を教えて」

- 「ガバメントクラウド移行後の運用最適化について、担当府省庁と期限を教えて」
- 「アドレス・ベース・レジストリの実施時期はどこに書いてある？」
- 「いま開いているページの論点を、原典へのリンク付きで整理して」

「いま開いているページ」と指定すると、そのページに検索を絞れます。

## AIアシスタントなしでツールを試す

WebMCPを有効にしてトップページを開き、Chromeのデベロッパー ツールで「Application」→「WebMCP」を選びます。「Available Tools」から `find_passages` を選び、`query` に「ガバメントクラウド移行後の運用最適化」、`limit` に `3` を入力して「Run tool」を押します。実行結果の `passages` に段落とリンクが表示されます。`read_policy` を選び、`id` に「1-14」を入力すると施策の構造化レコードを確認できます。手動実行にはAIのアカウントやAPIキーは不要です。[Chrome DevToolsの操作ガイド](https://developer.chrome.com/docs/devtools/application/webmcp)

## 音声で質問する

WebMCPは、AIアシスタントがサイトの本文を検索したり取得したりするための仕組みです。音声入力と回答の読み上げは、利用するアシスタントの機能によります。テキスト入力欄があれば、MacやWindowsの音声入力でも質問を入力できます。

Chromeには音声で会話できる「Gemini in Chrome Live」もあります。このサイトのWebMCPツールをLiveから呼び出せるかは未確認です。[ChromeでのGemini Liveの使い方](https://support.google.com/gemini/answer/16363185?hl=ja)
