# Github-NoSQL
自分のサイト・サーバー・リポジトリの文書や画像・音声・動画を、**非公開**の GitHub リポジトリに自動で保存し、分類と並べ替えをした一覧を作るプログラムです。あわせて NoSQL と SQL を相互に変換できます。

このリポジトリは**仕組みだけ**の公開版です。集めたファイル、一覧、設定は非公開リポジトリに置きます。

## 保存先
- 名前は `SecretNoSQL-作成日(YYYYMMDD)-URL-種類`。例: `SecretNoSQL-20261231-ion.tokyo-PDF`。同じ日に増えると `-2` が付きます。
- 種類は PDF / WORD / EXCEL / POWERPOINT / IMAGE / AUDIO / VIDEO。CAD・耐震解析・半導体回路図などは拡張子そのもの(例: `…-DWG`、`…-GDS`)で、`config.json` の `types.OTHER` に足せます。拡張子のないファイルは `OTHER`(フォルダー・サーバー・リポジトリから。Web 巡回では集めません)。
- 鍵や接続情報を拾わないため、表にない拡張子(`.env`・`.php` など)、隠しファイル、鍵らしい名前のファイル、秘密鍵を含むファイルは集めません。完全には防げないので、調べるフォルダーは絞ってください。
- サーバーから直接読むファイルの URL は、`config.json` の各接続先の `url` を使います(無い場合は接続先の名前)。
- URL と種類ごとに、700MB で次の保存先を先に作り、900MB を超える前に切り替えます。古い保存先はそのまま参照できます。
- 90MB を超えるファイルは分割します(`cat ファイル.part* > 元のファイル` で戻せます)。

## 設定(1回だけ)
1. **非公開**リポジトリ `SecretNoSQL-Index` を作る。
2. `config.example.json` を `config.json` という名前で、`template/ingest.yml` を `.github/workflows/ingest.yml` として入れ、`owner`・`sites`・`dirs` を直す。
3. 保存先を作成・書き込みできる fine-grained トークン(Administration と Contents の Read and write)を、`SecretNoSQL-Index` の Actions の Secret `GH_NOSQL_TOKEN` に登録する。
4. Actions → ingest → Run workflow。以後は毎日 05:17(日本時間)に動きます。

このプログラムを公開リポジトリで実行しないでください。実行ログにファイル名が出ます。

## サーバーの中も調べる(深さの制限なし)
登録していない接続先は飛ばします。サーバーのファイルは読むだけです。

- ロリポップ(FTPS): `NOSQL_FTP_LOLIPOP_HOST` / `_USER` / `_PASS`
- ConoHa VPS(SSH): `NOSQL_SSH_CONOHA_HOST` / `_USER` / `_KEY` / `_KNOWN_HOSTS`。専用の鍵と、読み取りだけできるユーザーを使ってください。

接続情報は Secrets にだけ登録し、ファイルには書かないでください。

## 一覧と検索
`SecretNoSQL-Index` の `data/CATALOG.md`(分類別、A〜Z、あいうえお順)。検索は `NOSQL_ROOT=. python3 program/nosql.py find 言葉`。

## NoSQL と SQL の相互変換(GitHub なしでも使えます)
- `python3 convert.py to-sql 入力.jsonl(またはフォルダー) 出力.db`
- `python3 convert.py to-sql 入力.jsonl 出力.sql --dialect postgres`(sqlite / postgres / mysql)
- `python3 convert.py to-nosql 入力.db(または.sql) 出力フォルダー`

SQL から読めるのは SQLite のファイルと、SQLite で実行できる `.sql` です。

## まだ確認していないこと
実際の GitHub 上での保存先の自動作成、ロリポップ・VPS への接続、PostgreSQL・MySQL での読み込み。GitHub は大容量の保管庫ではなく、使いすぎると制限されることがあります。大事なファイルは別の控えも持ってください。

## サイトのリンクの自動書き換え(`relink.py`)
ホームページの `<a href>` のリンク先を、非公開リポジトリの保存先に直します(`.html` `.htm` だけ。画像の埋め込みは変えません)。

- 最初は**予定を作るだけ**です(`data/relink.md`)。確認後、`config.json` の `relink.apply` を `true` にすると書き換えます。元のページは `data/backup/` に残します。
- `mode: "github"`: GitHub へ直接リンク。**リポジトリを見られる本人だけ**が開けます。訪問者には 404 になります。
- `mode: "gateway"`: 訪問者も開けます。`template/gateway.php` と `data/gateway-map.php` をサイトの公開フォルダーに置き、読み取り専用トークンを公開フォルダーの**外**の `nosql-token.php` に置きます。中継するファイルは**誰でも見られる**ので、公開してよいものだけにしてください。
- 対象は FTPS(ロリポップ)と `folders`。ConoHa VPS への自動書き込みはしません(SSH は読み取り専用のため)。
- サーバーの元ファイルは削除しません。
- 実際のサーバーと PHP では、まだ試していません。

## 公開型の保存(`publish.py`)
サイトで**すでに誰でも取得できる**ファイルは、公開リポジトリ `OpenNoSQL-年月日-URL-種類` にも置けます。訪問者がそのまま開けます。

1. `config.json` の `public.private_words` に、公開してはいけない氏名・住所などを書きます(この設定は非公開リポジトリに置きます)。
2. `public.enabled` を `true` にします。以後は自動です。

- 自動で公開するのは、文字を読めて、非公開の言葉・メールアドレス・電話番号・郵便番号が見つからないファイルだけです。
- 画像・音声・動画などは確認できないので保留し、`data/review.md` に載せます。公開してよいものは `data/approve.txt` に SHA-256 を足します。
- 検査は完全ではありません。PDF 内の画像の文字は読めません。**公開したものは取り消しきれません。**
- 有効にすると、リンクの書き換えは公開済みのファイル(と中継方式)だけになります。

## 閲覧ページ(`viewer/`、PHP)
レンタルサーバーに置く、ログインした管理者だけの PDF・動画の閲覧ページです。

- メールアドレスに6桁のワンタイムパスワードを送ってログイン(10分有効、5回まで)。管理者はログイン後に追加できます。
- PDF: 見開き・1ページ自動切り替え、左開き/右開き、拡大縮小、画面に合わせる、自動めくり、全画面、スワイプ。
- 動画: mp4・webm・mov の再生とシーク。

置き方
1. `viewer/` をサイトのフォルダー(例: `/viewer/`)にアップロードする。
2. `private/config.sample.php` を `private/config.php` という名前にして、管理者メール、送信元(自分のドメイン)、読み取り専用トークンを書く。`config.php` は公開リポジトリに入れない。
3. 非公開リポジトリの `data/viewer-map.php` を `private/` に置く。サーバー内のフォルダーを直接見せる場合は `local_dirs` に書く。
4. https で開く。`private/` が外から読めないことを確認する。

GitHub のファイルは、表示のときにサーバーへ一時的に取り込みます(`cache_bytes` が上限の目安)。実際のロリポップ、メールの到達、ブラウザでの画面表示は、まだ確認していません。PDF の表示には jsDelivr の pdf.js を読み込みます。

## 管理者ページ(`template/viewer/admin.php`)
非公開の保存ファイルを、サイト上で見ます。登録メールに届く6桁の番号でログインします。

- PDF: 見開き(縦長の画面では1ページ)、綴じ方向の自動判定と切替、拡大・縮小、画面に自動で合わせる。動画・音声・画像も再生・表示。
- 設定は公開フォルダーの**外**の `nosql-admin.php` に置きます(書き方は `admin.php` の先頭)。登録メール、読み取り専用トークン、送信元を書きます。
- `config.json` の `viewer.deploy` を `true` にすると、毎日の処理で FTPS アップロードします。URL は `https://サイト/nosql-admin/admin.php`(HTTPS で使ってください)。
- サーバーにファイル本体は保存せず、開くたびに GitHub から取り出します。大きな動画は遅くなります。
- トークンがサーバーに漏れると、そのトークンで読めるリポジトリが全部読まれます。保存先専用の GitHub アカウントや組織を分けると安全です。
- 実際のロリポップ・メール送信・GitHub では、まだ試していません。

## 管理者画面(`template/admin/`、PHP)
非公開の保存先のファイルを、サイト上で本人だけが見られます。リンクしていない PDF は、毎日の実行で非公開に自動バックアップされ、ここの一覧に出ます。

- ログイン: 登録済みのメールアドレスを入力 →「ワンタイムパスワードを送る」→ 6桁を入力。未登録のアドレスには送りません(画面の表示は同じ)。10分・1回限り、5回間違えると無効。ログイン後にアドレスを追加・削除できます。
- PDF: 見開き(自動 / 2ページ / 1ページ)、右綴じ・左綴じ、拡大縮小、自動調整、矢印キー。動画・音声の再生、画像表示。

設置(1回だけ):
1. `admin.php` と `viewer.js` を公開フォルダー内の好きな場所(例: `/nosql/`)に置きます。
2. `config.sample.php` を `nosql-admin-config.php` という名前で、公開フォルダーの**1つ上**に置き、メール・送信元・GitHub 名・読み取り専用トークンを書きます。そこに置けないサーバーでは、環境変数 `NOSQL_ADMIN_DIR` で別の公開されないフォルダーを指定してください。
3. `https://あなたのサイト/nosql/admin.php` を開きます。

手元の PHP と偽の GitHub でログインと再生(部分読み込み)を確認しました。**実際のロリポップ・メール送信・ブラウザでの PDF 表示は未確認**です。PDF 表示の部品(PDF.js)は jsDelivr から読み込みます。

## バックアップ確認後の削除(`cleanup.py`、初期設定はオフ)
- 手動実行のとき、Actions の画面で「控えを確認できた元ファイルを削除する」にチェックを付けます。毎日も行うなら `config.json` の `cleanup.delete_after_backup` を `true` にします。
- GitHub から控えをもう一度取得して内容が一致し、どのページからもファイル名が参照されていないものだけを削除します。チェックなしでは一覧(`data/cleanup.md`)を作るだけです。
- 対象は FTPS(ロリポップ)と `folders`。VPS は削除しません。
- **削除は元に戻せません。** データベース(WordPress など)や別のサーバーからの参照は見つけられません。最初は一覧を確認してください。
