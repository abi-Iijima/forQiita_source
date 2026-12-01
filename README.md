# tutorial-template

新規プロジェクトを始めるときのベースとして使うテンプレートリポジトリです。

`Use this template` から複製して、用途に合わせて各ディレクトリの中身を実装してください。

## ディレクトリ構成

```text
tutorial-template/
|- front/
|- back/
|- infra/
`- docs/
```

## 各ディレクトリの役割

- `front`: フロントエンドアプリケーションを配置します。
- `back`: バックエンドアプリケーションや API を配置します。
- `infra`: インフラ構成、IaC、運用設定を配置します。
- `docs`: 設計資料、運用手順、補足ドキュメントを配置します。

各ディレクトリには用途を説明する `README.md` を用意しています。

## GitHub Actions

### Initial Issue Setup

IT初心者学習用のIssue作成ワークフローです。

#### 利用方法

1. `Use this template`を押下
2. Ownerを自分のリポジトリに変更し、Repository nameに任意の名称を入力
3. Choose visibiliryを`private`に変更
4. `Create repository`を押下
5. 画面右上のユーザアイコンから`Setting`を押下
6. 画面左側のメニューの`Credentials`を押下
7. `Personal access tokens (classic)`を押下
8. `Generate new token(classic)`を押下
9. Select scopesの`repo`,`project`を全選択（Note,Expirationは任意の値）後`Generate token`を押下
10. 表示されたtokenをコピペでテキストエディタなどに一時保存
11. 4で作成したリポジトリに移動し、タブの`Settings`を押下
12. 画面左側のメニューの`Secrets and variables`から`Actions`を押下
13. Repository secretsの`New repository secret`を押下
14. Nameに`WF_TOKEN`と入力、Secretに10で保存したtokenを入力し、`Add secret`を押下
15. `Actions`タブを押下
16. 画面左側のメニューから`Initial Issue Setup`を押下
17. 画面中央に表示された`Run workflow`プルダウンを押下
18. プルダウン内の`Run workflow`ボタンを押下
19. 5分くらい待機
20. Issue & Project 作成完了!
