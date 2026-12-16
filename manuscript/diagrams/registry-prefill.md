```mermaid alt="登記情報を行政機関の申請システムに連携し、登記事項証明書と同じ内容の申請項目をあらかじめ自動表示する"
flowchart TD
    Records["登記情報"] -->|連携| Form["申請画面"]
    Form --> Prefill["自動表示"]
```
