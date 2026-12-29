# REDS / GitHub Pages 移行・運用手順

熊本大学の旧サイト (http://phys.iina.kumamoto-u.ac.jp/reds/) の提供原本を、SSI (Server Side Includes) の記述を維持した状態で静的な GitHub Pages に移行するためのパッケージです。HTML デザイン・CSS・画像は原則維持し、生成時のみ内部リンクと文字コード指定を調整します。

## 1. パッケージの内容

| パス | 役割 |
|---|---|
| src/ | 現行の公開ページ・SSI原本・年別の断片・必要な画像/PDF/CSS。更新はここで行う。 |
| archive_original/ | 原本のうち現行ページから使われない80ファイル。編集用素材、旧版HTMLなど。ローカル保管専用（Git対象外）。 |
| pages.json | 公開する14のページの原本ファイル名。新しい独立ページを作る際に追記。 |
| scripts/build_ssi.py | SSIを再帰展開し、HTML、リンク、必要な画像等を dist/ に生成。Python標準ライブラリのみ。 |
| scripts/verify_site.py | 生成された14ページのローカルリンク・ファイルの存在等を検証。 |
| tests/ | 自動テスト（8件）。 |
| .github/workflows/deploy.yml | mainへのPush時に自動ビルドし、GitHub Pagesに公開する設定。 |
| dist/ | 生成済みの確認用Webサイト。Git管理対象外。 |
| build_report.json | 直近ビルドの機械可読レポート。Git管理対象外。 |
| MIGRATION_REPORT.md | 初回の移行調査・検証結果。Git管理対象外。 |

元ZIP内の209ファイルを内容を変えずに src/ または archive_original/ に保管しています。バックアップはGitHubにも公開しない設計です。ZIP自体は保管してください（GitHubからcloneしてもアーカイブは戻りません）。

## 2. PC上で確認（Windows 11 / Ubuntu）

ZIPを展開し、VS Codeで展開先の REDS_GitHub_Pages フォルダ（pages.json、.github、srcが直下にあるフォルダ）を開いてください。Python 3.10以上を用意します。追加パッケージのインストールは不要です。

VS Codeのターミナルから実行：

```bash
python scripts/build_ssi.py
python scripts/verify_site.py
python -m http.server 8000 --directory dist
```

Windowsで `python` が認識されない場合は `py -3`、Ubuntu で `python` がない場合は `python3` を使用してください。サーバーが起動したらブラウザで http://localhost:8000/ を開きます。Ctrl+C で停止します。

生成済みの dist/index.html も同梱しています。ファイルを直接開くより、上記HTTPサーバーで確認することを推奨します。確認項目：日本語・英語ページ、論文/学会発表/ニュース、画像・PDFリンク、文字化け、古い資料へのリンク。

警告は初回時点では9件（異なる対象6ファイル）です。詳細は MIGRATION_REPORT.md / build_report.json。従来の旧URLを残しており、元から存在しないPDFなどは補完していません。すべての内部参照が存在することを必須にする場合は `python scripts/build_ssi.py --strict-links` を使用します（初回の既知欠損を解消するまでは失敗します）。

## 3. GitHubで空のリポジトリを新規作成

1. https://github.com/new を開く。
2. Repository name を **reds** とする（別名でも相対リンクにより動作）。
3. 無料プランの GitHub Pages を使う場合は **Public** を選択する。ただし後述の公開内容を事前に確認する。
4. README、.gitignore、license の初期追加を全てオフにして空のリポジトリを作る。
5. GitHubのユーザー名を確認する。

**重要：Publicリポジトリでは src/ の原本とコードも誰でも閲覧可能です。** 公開可能な論文・学会発表情報・写真・PDFのみに限定されているか、特に元公開ページとの差分や将来の学会情報を事前に確認してください。本パッケージは archive_original/ をGit対象外にしますが、公開権限や個人情報を完全に判定するものではありません。編集用素材や未公開資料をGitHubに置く必要がある場合は、別途アクセス制限された保管場所を利用してください。

## 4. Gitでアップロード

展開先のルートに移動済みであることを確認し、次を実行します（PowerShell、Git Bash、Ubuntuいずれも可）。USERNAMEを実際のGitHubアカウント名に置換してください。

```bash
git init -b main
git add .
git status --short
git diff --cached --stat
```

archive_original/、dist/、build_report.json がGitのステージング一覧に含まれないこと、src/、scripts/、tests/、pages.json、.github/workflows/deploy.yml が含まれることを確認した後：

```bash
git commit -m "Migrate REDS SSI website to GitHub Pages"
git remote add origin https://github.com/iakaiPLTOP/reds.git
git push -u origin main
```

HTTPS認証にはGit Credential ManagerまたはGitHub CLI等を使用し、パスワードやトークンをファイルに書かないでください。SSH接続を既に使用している場合はremoteを `git@github.com:USERNAME/reds.git` に変更できます。

## 5. GitHub Pages の設定

1. GitHubの reds リポジトリで Settings → Pages を開く。
2. Build and deployment → Source を **GitHub Actions** に設定する（Deploy from a branch ではありません）。
3. Actions タブ → Build and deploy REDS to GitHub Pages を開く。
4. 初回PushでまだPagesが有効でなかったため失敗した場合は Run workflow → main を選択して実行する（または失敗したrunの Re-run all jobs）。
5. build および deploy が成功すると、Settings → Pages に公開URLが表示されます。

例： `https://USERNAME.github.io/reds/`

GitHub上でPagesやActionsの利用が組織ポリシーで制限される場合、管理者の許可が必要です。こちらではGitHubアカウントへの実際の公開処理は行っていません。

## 6. 日常の更新方法

これまで同じ形式で年別ファイルを編集することができます。生成済み dist/ ではなく、src/ 以下だけを編集してください。

- 論文：src/papers/papers2026.html（以降の年は同じ形式で追加）。日本語版と英語版の索引が同じ断片を参照します。
- 学会発表：src/gakkai/gakkai2027.html など。
- ニュース：src/news/news2021.html など。
- メニュー等：各ページのHTML/SHTML（現在は共通メニューのSSIではなく、年別リストをSSI化した構成）。

新年のファイルを追加する場合、同じディレクトリの原本に、例えば `papers2027.html` を追加し、src/papers/index.shtml と src/papers/index-e.shtml の両方に以下を適切な位置に追加します。

```html
<!--#include file="papers2027.html" -->
```

追加年の見出しが本体にある学会発表・ニュースは見出しも追加します。画像/PDFを src/ に置き、公開ページから相対パスでリンクするとビルド時に自動コピーします。独立したページを増やす場合は pages.json に原本パスを追加し、既存ページからリンクしてください。archive_original/ の旧版を使いたい場合は必要なファイルだけ src/ に戻して参照を追加します。

変更後：

```bash
python scripts/build_ssi.py
python scripts/verify_site.py
git add src pages.json
git commit -m "Update REDS publications"
git push
```

GitHub Actionsが自動実行されます。公開ページ側では `papers/index.html` のように .html になりますが、編集側は従来どおり .shtml です。旧ドメインからのリダイレクトは大学サーバーの管理者に別途依頼してください。

## 7. SSI処理の仕様

- 現行原本で使われている113回の `#include file` 全てを展開する。
- 再帰インクルードに対応。範囲内の静的 `#include virtual` にも対応する。
- 存在しないインクルード、循環参照、未対応のSSIディレクティブはエラーで停止。
- .shtml は .html として生成し、内部のリンクを相対パスに変換する。古い .html 版と競合する場合はページ一覧で指定した .shtml を優先する。
- SSI断片や作業コピーを独立ページとして公開しない。必要な画像等のみ自動的にコピーする。
- 旧REDS以外のサイトへの相対リンクは、旧サーバー上の絶対URLに変更する。未取得の旧資料はその旧URLを維持し警告する。
- GitHub Pagesは静的ホスティングのため、サーバー側の動的なSSI (exec/echo/ifなど) は実行しない。

公式資料：
- https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages
- https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site
- https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site
