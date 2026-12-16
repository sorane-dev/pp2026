---
title: 2026年 デジタル重点計画
subtitle: 2026年7月21日閣議決定・概要版
lang: ja-JP
marp: true
theme: dads
paginate: true
layout: visual-top
footer: "デジタル庁「デジタル社会の実現に向けた重点計画」 2026年7月21日閣議決定"
---

# 2026年 デジタル重点計画

一人ひとりが、必要なサービスを選べる社会へ

```chart alt="2026年7月21日閣議決定。社会課題に対応する4本柱と、それを支える4つの横断施策。"
type: stat
width: 730
columns: 3
items:
  - { label: 閣議決定, value_text: 2026年7月21日 }
  - { label: 社会課題への対応, value_text: 4本柱 }
  - { label: 4本柱の共通基盤, value_text: 4つの横断施策 }
```

[デジタル庁の公表ページ](https://www.digital.go.jp/policies/priority-policy-program)

---

# 計画を更新する背景

```chart alt="生産年齢人口は2025年の約7,400万人から2050年には約5,500万人に減る見通し。"
type: column
width: 630
height: 225
title: 生産年齢人口の見通し（万人）
categories: [2025年, 2050年]
series:
  - 人口: [7400, 5500]
legend: false
show_values: true
```

- 約25％の減少を見込み、少人数で行政サービスを維持できるよう業務を見直す。
- 生成AIの普及に合わせて制度・手続を見直し、システム運用と供給網の安全性を高める。

---

# 社会課題に対応する4本柱

::: include diagrams/plan-structure.md

- **国・自治体**は業務環境やクラウド、基幹業務の標準化を進める。
- **暮らし・経済**では手続やサービスを改善し、AI・計算基盤とデータ連携を整える。

---

# 国の業務・給付を支える基盤

```chart alt="政府共通の業務環境GSSは2026年3月に約7万人が利用。2030年度末までに27万人以上が目標。"
type: stat
width: 730
columns: 2
items:
  - { label: GSS利用者・2026年3月, value_text: 約7万人 }
  - { label: GSS利用者・2030年度末の目標, value_text: 27万人以上 }
```

- **ガバメントAI「源内」**　府省庁で活用。MCP等の対応方針を2026年度に策定し、2027年度以降に実装・展開。
- **平時・非常時の給付**　2026年度から、給付支援サービスや公金受取口座を活用した直接給付の基盤整備に着手。

---

# 自治体サービスを変える工程

```chart alt="自治体サービスの工程。現状は標準準拠システムへの移行、短期は窓口・庁内連携、中期はAIによる相談・処理支援。2030年代半ばごろの姿は少ない手続で支援を受けられる社会。"
type: timeline
width: 690
periods:
  - { label: 現状, events: [標準化へ移行, 対象の約7割] }
  - { label: 短期・2年以内を目途, events: [窓口・庁内連携, 手続の一元化] }
  - { label: 中期・5年以内を目途, events: [データのAI可読化, 相談・申請支援] }
  - { label: 2030年代半ばごろ, events: [少ない手続で, 必要な支援へ] }
```

---

# 暮らしと事業者の手続

```chart alt="2026年3月時点でマイナポータルの利用登録は約8,500万人。2026年3月末時点で約3分の1の法人がＧビズIDを取得。"
type: stat
width: 730
columns: 2
items:
  - { label: マイナポータル利用登録・2026年3月, value_text: "約8,500万人" }
  - { label: ＧビズID取得法人の割合・2026年3月末, value_text: 約3分の1 }
```

- **個人**　マイナンバーカードのスマホ搭載やオンライン手続を拡大。
- **事業者**　Ｇビズポータルで電子ロッカー、Jグランツ・e-Govとの連携を拡充。
- **暮らし**　電子カルテの標準化、学校での安全なAI利用、防災情報の連携を推進。

---

# AI・データを経済成長につなげる

```jsoncanvas alt="政府がつくる初期需要、民間の基盤投資、安全なデータ流通の3方向から、AIの供給力と利活用を強化する。"
{
  "nodes": [
    {"id":"government","type":"text","x":0,"y":0,"width":183,"height":62,"color":"5","text":"政府の初期需要"},
    {"id":"industry","type":"text","x":215,"y":0,"width":183,"height":62,"color":"5","text":"民間の基盤投資"},
    {"id":"data","type":"text","x":430,"y":0,"width":183,"height":62,"color":"4","text":"安全なデータ流通"},
    {"id":"growth","type":"text","x":174,"y":105,"width":267,"height":65,"color":"5","text":"AIの供給力と利活用"}
  ],
  "edges": [
    {"id":"a","fromNode":"government","fromSide":"bottom","toNode":"growth","toSide":"top","toEnd":"arrow"},
    {"id":"b","fromNode":"industry","fromSide":"bottom","toNode":"growth","toSide":"top","toEnd":"arrow"},
    {"id":"c","fromNode":"data","fromSide":"bottom","toNode":"growth","toSide":"top","toEnd":"arrow"}
  ]
}
```

- **政府**は国内外のモデルの評価・選択と、国内クラウドの活用を進める。
- **民間**では半導体、国産基盤モデル、電力系統と連携したデータセンターに投資。
- **データ**は政府認証基盤と連携ルールを整え、DFFTを具体化する。

---

# 4本柱を支える横断施策

```jsoncanvas alt="横断施策はサイバー対策、デジタル人材、利用しやすさ、推進体制の4分野。"
{
  "nodes": [
    {"id":"security","type":"text","x":0,"y":0,"width":315,"height":96,"color":"5","text":"サイバー対策\nCOSMOSを強化。自治体・病院・中小企業の対策を支援。"},
    {"id":"skills","type":"text","x":330,"y":0,"width":315,"height":96,"color":"4","text":"デジタル人材\n次の育成目標を設定し、AI人材の確保とスキルの可視化を進める。"},
    {"id":"access","type":"text","x":0,"y":109,"width":315,"height":96,"color":"4","text":"利用しやすさ\n地域の利用支援、アクセシビリティ向上、偽・誤情報への対応。"},
    {"id":"governance","type":"text","x":330,"y":109,"width":315,"height":96,"color":"5","text":"推進体制\n推進会議で制度を見直し、政府システムの費用対効果を審査。"}
  ],
  "edges": []
}
```

---

# 手続を支えるベース・レジストリ

```chart alt="不動産データの5年間の政策効果見込み。添付書面の省略46.6億円、登記情報の確認302.7億円、地図・図面の確認59.4億円。合計408.7億円。"
type: column
width: 690
height: 210
title: 不動産データの政策効果見込み（5年間で計408.7億円）
y_title: 億円
categories: [添付書面の省略, 登記情報の確認, 地図・図面の確認]
series:
  - 効果見込み: [46.6, 302.7, 59.4]
legend: false
show_values: true
```

- **法人**　登記情報を連携し、申請項目を事前表示する。
- **不動産**　2027年度末の地図情報、2028年度中ごろの登記情報の提供を目指す。
- **住所・所在地**　町字データを提供し、住居表示業務のシステム共通化を検証する。
