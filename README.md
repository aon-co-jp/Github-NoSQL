# Github-NoSQL
自分のサイトやリポジトリの PDF を、非公開の GitHub リポジトリに自動で保存し、分類・並べ替えした一覧を作る仕組みです。VPS は使いません。

## 動き
- 毎日 05:17(日本時間)に GitHub Actions が、`config.json` の `sites`(同じサイト内のリンクをたどる)と `repos` から PDF を集めます。
- 保存先は `Github-NoSQL-data-0001`(非公開)。700MB で次の保存先を先に作り、900MB を超える前に新しい保存先へ切り替えます。古い保存先は移動せず、そのまま参照できます。
- 一覧は `data/CATALOG.md`(分類別、A〜Z、あいうえお順)。データの目録は `data/catalog.jsonl`。
- 検索: `python3 nosql.py find 言葉`(題名・読み・分類・元の場所)。状態: `python3 nosql.py status`。
- 90MB を超える PDF は分割して保存します(`cat ファイル.part* > 元.pdf` で戻せます)。

## 最初の設定(1回だけ)
1. GitHub の Settings → Developer settings → Fine-grained tokens で、新しいトークンを作る。対象は「All repositories」、権限は Administration と Contents を「Read and write」。
2. このリポジトリの Settings → Secrets and variables → Actions に、名前 `GH_NOSQL_TOKEN` で登録する。トークンは他のどこにも貼らない。
3. Actions → ingest → Run workflow。

## 注意
- サイトのどこからもリンクされていない PDF は、巡回では見つかりません。
- 画像だけの PDF は文字が読めないため、ファイル名で分類します。分類語は `config.json` で変えられます。
- 非公開リポジトリの Actions には、毎月の無料時間の上限があります。

## NoSQL と SQL の相互変換(GitHub なしでも使えます)
`python3 convert.py to-sql 入力.jsonl(またはフォルダー) 出力.db`
`python3 convert.py to-sql 入力.jsonl 出力.sql --dialect postgres`(sqlite / postgres / mysql)
`python3 convert.py to-nosql 入力.db(または.sql) 出力フォルダー`

- 表1つが JSON Lines ファイル1つになります。入れ子は JSON 列、バイナリは `{"$base64": ...}` です。
- SQL から読めるのは SQLite のファイルと SQLite で実行できる `.sql` です。PostgreSQL・MySQL のサーバーやその専用ダンプは直接読めません。PostgreSQL・MySQL 向けの出力は、実際のサーバーではまだ試していません。
- 文書にないキーは、戻すと `null` になります。既存の出力は上書きしません。

## Web にリンクのない PDF(ロリポップ・ConoHa VPS)
下の階層もすべて調べます。接続情報は Actions の secrets にだけ登録します(未登録の接続先は飛ばします)。

- ロリポップ(FTPS): `NOSQL_FTP_LOLIPOP_HOST` / `_USER` / `_PASS`
- ConoHa VPS(SSH): `NOSQL_SSH_CONOHA_HOST` / `_USER` / `_KEY` / `_KNOWN_HOSTS`。この用途だけの鍵と、読み取りだけできるユーザーを使ってください。
- 調べるフォルダーは `config.json` の `ftp`・`ssh` の `dirs`。`folders` に `{"name": "pc", "dir": "..."}` を足すと、手元のフォルダーも集められます。
- 実際のロリポップ・VPS への接続はまだ試していません。海外(GitHub)からの接続が拒まれる可能性もあります。
- 公開したくない PDF があるフォルダーは指定しないでください。

## サーバーの中を直接スキャン(12階層下まで)
リンクのない PDF も集めます。場所は `config.json` の `sources`、深さは `max_depth`(開始フォルダーの下12階層)。サーバーのファイルは読むだけです。

GitHub の Settings → Secrets and variables → Actions に登録します(未登録の接続先は飛ばします)。

| 接続先 | 名前 |
|---|---|
| ConoHa VPS(SSH) | `CONOHA_HOST` `CONOHA_USER` `CONOHA_SSH_KEY` `CONOHA_KNOWN_HOSTS` |
| ロリポップ(FTPS) | `LOLIPOP_HOST` `LOLIPOP_USER` `LOLIPOP_PASSWORD` |

- VPS には、PDF のフォルダーを読むだけの専用ユーザーと専用の鍵を使ってください(root の鍵は登録しない)。
- スキャン開始は VPS が `/var/www`、ロリポップが `/`。違う場所なら `paths` を直します。
- 公開したくない PDF も非公開の保存先に入ります。除きたいフォルダーがある場合は `paths` を絞ってください。
- 実際の ConoHa・ロリポップへの接続はまだ試していません。
