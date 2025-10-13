# Alexa GPT-5 Chat Assistant with Notion Integration & RAG

Amazon AlexaスキルとOpenAI GPT-5-chat-latest、Notion API、S3ベースRAGを統合した高度な対話型AIアシスタント「ぴこ」

## 🚀 主要機能

- **OpenAI GPT-5統合**: 最新のGPT-5-chat-latestモデルによる自然な対話
- **Notion検索・読み書き**: ナレッジベースからの情報取得と音声による記録
- **Claude整理機能**: Notion書き込み時に内容を自動整理（オプション）
- **RAG（Retrieval-Augmented Generation）**: コンテキストを強化した回答生成
- **S3データ永続化**: ユーザー別の会話履歴とRAGデータの保存（2週間保持）
- **会話履歴参照**: 「前回の話」「一覧を出して」等で過去の会話を振り返り
- **多言語対応**: 日本語・英語の完全サポート

## 📋 現在の実装状況

### システム構成

#### モジュール概要
- **lambda_function.py**: Alexaリクエストのルーティングとインテントハンドラー管理
- **convo_core.py**: OpenAI GPT-5統合と会話制御（SSML処理・履歴管理・S3永続化）
- **notion_utils.py**: Notion API経由でのページ検索・本文取得・作成
- **claude_notion_utils.py**: Claude API統合による内容整理機能
- **rag_store_s3.py**: ユーザー別RAGデータ、会話履歴、Notion結果のS3永続化
- **config.py**: 環境変数の階層的管理（os.environ > .env > defaults）
- **utils.py**: OpenAI API基本ユーティリティ関数

#### モジュール間の関係性
```mermaid
graph LR
    subgraph "Alexa Skills Kit"
        A[User Voice Input]
    end

    subgraph "Lambda Function"
        B[lambda_function.py<br/>Request Router]

        B --> C[convo_core.py<br/>Conversation Core]
        B --> D[notion_utils.py<br/>Notion Integration]
        B --> E[rag_store_s3.py<br/>RAG Storage]

        C --> F[utils.py<br/>OpenAI Utils]
        C --> G[config.py<br/>Config Manager]
        D --> G
        E --> G
        F --> G
    end

    subgraph "External Services"
        H[(S3 Bucket<br/>User Data)]
        I[OpenAI API<br/>GPT-5]
        J[Notion API<br/>Knowledge Base]
    end

    A --> B
    E <--> H
    F --> I
    D --> J

    style B fill:#f9f,stroke:#333,stroke-width:2px
    style C fill:#bbf,stroke:#333,stroke-width:2px
    style I fill:#ff9,stroke:#333,stroke-width:2px
```

### 環境設定
```bash
# LLMプロバイダー選択
LLM_PROVIDER=openai  # または claude

# OpenAI設定
OPENAI_API_KEY=sk-proj-xxxxx
OPENAI_MODEL=gpt-5-chat-latest

# Claude設定（Notion整理機能用）
ANTHROPIC_API_KEY=sk-ant-api03-xxxxx
CLAUDE_MODEL=claude-sonnet-4-5-20250929

# Notion API設定
NOTION_TOKEN=ntn_xxxxx
NOTION_VERSION=2022-06-28
NOTION_DEFAULT_PARENT_ID=xxxxxxxxxxxxx  # 書き込み先の親ページID
NOTION_DEFAULT_DATABASE_ID=xxxxxxxxxxxxx  # 書き込み先のデータベースID

# S3設定（Alexa Hosted標準）
S3_BUCKET=alexa-hosted-bucket-id
S3_PREFIX=Media

# パフォーマンスチューニング
HTTP_TIMEOUT_SEC=3.0      # API呼び出しタイムアウト（会話が長い場合は6.0推奨）
HARD_DEADLINE_SEC=4.8     # Lambda処理制限（会話が長い場合は7.0推奨）
MAX_HISTORY_TURNS=6       # 会話履歴保持数
NOTION_SEARCH_LIMIT=3     # Notion検索結果上限
NOTION_SNIPPET_CHARS=300  # 抽出文字数
```

### キャラクター設定

「ぴこ」は元気で可愛い相棒アシスタント：
- 一人称：「ぼく」
- 語尾：やわらかく（〜だよ/〜だね/〜かな）
- 最初は50〜100字で要点を伝える
- 絵文字・顔文字・URLは使用しない
- 具体例は短く提供
- 必要に応じて次の提案を一言添える

## 🏗️ アーキテクチャ

### モジュール構成と責務

#### 1. **lambda_function.py** - メインハンドラー
- Alexaリクエストのルーティング
- インテントハンドラーの管理
- セッション管理

#### 2. **convo_core.py** - 会話処理コア
- OpenAI API統合
- SSML安全化処理
- 会話履歴管理
- システムプロンプト管理

#### 3. **notion_utils.py** - Notion統合
- ページ検索API呼び出し
- ページ内容抽出（最初の300文字）
- タイトル・URL取得
- ページ作成・書き込み（音声入力対応）
- データベースエントリ追加

#### 4. **rag_store_s3.py** - RAGストレージ
- ユーザー別データ永続化
- RAGスニペット管理（最大40件）
- Notion検索結果キャッシュ
- **会話履歴の永続化**（NEW）:
  - 3回以上のやり取りで自動保存
  - 2週間の保持期間
  - セッション開始時に自動ロード
  - タイムスタンプ付き履歴

#### 5. **config.py** - 設定管理
- 環境変数の階層的読み込み
- .envファイルサポート
- デフォルト値管理

### データフロー
```mermaid
graph TD
    A[ユーザー発話] --> B[Lambda Function]
    B --> C{インテント判定}

    C -->|一般質問| D[GenericQueryIntents]
    C -->|Notion検索| E[NotionSearchIntent]
    C -->|Notion読込| F[NotionReadIntent]
    C -->|Notion書込| G[NotionCreatePageIntent]
    C -->|DB追加| H[NotionAddToDatabaseIntent]

    D --> I[S3からRAG取得]
    I --> J[OpenAI GPT-5]

    E --> K[Notion API検索]
    K --> L[S3にキャッシュ]
    L --> M[RAG追加]

    F --> N[キャッシュ確認]
    N --> O[Notion本文取得]
    O --> P[RAG追加]

    G --> Q[Notionページ作成]
    H --> R[Notionデータベース追加]

    J --> S[SSML生成]
    Q --> S
    R --> S
    S --> T[Alexa応答]
```

### SSML安全化処理
- 制御文字の削除
- URLを「リンク」に置換
- 絵文字の除去（TTS互換性のため）
- 改行をSSMLの`<break>`タグに変換
- 句点の自動付与（無音回避）

## 📝 対応インテント

### メインクエリインテント
以下のインテントはすべて`GenericQueryIntentsHandler`で処理：
- **GptQueryIntent** - 基本的な質問
- **CreativeIntent** - 創作・作成
- **EntertainmentIntent** - エンタメ
- **EmotionalIntent** - 感情的応答
- **AnalysisIntent** - 分析・評価
- **HelpIntent** - アドバイス
- **PhilosophicalIntent** - 哲学的思考
- **PracticalIntent** - 実践的ガイド
- **DetailRequestIntent** - 詳細リクエスト
- **NavigationIntent** - ナビゲーション
- **SelectionIntent** - 選択

### Notion統合インテント
- **NotionSearchIntent**: Notionページの検索
  ```
  「Notionで React を検索して」
  → 上位3件のタイトルを返答、結果をS3にキャッシュ
  ```
- **NotionReadIntent**: Notionページの本文読み込み
  ```
  「1件目の本文を読んで」
  「最初の本文を読んで」
  「真ん中のやつを読んで」
  → ページの最初300文字を要約して返答、RAGストアに追加
  ```
- **NotionCreatePageIntent**: Notionページの作成（新機能）
  ```
  「Notionに今日の予定というタイトルで会議が3件ありますを書いて」
  「Notionに買い物リストを追加して」
  → 指定した親ページの下に新しいページを作成
  ```
- **NotionAddToDatabaseIntent**: データベースエントリの追加（新機能）
  ```
  「Notionのデータベースにタスク1を追加して」
  「データベースに新しいアイデアを記録して」
  → 指定したデータベースに新しいエントリを追加
  ```

### 履歴参照インテント（NEW）
- **HistoryReferenceIntent**: 明確な履歴参照
  ```
  「前回の話を教えて」→ 会話全体の要約
  「前回のAlexaについて」→ 特定トピックの履歴
  「前回の一覧を出して」→ 箇条書きの会話リスト（キーワード検出）
  「さっきのまとめを教えて」→ 箇条書きの会話リスト
  ```
  - リスト/まとめキーワード: 「一覧」「リスト」「まとめ」「全部」「すべて」
  - 助詞の自動削除処理（「の」「は」「を」等）

- **SessionStartQueryIntent**: 曖昧な質問（セッション開始時のみ履歴要約）
  ```
  「何があった」→ セッション開始直後（2往復以内）は履歴要約
  「何が」→ 会話途中では文脈に沿った質問として処理
  ```

- **AcknowledgmentIntent**: 感謝表現への応答
  ```
  「ありがとう」「助かった」「どうも」→ 軽い応答で会話を継続
  ```

### 特殊インテント
- **RefineIntent**: 条件を追加して絞り込み
- **ContinuationIntent**: 会話の続きや詳細を要求
- **TestIntent**: S3接続とデータ永続化の動作確認

### システムインテント
- **AMAZON.HelpIntent**: 使い方の説明
- **AMAZON.StopIntent/CancelIntent**: スキル終了
- **AMAZON.NavigateHomeIntent**: ホームに戻る
- **AMAZON.FallbackIntent**: 聞き取れなかった場合

## 🔄 会話フロー

### 1. 通常の質問処理（RAG強化）
```
1. ユーザー入力を受信（スロット値から取得）
2. S3からRAGスニペット取得（最新5件）
3. デッドライン（4.8秒）チェック
4. OpenAI APIを呼び出し（2秒タイムアウト）
5. 成功時：応答を返却、履歴に追加
6. 失敗時：「続けて」メッセージでリトライを促す
```

### 2. Notion検索フロー（NotionSearchIntent）
```
1. 検索クエリを受信
2. Notion APIで検索（最大3件）
3. 結果をS3にキャッシュ保存
4. RAGストアに追加（将来の参照用）
5. タイトル一覧を音声で返答
```

### 3. Notion読み込みフロー（NotionReadIntent）
```
1. 番号/位置/タイトルを解析
2. S3キャッシュから該当ページを特定
3. Notion APIで本文の最初300文字を取得
4. RAGストアに追加
5. 要点を音声で返答
```

### 4. 継続処理（ContinuationIntent）
```
1. pending_promptがあればそれを使用
2. なければ最後のユーザー発話から継続プロンプトを生成
3. RAGスニペットを付加
4. 「続きと詳細を短く」を付加して処理
```

### 5. 絞り込み処理（RefineIntent）
```
1. フィルター条件をスロットから取得
2. 元のプロンプトに条件を追加
3. RAGスニペットを付加
4. 「要点だけ短く」を付加して処理
```

## 🚀 セットアップ

### 1. 必要なAPIキーと設定

#### 必須設定
```bash
# lambda/.env ファイルまたは環境変数で設定

# OpenAI API（必須）
OPENAI_API_KEY=sk-proj-xxxxxxxxxxxxx

# Notion API（オプション - Notion機能を使う場合）
NOTION_TOKEN=ntn_xxxxxxxxxxxxx
NOTION_VERSION=2022-06-28

# S3設定（Alexa Hosted環境では自動設定）
S3_BUCKET=your-alexa-hosted-bucket
S3_PREFIX=Media
```

#### 設定方法

**方法1: .envファイル（開発環境）**
```bash
cd lambda
# サンプルファイルをコピーして編集
cp .env_sample .env
# .envファイルを編集して各キーを設定
nano .env  # または vim, code などお好みのエディタで
```

**方法2: Alexa開発者コンソール**
1. [Alexa開発者コンソール](https://developer.amazon.com/alexa/console/ask)にログイン
2. スキルを選択 → 「コード」タブ
3. `.env`ファイルを作成または編集
4. 「デプロイ」ボタンをクリック

**方法3: AWS Lambda環境変数（本番環境推奨）**
1. AWS Lambdaコンソール → 設定 → 環境変数
2. 各キーと値を追加
3. 保存

### 2. デプロイ手順

#### 🚨 重要: GitHub vs Alexa Console の違い

このプロジェクトでは2つのリモートリポジトリを使い分けています：

| リモート | 用途 | .env の扱い |
|---------|------|------------|
| **origin** (GitHub) | コードのバックアップ・共有 | ❌ 除外（.env.sampleのみ） |
| **alexa** (Alexa Console) | 実際のスキルデプロイ | ✅ 含む（動作に必須） |

**自動防止機能**:
- ✅ Git pre-commitフックが`.env`のコミットを自動ブロック
- ✅ デプロイスクリプト（`deploy.sh`）で安全に運用

#### 方法A: デプロイスクリプト使用（推奨）

```bash
# デプロイスクリプトを実行
./deploy.sh

# オプション選択:
# 1) GitHub only - コードバックアップ（.env除外）
# 2) Alexa Console only - スキルデプロイ（.env含む）
# 3) Both - 両方に自動デプロイ
```

#### 方法B: 手動デプロイ

**GitHubへのバックアップ**:
```bash
# .envは自動的に除外されます（.gitignoreで設定済み）
git add .
git commit -m "変更内容"
git push origin main
```

**Alexa Consoleへのデプロイ**:
```bash
# .envを含めてデプロイ（動作に必須）
git push alexa main:master

# デプロイ完了まで2-3分待機
```

#### 方法C: ASK CLI（従来の方法）
```bash
# ASK CLIのインストール（初回のみ）
npm install -g ask-cli

# 認証設定（初回のみ）
ask configure

# スキルの初期化（初回のみ）
ask init --hosted-skill-id amzn1.ask.skill.xxxxxxxxxxxxx

# デプロイ（コード変更後）
ask deploy

# Lambda関数のみデプロイ
ask deploy --target lambda

# スキルマニフェストのみデプロイ
ask deploy --target skill-metadata

# インタラクションモデルのみデプロイ
ask deploy --target model
```

#### 方法B: Alexa開発者コンソール
```bash
# Alexa開発者コンソールから直接デプロイ
1. コードエディタで変更を行う
2. 「保存」ボタンをクリック
3. 「デプロイ」ボタンをクリック
```

#### 方法C: AWS CLI使用（カスタムLambda環境）
```bash
# 全ファイルを含むZipファイル作成
cd lambda
zip -r lambda-function.zip *.py requirements.txt .env_sample

# Lambda関数を更新
aws lambda update-function-code \
    --function-name AlexaGptSkill \
    --zip-file fileb://lambda-function.zip \
    --region us-west-2

# 依存関係の更新が必要な場合はLayerも更新
pip install -r requirements.txt -t python/
zip -r layer.zip python/
aws lambda publish-layer-version \
    --layer-name alexa-gpt-dependencies \
    --zip-file fileb://layer.zip
```

### 3. スキルの起動
- 日本語: 「アレクサ、ぴこを開いて」
- 英語: "Alexa, open pico assistant"

## 🧪 テストシナリオ

### 基本動作
```
「アレクサ、ぴこを開いて」
→ "ぴこだよ。なんでも聞いてみて！"

「AIについて教えて」
→ GPT-5の応答（50-100字程度、RAGコンテキスト付き）

「もっと詳しく」
→ 詳細な説明が返る
```

### Notion統合テスト
```
「Notionで React Hooks を探して」
→ "Notionの上位3件だよ。1件目、React Hooks入門..."

「2件目の本文を読んで」
→ "『React Hooksパターン』の要点だよ。useStateは..."

「最初のやつを読んで」
→ "『React Hooks入門』の要点だよ..."
```

### S3永続化テスト
```
「テストして」（TestIntent）
→ "S3保存 OK。通し番号は 1 回目だよ。"

「テストして」（再度実行）
→ "S3保存 OK。通し番号は 2 回目だよ。"
```

### タイムアウト処理
```
長い処理が必要な質問
→ "ごめん、いまはうまく答えを取れなかった。『続けて』で試せるよ。"

「続けて」
→ 再処理して応答（pending_promptから継続）
```

## 📊 設定値の詳細

| 設定項目 | デフォルト値 | 推奨値 | 説明 |
|---------|-------------|--------|------|
| HARD_DEADLINE_SEC | 4.8秒 | **7.0秒** | Lambda処理の最大時間 |
| HTTP_TIMEOUT_SEC | 3.0秒 | **6.0秒** | API呼び出しのタイムアウト |
| Lambda Timeout | 8秒 | **15秒** | Lambda関数全体のタイムアウト（Alexaコンソールで設定） |
| MAX_HISTORY_TURNS | 6 | 6 | 会話履歴の保持数（6往復=12メッセージ） |
| CONVERSATION_RETENTION_DAYS | 14日 | 14日 | S3会話履歴の保持期間 |
| NOTION_SEARCH_LIMIT | 3 | 3 | Notion検索結果の最大件数 |
| NOTION_BLOCKS_PAGE_SZ | 20 | 20 | Notionページから取得するブロック数 |
| NOTION_SNIPPET_CHARS | 300 | 300 | Notionページから抽出する文字数 |
| RAG最大件数 | 40 | 40 | S3に保存するRAGスニペットの最大数 |
| RAG取得件数 | 5 | 5 | GPTに提供するRAGスニペット数 |
| SSML最大長 | 7000文字 | 7000文字 | Alexa制限（8000）に対して余裕を持たせた値 |

### ⚠️ タイムアウト設定の重要な注意

**問題**: 現在のデフォルト設定（`HTTP_TIMEOUT_SEC=3.0`, `HARD_DEADLINE_SEC=4.8`）では、会話履歴が増えると2回目以降の質問でタイムアウトする場合があります。

**原因**:
- 1回目の質問: 履歴なし → 3.8秒で完了 ✅
- 2回目の質問: 履歴あり（16 messages） → 8秒でタイムアウト ❌

**解決方法**:
1. **Alexaコンソールで`.env`を編集**（APIキーが含まれるためGitHubにはコミット不可）:
   ```bash
   HTTP_TIMEOUT_SEC=6.0      # 3.0 → 6.0
   HARD_DEADLINE_SEC=7.0     # 4.8 → 7.0
   ```

2. **Lambda関数のタイムアウトも延長**:
   - Alexaコンソール → Code タブ → Lambda Settings
   - Timeout: `8秒` → `15秒` に変更

## 📁 ファイル構成

```
alexa-genai/
├── .ask/                       # ASK CLI設定
│   └── ask-states.json         # スキルID等の状態管理
├── lambda/                     # Lambda関数のソースコード
│   ├── lambda_function.py      # Alexaリクエストルーティング
│   ├── convo_core.py           # OpenAI GPT-5会話制御
│   ├── notion_utils.py         # Notion API統合
│   ├── claude_notion_utils.py  # Claude API統合（内容整理機能）
│   ├── rag_store_s3.py         # S3ベースRAG永続化・会話履歴
│   ├── config.py               # 階層的設定管理
│   ├── utils.py                # OpenAIユーティリティ
│   ├── requirements.txt        # Python依存関係
│   ├── .env_sample             # 環境変数サンプル（Git管理対象）
│   └── .env                    # 環境変数（gitignore対象）
├── skill-package/              # Alexaスキル設定
│   ├── skill.json              # スキルマニフェスト
│   ├── assets/                 # アイコン画像
│   │   └── images/
│   │       ├── en-US_*.png
│   │       └── ja-JP_*.png
│   └── interactionModels/
│       └── custom/
│           ├── ja-JP.json      # 日本語インタラクションモデル
│           └── en-US.json      # 英語インタラクションモデル
├── ask-resources.json          # ASK CLIリソース定義
├── .gitignore                  # Git除外設定
└── README.md                   # このファイル
```

### モジュール詳細

#### lambda_function.py
Alexaリクエストのルーティングと各種インテントハンドラーの管理
- **LaunchRequestHandler**: スキル起動時の挨拶（会話履歴を自動ロード）
- **GenericQueryIntentsHandler**: 11種類の質問インテント統合処理
- **NotionSearchIntentHandler**: Notion検索と結果キャッシュ
- **NotionReadIntentHandler**: キャッシュから選択してNotion本文取得
- **NotionCreatePageIntentHandler**: Notionページ作成（Claude整理オプション）
- **NotionAddToDatabaseIntentHandler**: Notionデータベースエントリ追加
- **HistoryReferenceIntentHandler**: 明確な履歴参照（リスト/まとめキーワード検出）
- **SessionStartQueryIntentHandler**: 曖昧な質問の文脈判定
- **AcknowledgmentIntentHandler**: 感謝表現への応答
- **RefineIntentHandler**: 条件追加による絞り込み応答
- **ContinuationIntentHandler**: 未完了プロンプトの継続処理
- **TestIntentHandler**: S3接続とデータ永続化の動作確認
- **SessionEndedRequestHandler**: セッション終了時に会話履歴を保存

#### convo_core.py
OpenAI GPT-5統合と会話制御の中核モジュール
- 「ぴこ」キャラクター設定のシステムプロンプト管理
- SSML安全化処理（制御文字・URL・絵文字の除去と変換）
- セッションベース会話履歴管理（最大6ターン保持）
- RAGコンテキスト付きOpenAI API呼び出し
- **S3会話履歴の自動保存・ロード**（NEW）:
  - `save_history_to_s3()`: 3回以上のやり取りで自動保存
  - `load_history_from_s3()`: セッション開始時に自動ロード（2週間以内）

#### notion_utils.py
Notion APIとの統合インターフェース
- v1/search APIでのページ検索（最大3件）
- ページプロパティからタイトル抽出
- blocks/{id}/children APIでの本文取得（300文字要約）
- **ページ作成・書き込み機能**（NEW）:
  - `notion_create_page()`: 指定親ページ配下に新規ページ作成
  - `notion_add_to_database()`: データベースエントリ追加
- HTTPタイムアウトとエラーハンドリング

#### claude_notion_utils.py（NEW）
Claude API統合による内容整理機能
- **`parse_claude_instruction()`**: 「整理して」等の指示検出
- **`should_use_claude()`**: Claude処理の判断ロジック（長文・指示あり時）
- **`organize_with_claude()`**: Claudeによる内容整理とタイトル生成
- Version 3.8 WITH_OPTIONS: タイムアウト保証機能

#### rag_store_s3.py
S3を使用したユーザー別データ永続化層
- ユーザーIDベースのKVストア実装
- RAGスニペット管理（最大40件、FIFO）
- Notion検索結果の一時キャッシュ
- タイムスタンプ付き履歴と最新5件取得
- **会話履歴の永続化機能**（NEW）:
  - `save_conversation_history()`: 3回以上のやり取りで自動保存
  - `load_conversation_history()`: 2週間以内の履歴をロード
  - `cleanup_old_conversations()`: 古い履歴の自動削除

#### config.py
アプリケーション設定の一元管理
- 3層階層設定（os.environ > .env > defaults）
- 必須APIキーの存在チェックと警告
- タイムアウトとリトライ設定の管理

## ⚠️ 注意事項

### セキュリティ

#### APIキー管理
- **開発環境**: `.env`ファイルで管理（`.gitignore`で除外）
- **本番環境**: AWS Lambda環境変数またはSecrets Manager推奨
- **Alexa Hosted**: 開発者コンソールの環境変数機能を使用

#### 🔒 シークレット保護機能（重要）

このプロジェクトには、APIキーを誤ってGitHubにpushするのを防ぐ機能が組み込まれています：

1. **Git pre-commitフック** (`.git/hooks/pre-commit`)
   - `.env`ファイルがステージングされていると自動的にコミットをブロック
   - APIキーのパターンを検出して警告

2. **デプロイスクリプト** (`deploy.sh`)
   - GitHub（.env除外）とAlexa Console（.env含む）を自動的に振り分け
   - 安全なデプロイフローを提供

3. **`.gitignore`設定**
   - `lambda/.env` - 常にgit追跡から除外
   - `lambda/.env.sample` - テンプレートとしてGitHubに含める

**重要**:
- ✅ GitHubには`.env.sample`のみ（APIキー無し）
- ✅ Alexa Consoleには実際の`.env`（APIキー含む）
- ❌ GitHubに実際の`.env`は絶対に含めない

### パフォーマンス
- **タイムアウト設計**: Lambda 8秒制限に対して3.2秒の余裕
- **API呼び出し**: 2秒でタイムアウトして確実に応答
- **履歴制限**: 6往復分のみ保持してトークン数を制御
- **RAG最適化**: 最新5件のスニペットのみGPTに提供

### データ永続性
- **S3ベース**: Alexa Hosted標準のS3バケットを使用
- **ユーザー分離**: user_idベースでデータを分離
- **容量制限**: RAGスニペット最大40件で自動ローテーション

### 現在の制限事項
- Notion APIのレート制限（3リクエスト/秒）
- S3アクセスにはIAMロールが必要
- エラー時のリトライは手動（「続けて」と言う必要あり）
- 画像やファイルの内容は取得不可

#### 5. CloudWatchログが見れない
Lambda関数のロググループを確認:
- ロググループ名: `/aws/lambda/AlexaGptSkill`
- リージョン: xx-xxxx

## 📈 パフォーマンス指標

| 指標 | 目標値 | 説明 |
|------|--------|------|
| 平均応答時間 | < 3秒 | OpenAI API呼び出し時間 |
| タイムアウト率 | < 10% | 3秒を超える応答の割合 |
| Lambda実行時間 | < 6秒 | 8秒制限に対して余裕を確保 |
| エラー率 | < 5% | API呼び出しの失敗率 |

## 📝 最新の変更履歴

### 2025-10-13
- **リスト/まとめキーワード検出機能追加** (commit: `82c1cd4`)
  - 「前回の一覧を出して」で箇条書きの会話リストを返す
  - キーワード: 「一覧」「リスト」「まとめ」「全部」「すべて」

- **助詞削除処理の実装** (commit: `0415b3a`)
  - NLUモデルで助詞なしパターンを許可
  - Lambda側で先頭助詞を自動削除（「の」「は」「を」等）

- **履歴関連インテントの認識修正** (commit: `5a053da`)
  - ContinuationIntentから「前 {query}」「過去 {query}」を削除
  - HistoryReferenceIntentに明示的なパターン追加

- **自動履歴サマリーの削除** (commit: `cb63069`)
  - スキル起動時の「前回は〇〇について話したね」を削除
  - シンプルな挨拶のみに変更

### 既知の問題
- **タイムアウト設定が短い**: デフォルト設定では会話履歴が増えると2回目以降の質問でタイムアウトする
  - 解決方法: Alexaコンソールで`.env`の`HTTP_TIMEOUT_SEC=6.0`, `HARD_DEADLINE_SEC=7.0`に変更
  - Lambda Timeout: 15秒推奨

### 今後の改善予定
- [ ] タイムアウト設定のデフォルト値を延長
- [ ] Claude整理機能の精度向上
- [ ] エラーハンドリングの強化
- [ ] 会話履歴の検索機能
