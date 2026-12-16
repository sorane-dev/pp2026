---
type: reference
title: 機械可読データ
description: 重点計画の施策・本文・整備改善計画をデータとして利用する
---
- [重点政策一覧（JSON）](media/data/policies.json) は、全381施策を施策IDで取得できます。柱、主担当・関係府省庁、取組概要、目標と取組期限、備考を別々の項目として持ちます。
- [本文（JSON）](media/data/plan.json) は見出しの階層、見出しごとのMarkdownを収録します。
- [整備改善計画（JSON）](media/data/registry.json) はテーマ別のMarkdownと、住所・所在地情報管理システムの実証参加32自治体の構造化データを収録します。

## 施策レコード

各施策には `id`、`title`、`pillar`、`lead_agencies`、`related_agencies`、`overview`、`goals`、`notes`、`url` があります。`goals` には目標文と、文中に明記された和暦の時期表現が入ります。対象年度の西暦開始年、暦年と年度の別、「以降」「までに」などの表現を取得できます。時期表現には実績や背景の記述も含みます。「令和9年度以降：…」のように時期と実施事項を明示した目標では、`scheduled_action` に工程も収録します。

数値表現の `quantity_expressions` は、対応する単位と「以上」「程度」などの条件を保持します。例えば「27万人以上」は、値270000、単位「人」、比較条件「以上」として取得できます。実績・目標の意味を確認するには目標文も参照してください。

WebMCPでは `list_policies` で柱・主担当府省庁・目標文に現れる年を指定でき、`read_policy` で施策IDからレコードを取得できます。
