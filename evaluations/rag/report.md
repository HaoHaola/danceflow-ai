# Dance Knowledge RAG 實驗紀錄

## 2026-11-21 — Synthetic corpus 匯入與驗證

- **狀態** 已執行。兩份樣本只用來驗證資料流程，明確排除於正式 RAG 品質評估。
- **輸入** `corpus/manifest.json` 記錄原始檔路徑、SHA-256、來源、作者、語言、字幕類型、使用條件與快照版本。兩份自製快照的版本均為 `1`。STEEZY 和 Dance With Ceech 仍是候選來源，尚未確認個別 URL 或取得資料。
- **決策** 用本機 Markdown 與 WebVTT 快照驗證兩種輸入結構，使用 Python 標準函式庫。日後若實際字幕軌需要更完整的格式支援，再依樣本決定是否引入 parser。
- **清理版本** `1`。原始檔先以位元組驗證 SHA-256，再讀取 UTF-8。清理會移除 BOM、統一換行、移除行尾空格與 tab，並以空行分隔區塊。文章支援一般段落、清單原文與 ATX 標題階層。輸出保留措辭和自 1 起算的原始行範圍，範圍包含首尾。
- **輸出** 每份文件各一個 UTF-8 JSON，包含 metadata、清理版本、區塊或 cue。輸出無執行時間，檔案自身的 SHA-256 與筆數列在 stdout 摘要。相同輸入與清理版本重跑時，輸出與摘要一致。

### WebVTT v1 支援範圍

支援不帶附加文字的 `WEBVTT` 標頭、標頭後的空行，以及空行分隔的 cues。Cue 可有一行由 ASCII 字母、數字、底線或連字號組成的來源 ID。時間接受 `MM:SS.mmm` 與 `HH:MM:SS.mmm`，輸出為整數毫秒。開始時間依序非遞減，結束須晚於開始；不同 cues 可以重疊。文字可有多行，保留重複字幕、數拍、`[Music]` 等提示。

附加標頭內容、`NOTE`、`STYLE`、`REGION`、cue 位置等 timing settings、HTML 或 WebVTT cue markup、文字實體及內嵌時間戳均超出這一版範圍。遇到不支援的語法或無效時間區間，程式回報檔名和行號，並以非零狀態結束。自動去重留作獨立實驗。

### 實際驗證

從 repository 根目錄執行：

```sh
out="$(mktemp -d)"
backend/.venv/bin/python evaluations/rag/prepare_corpus.py \
  --manifest evaluations/rag/corpus/manifest.json --output-dir "$out"
```

| Clean JSON | 筆數 | SHA-256 |
| --- | ---: | --- |
| `synthetic-groove.json` | 5 | `bf8121332259063cd329fbfd7a74787fa977131f49b5e993dd6f3fe92ba88b41` |
| `synthetic-counts.json` | 3 | `e20a70d0f8a3ec27536dd23c2c5effb1350bc7da81a018ef6fbbf9dfa60c678a` |

從 `backend/` 使用 Python 3.13.3 執行：

| 指令 | 觀察結果 |
| --- | --- |
| `.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_rag_preparation.py` | 13 passed，涵蓋輸出重現性、原始檔不變、回溯位置、重複 cue、邊界時間及錯誤診斷 |
| `.venv/bin/python -B -m pytest -p no:cacheprovider` | 77 passed，5 個需啟用的 MySQL 整合測試按預設跳過 |
| `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql' --collect-only` | 沿用現有 CI 的 marker 篩選，共收集 77 個案例，包含 13 個新案例 |
| `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'` | 77 passed，5 deselected |

以上 pytest 各出現一則既有 Starlette TestClient 棄用警告。根目錄 `git diff --check` 無 whitespace 診斷。

### 人工核對

- 使用者已人工核對 `synthetic-groove.json`，確認文字、標題階層、清單與 `raw_lines` 均與原始 Markdown 一致。
- `synthetic-counts.json` 的文字、`raw_lines` 與 cue 起訖時間仍待人工確認。目前已有自動測試結果。

### 未執行

- 真實來源匯入、字幕自動去重及 chunking 比較均未執行。
- Dense baseline、檢索品質、延遲與任何正式 RAG 評估均未執行。

## 2026-11-21 — 第一批真實資料匯入規劃

已查核公開來源頁與平台條款。三筆皆為候選，授權與實際快照版本待確認。以下相容性來自閱讀清理版本 `1` 的程式，真實輸入的驗證尚未執行。

| 候選來源 | 教學主題與選取理由 | 取得方式與格式相容性 |
| --- | --- | --- |
| [The Ultimate Beginner Dance Guide](https://www.steezy.co/posts/how-to-be-a-good-dancer) · STEEZY，Charise Roberts | 音樂、基本 groove 與 freestyle 入門。編號清單和分節可驗證標題階層與清單原文保留。 | 經授權後向 STEEZY 取得文本，或依授權從公開頁手動整理正文為 UTF-8 Markdown。現有 parser 支援 ATX 標題、段落與清單文字，網頁 HTML 須先轉換。 |
| [How To Execute Movement For Beginner Dancers](https://www.steezy.co/posts/how-to-execute-movement) · STEEZY，Jessie Ma | Hitting、動作速度與質感。分節搭配練習要點，可驗證技術術語與項目清單的保留。 | 同樣經授權後取得 Markdown 快照，只整理正文，將導覽、促銷和嵌入媒體排除在快照正文之外。現有 parser 可處理整理後的 Markdown。 |
| [Dance Tutorial Basics: Hip Hop Bounce](https://www.youtube.com/watch?v=Aj34T435FAg) · Nustudios 上傳，影片說明標記 Dance With Ceech | 從 bounce、重心轉移練到手腳配合與八拍。影片章節可協助定位抽查區段。 | 先在播放器確認英文 CC 或 Show transcript、字幕語言與人工或自動類型，目前未確認。優先向權利人取得已授權且含起訖時間的 WebVTT。現有 parser 接受基本 WebVTT cues，含定位設定、markup 或內嵌時間戳的輸入會報錯。僅有畫面上的起始時間時，仍須取得 cue 結束時間。 |

- **文章使用條件** 兩篇共用 STEEZY 服務條款。條款將一般使用授權限於服務本身。匯入前取得涵蓋專案儲存與處理的事前書面許可，另記錄 Git 或公開展示的許可範圍。 [STEEZY Terms of Service](https://www.steezy.co/terms)
- **字幕使用條件** Show transcript 可用於平台內查看。匯入前確認字幕權利人允許專案儲存與處理，並確認取得方式符合平台條款。官方 `captions.download` 支援要求 VTT 格式，需有影片編輯權限，可由有權限的上傳者操作。 [YouTube 台灣服務條款](https://tw.youtube.com/t/terms) · [Show transcript](https://support.google.com/youtube/answer/15930243) · [Captions download](https://developers.google.com/youtube/data/reference/rest/v3/captions/download)
- **CLI 限制** `prepare_corpus.py` 目前要求 `synthetic: true` 和 `eligible_for_rag_quality_evaluation: false`。三筆真實資料都會被現有 CLI 拒絕，即使格式符合個別 parser。待另行核准後再調整 manifest 驗證，保留真實標記 `synthetic: false`，第一批的品質評估資格先設為 `false`。

### 最小匯入計畫

1. 逐筆記錄來源 URL、作者或頻道、使用範圍與授權證據。先確認影片字幕軌是否存在及其語言、類型。授權不明、字幕不可取得或格式不相容的項目先保留候選狀態。
2. 下一輪取得授權後，建立兩份 UTF-8 Markdown 與一份含起訖時間的 WebVTT 快照，使用獨立 manifest 記錄取得日期、快照版本、路徑、SHA-256 與字幕類型。若字幕需要格式整理，保留所取得的原檔與轉換紀錄。文章的 `raw_lines` 對應本機 Markdown 快照。
3. 待核准 CLI 支援真實 manifest 後，清理到暫存目錄。確認每筆非空、重跑 SHA-256 一致，抽查文章標題、清單及原始行範圍，並按影片章節抽查字幕文字與起訖時間。首批驗收止於 3 份可追溯的 clean JSON。

本輪只記錄選源與相容性，未下載全文或字幕檔，真實匯入與正式品質評估未執行。

## Week 2 — 真實 manifest 支援與來源取得結果

### 來源取得

| 來源 | 實際查核與結果 |
| --- | --- |
| [The Ultimate Beginner Dance Guide](https://www.steezy.co/posts/how-to-be-a-good-dancer) · Charise Roberts | 公開頁能查到英文正文、分節與清單。[STEEZY 條款](https://www.steezy.co/terms) 明確限制站外專案重製與儲存。未建立快照。 |
| [How To Execute Movement For Beginner Dancers](https://www.steezy.co/posts/how-to-execute-movement) · Jessie Ma | 公開頁能查到英文正文與練習要點。適用相同條款，未建立快照。 |
| [Dance Tutorial Basics: Hip Hop Bounce](https://www.youtube.com/watch?v=Aj34T435FAg) · Nustudios | 影片標題及說明可查。尚未確認字幕語言代碼、人工或自動類型、是否翻譯。[YouTube 台灣條款](https://tw.youtube.com/t/terms) 限制未經許可的自動存取及下載，本機也沒有 `yt-dlp`。未執行 `yt-dlp --list-subs` 或 `youtube-transcript-api`，未取得字幕、影片或音訊。可向上傳者索取原語言人工 VTT，其次為原語言自動 VTT，並確認可供本專案使用的範圍。 |
| [Posture, alignment and balance](https://www.open.edu/openlearn/education-development/dance-skills/content-section-2) 與 [Dance combinations](https://www.open.edu/openlearn/education-development/dance-skills/content-section-3) · OpenLearn / The Open University | 替代教材涵蓋對位、平衡及舞步組合。[課程致謝與授權](https://www.open.edu/openlearn/mod/oucontent/view.php?id=3140&printable=1) 標示課程自有文字為 CC BY-NC-SA 4.0，另列第三方材料。可用於本地非商業流程開發，需保留署名、授權與修改紀錄，分享衍生內容時遵守相同授權。以 curl 8.7.1 分別請求公開 HTML，初次 sandbox 環境發生 DNS 解析錯誤，授權重試後兩個 URL 均回傳 HTTP 403（curl exit 56）。未取得可雜湊的原始快照。 |

實際取得並匯入 **0 篇文章、0 支影片字幕**。沒有來源／快照版本、下載日期或雜湊可記錄。無實際字幕格式可供確認，WebVTT parser 維持 v1 支援範圍。

### 已實作的資料契約

- 第三方原始檔、衍生 Markdown／VTT、manifest、clean JSON 放在 Git 忽略的 `evaluations/rag/local/`。沿用既有欄位，真實來源另填 `acquisition_tool`（名稱與版本）。未知的來源資訊用 `unknown` 明記，`raw_sha256` 必須為文件實際雜湊。
- 網頁擷取與 Markdown 清理分兩步。取得可用的原始 HTML 後，保存於 `raw/` 並填 `original_path`、`original_sha256`。從正文標題起取到章節正文最後一段或清單，排除導覽、站點頁尾與第三方附件，將標題、段落、清單和原文轉成 UTF-8 Markdown，填寫 `extraction_method` 與 `extraction_boundary`。OpenLearn 可用章節 H1 至上一頁／下一頁導覽前作為邊界。第二步由 reader 驗證 HTML 與 Markdown 雜湊後，從 Markdown 產生可回溯至該快照的 `raw_lines`。HTML 到 Markdown 的保真度需由來源抽查驗證。
- 真實字幕記錄 `caption_type` 與 `caption_is_translation`。基本 VTT 可直接作為 reader 輸入。未來若以其他格式取得或需要轉換，保留原始快照與 SHA-256，記錄轉換方法及原始時間資訊。現有 reader 保留 cue 行號、起訖時間、重複文字與節拍提示。
- `validation_status` 由本次執行產生。檔案、metadata、時間或非空檢查失敗時，CLI 以非零退出，摘要與 clean JSON 不產出。可解析但文字與正規化來源對不起來時標記 `needs_review`。成功摘要包含輸入與輸出文字行數、行尾空白及 BOM／換行正規化紀錄。清理規則仍為 `1`，輸出 JSON 的 metadata 已擴充。
- `review_status` 預設 `pending`，`review_method` 預設空值。已有人工結果時可於 manifest 記錄 `reviewed`、`manual_full` 或 `manual_sample` 和輸出的 `review_fingerprint`。原始／reader 輸入雜湊、來源版本、取得／擷取方式或清理版本變化時，現有審核結果會回到待核對。首批真實資料的 `eligible_for_rag_quality_evaluation` 維持 `false`，synthetic fixture 亦排除於正式評估。

### 實測與抽查

- 從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_rag_preparation.py`，**18 passed**。`.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'`，**82 passed、5 deselected**。各有一則既有 Starlette TestClient 棄用警告。真實 manifest 的測試使用自製位元組，CI 無須外部網站。
- 使用本節前述 `prepare_corpus.py` 指令輸出至兩個暫存目錄，`cmp` 確認各份 clean JSON 與摘要逐位元一致，執行前後原始檔 SHA-256 一致。`git check-ignore` 確認本機原始及衍生輸出路徑都被忽略。
- 真實來源對照待取得後執行。下表為自製樣本的抽查位置。字幕仍待人工確認。

| 位置 | 原始快照 | Clean JSON |
| --- | --- | --- |
| 文章段落 | 第 5 行 `Shift your weight slowly on counts 1 and 3.` | `block-3` 相同文字，`raw_lines: [5, 5]` |
| 字幕開頭 | 第 3–6 行，00:00.000–00:02.000，`[Music]` 與 `Count 5, 6, 7, 8.` | `cue-1`，0–2000 ms，兩行文字保留 |
| 字幕中段 | 第 8–9 行，00:01.500–00:03.000，`Count 5, 6, 7, 8.` | `cue-2`，1500–3000 ms，相同文字 |
| 字幕結尾 | 第 11–12 行，00:03.000–00:04.000，`Count 5, 6, 7, 8.` | `cue-3`，3000–4000 ms，重複文字保留 |

真實來源匯入、HTML 擷取驗證、真實字幕抽查、正式評估指標與 RAG 品質結果均未執行。

## 2026-11-21 — STEEZY 與 YouTube 第一批本機匯入

本輪依更新後的範圍完成 **3/3** 筆取得與本機匯入，OpenLearn 暫緩。以下路徑相對於 Git 忽略的 `evaluations/rag/local/`。三筆資料的授權均未確認，內容審核均為 `pending`，正式 RAG 評估資格均為 `false`。

| 來源 | 實際取得 | 快照與輸出 |
| --- | --- | --- |
| [The Ultimate Beginner Dance Guide](https://www.steezy.co/posts/how-to-be-a-good-dancer) · Charise Roberts | 一般 HTTPS GET 回傳 200，無登入或付費頁。 | `raw/steezy-how-to-be-a-good-dancer.html`、同名 `.md`、`clean/steezy-how-to-be-a-good-dancer.json`，100 blocks |
| [How To Execute Movement For Beginner Dancers](https://www.steezy.co/posts/how-to-execute-movement) · Jessie Ma | 一般 HTTPS GET 回傳 200，無登入或付費頁。 | `raw/steezy-how-to-execute-movement.html`、同名 `.md`、`clean/steezy-how-to-execute-movement.json`，27 blocks |
| [Dance Tutorial Basics: Hip Hop Bounce](https://www.youtube.com/watch?v=Aj34T435FAg) · Nustudios | `yt-dlp --list-subs` 列出自動字幕，人工字幕欄回報 `has no subtitles`。指定 `en-orig` 取得原語言英文（VTT `Language: en`），自動字幕，非翻譯。 | `raw/youtube-Aj34T435FAg.en-orig.vtt`、`clean/youtube-hip-hop-bounce.json`，339 cues |

- **工具與條件** 2026-11-21 以 curl 8.7.1 取得 HTML。依 `--skip-download --write-auto-subs --sub-langs '^en-orig$' --sub-format vtt` 取得 VTT。取得環境為 `local/.venv/`，安裝 yt-dlp 2026.10.26 與 Beautiful Soup 4.15.0。字幕查詢及下載都有 JavaScript runtime 警告，VTT 寫入另有無 impersonation target 的警告，查詢與寫入仍都以 exit 0 結束。原始輸出保存在 `acquisition/youtube-list-subs.log` 與 `acquisition/youtube-download.log`。本機僅有 VTT，沒有下載影片或音訊，未使用 youtube-transcript-api。
- **使用條件** STEEZY 條款限制服務外的重製與儲存，YouTube 台灣條款限制自動存取、下載與再利用。技術取得結果已記錄，專案專用許可未知，全文、衍生資料及取得紀錄僅留本機。 [STEEZY 條款](https://www.steezy.co/terms) · [YouTube 台灣條款](https://tw.youtube.com/t/terms)
- **正文擷取** 本機 `prepare_manifest.py` v1 使用 Beautiful Soup 的 `html.parser`，取 `h1.post-header` 與 `div.rich-text.w-richtext`。輸出保持 HTML 標題層級、分段、列表順序及正文文字，統一 HTML 空白，將連結及行內樣式保留為可見文字。省略無文字的媒體 figure、空元素與正文邊界外的版面。擷取時逐行比對去掉 Markdown 結構標記後的文字與 HTML 節點文字。既有 reader 只執行後段 Markdown 清理。
- **VTT 規則** 清理版本 2 僅用於這種帶 `Kind: captions` 與 `Language: en` 標頭的樣本。輸出保留標頭、cue 定位設定、行號、起訖時間，以及 `<時間戳><c>…</c>` 和 `&amp;` 原文。空白字幕行清為空字串並保留行位置，兩個純空白 cues 亦保留時間範圍。整份字幕仍需有非空文字，遇到未支援語法或不合法時間會報錯。Markdown 與基本 VTT 仍走版本 1。
- **雜湊與驗收** `manifest.json` 保存來源、取得日期、快照版本與 SHA-256，`acquisition/before.sha256` 和 `acquisition/validation-summary.json` 保存原始及輸出驗證結果。重跑擷取與清理後，原始 HTML、Markdown、VTT、manifest 的雜湊均相同，兩輪 clean JSON 與摘要亦逐位元相同。自動驗證三筆皆為 `passed`，文字行數清理前後依序為 115、46、678。

| 來源對照 | Clean JSON |
| --- | --- |
| Beginner Guide 正文第一個有序清單由「Get inspired」開始，Markdown 第 7–22 行 | `block-4`，`raw_lines: [7, 22]`，保留 16 個清單項目 |
| Execute Movement 文章的 Hitting 小節，Markdown 第 5 行 | `block-3`，`raw_lines: [5, 5]`，同一小節標題 |
| VTT 第 5–7 行，00:00:00.880–00:00:23.529，含 `[Music]` 與定位設定 | `cue-1`，880–23529 ms，`raw_lines: [5, 7]`，保留音樂提示及 `cue_settings` |

從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_rag_preparation.py` 得 **22 passed**，執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'` 得 **86 passed、5 deselected**。兩次各有一則既有 Starlette TestClient 棄用警告。MySQL 測試與正式 RAG 品質評估未執行。

## 2026-11-21 — 字幕純文字、滾動去重與連續 transcript

- **輸入** 沿用 `local/raw/youtube-Aj34T435FAg.en-orig.vtt`，SHA-256 為 `70ed2782897d18b6f45ca216fce1246605133be1c7f2fb40c275a21075334c9a`，使用既有 manifest，無重新下載。保留舊版 `local/clean/`，本輪輸出為 `local/transcript-v1/youtube-hip-hop-bounce.json`，SHA-256 為 `6498b54eb1e3a2562b75e54c97aff3a3988ae2f7252bb7621e9caa060effd2aa`。
- **純文字** 保留 cue 的 `text`、兩種 ID、起訖時間、定位設定與 `raw_lines`。`plain_text` 移除已支援的 `<時間戳><c>…</c>` 標記，解碼有分號的已識別 HTML entities，將空白折成單一空格。未知顯示標記或 entity 會回報檔案與行號。純空白 cue 仍在來源記錄中，合併時不產生文字，並中斷相鄰重疊比對。
- **去重** 只比對時間相接或重疊的相鄰 cues，尋找前一 cue 尾端與下一 cue 開頭的相同整行。有相同的詞級時間標記，或已具詞級時間的同一行穿過相接且至多 10 ms 的過渡 cue，才移除副本。規則保留不同詞級時間的重複文字。只有部分詞重疊，或整行重疊但時間證據不足時，保留文字並列入 `doubts`。每次移除在 `removals` 記錄前一 cue、移除來源、保留來源、文字範圍與理由。
- **合併與回溯** 以單一空格串接保留下來的文字。沒有補標點或推斷教學邊界。獨立的 `[Music]` 類提示保留且標為 `hint`。每段 `char_range` 對應合併文字，每筆來源的 `plain_range` 對應該 cue 的 `plain_text`。兩者都是 Unicode code point、從 0 起算的半開區間 `[start, end)`。段間空格沒有來源範圍。段的時間覆蓋所有來源 cues 的最早開始至最晚結束，未推測詞級起訖。來源 cue ID 可再定位 `records` 的 VTT 行號。
- **決策與限制** 採整行比對，因本批自動字幕的過渡主要是整行搬移。若僅用文字後綴與前綴消除部分詞，可能刪掉老師實際重複數拍。全文件去重也會混淆不同時間的同一句練習。10 ms 是從本快照觀察到的格式特徵，遇到未見過的轉場或字幕切行方式時，仍可能留下副本。獨立提示的標記依方括號整行辨識。
- **版本與審核** `transcript.version=1` 已納入字幕審核指紋。既有文章的版本及審核指紋維持原樣。真實字幕已通過格式及來源驗證，人工審核維持 `pending`，正式評估資格仍為 `false`。

| 處理統計 | 實測 |
| --- | ---: |
| 原始 cues（含 2 個空白 cues） | 339 |
| 去重前純文字字元（非空 cues 以空格串接） | 18,177 |
| 合併後字元 | 6,145 |
| 移除的字元差（含分隔空格） | 12,032 |
| 移除的整行副本 | 326 |
| 保留並標記的疑點 | 8 |

326 次移除分別為 163 次進入短過渡，以及 163 次由短過渡延續到下一 cue。8 處疑點皆為整行相同但時間證據不足。這些數量只描述此規則的輸出，去重品質仍需依原始字幕與影片抽查。

- **移除範例** `cue-3` 的末行帶詞級時間，`cue-4` 是 27380–27390 ms 的短過渡，`cue-5` 的首行又包含同一句。合併文字留一份，來源指向三個 cues，`removals` 分別記錄 `cue-4` 與 `cue-5`。
- **保留範例** `cue-13` 的「left right right then left right left」在兩個 `right` 上有各自的詞級時間，兩個詞都保留。合併字元區間為 `[213, 250)`。
- **疑點範例** 開頭 `cue-1` 至 `cue-3` 都有 `[Music]`，缺少可證明同一個提示的詞級時間，因此保留三個 `hint` 並記兩個相鄰疑點。

從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_rag_preparation.py` 為 **25 passed**，執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'` 為 **89 passed、5 deselected**。各有一則既有 Starlette TestClient 棄用警告。以相同 manifest 跑兩次 CLI，`diff -qr` 確認輸出 JSON 和摘要一致，`shasum -a 256 -c local/acquisition/before.sha256`（從 repo 根目錄以完整路徑執行）確認輸入未變。逐一核對所有真實字幕 spans 的字元切片及 cue 時間，並比對原 cue 欄位與舊版一致、兩篇文章 JSON 逐位元一致。

Chunking、MySQL 測試和正式 RAG 品質評估未執行。人工確認可先看 `transcript.removals[0:2]` 及 `transcript.doubts[0:2]`，再依 `cue_id` 和 `raw_lines` 回看原始 VTT。

## 字幕去重版本 2 — 精確 10 ms 單行過渡

使用者對照影片確認 `cue-303`（525580–526260 ms）的末行 `atm` 與 `cue-304`（526260–526270 ms）是同一次發聲。這是單一案例的人工判定。字幕原文的 `1 atm` 含 ASR 錯字，維持原樣。

既有詞級時間規則優先。若既有規則未判定，且當前 cue 緊接來源順序的前一 cue、恰為 10 ms、唯一非空正規化文字行與前一 cue 最後一行完全相同，且當前行沒有詞級時間或獨立方括號提示，就沿用既有來源映射，只在合併文字移除當前副本。去重理由記為 `single_line_exact_10ms_transition`。這項判定來自本批字幕的顯示過渡特徵，等文字、較長時間或局部重疊仍需原有的時間證據。

| 指標 | v1 | v2 |
| --- | ---: | ---: |
| 原始 cues | 339 | 339 |
| 去重前純文字字元 | 18,177 | 18,177 |
| 合併字元 | 6,145 | 6,131 |
| 移除字元（含空格） | 12,032 | 12,046 |
| 移除整行副本 | 326 | 329 |
| 疑點 | 8 | 5 |

- 新規則移除 `cue-168`（278219–278229 ms，`okay`）、`cue-242`（390570–390580 ms，`good`）及 `cue-304`。前兩筆是規則判定，尚未經影片人工核對。疑點數是處理統計，去重正確率未評估。
- `cue-304` 的原始記錄仍存在，`removals` 指向保留的 `cue-303`。合併 `[5499, 5502)` 的 `atm` 可回溯到 `cue-303` 和 `cue-304`，共同覆蓋 525580–526270 ms。下一個 `cue-305` 也攜帶 `atm`，因時間證據不足保留在 `[5503, 5506)` 並標為疑點，可由 `cue-304` 的移除紀錄回查前一份來源。
- 沿用同一份已保存的 VTT 和 manifest，兩次輸出逐位元相同，原始快照雜湊與 cue 記錄一致。新輸出是 `local/transcript-v2/youtube-hip-hop-bounce.json`，SHA-256 為 `e206051dde032e86c986b3dd97c149250a3607a1818169641437c36f0d19022a`。規則版本納入字幕審核指紋，已確認和 v1 不同。字幕整體仍為 `pending`，正式評估資格為 `false`。

從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_rag_preparation.py` 為 **34 passed**，`.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'` 為 **98 passed、5 deselected**。各有一則既有 Starlette TestClient 棄用警告。正式 RAG 評估未執行。

## 字幕去重版本 3 — 延續已辨識的 10 ms 過渡

- 使用者確認 `cue-305` 的 `atm` 是 `cue-303` 經 `cue-304` 過渡後繼續顯示的副本，第二行才是新講解。v3 沿用原始快照與正規化。當前兩行 cue 必須緊接上一個已被 `single_line_exact_10ms_transition` 移除的 cue，首行完全相同且沒有新詞級時間，第二行須有詞級時間。只有首行可標記為 `single_line_carried_through_10ms_transition`。較長的鏈、時間間隔或首行新詞級時間不觸發本次規則。
- v2 的個案合併文字為 `… go 1 atm atm right leg …`，v3 為 `… go 1 atm right leg …`。`atm` 的合併字元範圍為 `[5489, 5492)`，來源包含 `cue-303`、`cue-304`、`cue-305`。第二行在 `[5493, 5520)`，僅指向 `cue-305`。原始 cue payload 和 ASR 文字保留。
- 真實重跑同時識別 `cue-169` 的 `okay` 與 `cue-243` 的 `good`，這兩筆仍待影片抽查。總移除整行 329 → 332，合併字元 6,131 → 6,117，疑點 5 → 2，兩筆剩餘疑點均為開頭的 `[Music]`。原始 339 cues、去重前 18,177 字元維持一致。統計只描述規則輸出。
- 輸出在 `local/transcript-v3/youtube-hip-hop-bounce.json`，SHA-256 為 `d8d7c5fb034c631b0dbfcbe0903946961eee5a83d977abde1d53d4f59d011cd0`。兩次輸出及摘要逐位元一致，原始檔與 manifest 雜湊一致，cue 記錄與 v2 一致。字幕審核指紋已隨版本更新，整份字幕仍為 `pending`。

從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_rag_preparation.py` 為 **37 passed**，`.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'` 為 **101 passed、5 deselected**。各有一則既有 Starlette TestClient 棄用警告。正式 RAG 評估未執行。

## Week 2 資料準備交付驗證

- 交付範圍涵蓋本機快照匯入、來源回溯與 transcript v3。Git 保留程式、離線測試、自製 fixtures 與文件。第三方快照、衍生全文、真實 manifest 及取得工具環境留在忽略的 `local/`；目前本機輸出為 `local/transcript-v3/`。
- ASR 措辭維持原樣，`cue-169`、`cue-243` 尚待影片抽查，真實字幕的整體人工審核為 `pending`。正式 RAG 評估未執行。
- GitHub Actions 的 `CI` 在目標為 `main` 的 PR 上執行，沒有路徑篩選。`API tests` 從 `backend/` 執行 `python -m pytest -m "not mysql"`，RAG tests 只使用版本庫內的自製 fixtures 和暫存目錄。沿用既有 workflow 與 MySQL job。
- 提交前在本機重跑 RAG suite 為 **37 passed**，非 MySQL suite 為 **101 passed、5 deselected**。兩者各有一則既有 Starlette TestClient 棄用警告。另從 `git archive cb827e3` 匯出的快照重跑相同非 MySQL 指令，仍為 **101 passed、5 deselected**，該快照無 `evaluations/rag/local/`。
- 遠端 [PR #3](https://github.com/HaoHaola/danceflow-ai/pull/3) 的實作提交 `cb827e32a3e1d44b7d6f1ccdfe401c9ae331624d` 觸發 [CI run 44914866078](https://github.com/HaoHaola/danceflow-ai/actions/runs/44914866078)，API tests 與 MySQL integration tests 均為 `success`。

## Week 2.1 — 第一批語料收集與清理

2026-11-22 完成 10 篇 STEEZY 文章、5 支 Ceech 教學影片的本機匯入。基準為 PR #3 合併提交 `9c6464c`。沿用 2026-11-21 保存的兩份 HTML 和一份 VTT，當日新增 8 份 HTML、4 份 VTT。下列雜湊前綴識別原始快照版本，完整 SHA-256 及清理輸入檔雜湊保存在本機 manifest。

### STEEZY 文章

| 公開來源 | 作者 | Clean blocks | 原始 HTML SHA-256 前綴 |
| --- | --- | ---: | --- |
| [The Ultimate Beginner Dance Guide](https://www.steezy.co/posts/how-to-be-a-good-dancer) | Charise Roberts | 93 | `7ec9e3db2e6c` |
| [How To Execute Movement For Beginner Dancers](https://www.steezy.co/posts/how-to-execute-movement) | Jessie Ma | 26 | `5866fc036fe0` |
| [Basics of Dance Musicality](https://www.steezy.co/posts/basics-dance-musicality) | Charise Roberts | 56 | `b243fd70c55b` |
| [How To Freestyle Dance](https://www.steezy.co/posts/how-to-freestyle-dance-2) | Charise Roberts | 60 | `d591f228079d` |
| [How To Learn Popping – The Ultimate Popping Training Guide](https://www.steezy.co/posts/how-to-learn-popping) | Charise Roberts | 144 | `18af92d0058f` |
| [How To Take A Dance Class](https://www.steezy.co/posts/how-to-take-a-dance-class-2) | Charise Roberts | 100 | `9ee7edc033ed` |
| [How To Train Your Foundation / Fundamentals](https://www.steezy.co/posts/how-to-train-your-foundation-fundamentals-2) | Charise Roberts | 63 | `0ea96c4fd82d` |
| [How To Train Your Musicality As A Dancer](https://www.steezy.co/posts/how-to-train-your-musicality-as-a-dancer) | Evan Zhou | 23 | `e34dd5913062` |
| [What Is House Dance?](https://www.steezy.co/posts/what-is-house-dance) | Charise Roberts | 132 | `f3efcac5414d` |
| [What Is Popping? (Popping Dance)](https://www.steezy.co/posts/what-is-popping-dance) | Charise Roberts | 99 | `fd1f15b33680` |

### Nustudios 上傳的 Ceech 教學

| 公開來源 | Cues | 合併字元 | 去除副本 | 保留疑點 | 原始 VTT SHA-256 前綴 |
| --- | ---: | ---: | ---: | ---: | --- |
| [Dance Tutorial Basics: Hip Hop Bounce](https://www.youtube.com/watch?v=Aj34T435FAg) | 339 | 6117 | 332 | 2 | `70ed2782897d` |
| [Dance Drills Basics - Arm Waves Inside Out](https://www.youtube.com/watch?v=Y1yURow9_4Q) | 533 | 9394 | 504 | 2 | `ffecd7b47c97` |
| [Learn Hip-Hop Dance for Beginners and Intermediate Dancers \| Step-by-Step Tutorial](https://www.youtube.com/watch?v=okd4X8fVn80) | 353 | 6119 | 339 | 3 | `9b829243814e` |
| [Locking Fundamentals - The Lock (in 4k)](https://www.youtube.com/watch?v=U_x-AxjcfNE) | 299 | 4310 | 198 | 20 | `3764799de324` |
| [Hip-Hop Dance Tutorial: Learn Locking, Running Man and Skeeter Rabbit in Less Than 10 Minutes](https://www.youtube.com/watch?v=-0AVDqDu2As) | 409 | 6397 | 373 | 1 | `dd37bb090cd7` |

- 五支影片使用 `yt-dlp 2026.10.26` 的原語言英文自動字幕 `en-orig`，格式 VTT。影片說明為授課者證據。Arm Waves Inside Out 與 Hip Hop Bounce 的說明使用 Dance With Ceech 署名，The Lock 自我介紹為 Ceech，另外兩支明列 Ceech 為授課者。
- 候選 [Shuffle aka Running Man](https://www.youtube.com/watch?v=7TQahj_DQ2I) 由 Margarita 教授，排除。替代項 [Locking, Running Man and Skeeter Rabbit](https://www.youtube.com/watch?v=-0AVDqDu2As) 保留 Running Man 主題，另有動作組合，與專講 The Lock 的來源用途不同。
- 舞風及程度依本文、標題或影片說明標記，例如 House 歷史的舞風為 `house`，程度為 `unknown`。所有來源的內容審核為 `pending`，正式 RAG 評估資格為 `false`。

### 處理與回溯

- 原始 HTML 以 curl 8.7.1 取得。Beautiful Soup 擷取 `h1.post-header` 和 `div.rich-text.w-richtext`，排除無文字 figure、內嵌促銷和純導覽段落。保留原文標題、段落、清單及 House 文章的引述文字。每篇正文排除位置由 manifest 的 `extraction_boundary` 記錄為原始正文直接元素的零起算索引。重新清理舊文章時沿用原 HTML 和取得日期。
- 兩支字幕的相鄰詞級標籤各有重複時間值。將同一時間值下的相鄰標籤合成一組，原始 VTT、文字、cue 時間和行號均保留。`caption_review_lines` 記錄 Hip-Hop Fundamentals 第 935、1247、1375 行，及 Locking / Running Man / Skeeter Rabbit 第 303、751、911、1191 行。這些位置的重複發聲仍待人工檢查。
- `prepare_corpus.py` 沿用 transcript v3 移除格式標籤和有時間證據的滾動副本。`transcript.doubts` 保留其餘 28 筆重疊疑點。既有 Bounce 的去重規則移除位置 `cue-169`、`cue-243` 亦待人工抽查。ASR 辨識錯字保留原樣，包含已知的 `1 atm`。
- 第三方全文、VTT、manifest、clean JSON 和兩支本機腳本保存在 Git 忽略的 `evaluations/rag/local/week2.1/`。網站內容的專案使用授權仍待確認。本次 Git 交付為來源與驗證紀錄。

### 實測

- 本機 `prepare_batch.py` 產生對應快照與 manifest。從 repo 根目錄執行 `backend/.venv/bin/python -B evaluations/rag/prepare_corpus.py --manifest evaluations/rag/local/week2.1/manifest.json --output-dir evaluations/rag/local/week2.1/clean`，15/15 為 `passed`。重跑至 `repeat/`，`diff -qr` 和摘要 `cmp` 均一致。
- `python3 -B evaluations/rag/local/week2.1/verify_batch.py` 通過 10/5 筆數、唯一 URL／ID／雜湊、輸入 SHA-256、metadata 一致、非空內容、文章與 VTT 行號回溯、字幕起訖與起始時間順序、合併文字的來源切片、七行修正前後的去標籤文字一致性。十篇文章之間無完全相同的正規化 paragraph record，五支影片兩兩共有的八詞序列最高占較短一方約 1.22%。此檢查可辨識明顯重複，字幕文字與畫面仍待完整人工抽查。
- 從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider`，**101 passed、5 skipped**，含 37 個離線語料測試。5 個 MySQL 測試因預設未啟用而跳過，另有一則既有 Starlette TestClient 棄用警告。`git diff --check` 通過。
- Chunking、embedding、Qdrant ingestion、retrieval、RAG baseline 與正式 RAG 品質評估未執行。

### Week 2.1 — 字幕滾動重疊人工審查清單

- 沿用上述 2026-11-22 批次的 manifest、VTT 與 transcript v3。從五份字幕 clean JSON 的 `transcript.doubts` 讀取原有疑點，按報告的影片順序及檔內順序編號，使用 cue 時間與 `raw_lines` 提供影片和快照定位。本機清單位於 Git 忽略的 `local/week2.1/subtitle-overlap-review.md`，共 28 筆，分布為 2、2、3、20、1。
- 從 repo 根目錄執行 `python3 -B evaluations/rag/local/week2.1/verify_batch.py`，檢查通過。另以 Python 核對 15 份 clean JSON 的 SHA-256 均與既有 `validation-summary.json` 一致，確認 28 筆的相鄰 cue、時間及吻合文字切片均能對應來源紀錄。
- 清單僅記錄文字與時間的初判，28 筆均為 `needs_review`。音訊審查、chunking、embedding、Qdrant ingestion、retrieval 與正式 RAG 評估均未執行。

### Week 2.1 — Transcript v4 滾動去重與數拍待校對

- 沿用同一批 manifest、原始快照與 WebVTT parser。v4 移除以整行相同及 10 ms 過渡為基礎的無詞級時間規則及其延續規則。相鄰 cue 必須有整行後綴／前綴延續，並有重疊且一致的詞級時間，或由帶有詞級時間的原行經無縫短過渡延續，才合併來源。證據不足的吻合內容保留並標記。
- `transcript.chunking_input` 由合併後的 spans 投影，僅排除整行 `[Music]`、`[Applause]`。其 spans 的字元位置對應衍生文字。排除項記錄原 transcript 的 span 與來源。原始 VTT、cue 文字、時間和 `raw_lines` 均保留。
- 使用者聽音回報數拍漏字。RO-05、RO-06、RO-07、RO-28 的記錄為「疑似滾動重複，且使用者聽音發現數拍漏字；精確轉寫待確認。」三段範圍與現有 cue 文字保存在 Git 忽略的 `local/week2.1/count-transcription-review.md`。四筆仍保留文字與疑點。ASR 內容未校對，整份字幕的人工審核狀態仍為 `pending`。
- 從 repo 根目錄執行 `backend/.venv/bin/python -B evaluations/rag/prepare_corpus.py --manifest evaluations/rag/local/week2.1/manifest.json --output-dir evaluations/rag/local/week2.1/clean-v4`，15 份通過自動驗證。另輸出至暫存目錄，`diff -qr` 和摘要 `cmp` 一致。`python3 -B evaluations/rag/local/week2.1/verify_batch.py` 通過。以 Python 核對既有 15 份 clean JSON SHA-256、v4 的 cue records、10 份文章輸出及字幕 span 的文字／時間回溯。
- 五支影片合計去重 1,690 次，較 v3 少 56 次。疑點由 28 增至 84，原有 28 筆均保留。衍生輸入排除 78 個非語音 marker spans，數量獨立於滾動去重。
- 從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider`，102 passed、5 skipped，另有一則既有 Starlette TestClient 棄用警告。`git diff --check` 通過。Chunking、embedding、檢索與正式 RAG 評估未執行。

### Week 2.1 — 選定 transcript v3 作為 baseline

- 採用既有 transcript v3 規則，保守的 v4 結果只作歷史比較。v3 優先減少相鄰滾動字幕的重複顯示，接受短過渡等啟發式判定可能誤刪真實重複口令。規則仍限制在相鄰 cue 的後綴／前綴與時間關係，沒有全域單字去重。
- baseline 輸出位於 Git 忽略的 `local/week2.1/clean-v3-baseline/`。僅新增 `transcript.chunking_input`，從 v3 spans 排除整行 `[Music]`、`[Applause]`，保留同 cue 口語行。衍生文字的 spans 使用重算的字元區間，並保留原 cue、時間與原始行號回溯。排除清單的字元區間對應原 transcript。
- 沿用同一 manifest、5 支影片與 10 篇文章。ASR 內容未校對，未補寫漏字或修正錯字。人工審核維持 `pending`，沿用三段數拍待校對紀錄。
- 從 repo 根目錄執行 `backend/.venv/bin/python -B evaluations/rag/prepare_corpus.py --manifest evaluations/rag/local/week2.1/manifest.json --output-dir evaluations/rag/local/week2.1/clean-v3-baseline`。同一輸入再跑至暫存目錄，`diff -qr` 和摘要 `cmp` 一致。`python3 -B evaluations/rag/local/week2.1/verify_batch.py` 通過，原始快照與清理輸入雜湊一致。
- 15 份輸出完整。以 Python 比對，10 份文章逐位元一致，5 份字幕除新增衍生欄位外與既有 v3 完全相同，既有 15 份檔案 SHA-256 仍與原摘要一致。v3 共去重 1,746 次、保留 28 筆疑點，另從衍生文字排除 78 個標記 spans。衍生文字的切片和來源映射均核對通過。
- 從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider`，102 passed、5 skipped，含一則既有 Starlette TestClient 棄用警告。`git diff --check` 通過。Chunking、embedding、檢索與正式 RAG 評估未執行。

### Week 2.1 — Embedding 選型與本機 smoke test

官方模型卡查核日期為 2026-11-22（Asia/Taipei）。DanceFlow 需要接受中文、英文提問，檢索英文舞蹈文章與影片字幕。本輪採用 **Qwen/Qwen3-Embedding-0.6B**。官方支援多語言及跨語言檢索、可直接沿用 SentenceTransformers，0.6B 規模適合先在本機驗證，權重採 Apache-2.0。模型提供 32K context，使用完整 1024 維 dense 向量。以下成本比較依參數量、向量維度與整合需求推估，候選未做本機效能比較。DanceFlow retrieval 評估尚未執行，選型不代表此模型在專案語料上效果最佳。[Qwen 0.6B 官方模型卡](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B)

| 候選 | 功能、成本與授權取捨 | 官方來源 |
| --- | --- | --- |
| Qwen3-Embedding-4B | 同系列，多語、32K、最高 2560 維，可用同一個 SentenceTransformers 介面。4B 權重預期需要更多下載空間、記憶體與運算，若使用完整維度，每筆向量也較大。Apache-2.0。 | [Qwen 模型卡](https://huggingface.co/Qwen/Qwen3-Embedding-4B) |
| BGE-M3 | 多語、8192 tokens、1024 維 dense，也提供 sparse 與 ColBERT multi-vector。Dense 可沿用 SentenceTransformers，後兩種輸出若納入實驗，會增加整合、索引和查詢成本。MIT。 | [BAAI 模型卡](https://huggingface.co/BAAI/bge-m3) |
| Jina v5-text-small | 677M、32768 tokens、最高 1024 維。與選用模型規模接近，支援 retrieval、matching、clustering、classification，官方本機用法另列 PEFT。CC BY-NC 4.0，商用需洽 Jina。 | [Jina small 模型卡](https://huggingface.co/jinaai/jina-embeddings-v5-text-small) |
| Jina v5-text-nano | 239M、8192 tokens、最高 768 維，支援同系列四種任務。權重較小，完整向量占用較少空間，輸入長度上限較短。CC BY-NC 4.0，商用需洽 Jina。 | [Jina nano 模型卡](https://huggingface.co/jinaai/jina-embeddings-v5-text-nano) |

本機為 Apple M4 Pro（arm64、12 CPU cores、24 GiB RAM），backend Python 3.13.3，既有 backend 依賴沒有 PyTorch、Transformers 或 SentenceTransformers。本輪在 Git 忽略的 `evaluations/rag/local/.embedding-venv/` 安裝 embedding 套件。CI 繼續使用既有離線 fixtures，真實模型 smoke test 由本機指令手動執行。

#### 重現方式

從 repo 根目錄執行。前兩步安裝套件，接著將官方固定 revision 的模型下載至 Git 忽略的快取。最後一行可在離線環境重跑。

```sh
backend/.venv/bin/python -m venv evaluations/rag/local/.embedding-venv
evaluations/rag/local/.embedding-venv/bin/python -m pip install -r evaluations/rag/requirements-embedding.txt
HF_HUB_CACHE=evaluations/rag/local/hf-cache evaluations/rag/local/.embedding-venv/bin/hf download \
  Qwen/Qwen3-Embedding-0.6B --revision 97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3
HF_HUB_CACHE=evaluations/rag/local/hf-cache HF_HUB_OFFLINE=1 \
  evaluations/rag/local/.embedding-venv/bin/python -B evaluations/rag/smoke_embedding.py
```

本次權重及設定檔透過 Hugging Face 的固定 revision URL 下載，權重為 1,191,586,416 bytes，本機 SHA-256 與官方回應的權重雜湊一致（`0437e45c94563b09e13cb7a64478fc406947a93cb34a7e05870fc8dcd48e23fd`）。[官方模型快照](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B/tree/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3)

完整 query prefix 如下。第二行冒號後有一個空格，再接上原始 query。格式採官方 instruction 模式，指令以英文描述 DanceFlow 的檢索任務。兩段測試文件以原文編碼，呼叫 `encode(..., prompt="")` 明確使用空 prompt。

```text
Instruct: Given a street dance question, retrieve relevant English passages from dance articles and instructional video transcripts that answer it.
Query: <query>
```

#### 實測結果

- 固定 revision 為 `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`。Python 3.13.3、macOS 26.6.2、PyTorch 2.8.0、Transformers 4.57.6、SentenceTransformers 5.1.2、huggingface-hub 0.36.2、tokenizers 0.22.2、safetensors 0.8.0、NumPy 2.5.5。
- 離線 smoke 指令 exit 0。模型與 tokenizer 均成功載入。裝置為 CPU，PyTorch 使用 4 個 intra-op threads，權重與輸出皆為 float32。Smoke 的 `max_seq_length=512`，與後續 chunking 設定分開。兩個帶 instruction 的 query 和兩段原文文件的 token 數依序為 38、36、20、16，均低於截斷上限。
- `normalize_embeddings=True`。Query 和文件各為 `(2, 1024)`，所有分量有限，四個向量的 L2 norm 實測均為 1.0，通過絕對誤差 `1e-6` 檢查。單次本機快取載入模型和 tokenizer 為 **1.456 s**，不含下載與 Python 套件 import。首批 2 個 query encode 為 **0.180 s**，接續一批 2 段文件 encode 為 **0.074 s**。每批 encode 時間含 tokenizer、模型推論及正規化，無另外 warm-up。
- 使用兩個自製英文文件，一段描述手臂波浪從手指到肩膀的動作傳遞，一段描述番茄澆水。單位向量的 dot product 即為 cosine similarity。這些短句只用於功能檢查，排除於正式 RAG 品質評估。

| Query | 手臂波浪文件 | 番茄澆水文件 |
| --- | ---: | ---: |
| 初學者怎麼練習手臂波浪？ | 0.711089 | 0.242114 |
| How can a beginner practice an arm wave? | 0.740947 | 0.224636 |

- `evaluations/rag/local/.embedding-venv/bin/python -m pip check` 回報 `No broken requirements found.` 從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'`，**102 passed、5 deselected**，含一則既有 Starlette TestClient 棄用警告。 `git diff --check` 通過。
- Chunking、15 份語料的批次 embedding、Qdrant ingestion、retrieval 與正式 RAG 評估均未執行。

### Week 2.2 — Chunking pilot，兩份來源

本輪使用 `local/week2.1/clean-v3-baseline/` 的兩份 clean JSON。輸入雜湊是 clean JSON 原始位元組的 SHA-256，產物另保留原始快照的 `raw_sha256`。影片的 cue records 及既有 transcript v3 與舊版快照相同，`chunking_input` 排除 4 個整行非語音 marker，保留 168 個去重後 spans。ASR 文字未修改，人工審核仍為 pending。

| 來源 | Cleaning / transcript 版本 | Clean JSON SHA-256 |
| --- | --- | --- |
| How To Execute Movement For Beginner Dancers | 1 / 不適用 | `95091b1ed122de1d26765d7d09b4a412a9b58a025c48578e658958a63d507424` |
| Dance Tutorial Basics: Hip Hop Bounce | 2 / 3 | `479bdef40d5ff5292b3c36bfb67e838a3deacb6fb1ea441e6d24057ed6d1702b` |

設定版本 `week2.2-pilot-1`。Tokenizer 使用上一輪同一個 Qwen revision `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`，Transformers 4.57.6、tokenizers 0.22.2。本機快取離線載入 tokenizer，未載入模型權重。每段 `embedding_text` 由來源標題、文章可用的小節路徑、空行和正文組成。保留原樣的 `text` 支援精確回溯，`embedding_text` 依 SentenceTransformers 的輸入處理移除外側空白。完整輸入以 `add_special_tokens=True`、`truncation=False` 計數，硬上限 512。Overlap 以重複正文單獨計數，最多 64 tokens，且納入完整輸入的 512 tokens 上限。本文未使用 LLM 轉寫。

- 文章按相鄰的 `heading_path` 分區，以完整清理區塊合併。過長區塊先依標點加空白判定句界，最後才以 tokenizer 字元 offsets 切分。保留 heading record，並保留 `block_range` 與原始行範圍。
- 影片依 v3 span 順序合併相鄰 cue，使用每個 span 首次保留的 cue 決定邊界，仍保留其他滾動副本的來源指標。超長 cue 才用 tokenizer offsets 續切。因時間粒度沿用來源 cue，拆分後的字元位置可精確回到 cue 的 `plain_text`，時間仍指向整個 cue。
- 每段先確認可容納新增單位，才保留前段末尾的完整句子、區塊或 cue 作 overlap。以 `new_body_range` 串回每個來源或小節，應逐字等於清理後正文。句界是啟發式規則，縮寫或無標點長文可能落到 token 切分。Pilot 的長段／長 cue fallback 由離線 fixtures 驗證。512／64 目前是 pilot 設定，尚無標註查詢結果可據以調整。

| 來源 | Chunk 數 | Token 數（依輸出順序） | 最小／中位／最大 | Overlap tokens |
| --- | ---: | --- | --- | --- |
| How To Execute Movement For Beginner Dancers | 5 | 119, 284, 261, 134, 218 | 119 / 218 / 284 | 0, 0, 0, 0, 0 |
| Dance Tutorial Basics: Hip Hop Bounce | 4 | 508, 506, 511, 90 | 90 / 507 / 511 | 0, 60, 60, 57 |

實驗時將完整 JSON 寫入 Git 忽略的 `local/week2.2/chunks/`，該目錄已刪除。`local/week2.2/boundary-preview.md` 列出文章 #2–4 和影片 #1–3 的完整正文，分別標記 overlap 與新增正文。文章這三段在各自小節內就能容納，因此 overlap 均為 0。影片 #2、#3 各有 60 tokens 來自前一 chunk。

從 repo 根目錄執行：

```sh
export HF_HUB_CACHE=evaluations/rag/local/hf-cache HF_HUB_OFFLINE=1
evaluations/rag/local/.embedding-venv/bin/python -B evaluations/rag/chunk_pilot.py \
  --input-dir evaluations/rag/local/week2.1/clean-v3-baseline \
  --output-dir evaluations/rag/local/week2.2/chunks
```

- 同指令輸出至獨立暫存目錄後用 `diff -qr` 比較，兩份 JSON 逐位元一致，包含 chunk IDs。另以固定 tokenizer 重算每段完整輸入及 overlap 的 token 數，驗證預算、非空與新增正文，以及每筆區塊或 cue 的字元位置、時間與原始行範圍。串接無 overlap 的新增正文後與原輸入逐字一致。
- 從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_rag_chunk_pilot.py` 為 **4 passed**。執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'` 為 **106 passed、5 deselected**。兩輪各有一則既有 Starlette TestClient 棄用警告。測試使用自製 fixture 和 token 計數替身，CI 無 tokenizer 或模型下載。`git diff --check` 通過。
- 其餘語料未切分。批次 embedding、Qdrant ingestion、retrieval 與正式 RAG 評估均未執行。

### Week 2.2 — 選定的 15 份來源完成批次 chunking

輸入使用 `local/week2.1/manifest.json`、`validation-summary-v3-baseline.json` 及 `clean-v3-baseline/`。批次入口只依固定的 15 個來源 ID 開檔，核對 manifest、驗證摘要中的 clean JSON SHA-256、原始來源雜湊與網址。5 支影片均使用 v3 投影，仍只排除整行 `[Music]`、`[Applause]`，ASR 原文維持。當時將逐來源輸入 SHA-256 與完整 token 序列寫入本機 `local/week2.2/batch/summary.json`。

沿用 `week2.2-pilot-1` 和 Qwen tokenizer revision `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`。文章分小節並合併完整區塊，字幕沿用連續保留 cue。完整 `embedding_text` 使用原 tokenizer 計數，含來源標題、小節及特殊 tokens，最多 512；重複正文的 overlap 預算為 64 tokens，每段須有新增正文。本輪維持相同規則，讓批次結果可直接與兩份 pilot 輸出比對。

| 來源 ID | Chunks | 最小／中位／最大 tokens | 有 overlap 的 chunk 序號及 token 數 |
| --- | ---: | --- | --- |
| `steezy-how-to-be-a-good-dancer` | 18 | 23／118.5／278 | 全 0 |
| `steezy-how-to-execute-movement` | 5 | 119／218／284 | 全 0 |
| `steezy-basics-dance-musicality` | 8 | 14／109.5／494 | #5 57 |
| `steezy-how-to-freestyle-dance-2` | 9 | 82／157／275 | 全 0 |
| `steezy-how-to-learn-popping` | 55 | 23／63／269 | 全 0 |
| `steezy-how-to-take-a-dance-class-2` | 9 | 55／267／500 | #6 53、#9 48 |
| `steezy-how-to-train-your-foundation-fundamentals-2` | 9 | 42／193／254 | 全 0 |
| `steezy-how-to-train-your-musicality-as-a-dancer` | 6 | 78／201／474 | 全 0 |
| `steezy-what-is-house-dance` | 17 | 44／175／438 | 全 0 |
| `steezy-what-is-popping-dance` | 25 | 25／65／347 | 全 0 |
| `youtube-hip-hop-bounce` | 4 | 90／507／511 | #2 60、#3 60、#4 57 |
| `youtube-arm-waves-inside-out` | 5 | 369／510／512 | #2 61、#3 64、#4 62、#5 60 |
| `youtube-hip-hop-fundamentals` | 3 | 501／504／512 | #2 60、#3 58 |
| `youtube-locking-the-lock` | 2 | 381／444／507 | #2 62 |
| `youtube-locking-running-man-skeeter-rabbit` | 4 | 223／505.5／512 | #2 64、#3 64、#4 62 |

共 **179 個 chunks**（文章 161、影片 18），實際 overlap 為 0–64 tokens，16 個 chunks 有 overlap。沒有觀察到單一文章區塊或單一保留 cue 被拆成多段。23 個文章 chunks 只含標題區塊，集中在 4 篇文章，其中 19 個來自 *How To Learn Popping*。依現有規則保留標題區塊，之後可檢查這些短 chunks 是否擠掉含動作說明的搜尋結果。

實驗時將代表性邊界的完整正文與 overlap 分開寫入 Git 忽略的 `local/week2.2/batch/boundary-preview.md`。

- *Basics of Dance Musicality* #4 → #5 在同一小節內切分。#4 為 494 tokens，#5 為 99 tokens。#5 沿用原文第 63、65、67 行（57 tokens），新增第 69 行。同篇 #1 為 14 tokens，只含標題。
- *Dance Tutorial Basics: Hip Hop Bounce* #3 → #4 在 cue 邊界切分。#3 為 511 tokens，尾段 #4 為 90 tokens，沿用 cue-319 到 cue-331 之間的 7 個保留 cue（57 tokens），新增保留 cue-333、cue-335、cue-337。#4 可回溯至 09:08.980–09:41.140，時間涵蓋 overlap 和所有相關來源 cue。

從 repo 根目錄執行：

```sh
export HF_HUB_CACHE=evaluations/rag/local/hf-cache HF_HUB_OFFLINE=1
evaluations/rag/local/.embedding-venv/bin/python -B evaluations/rag/chunk_batch.py \
  --baseline-root evaluations/rag/local/week2.1 \
  --output-dir evaluations/rag/local/week2.2/batch
```

- 179 段均通過非空、每段新增正文、完整輸入 token 上限、overlap 預算、文字覆蓋與來源回溯檢查。重跑至獨立暫存目錄，以 `diff -qr` 和 `cmp` 得到逐位元相同的 15 份 JSON 和 summary，包含 chunk IDs。兩份 pilot JSON 也與批次對應檔案逐位元相同。原始檔及 15 份 clean JSON 執行前後 SHA-256 清單一致。
- 從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'` 為 **108 passed、5 deselected**，含既有 Starlette TestClient 棄用警告。測試使用本機 fixtures 與 token 計數替身。 `git diff --check` 通過。
- 尚未執行批次 embedding、Qdrant ingestion、retrieval 或正式 RAG 品質評估。

### Week 2.2 — 文章標題改為正文的階層前綴

原批次有 23 個只含標題的 chunks。新版讓文章標題在完整 `embedding_text` 中提供小節脈絡，`text` 與其正文範圍只放非 heading records。按清理資料的 heading path 建立節點，每遇到同層標題便開始新的同層分支。每篇的 `article-structure/` JSON 保存所有標題的原文、path、父標題 block ID、原始行號與直接所屬正文 block IDs。無直接正文的父標題仍可作為下層祖先，無正文也無適用下層的標題只保存在結構。正文 chunks 使用 `heading_block_ids` 對回這些節點。即使小節只有短句，也保留。

文章設定版本為 `week2.2-article-headings-2`。用同一固定 Qwen tokenizer revision `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` 重算含階層前綴的完整輸入，仍採 512 tokens 硬上限和 64 tokens overlap 預算。字幕輸出及 chunk IDs 逐位元一致，繼續使用 v3。

| 範圍 | Chunks 前 → 後 | 最小／中位／最大 tokens 前 → 後 |
| --- | ---: | --- |
| 全部 15 份 | 179 → 154 | 14／119／512 → 32／139／512 |
| 10 篇文章 | 161 → 136 | 14／105／500 → 32／122.5／507 |
| 5 支影片 | 18 → 18 | 向量輸入逐位元一致 |

| 文章來源 ID | Chunks 前 → 後 | 最小／中位／最大 tokens 前 → 後 |
| --- | ---: | --- |
| `steezy-how-to-be-a-good-dancer` | 18 → 17 | 23／118.5／278 → 61／112／268 |
| `steezy-how-to-execute-movement` | 5 → 5 | 119／218／284 → 109／208／274 |
| `steezy-basics-dance-musicality` | 8 → 6 | 14／109.5／494 → 40／164.5／504 |
| `steezy-how-to-freestyle-dance-2` | 9 → 9 | 82／157／275 → 73／147／267 |
| `steezy-how-to-learn-popping` | 55 → 36 | 23／63／269 → 37／80／263 |
| `steezy-how-to-take-a-dance-class-2` | 9 → 8 | 55／267／500 → 47／260.5／507 |
| `steezy-how-to-train-your-foundation-fundamentals-2` | 9 → 9 | 42／193／254 → 32／190／250 |
| `steezy-how-to-train-your-musicality-as-a-dancer` | 6 → 6 | 78／201／474 → 66／191／457 |
| `steezy-what-is-house-dance` | 17 → 17 | 44／175／438 → 38／166／431 |
| `steezy-what-is-popping-dance` | 25 → 23 | 25／65／347 → 40／62／330 |

- *How To Learn Popping* 舊 #3 的 Hitting 標題（第 31 行）獨立成段。新版保存在結構；第 35、37 行正文歸到新版 #2，前綴保留原本的 `WEEK 1 > Learn how to hit:`（第 29、33 行標題）。第 31、33 行在來源同為二級標題，因此第 31 行的技術名維持同層節點。來源中的泛用標題（例如 `Things to remember:`）仍沿用原本的週次路徑，未推定其所屬技巧。
- *What Is Popping Dance* 原本獨立成段的 `Key moves in Popping Dance`（第 21 行）仍是 `Animation`（第 23 行）和 `The Boogaloo`（第 29 行）的父標題。兩段正文各自保留在新版 #3（第 25–27 行）和 #4（第 31–33 行），前綴共享父標題並各帶自身小節名。同層的 `Notable Poppers and Popping crews` 與 `Boogaloo Sam` 保留為獨立節點。
- Heading-only chunks 從 23 降至 0。移除正文內重複的標題後，另有兩處同小節正文可各少用一個 chunk。所有正文 block 的 heading path 與舊批次及 clean records 一致，完整覆蓋檢查逐字通過。

新版將 15 份 chunks、10 份標題結構、逐來源 summary 存在 Git 忽略的 `local/week2.2/batch-headings-v2/`；新版 pilot 在 `local/week2.2/pilot-headings-v2/`。舊版批次 `batch/` 與舊版 pilot `chunks/` 的本機產物均已刪除。重跑新版時使用新版輸出路徑：

```sh
export HF_HUB_CACHE=evaluations/rag/local/hf-cache HF_HUB_OFFLINE=1
evaluations/rag/local/.embedding-venv/bin/python -B evaluations/rag/chunk_batch.py \
  --baseline-root evaluations/rag/local/week2.1 \
  --output-dir evaluations/rag/local/week2.2/batch-headings-v2
evaluations/rag/local/.embedding-venv/bin/python -B evaluations/rag/chunk_pilot.py \
  --input-dir evaluations/rag/local/week2.1/clean-v3-baseline \
  --output-dir evaluations/rag/local/week2.2/pilot-headings-v2
```

- 新批次在獨立目錄重跑，chunks、標題結構與 summary 以 `diff -qr` 核對逐位元一致。新版 pilot 的兩份 chunks 及文章標題結構與新版批次相應檔案以 `cmp` 核對一致。所有輸入雜湊仍與原批次相同。核對全部 heading records 可從標題結構找回，正文來源、含前綴的 token 上限與新增內容驗證均通過。
- 從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'`，**109 passed、5 deselected**，含一則既有 Starlette TestClient 棄用警告。`git diff --check` 通過。
- 批次 embedding、Qdrant ingestion、retrieval 與正式品質評估尚未執行。這輪觀察是結構及覆蓋驗證，retrieval 是否改善仍未驗證。

### 本輪交接與後續評估範圍

- 本輪採用 v3 去重及其 `chunking_input`，排除整行 `[Music]`、`[Applause]`。ASR 漏字與錯字維持原樣；數拍疑點留有追蹤記錄，逐支影片完整聽音不是這次 baseline 的前置步驟。
- 模型使用 Qwen/Qwen3-Embedding-0.6B 的固定 revision 及隔離環境。CPU／float32 的 1024 維正規化 smoke test 已驗證中英 query instruction 和英文文件編碼流程。其自製短句與相似度紀錄只用於功能驗證。
- **目前批次為 `local/week2.2/batch-headings-v2/` 的 154 段**，其中 136 段文章、18 段影片，沒有 heading-only chunks。前面的 179 段及其執行結果是舊版實驗，重跑請使用新版段落中的輸出路徑。第三方文本、字幕、模型快取與本機產物均維持本機保存。
- 下次先準備並審查 retrieval 評估集，再依序執行批次 embedding、Qdrant ingestion 和 retrieval baseline。這些步驟與正式 retrieval 品質評估均未執行。

### Week 2.2 — Retrieval 評估集 5 題 pilot

以 `local/week2.1/clean-v3-baseline/` 與 `local/week2.2/batch-headings-v2/` 為輸入。比對 15 份 clean JSON 與批次摘要的 SHA-256，並確認 154 個 chunk IDs 可由輸入雜湊、chunking 設定與來源順序重算。批次摘要 SHA-256 為 `ab88dba3eba8486c83d5615fa12cdcd99ced80264d942b9f2689f6e8516ed9d4`。資料集另存各來源的原始快照雜湊（沿用 metadata）、clean 和 chunks 檔案雜湊、清理／transcript 版本及完整 chunking 設定。文章用 `week2.2-article-headings-2`，字幕用 transcript v3 及 `week2.2-pilot-1`。

草稿與審查預覽分別寫入 Git 忽略的 `local/week2.2/retrieval-pilot-v1/dataset.json` 與 `review.md`。5 題涵蓋繁中 Hip Hop Bounce、Musicality、Freestyle，以及英文 Arm Wave、Popping Hit。對 15 份語料檢查可直接支持練習步驟的文字。只談同類動作的段落、指向外部示範的段落，以及需要看影片才能辨認的動作都沒有列入。影片僅採文字可判讀的 cue，ASR 保持原樣。

- 每筆證據記錄要點、相關性理由、chunk 內字元範圍、原始行號，以及 clean block／cue 內零起算、右端不含的字元範圍。文章記錄 heading path，字幕記錄保留 cue 的完整起訖時間。時間粒度為 cue，文章連結指向來源頁並另列小節。
- `single_chunk` 表示某個 chunk 可涵蓋該組證據。`all_required` 表示具體的作答方式需要合併多段。每組分別記錄 `complete_for_group` 與 `partial_for_group`，同一 chunk 可完整支持較短的作答方式，並只支持較詳盡作答方式的一部分。`answer_options[].any_of` 保留可獨立採用的替代組。相同證據跨 overlap 時保留涵蓋其完整範圍的 chunk IDs。
- Bounce 字幕支持基本動作及重心提示，無法診斷個人看起來僵硬的原因。Arm Wave 的文章文字支持逐點拆開與慢速 drill，缺少完整 12 點順序；字幕可驗證向外傳遞的順序，兩種練法各自成組。所有題目仍為 `needs_review`，語料的正式評估資格沿用既有狀態。

從 repo 根目錄執行 `python3 -B evaluations/rag/validate_retrieval_pilot.py`，結果為 **5 題、33 筆證據、15 份 clean sources、154 個 chunks 驗證通過**。驗證包含唯一 ID、語言配比、批次鎖定、證據全文與範圍、clean block／cue 映射、overlap 與證據組完整性。這次沒有執行批次 embedding、Qdrant ingestion、retrieval 或正式品質評估。

#### 5 題 pilot 相關性標籤修訂

沿用同一批 15 份 clean sources、154 個 chunks 與 33 筆證據，資料集 schema 升為 2。每題的 `minimum_sufficient.evaluation_chunk_sets` 外層為 OR，內層為 AND。同一組內重複 ID 只計一次，原文證據細節仍逐筆保留。`supplemental_group_ids` 收錄 partial 與擴充作答證據。只有擴充答案確實需要不同 chunks 時，才使用 `all_required`。字幕 overlap 的等價片段可替代其所覆蓋的證據。

- Bounce 的「下拍時機」改為 partial，雙腳彎膝、臀部下沉再回升的 chunk 可獨立作答。單腳重心是同一 chunk 內的擴充。
- Arm Wave 人工修正僅適用 12-point 組。`steezy-how-to-learn-popping:47f727ef938599c5:0006` 與 `steezy-how-to-learn-popping:47f727ef938599c5:0007` 支持逐點練習、慢練與拍數，文字缺少完整 12 點及順序。兩段均為 partial，移出充分方案。向外四拍仍可由單一 chunk 支持。
- Musicality、Popping Hit、Freestyle 的單段作答方式各自保留為 OR 替代方案。Musicality 的聽辨加動作質感、Popping Hit 的收放加單部位 drill，列為 `all_required` 擴充方案。

`python3 -B evaluations/rag/validate_retrieval_pilot.py` 通過，確認 5 題、33 筆證據、15 份 clean sources、154 個 chunks，以及最小證據方案的 OR／AND、ID 去重和 partial 排除規則。5 題維持 `needs_review`。Embedding 與 retrieval 未執行。

#### 30 題草稿與人工審查進度

2026-11-24（Asia/Taipei），使用者於本次對話確認原 5 題的問題、答案要點及修正後的證據標註可以採用。原 5 題加入 `approved`、日期、審查人與確認依據。原始標註及 Arm Wave 人工修正紀錄保留。Bounce 的下拍時機，以及 12-point 的 `0006`、`0007` 仍為 `partial`。

沿用 schema 2 及同一目錄內的 `dataset.json` 與 `review.md`。新增繁中 12 題、英文 13 題，合計 30 題（繁中 15、英文 15），新增題全為 `needs_review`。全集證據涵蓋 10 篇文章與 5 支影片字幕，包括概念辨析、節奏與動作練習、常見課堂指令及動作轉換。新增 24 題有單段充分方案。Dime Stop 與 Strobing 比較題使用 AND 組合，兩段各自提供一半的定義或關係。替代方案沿用 OR，同一方案內的重複 chunk ID 只計一次。字幕證據以可判讀的文字片段為限，正式語料評估資格維持既有狀態。

`python3 -B evaluations/rag/validate_retrieval_pilot.py` 通過。驗證 30 個唯一題目 ID、繁中及英文各 15 題、5 題已審查、25 題待審查、61 筆證據及其範圍與映射。仍使用 15 份 clean sources 與 `batch-headings-v2` 的 154 個 chunks，批次摘要 SHA-256 為 `ab88dba3eba8486c83d5615fa12cdcd99ced80264d942b9f2689f6e8516ed9d4`。另將原 5 題與擴充前 JSON 逐欄比對，差異限於審查狀態與紀錄。未執行 embedding、Qdrant ingestion 或 retrieval。

#### Week 2.2 收尾與版本鎖定

2026-11-24（Asia/Taipei），使用者在本次對話確認快速審閱表中的新增 25 題皆可採用。新增題的審查紀錄保存日期、審查人及確認依據。原 5 題的核准、修正與證據判定保留。現行版本 `week2.2-retrieval-set-v1` 為 **30 題全數 approved**（繁中與英文各 15 題），共 **61 筆證據**。Q1 下拍時機與 Q2 12-point 的兩段文章證據維持 partial。充分方案的 OR／AND 關係未變。

- 最終 chunk 批次為 `batch-headings-v2`，**154 段（文章 136、影片 18、純標題 0）**。Qwen3-Embedding-0.6B 固定 revision 的選型及本機 embedding smoke test 已完成。
- [版本鎖定檔](retrieval-set-v1.lock.json) 記錄批次摘要 SHA-256、評估集 SHA-256 `ac192e43f8450ffd2ce05e387aac48dcd31dffcccd5d1e236ada35f69e35f57b` 及審查預覽 SHA-256。含摘錄的 `dataset.json` 與 `review.md` 存於 Git 忽略的 `local/week2.2/retrieval-pilot-v1/`。以 [README](../../README.md#run-the-embedding-smoke-test-and-chunking) 的本機輸入、固定 tokenizer 和指令重建 chunks，再用原始核准的本機標註副本重跑驗證。鎖定檔可驗證副本內容。
- 從 repo 根目錄執行 `python3 -B evaluations/rag/validate_retrieval_pilot.py`，驗證 30 題、61 筆證據、15 份來源和 154 段。另以既有快取、`HF_HUB_OFFLINE=1` 與固定 Qwen tokenizer 呼叫 `chunk_batch.verify_chunks`，15 份來源共 154 段通過，這輪只載入 tokenizer。
- 從 `backend/` 執行 `.venv/bin/python -B -m pytest -m 'not mysql'`，**112 passed、5 deselected**，含一則既有 Starlette TestClient 棄用警告。CI 的 API job 在 `backend/` 執行 `python -m pytest -m "not mysql"`，沒有 paths filter 或限制 RAG 模組的收集設定。RAG prep、chunking 和評估集驗證的測試都位於 `backend/tests/test_rag_*.py`。CI 使用自製 fixtures 與替代計數器，固定 Qwen tokenizer 重算及正式標註驗證在本機執行。

Week 2.2 結束於 chunking 與評估集完成。Week 2.3 待辦依序為批次 embedding、Qdrant ingestion 和 dense retrieval baseline。

## Week 2.3 — 批次文件 embedding

2026-11-25（Asia/Taipei）完成第一階段。輸入沿用 transcript v3、`batch-headings-v2` 的 154 個既有 chunks，以及 `retrieval-set-v1.lock.json` 鎖定的 30 題 approved 評估集和 61 筆證據。CLI 在推論前核對 release lock、clean／chunk 檔雜湊、可重算的 chunk IDs、原始快照雜湊、來源回溯與正文覆蓋。用固定 tokenizer 重算每筆 `embedding_text` 的完整 token 數，含前綴及 special tokens，停用 truncation。實測最大完整輸入 512 tokens，最大 overlap 64 tokens。

- 文件採 `prompt=""`，直接編碼既有 `embedding_text`。使用 Qwen/Qwen3-Embedding-0.6B revision `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`，CPU／float32、4 個 PyTorch threads、batch size 8、1024 維、L2 normalization，norm 絕對容差 `1e-6`。沿用 Apple M4 Pro／24 GiB 與隔離 venv。此次 manifest 記錄 macOS 26.6.2 arm64、Python 3.13.3、torch 2.8.0、transformers 4.57.6、sentence-transformers 5.1.2、huggingface-hub 0.36.2、tokenizers 0.22.2、safetensors 0.8.0、NumPy 2.5.5。
- 產物存入 Git 忽略的 `local/week2.3/embeddings/<fingerprint>/`。Manifest 保存鎖定輸入、逐來源雜湊和 chunking 設定、編碼環境及依向量列順序排列的 chunk IDs。`vectors.json` 保存由 float32 輸出轉成 JSON 數字的矩陣。Fingerprint 涵蓋輸入、設定、環境及列順序。同一 fingerprint 重跑時，CLI 重新驗證輸入、manifest、向量檔 SHA-256 與向量規格後才重用。檢查失敗會報錯。
- 正式輸出 `154 × 1024`，154 個唯一 ID 與鎖定 chunk 順序逐筆相符，向量分量均有限，重新讀取產物後最大 L2 norm 絕對偏差約 `1.81e-7`。向量檔 SHA-256 為 `cd222389588ea66c7415bb36c45f6ec4f9c7b157af2fc07c57bbe7889258a02b`。模型載入及文件編碼合計 **17.310 s**，含 encode 內的 tokenizer、推論與正規化，另行執行的 token preflight、產物寫入與驗證時間未計入。這是單次批次測量。

從 repo 根目錄執行下列指令兩次，首次 exit 0 並輸出 `Encoded`，第二次 exit 0 並輸出 `Reused`，向量雜湊相同。

```sh
HF_HUB_CACHE=evaluations/rag/local/hf-cache HF_HUB_OFFLINE=1 \
  evaluations/rag/local/.embedding-venv/bin/python -B evaluations/rag/embed_batch.py
```

從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'`，最終 **118 passed、5 deselected**，含一則既有 Starlette TestClient 棄用警告。新增 6 個離線案例，覆蓋完整輸入超長、向量筆數／維度／有限值／L2 norm 驗證，以及 ID 映射、重用與產物毀損。測試使用 synthetic fixtures 和固定向量。

Qdrant ingestion、持久化及 dense retrieval 品質與 latency 評估尚未執行。下一階段的部署決策為在既有 `compose.yaml` 加入固定官方 image 的 `qdrant` service 和 `qdrant_data` named volume，沿用 `.env`／`.env.example` 的設定方式。現行 GitHub Actions MySQL job 使用原生 `services.mysql`，本機 MySQL 測試的 Compose 啟動指令也明確指定 `mysql`。整合後再驗證 Compose 的服務選擇與操作指令。

### Week 2.3 — Qdrant 選型、部署與 ingestion

官方資料查核日期為 2026-11-25（Asia/Taipei）。本輪以單機自管、與現有 MySQL 並行、未來自管 cluster 的路徑及維運工作作為決策依據。跨資料庫速度、成本與檢索品質 benchmark 未執行。

| 方案 | 本案取捨 | 官方來源 |
| --- | --- | --- |
| FAISS | 提供向量搜尋 library。分散式服務與資料管理需要另建或另外整合。 | [FAISS 多節點專案](https://github.com/facebookresearch/distributed-faiss) |
| pgvector | 以 PostgreSQL extension 提供向量功能，採用後會在現有 MySQL 外再引入 PostgreSQL。 | [pgvector repo](https://github.com/pgvector/pgvector) |
| Pinecone | Managed service 由供應商負責資料庫部署與維運，與本輪練習目標不同。 | [Pinecone Database](https://docs.pinecone.io/guides/get-started/overview) |
| Chroma | 適合快速建立 RAG。官方保存 distributed 架構與歷史 BYOC 說明，該文章記載 BYOC 已停止提供。現行可自行部署及維運的分散式路徑需另行驗證。 | [Distributed Chroma](https://www.trychroma.com/engineering/distributed-chroma-byoc) |
| Milvus | 支援多種索引。Lite 為嵌入式，Standalone 是單機服務，Distributed 是多節點部署。若本案走向多節點自管，預期要處理較多部署依賴、資源配置與遷移工作。 | [部署選項](https://milvus.io/docs/install-overview.md) · [索引選項](https://milvus.io/docs/index-explained.md) |
| Qdrant | 單機 Docker 適合目前 MVP 與維運練習，未來可採自管 cluster。備份還原、shard 規劃與擴充仍須另行設計與驗證。 | [Docker 安裝](https://qdrant.tech/documentation/operations/installation/) · [自管 cluster](https://qdrant.tech/documentation/scaling/distributed_deployment/) · [Snapshots](https://qdrant.tech/documentation/snapshots/) |

- 官方 `qdrant/qdrant:v1.16.3` 在現有 `compose.yaml` 啟動，僅在 `127.0.0.1:6333` 提供 REST，`qdrant_data` 掛載到 `/qdrant/storage`。以 `docker buildx imagetools inspect qdrant/qdrant:v1.16.3` 確認官方 index 含 arm64，再由 `docker image inspect` 確認本機使用 `linux/arm64`。REST 回報 server 1.16.3，隔離 RAG venv 使用 `qdrant-client==1.16.2`。驗證兩版支援建立及讀回 collection metadata。 [Server release](https://github.com/qdrant/qdrant/releases/tag/v1.16.3) · [Client release](https://github.com/qdrant/qdrant-client/releases/tag/v1.16.2)
- 正式 collection 為 `danceflow_week2_3_dense_v1`，單一 1024 維 float32 cosine 向量。Collection metadata 保存 model、revision、release、批次摘要雜湊、artifact fingerprint、向量雜湊及 payload schema 版本。Payload 沿用 chunk 的正文、URL、來源版本、小節、行號、cue 與時間等現有欄位。Manifest 的第 i 個 chunk ID 對應第 i 列向量，UUIDv5 將該 ID 映射成 point ID，payload 保留原 ID。
- 讀取既有產物 `cb6d84b8fdaf7a6b14e0c0398a32acdcea45936ed668ab9ed40ac97701203f14`，沿用第一階段向量 SHA-256 `cd222389588ea66c7415bb36c45f6ec4f9c7b157af2fc07c57bbe7889258a02b`。在連線前驗證 lock、manifest、向量雜湊、列順序與數值。Collection 設定和 metadata 須相容才執行 `upsert(wait=True)`。

從 repo 根目錄執行 Compose 驗證。單獨啟動時只有 Qdrant 在運作。同時啟動時兩個服務均通過 `--wait`。MySQL 啟動時 Compose 更新了容器，掛載沿用 `danceflow-ai_mysql_data`。只重啟 Qdrant 前後，MySQL container ID 及啟動時間一致。

```sh
docker compose config --quiet
docker compose up -d --no-deps qdrant
docker compose up -d --wait --wait-timeout 90 mysql qdrant
docker compose restart --no-deps qdrant
curl -fsS --max-time 2 --retry 15 --retry-all-errors --retry-delay 1 http://127.0.0.1:6333/readyz
```

執行匯入兩次，重啟 Qdrant 後執行唯讀驗證。三次均 exit 0，以 exact count 與完整 scroll 核對同一組 **154** 個 UUID、向量及 payload，包含原 chunk ID 與來源回溯欄位。Stored vectors 以逐分量絕對容差 `1e-6` 比對，容許 cosine 寫入時的浮點正規化誤差。

```sh
rag_python=evaluations/rag/local/.embedding-venv/bin/python
artifact_dir=evaluations/rag/local/week2.3/embeddings/cb6d84b8fdaf7a6b14e0c0398a32acdcea45936ed668ab9ed40ac97701203f14
"$rag_python" -B evaluations/rag/ingest_qdrant.py --artifact "$artifact_dir"
"$rag_python" -B evaluations/rag/ingest_qdrant.py --artifact "$artifact_dir" --verify-only
"$rag_python" -B -m pytest -p no:cacheprovider evaluations/rag/integration/test_qdrant_ingestion.py
```

- 真實 Qdrant integration **6 passed、0 skipped**，只使用有獨立名稱的 synthetic test collections；測後列出 collection，只剩正式 collection。測試驗證重跑、payload、錯誤維度與 metric、模型 revision、資料 release 及缺少 metadata 均在寫入前被拒絕。
- 從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'`，**120 passed、5 deselected**，含一則既有 Starlette TestClient 棄用警告。新增離線測試涵蓋 artifact 毀損、順序與模型 revision。API CI 從 `backend/` 收集離線測試。MySQL CI 使用 GitHub Actions 的 `services.mysql`，本機 MySQL 測試仍以指定 `mysql` 的 Compose 指令啟動。
- 此次持久化驗收範圍是單機服務重啟。備份還原、分散式部署、跨 DB benchmark、dense retrieval 品質與 latency 評估尚未執行。

#### Qdrant integration CI

在 CI 新增獨立 job，沿用現有 push、pull request 與手動觸發條件。GitHub Actions 為該 job 啟動暫時的 Qdrant 1.16.3 service。Runner 從 repo 根目錄安裝固定 client 與 pytest，等 `/readyz` 後執行 `python -m pytest evaluations/rag/integration/test_qdrant_ingestion.py --junitxml="$report"`。JUnit 驗證要求至少有一個測例且零 skip。仍使用合成向量，API 和 MySQL job 沿用原測試方式。

本機 `actionlint .github/workflows/ci.yml` 通過。用本機 Qdrant 1.16.3 執行 workflow 的就緒檢查、pytest 與 JUnit 驗證，結果為 **6 passed、0 skipped**。GitHub Actions runner 尚未執行此變更。

### Week 2.3 — Dense retrieval baseline

2026-11-25（Asia/Taipei）執行正式 baseline。沿用 `week2.2-retrieval-set-v1`（30 題 approved，61 筆證據）、154 筆文件向量及 `danceflow_week2_3_dense_v1`。CLI 在查詢前核對 lock、artifact 雜湊、模型 revision、collection metadata、全量 UUID、payload 和向量。執行唯讀查詢，文件向量沿用第一階段產物。

- Qwen/Qwen3-Embedding-0.6B revision `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`。在 Apple M4 Pro 使用 CPU／float32、4 threads、1024 維及 L2 normalization。查詢沿用 smoke test 的完整 `QUERY_PROMPT`，含 instruction 與 special tokens，計數時停用 truncation。30 題最大 54 tokens，低於 512 上限，暖機三筆的輸入分別為 34、38、37 tokens。
- Qdrant 1.16.3、client 1.16.2，REST `query_points`、`exact=True`、cosine、top-5。每題與本機文件向量的 dot product 比對。分數絕對誤差門檻為 `1e-6`，排名差距在相同容差內可互換，包括第 5／6 名。30 題通過，實測最大分數誤差約 `1.01e-7`，30 題順序一致，零題在第 5／6 名落入容差。
- 評分以 Qdrant 實際前五名為準。只要命中任一最小充分方案的成員就計入「充分方案成員命中」。至少完整涵蓋一組才計入「最小充分方案完成」。逐題二元計分，各方案外層 OR、內層 AND，沿用 overlap 等價替代。Partial 和 supplemental 只用於診斷，充分方案完成衡量的是檢索到的證據。

| 分組 | 充分方案成員命中@5 | 最小充分方案完成@5 |
| --- | --- | --- |
| 整體 | 29/30（96.7%） | 29/30（96.7%） |
| 繁中 | 15/15（100%） | 15/15（100%） |
| 英文 | 14/15（93.3%） | 14/15（93.3%） |

唯一未完成題為英文 `pilot-arm-wave`。前五名中 3 筆是已標註 partial，包括同影片的前置段和兩段文章 drill。唯一最小充分方案的影片段（ID 尾碼 `0003`）未進前五。觀察到近主題的動作拆解及練習提示佔據前五，核准的完整動作步驟未被取回。命中多段 AND 方案成員但缺其他必要段落的題數為 0，完全沒有命中任何已標註證據的題數為 0。此次兩項指標恰好同值，仍各自計分。

固定 3 次暖機後，依資料集順序串行測量 30 題各一次，暖機不計入。P50／P95 在排序後按零起算索引 `(n - 1) × p` 線性插值。

| Latency 階段 | n | P50 (ms) | P95 (ms) |
| --- | ---: | ---: | ---: |
| Query embedding，含 encode 中的 tokenization、推論與正規化 | 30 | 73.15 | 88.90 |
| Qdrant client 往返，含 REST 請求與回應解析 | 30 | 7.66 | 11.76 |
| 端到端，從 query 編碼到建好 top-5 結果 | 30 | 82.73 | 96.99 |

模型載入 1.488 s；語料、產物與 collection 驗證 0.195 s；全題 token preflight 0.004 s；逐題結果驗證、dot product 對照與計分合計 0.174 s，均另列。此次是 154 筆、單機 exact、無並行的 warm run，P95 對少量高延遲樣本敏感。繁中與英文各 15 題，語言分組差距只有一題；這次結果的品質結論限於已核准的題目與證據。

從 repo 根目錄執行，exit 0。產物為 Git 忽略的 `local/week2.3/dense/baseline-20261124T165129014791Z.json`（檔名為 UTC），含每題 ID、排名、score、來源 payload、計分與延遲。每次執行寫入新的時間戳檔案。

```sh
artifact_dir=evaluations/rag/local/week2.3/embeddings/cb6d84b8fdaf7a6b14e0c0398a32acdcea45936ed668ab9ed40ac97701203f14
HF_HUB_CACHE=evaluations/rag/local/hf-cache HF_HUB_OFFLINE=1 \
  evaluations/rag/local/.embedding-venv/bin/python -B evaluations/rag/evaluate_dense.py --artifact "$artifact_dir"
```

- 從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'`，**131 passed、5 deselected**，含一則既有 Starlette TestClient 棄用警告。新增 11 個離線案例涵蓋 OR／AND、overlap 替代、partial、near ties、排名錯誤及 query token preflight。真實 Qdrant 依既有 CI 步驟執行 `python -m pytest evaluations/rag/integration/test_qdrant_ingestion.py --junitxml="$report"`，**7 passed、0 skipped**，新增案例確認固定向量、精確排名及 payload。JUnit 檢查通過。

- Week 2.3 [PR #6](https://github.com/HaoHaola/danceflow-ai/pull/6) 的 [CI run 45862328146](https://github.com/HaoHaola/danceflow-ai/actions/runs/45862328146) 已完成，API tests、MySQL integration tests、Qdrant integration tests 均為 `success`。PR 以 merge commit `76a0b3e4deaab5469e8bb8a0d9d5eae54c28e7e6` 進入 `main`。此 CI 結果對應 Week 2.3，五題生成結果下一步仍是人工評分及引用核對。

下一個獨立比較可先固定模型及標註，量測該題充分段落的完整排名，再比較 `k=5` 與 `k=10` 的方案完成率及額外上下文成本。原始 top-5 baseline 保留。

### Week 2.3 — 看過 baseline 後的 k 值與排名診斷

2026-11-26（Asia/Taipei）。這是同一批 30 題的事後探索，品質結論限於這批題目。沿用原 baseline 的 lock、154 筆文件向量、collection、固定 Qwen revision 與 `QUERY_PROMPT`。維持 CPU／float32、L2 normalization、exact cosine 和 `1e-6` 比對容差。每題重新編碼 query 一次、查詢一次 exact top-10，以同一排名的前綴比較 k。Arm Wave 以同一 query 向量額外取得 154 筆完整排名。30 題前綴與完整排名都通過本機 dot product 對照，最大分數誤差約 `1.01e-7`。30 題的 top-5 前綴與原 baseline 一致，Arm Wave 的 top-10 也與完整排名前十筆一致。

| k | 分組 | 充分方案成員命中 | 最小充分方案完成 |
| ---: | --- | ---: | ---: |
| 3 | 整體 | 28/30（93.3%） | 28/30（93.3%） |
| 3 | 繁中 | 15/15（100%） | 15/15（100%） |
| 3 | 英文 | 13/15（86.7%） | 13/15（86.7%） |
| 5 | 整體 | 29/30（96.7%） | 29/30（96.7%） |
| 5 | 繁中 | 15/15（100%） | 15/15（100%） |
| 5 | 英文 | 14/15（93.3%） | 14/15（93.3%） |
| 10 | 整體 | 30/30（100%） | 30/30（100%） |
| 10 | 繁中 | 15/15（100%） | 15/15（100%） |
| 10 | 英文 | 15/15（100%） | 15/15（100%） |

k=3 未完成 `pilot-arm-wave`、`draft-hip-hop-shift-before-move`。k=5 只剩 `pilot-arm-wave`。k=10 全部完成。各 k 獨立依既有 OR／AND 規則計分，保留 overlap 的替代方案及 supplemental 診斷。

#### Arm Wave 完整排名

唯一最小充分方案需要 `youtube-arm-waves-inside-out:cef3e8ea0c9b1ba3:0003`，排名 **6**、cosine score **0.6106354**。k=3 和 k=5 均缺這段，k=10 已取回。完成任一方案所需的最小 k 是 **6**，計算方式是先取每個 AND 方案內所需段落的最大排名，再從 OR 替代方案中取最小值。

| 排名 | Chunk ID | Score | 文字所提供的資訊 |
| ---: | --- | ---: | --- |
| 1 | `youtube-arm-waves-inside-out:cef3e8ea0c9b1ba3:0001` | 0.688655 | 介紹逐段拆解與維持起終點位置的視覺效果，未列出完整慢練順序。 |
| 2 | `youtube-arm-waves-inside-out:cef3e8ea0c9b1ba3:0002` | 0.678708 | 有放鬆手臂、肩起與肘外移，後續多靠指示語和視覺示範。這是外向練習的 partial。 |
| 3 | `steezy-how-to-learn-popping:47f727ef938599c5:0005` | 0.652435 | 引介 12 點拆解，這個文字段未列出各點。 |
| 4 | `steezy-how-to-learn-popping:47f727ef938599c5:0007` | 0.652355 | 逐點練習、放鬆手和對鏡檢查等提示，缺少完整順序。 |
| 5 | `steezy-how-to-learn-popping:47f727ef938599c5:0006` | 0.618547 | 提供慢速、原速、換邊與方向變化的拍數安排，預設已知道 12 點動作。 |
| 6 | `youtube-arm-waves-inside-out:cef3e8ea0c9b1ba3:0003` | 0.610635 | 可由文字找回向外四拍慢練，逐次帶出肩、肘、腕後回直，並保持手臂線條。 |

可觀察到第 5 與第 6 名分數差約 0.00791，超出浮點比對容差。前五筆提供拆解概念、局部動作或練習安排，核准的完整慢練步驟落在下一筆。可能原因是向量相似度偏好直接談拆解與練習的段落，而充分段的字幕含重複計數、口語及 ASR 雜訊。本輪沒有用消融實驗驗證模型對這些特徵的敏感度。

#### 候選文字成本

用固定 Qwen tokenizer 對每段 `embedding_text` 計數後相加，包含原有標題前綴，逐段計數時排除 special tokens，保留重疊文字的實際成本。數字代表候選池文字量，實際 LLM prompt 仍取決於選入哪些段落與組裝格式。

| k | 30 題候選 tokens 合計 | 每題平均 | 每題範圍 |
| ---: | ---: | ---: | ---: |
| 3 | 23,000 | 766.7 | 161–1,522 |
| 5 | 34,566 | 1,152.2 | 432–2,406 |
| 10 | 62,456 | 2,081.9 | 685–4,253 |

下一輪優先比較擴大 dense 候選池加 reranker。這批題目的充分證據已出現在 top-10，Arm Wave 只差一個順位。可檢驗 reranker 是否能把充分證據挑回較小輸出集合，再以新題驗證。BM25／hybrid 可留待檢查 dense 候選池內仍缺證據的案例。直接採用全部 10 段會比 5 段多約 81% 候選文字，本輪未衡量送入 LLM 的效果。

從 repo 根目錄執行，exit 0。逐題資料、完整排名與來源文字留在 Git 忽略的 `local/week2.3/dense/diagnostics-20261125T160435584392Z.json`，原 `baseline-*.json` 保留。

```sh
artifact_dir=evaluations/rag/local/week2.3/embeddings/cb6d84b8fdaf7a6b14e0c0398a32acdcea45936ed668ab9ed40ac97701203f14
HF_HUB_CACHE=evaluations/rag/local/hf-cache HF_HUB_OFFLINE=1 \
  evaluations/rag/local/.embedding-venv/bin/python -B evaluations/rag/evaluate_dense.py --artifact "$artifact_dir" --diagnose
```

從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'`，**133 passed、5 deselected**，一則既有 Starlette TestClient 棄用警告。新增 synthetic 測試覆蓋前綴、token 加總、OR／AND 與最小完成排名。 `git diff --check` 通過。

### Week 2.3 — Qwen reranker 開發評估

沿用已用於診斷的 30 題 approved 問題（繁中、英文各 15）及鎖定的 154 chunks。比較結果屬於開發評估。跑之前用 `git ls-remote` 確認分支 `feature/week2.3-dense-baseline` 的本機 HEAD 與遠端皆為 `a845ed9`，前一輪診斷有 5 個未提交檔案。GitHub Actions API 查該分支為 0 筆 runs。資料、原 baseline 與診斷結果以唯讀方式重用，每次實驗另寫一份帶時間戳的 local JSON。

官方模型與 tokenizer 固定為 `Qwen/Qwen3-Reranker-0.6B@e61197ed45024b0ed8a2d74b80b4d909f1255473`。既有 Python 3.13.3、PyTorch 2.8.0、Transformers 4.57.6、Sentence Transformers 5.1.2。檢查本機 5.1.2 的 CrossEncoder 載入器使用序列分類模型，官方的 CausalLM 模組整合屬於較新的版本。此輪採官方相容的 Transformers `AutoModelForCausalLM` forward，用固定 revision 的 `chat_template.jinja`，讀取最末位置的 `yes` 減 `no` logits 做相關性排序。這個差值與官方 yes/no 二分類 softmax 的正類機率有相同排序。 [Qwen 固定版本模型卡](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B/tree/e61197ed45024b0ed8a2d74b80b4d909f1255473) · [CrossEncoder 整合說明](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B/discussions/24)

官方預設 instruction 為 `Given a web search query, retrieve relevant passages that answer the query`。輸入為原 query 與 dense 已使用的 `embedding_text`，保留原來已存在的標題前綴。Reranker 只接收文字配對及固定 instruction。排序同分時保留原 dense rank。套件沿用原 venv。權重下載約 130.23 s，tokenizer／設定下載批次約 9.12 s。模型載入時間另計。

- Apple M4 Pro／24 GiB。第一次 MPS／float16、SDPA 的英文 smoke 相關分數為 10.375，無關分數為 NaN，流程停止。改用 MPS／float32、eager attention 後繼續，這次同時調整 dtype 與 attention，尚無法將初次失敗歸因於單一因素。
- 固定 batch size 2、最大長度 8192、左 padding、`logits_to_keep=1`、`use_cache=False`。實際 token 化包括固定模板、instruction、query、文件及模板特殊標記，padding 另外發生。過長時報出超量 token 數及候選序位，停止比較。候選文本量使用原 Qwen embedding tokenizer `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`，將各變體選中的原 `embedding_text` 依排名以兩個換行組裝後一起計數，不加入 special tokens。字元數採 Python Unicode `len()`。此處是文字代理量。
- 固定既有保存的 exact top-10 與原 top-5。查詢時逐題重新執行 CPU／float32 query embedding、Qdrant exact top-10 並核對 ID、文本、payload、原始分數及排名。一次 rerank 取兩個前綴，品質只計第一輪。每次執行先跑合成中英 smoke，再用 3 題各暖機一次。正式 30 題逐題串行，共 3 輪。每題以單次牆鐘量測完整流程，MPS scores 取回 CPU 後 synchronize 才結束計時。

#### 實測結果

MPS／float32 smoke 全數有限。英文相關／無關為 **10.377／−9.907**，繁中為 **5.309／−9.368**。300 組開發評估配對共有 **88,866** 個未 padding 的實際模板 tokens，平均每題 **2,962.2**，最長一組 **609**，零截斷。依每兩筆左 padding 的 batch 尺寸還原，共 **106,704** 個張量位置。兩個 rerank 輸出使用相同的十組分數。

下表每格依序為**成員命中／充分方案完成**，兩項各自計分。

| 輸出 | 整體 | 繁中 | 英文 |
| --- | --- | --- | --- |
| Dense top-3 | 28/30（93.3%）／28/30（93.3%） | 15/15（100%）／15/15（100%） | 13/15（86.7%）／13/15（86.7%） |
| Dense top-5 | 29/30（96.7%）／29/30（96.7%） | 15/15（100%）／15/15（100%） | 14/15（93.3%）／14/15（93.3%） |
| Dense top-10 | 30/30（100%）／30/30（100%） | 15/15（100%）／15/15（100%） | 15/15（100%）／15/15（100%） |
| Dense top-10 → rerank top-3 | 29/30（96.7%）／28/30（93.3%） | 15/15（100%）／14/15（93.3%） | 14/15（93.3%）／14/15（93.3%） |
| Dense top-10 → rerank top-5 | 29/30（96.7%）／29/30（96.7%） | 15/15（100%）／15/15（100%） | 14/15（93.3%）／14/15（93.3%） |

- **Top-3 同 k 比較。** 成員命中改善一題 `draft-hip-hop-shift-before-move`，其餘 29 題不變。充分方案完成救回同一題，但 `draft-dime-stop-versus-strobing` 退步，其他 28 題不變。後者需要兩段共同支持，rerank top-3 遺漏 `steezy-what-is-popping-dance:32283b36c08fadd5:0006`，rerank top-5 找齊。這是從 rerank top-5 縮到 top-3 唯一失去充分方案的題。
- **Top-5 同 k 比較。** 30 題兩項指標皆無升降。Arm Wave 的充分段仍為第 6，reranker 原始 logit 差為 **5.3917**，dense score 為 **0.6106354**。兩個分數使用不同尺度。候選池已包含充分段，但這次重排仍未把它選入前五。
- **相對 dense top-10。** Rerank top-5 遺失 Arm Wave 的充分方案，rerank top-3 再遺失 Dime Stop/Strobing 的第二段證據。結果只支持本次配對、模板與小型開發集的觀察。

| 輸出 | 總字元／每題平均 | 總代理 tokens／每題平均 |
| --- | ---: | ---: |
| Dense top-3 | 100,920／3,364.0 | 23,021／767.4 |
| Dense top-5 | 150,557／5,018.6 | 34,609／1,153.6 |
| Dense top-10 | 271,281／9,042.7 | 62,542／2,084.7 |
| Rerank top-3 | 91,428／3,047.6 | 20,909／697.0 |
| Rerank top-5 | 148,850／4,961.7 | 34,312／1,143.7 |

Rerank top-3 相對 dense top-10 減少 **66.30% 字元、66.57% tokens**，相對 dense top-3 減少 **9.41%、9.17%**。Rerank top-5 相對 dense top-10 減少 **45.13%、45.14%**，相對 dense top-5 減少 **1.13%、0.86%**。這次將選中文本組裝後再計數，前一輪 k 診斷則逐段加總。逐題絕對差異與改善／退步／不變清單保存在獨立產物。

| 項目（每項 n=90） | P50 (ms) | P95 (ms) |
| --- | ---: | ---: |
| CPU query embedding | 74.44 | 79.85 |
| Qdrant REST client 往返，exact k=10 | 8.85 | 16.92 |
| Dense 路徑全程，exact k=10 | 84.86 | 92.84 |
| 10 candidates 的 rerank（含 tokenize、forward、取回分數與排序） | 1,380.38 | 2,293.21 |
| 完整 query embedding → Qdrant k=10 → rerank | 1,464.01 | 2,382.72 |

P50／P95 對各階段的實測樣本線性插值。完整流程另以牆鐘計時。Dense top-3／top-5 品質用 k=10 前綴，未獨立量測搜尋 k=3 或 k=5。Rerank top-3 和 top-5 共用一次十段評分成本。Reranker 本機載入 **0.697 s**，query encoder **1.542 s**，下載另列。macOS Python process RSS 高水位 **3.84 GiB**。在載入、暖機及逐題後取樣，MPS current／driver allocation 的最高觀察值分別 **2.22／3.65 GiB**。這些值的範圍有重疊。MPS 取樣可能錯過推論中的瞬時峰值，未量測系統或 Qdrant 的峰值。

**保留原 dense baseline。** Rerank top-5 的充分方案沒有增益，相對同 k 只少 0.86% 代理 tokens。Top-3 雖少約 9.17% tokens，卻有一題多段證據退步，且與 top-5 承擔同一評分延遲。不以本開發集估計新題表現，回答與引用品質留待生成階段。

從 repo 根目錄執行，exit 0，並完成 30 題 × 3 輪核對。原 baseline 與診斷檔 SHA-256 事後比對相符。

```sh
export HF_HUB_CACHE=evaluations/rag/local/hf-cache
dense_dir=evaluations/rag/local/week2.3/dense
artifact_dir=evaluations/rag/local/week2.3/embeddings/cb6d84b8fdaf7a6b14e0c0398a32acdcea45936ed668ab9ed40ac97701203f14
HF_HUB_OFFLINE=1 evaluations/rag/local/.embedding-venv/bin/python -B \
  evaluations/rag/evaluate_reranker.py --artifact "$artifact_dir" \
  --baseline "$dense_dir/baseline-20261124T165129014791Z.json" \
  --diagnostics "$dense_dir/diagnostics-20261125T160435584392Z.json"
```

Git 忽略的結果位於 `local/week2.3/reranker/development-20261125T163120818499Z.json`。記錄完整排名、逐題五組指標與候選量、90 筆 latency、Git HEAD／工作目錄狀態、腳本雜湊、資料與候選檔雜湊，以及完整套件版本。從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'`，**136 passed、5 deselected**，一則既有 Starlette 棄用警告。API CI 的現有 pytest 自動收集三個新測例。這些測試使用合成資料，無需模型、MPS 或 Qdrant。遠端未執行本輪變更。

### Week 2.3 — Evidence-v1 instruction 對照

這個 instruction 是看過 Arm Wave 和 Dime Stop／Strobing 失敗案例後才設計的。沿用同一批 30 題 approved 題目，結果屬於開發評估。

原 default 保留為 `Given a web search query, retrieve relevant passages that answer the query`。本次只替換固定 Jinja 模板的 `<Instruct>`：

> Retrieve passages containing explicit textual evidence useful for answering the dance question, including definitions, movement sequences, or practice instructions. A passage may support only part of the question. Mere topic mentions or introductions to unavailable media are insufficient.

固定 `Qwen/Qwen3-Reranker-0.6B@e61197ed45024b0ed8a2d74b80b4d909f1255473` 與同 revision tokenizer、MPS、float32、eager attention、batch size 2、左 padding、8192 長度上限、無 truncation。沿用模板末位置的 yes 減 no logits 與 dense rank 同分規則。從鎖定 corpus 取原本的 `embedding_text`，核對 top-10、baseline top-5、default 原始排名與標註計分。分數重跑，由同一排序取 top-3 與 top-5。

小批中英文 smoke 先確認分數方向與有限值，再暖機三題。以已保存的 exact top-10 串行跑全 30 題三輪，rerank 計時含文字配對、tokenization、推論、同步取回分數與排序。只計第一輪品質。Query embedding、Qdrant 往返與端到端未重測。文字量沿用原 embedding tokenizer、雙換行組裝與排除 special tokens 的代理計數方式。

重現指令如下，從 repo 根目錄執行。

```sh
dense_dir=evaluations/rag/local/week2.3/dense
rerank_dir=evaluations/rag/local/week2.3/reranker
artifact_dir=evaluations/rag/local/week2.3/embeddings/cb6d84b8fdaf7a6b14e0c0398a32acdcea45936ed668ab9ed40ac97701203f14
HF_HUB_CACHE=evaluations/rag/local/hf-cache HF_HUB_OFFLINE=1 \
  evaluations/rag/local/.embedding-venv/bin/python -B evaluations/rag/evaluate_reranker.py \
  --instruction evidence-v1 --artifact "$artifact_dir" \
  --baseline "$dense_dir/baseline-20261124T165129014791Z.json" \
  --diagnostics "$dense_dir/diagnostics-20261125T160435584392Z.json" \
  --default-result "$rerank_dir/development-20261125T163120818499Z.json"
```

實際執行 exit 0，結果為 `local/week2.3/reranker/evidence-v1-20261125T173827948586Z.json`。各格依序為成員命中／充分方案完成。繁中和英文各 15 題，整體 30 題。

| 輸出 | 整體 | 繁中 | 英文 | 總字元／每題平均 | 總代理 tokens／每題平均 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dense top-3 | 28/30／28/30 | 15/15／15/15 | 13/15／13/15 | 100,920／3,364.0 | 23,021／767.4 |
| Dense top-5 | 29/30／29/30 | 15/15／15/15 | 14/15／14/15 | 150,557／5,018.6 | 34,609／1,153.6 |
| Dense top-10 | 30/30／30/30 | 15/15／15/15 | 15/15／15/15 | 271,281／9,042.7 | 62,542／2,084.7 |
| Default rerank top-3 | 29/30／28/30 | 15/15／14/15 | 14/15／14/15 | 91,428／3,047.6 | 20,909／697.0 |
| Default rerank top-5 | 29/30／29/30 | 15/15／15/15 | 14/15／14/15 | 148,850／4,961.7 | 34,312／1,143.7 |
| Evidence-v1 rerank top-3 | 29/30／29/30 | 15/15／15/15 | 14/15／14/15 | 99,025／3,300.8 | 22,692／756.4 |
| Evidence-v1 rerank top-5 | 29/30／29/30 | 15/15／15/15 | 14/15／14/15 | 148,767／4,958.9 | 34,178／1,139.3 |

- **同 k default。** Top-3 只有 `draft-dime-stop-versus-strobing` 的完成指標改善，成員命中全數持平。Dime Stop 定義段 `0006` 從第 4 到第 3，Strobing 的 `0013` 保持第 2，兩段都進前三。Top-5 全部題目兩項指標均持平。
- **同 k dense。** Top-3 只有 `draft-hip-hop-shift-before-move` 在兩項指標改善，其他 29 題均持平。Top-5 全部持平。這四項對照皆無退步，包含兩個焦點案例以外的 28 題。完整逐題清單存於 JSON `comparisons`。
- **Arm Wave。** 引介媒體的文章段 `0005` 從 default 第 1 降到第 5，仍在前五。影片充分段 `0003` 固定在第 6，因此 top-3、top-5 都沒有救回。
- **文字量。** Evidence-v1 top-3 相對 default top-3 多 8.31% 字元、8.53% 代理 tokens，相對 dense top-3 少 1.88%、1.43%。Top-5 相對 default top-5 少 0.06%、0.39%，相對 dense top-5 少 1.19%、1.25%。

Evidence-v1 的 300 組正式品質配對共 **98,466** 未 padding tokens，每題平均 **3,282.2**，最長 **641**，零截斷。與 default 相比多 9,600 tokens，每組多 32。三輪 90 筆同步 rerank 實測 P50 **1,517.45 ms**、P95 **2,422.48 ms**，以排序樣本線性插值。Default 前一輪 rerank 階段為 1,380.38／2,293.21 ms，跨輪差距是描述值。此次模型載入 1.819 s，另計。中英文 smoke 的相關／無關分數依序為 7.638／−12.213、2.968／−12.059，全部有限。

Evidence-v1 可保留為 top-3 的後續驗證候選。目前保留既有 dense baseline 與 default 設定。開發集 top-3 完成改善一題、top-5 無改善，Arm Wave 仍然漏掉，且每題 rerank 中位約 1.52 s。

SHA-256 已事後核對。

| 產物 | SHA-256 |
| --- | --- |
| 鎖定 dataset | `ac192e43f8450ffd2ce05e387aac48dcd31dffcccd5d1e236ada35f69e35f57b` |
| 原 top-5 baseline JSON | `74718bd81c9ec240d62518015a150a77568ab1dee4ce99fceeb1e72967c2e1bd` |
| 原 top-10 診斷 JSON | `11f78bf13109319c61d645e11061965ce0b721c2ac5d2ffe9b5165abc07de1cd` |
| 原 default rerank JSON | `58b84e84270a3e713a63fcb17f9d4cbb8f57498abc2cc07aa43015932531665b` |
| Evidence-v1 結果 JSON | `bb25fbcd1635b13de64eb07031a18dc5b7a8cb4146325f2ac319be918122ec35` |

從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider -m 'not mysql'`，**137 passed、5 deselected**，一則既有 Starlette 棄用警告。新增測試確認預設仍選原 instruction，顯式選項使用完整指定文字。 `git diff --check` 通過。結果保存在 Git 忽略的本機目錄。

#### Evidence-v2 部位與動作順序

在 evidence-v1 後只附加一句 `Treat descriptions of the relevant body parts and how they move together or in sequence as evidence for the queried movement, even when the movement itself is not named.` 沿用上方指令與同一批候選，把 `--instruction evidence-v1` 改成 `--instruction evidence-v2` 即可重現。中英文 smoke 通過，30 題共 300 組配對重跑一輪。模型、設定、候選、原題與計分均沿用。只與已保存的 evidence-v1 結果做逐題對照。

| 輸出 | Evidence-v1 成員／完成 | Evidence-v2 成員／完成 |
| --- | --- | --- |
| Top-3 | 29/30／29/30 | 29/30／28/30 |
| Top-5 | 29/30／29/30 | 30/30／30/30 |

Top-5 唯一改善是 Arm Wave，充分影片段由第 6 到第 5，媒體引介由第 5 到第 6。Top-3 唯一退步是 Dime Stop／Strobing 的充分方案，Dime Stop 定義由第 3 降到第 4，Strobing 仍第 2。其餘題目在同 k 的兩項指標持平。這是看過案例後在原 30 題上的開發實驗。

300 組共 107,766 個未 padding tokens，最長 672，零截斷。30 筆 rerank 階段計時 P50／P95 為 1,628.00／2,371.71 ms，本輪只跑一輪，未重測端到端。獨立結果為 Git 忽略的 `local/week2.3/reranker/evidence-v2-20261125T175608762090Z.json`，SHA-256 `c9e0a3be6eaac9259be67e4bdbbe203131ad57165b464b62915c1d2b8f0daffe`。原產物均保留。

從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_rag_reranker.py tests/test_rag_dense_evaluation.py`，17 passed，含一則既有棄用警告。`git diff --check` 通過。

#### Evidence-v3 比較題單側證據簡測

在 evidence-v2 後以一個空白加上 `For comparison questions, definitions and explanations of either individual concept are useful evidence, even when the passage does not mention the other concept. Do not favor a passage solely because it mentions multiple query terms.` 以上方對照指令改用 `--instruction evidence-v3` 重現。固定候選、設定與標註，只執行 v3 的一輪正式 300 組配對，另沿用原 runner 的 smoke 與暖機。使用保存候選，未重跑檢索。這是同一批 30 題的開發評估。

各格為成員命中／充分方案完成。Top-3 的 v1、v2、v3 依序為 **29/30／29/30、29/30／28/30、29/30／28/30**。Top-5 依序為 **29/30／29/30、30/30／30/30、30/30／30/30**。v3 相對 v2 各題兩項指標均持平。相對 v1，只有 Arm Wave 的 top-5 兩項改善，以及 Dime Stop／Strobing 的 top-3 完成退步。

v1→v2→v3 排名：Arm Wave 充分段 `0003` 為 6→5→5，媒體引介 `0005` 為 5→6→6。Dime Stop 定義 `0006` 為 3→4→4，Strobing `0013` 為 2→2→2。本次追加句未改善這批題目的指標。

正式配對最長 711 tokens，零截斷。單輪附帶 30 筆 rerank 計時，P50／P95 為 1,822.03／2,567.41 ms，未重測端到端。獨立 JSON 為 Git 忽略的 `local/week2.3/reranker/evidence-v3-20261125T180549478204Z.json`，SHA-256 `443f9dffcd9f3cc307d1711a0dd1bb72c58af77bd45bf535dafc740a20f45a7f`。從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_rag_reranker.py`，4 passed，含一則既有棄用警告。`git diff --check` 通過。

#### BGE reranker 開發對照

固定 `BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`，模型與 tokenizer 同 revision。使用原環境 Transformers 4.57.6、PyTorch 2.8.0，直接用 `AutoTokenizer` 產生 XLM-R 的 query/document pair，`AutoModelForSequenceClassification` 在 eval／inference mode 回傳單一分類 logit，按原始分數降序，同分按 dense rank。MPS／float32、eager attention、batch size 2。使用 BGE 的右 padding 與原始配對輸入。 [BAAI 固定版模型卡](https://huggingface.co/BAAI/bge-reranker-v2-m3/tree/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e)

鎖定 30 題、相同的原 query 與 `embedding_text`、已保存的 exact top-10。程式核對 dense 與舊 Qwen 候選、排名和既有標註，評分繼續使用原 OR／AND 規則。BGE tokenizer 逐組含 pair special tokens 預檢，300 組長度 53–592，模型及 tokenizer 共同上限 8,192。正式 30 題各一次，從同次排名切 top-3／top-5。token 代理量仍用原 embedding tokenizer 和雙換行組裝。這是重用同一批開發題的跨模型比較。

重現指令從 repo 根目錄執行。首次取得六個檔案共 **143.65 s**，另於離線執行時量測載入。

```sh
export HF_HUB_CACHE=evaluations/rag/local/hf-cache
evaluations/rag/local/.embedding-venv/bin/hf download BAAI/bge-reranker-v2-m3 \
  --revision 953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e \
  config.json tokenizer.json tokenizer_config.json sentencepiece.bpe.model special_tokens_map.json model.safetensors

d=evaluations/rag/local/week2.3
HF_HUB_OFFLINE=1 evaluations/rag/local/.embedding-venv/bin/python -B \
  evaluations/rag/evaluate_reranker.py --reranker bge \
  --artifact "$d/embeddings/cb6d84b8fdaf7a6b14e0c0398a32acdcea45936ed668ab9ed40ac97701203f14" \
  --baseline "$d/dense/baseline-20261124T165129014791Z.json" \
  --diagnostics "$d/dense/diagnostics-20261125T160435584392Z.json" \
  --default-result "$d/reranker/development-20261125T163120818499Z.json" \
  --evidence-v1-result "$d/reranker/evidence-v1-20261125T173827948586Z.json" \
  --evidence-v2-result "$d/reranker/evidence-v2-20261125T175608762090Z.json"
```

MPS smoke 通過，相關／無關 logit 為英文 3.668／−11.017、繁中 −1.851／−11.006。快取載入 **1.795 s**，smoke **1.126 s**（4 組），暖機 **3.655 s**（3 題、30 組）。正式 300 組共 72,838 個未 padding tokens，最長 592，零截斷。30 筆同步 rerank P50／P95 **624.16／1,076.44 ms**，包含 tokenization、推論、取回分數與排序，按排序樣本線性插值。未測端到端。Qwen v1 與 v2 既有階段 P50／P95 分別為 1,517.45／2,422.48 ms 與 1,628.00／2,371.71 ms，跨輪次比較為初步觀察。

各品質欄為成員命中／充分方案完成。

| 排名 | 整體 | 繁中 | 英文 | 總字元／每題平均 | 總代理 tokens／每題平均 |
| --- | --- | --- | --- | ---: | ---: |
| Dense 3 | 28/30／28/30 | 15/15／15/15 | 13/15／13/15 | 100,920／3,364.0 | 23,021／767.4 |
| Dense 5 | 29/30／29/30 | 15/15／15/15 | 14/15／14/15 | 150,557／5,018.6 | 34,609／1,153.6 |
| Dense 10 | 30/30／30/30 | 15/15／15/15 | 15/15／15/15 | 271,281／9,042.7 | 62,542／2,084.7 |
| Qwen v1 3 | 29/30／29/30 | 15/15／15/15 | 14/15／14/15 | 99,025／3,300.8 | 22,692／756.4 |
| Qwen v1 5 | 29/30／29/30 | 15/15／15/15 | 14/15／14/15 | 148,767／4,958.9 | 34,178／1,139.3 |
| Qwen v2 3 | 29/30／28/30 | 15/15／14/15 | 14/15／14/15 | 97,243／3,241.4 | 22,335／744.5 |
| Qwen v2 5 | 30/30／30/30 | 15/15／15/15 | 15/15／15/15 | 156,873／5,229.1 | 36,111／1,203.7 |
| BGE 3 | 29/30／29/30 | 15/15／15/15 | 14/15／14/15 | 111,981／3,732.7 | 25,761／858.7 |
| BGE 5 | 29/30／29/30 | 15/15／15/15 | 14/15／14/15 | 167,567／5,585.6 | 38,695／1,289.8 |

同 k 對照如下，其餘題目兩項均持平。

- **Dense → BGE。** Top-3 的 `draft-hip-hop-shift-before-move` 兩項改善。Top-5 無改善或退步。
- **Qwen v1 → BGE。** 兩個 k 都無改善或退步。
- **Qwen v2 → BGE。** Top-3 的 `draft-dime-stop-versus-strobing` 充分方案改善，成員無變化。Top-5 的 `pilot-arm-wave` 兩項退步。

| 必要或診斷段落 | Dense rank | Qwen v1 | Qwen v2 | BGE |
| --- | ---: | ---: | ---: | ---: |
| Arm Wave 影片充分段 `0003` | 6 | 6 | 5 | 6 |
| Arm Wave 文章媒體引介 `0005` | 3 | 5 | 6 | 5 |
| Dime Stop 定義 `0006` | 2 | 3 | 4 | 3 |
| Strobing 定義 `0013` | 1 | 2 | 2 | 2 |

BGE 相對同 k 的候選文字量都較高，例如相對 dense 代理 tokens 多約 11.90%／11.81%，相對 v1 多 13.52%／13.22%，相對 v2 多 15.34%／7.16%。本輪較快的 rerank 階段有實測支持。品質方面 BGE top-3 與 v1 持平、top-5 比 v2 少一題，保留既有預設。結果無法估計新題表現。

正式指令 exit 0。獨立產物 `local/week2.3/reranker/bge-20261126T131757550106Z.json`，SHA-256 `0eb50645a7a5937884629f8ebc11680a2304b1e842e3a1265a5c7f06800043a5`，含逐題候選、原始分數、排名、計分、延遲與輸入雜湊。從 `backend/` 執行 `.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_rag_reranker.py`，**5 passed**，一則既有棄用警告。`git diff --check` 通過。

### Week 2.4 檢索決策

目前 Week 2.5 CLI 採用 **dense exact top-10 → Qwen3-Reranker-0.6B（`evidence-v2`）→ top-5**。前述初始 Qwen default 實驗的保留 baseline 判斷是當時的歷史結論。最終設定使 Arm Wave 充分段由第 6 升至第 5，在固定開發集 top-5 完成 30/30，歷史 dense top-5 為 29/30。Evidence-v3 沒有增益。BGE 該輪 rerank 較快，但其 top-5 失去 Arm Wave 充分段，且平均選出 5,585.6 字元／1,289.8 代理 tokens，高於 v2 的 5,229.1／1,203.7。保留原 dense baseline 作歷史對照。計時為分輪觀察，BGE 及 evidence-v2/v3 未重測完整 retrieval 流程。

「成員命中」是取回任一最小充分方案的成員，「方案完成」是取回至少一組的所有必要成員。兩者衡量固定 30 題的 retrieval 證據，新題尚未驗證。選中文字量以字元與代理 tokens 報告，OpenAI 用量另依 API 回傳記錄。生成回答正確性與引用品質需由人工另行判定。

### Week 2.5 OpenAI 設定與 smoke test

`.env.example` 的 key 欄留空。根目錄 Git 忽略的 `.env` 由共用 dotenv loader 載入，模型預設 `gpt-6.1-terra`。使用者已確認 在 `backend/` 執行的 `.venv/bin/python -m app.smoke_openai`的真實測試成功。Smoke 使用 Responses、reasoning effort none、256 output tokens、30 秒 timeout 與零重試。缺 key 在發送前退出，API 錯誤只顯示 HTTP 狀態與例外類型。使用者確認未附原始 smoke 數值。

### Week 2.5 單題 RAG CLI

- 輸入為鎖定的 `week2.2/batch-headings-v2` 154 段，批次 SHA-256 `ab88dba3eba8486c83d5615fa12cdcd99ced80264d942b9f2689f6e8516ed9d4`。使用既有 embedding artifact `cb6d84b8fdaf7a6b14e0c0398a32acdcea45936ed668ab9ed40ac97701203f14`，唯讀驗證 `danceflow_week2_3_dense_v1` 的 payload、向量及 metadata。CLI 讀取 corpus 與 artifact，評估題檔並未載入。
- Query encoder 為 Qwen3-Embedding-0.6B @ `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`，CPU／float32、既有 query prompt、L2 normalization、exact cosine top-10。Qwen3-Reranker-0.6B @ `e61197ed45024b0ed8a2d74b80b4d909f1255473` 用 MPS／float32、batch size 2 和 `evidence-v2` instruction，取 top-5。兩個階段沿用 Week 2.4 設定，讓本輪驗證聚焦在 evidence context 與回答生成的串接。
- Generation prompt 為 `week2.5-generation-v1`。Responses API 使用 `gpt-6.1-terra`，reasoning effort `none`，輸出上限 1500 tokens，timeout 60 秒，重試 0 次。Prompt 要求標示教材引用，並分開呈現練習補充。

指定問題「我做 bounce 時看起來很僵硬，練習時應該注意哪些身體動作？」先執行 README 的 dry-run，再執行一次真實 RAG。兩次 sources 一致。JSON 檔在 Git 忽略的 `local/week2.5/bounce-dry-run.json` 和 `local/week2.5/bounce-live.json`，含完整來源文字、排名、設定與原始計時。

| 階段 | Dry-run（ms） | 真實 RAG（ms） |
| --- | ---: | ---: |
| 語料與 collection 驗證 | 196.425 | 179.090 |
| Encoder 載入與問題驗證 | 1564.141 | 333.667 |
| Reranker 載入 | 2531.742 | 584.891 |
| Query embedding | 406.237 | 159.390 |
| Qdrant 查詢 | 21.041 | 15.297 |
| Rerank | 1901.475 | 1872.677 |
| Context 組裝 | 0.079 | 0.077 |
| 生成與引用編號檢查 | 未執行 | 11451.505 |
| CLI 量測總耗時（從依賴匯入後起算） | 6621.273 | 14596.789 |

- API 回傳 `gpt-6.1-terra`、`completed`，無中斷原因。輸入 2,457 tokens（cache hit 0、30 分鐘 cache write 2,454），輸出 341 tokens（reasoning 0），總計 2,798。
- 回答引用 [S1] 和 [S2]，查表均存在。逐段核對，膝蓋彎曲與臀部下沉再回升、用腳尖輔助平衡、在「and」腳尖落地，以及換邊節奏都有字幕描述。先不加手是從影片先練腿的教學順序推得。照鏡子、錄影及呼吸屬獨立練習建議。本輪只核對單題，未執行 30 題生成評估。
- 從 `backend/` 執行 `env -u OPENAI_API_KEY PYTHON_DOTENV_DISABLED=1 .venv/bin/python -m pytest -m 'not mysql'`，**148 passed、5 deselected**，一則既有 Starlette TestClient 棄用警告。新增 10 案例使用合成資料與 mocks。用同樣環境變數透過 FastAPI TestClient 請求 `GET /health` 得 200。 `actionlint` 和 `git diff --check` 通過。遠端 GitHub Actions 與 MySQL 整合測試未執行。

### Week 2.5 generation 評估 pilot v1 標註草稿（歷史）

- 輸入為鎖定的 `week2.2-retrieval-set-v1`（dataset SHA-256 `ac192e43f8450ffd2ce05e387aac48dcd31dffcccd5d1e236ada35f69e35f57b`）與 `week2.2/batch-headings-v2`。從原五題逐字保留 ID、題文及語言，把 generation 的最低回答要求、參考方案及 0／1／2 錨點與 retrieval 的相關性標註分開。
- 本機草稿為 `local/week2.5/generation-pilot-v1/dataset.json` 與同目錄的 `review.md`。五題都是 `needs_review`，reviewer、reviewed_at、實際分數與 RAG 檢查結果留空。Arm Wave 的向外慢練是完整可用的回答方式，12-point 方案以已知點位或另有示範為前提。Bounce 教材供自查，個人原因仍待觀察。
- 執行 `PYTHONPATH=. python3 -B /tmp/danceflow_validate_generation_pilot.py`，重讀草稿和鎖定 release，驗證 5 題原文一致、18 個參考方案、27 個定位（22 個 chunks、9 個來源）、45 個評分錨點及留空欄位。每個定位用既有 `locations()` 重算，核對到 clean block 或 cue。執行 `python3 -B evaluations/rag/validate_retrieval_pilot.py`，確認原 release 仍為 30 題 approved、61 筆證據、15 個來源、154 個 chunks。Release lock 無 diff，`git diff --check` 通過。
- RAG 引用存在性、內容支持、漏引與補充誤歸屬獨立記錄。LLM-only 無教材引用時記 N/A。付費 API、回答生成、模型分數及回答比較均未執行。

### Week 2.5 五題核准版與成對生成

- 使用者於本次對話確認修訂，登錄時間為 2026-11-27T00:30:25+08:00。核准版本 `week2.5-generation-pilot-v1-approved.1`，dataset SHA-256 `e047e457424c69d0100028696af79a1fd16c1f13d91b4bbb77a83b7ec96e4473`，review SHA-256 `2a4c98e5adda7d6fc96c08e78894e60ea2bf1b7f832d31cdfb6a0fac81c5a90e`。本機 `local/week2.5/generation-pilot-v1/generation-pilot-v1.lock.json` 記錄兩個雜湊與原 retrieval lock 雜湊。
- 空白或完全無關直接三項給 0。有相關內容時，Correctness 依實際技術說法判定，遺漏與含糊由完整性和實用性判定。引用支持與教材歸屬獨立，方案標示教材內容或整理出的練習安排。逐題更新雙腳 bounce、Arm Wave 外部點序、Musicality 的選擇性說法、Popping Hit 可操作檢查及 Freestyle 的概念轉動作錨點。
- `answer.py --mode llm-only` 以 `week2.5-llm-only-v1` 只傳原題與指示。RAG 沿用原 prompt `week2.5-generation-v1`、exact dense top-10、Qwen3-Reranker-0.6B 的 `evidence-v2` 及 top-5。兩者沿用 OPENAI_MODEL、reasoning effort none、1500 output tokens、60 秒與零重試。Runner 只從鎖定資料擷取原題傳給 CLI。
- 從 repo 根目錄執行 `PYTHONPATH=. python3 -B /tmp/danceflow_generate_pairs.py --validate-only` 驗證核准版、原五題、27 筆定位及空白評分欄位。既有 `python3 -B evaluations/rag/validate_retrieval_pilot.py` 驗證原 release 仍為 30 題、61 筆證據、154 個 chunks，原 lock 無 diff。從 backend 執行 `env -u OPENAI_API_KEY PYTHON_DOTENV_DISABLED=1 .venv/bin/python -m pytest -m 'not mysql'`，151 passed、5 deselected，一則既有 Starlette 棄用警告。`git diff --check` 通過。
- 實際按固定順序執行五題各一筆 RAG 與 LLM-only，10 筆均為 `completed` 且有非空文字，API 模型均為 `gpt-6.1-terra`。零重試、零失敗、零截斷。總用量 10,359 input、2,995 output，合計 13,354 tokens。RAG 每題有五筆來源，引用編號檢查未發現表外編號。實質支持與漏引留待人工審查。
- `local/week2.5/generation-pairs-v1-approved.1/` 保存逐模式 JSON、run manifest 與完整 `review.md`。CLI 計時與程序 wall time 分列。未自動評分、未使用 LLM judge、未執行完整 30 題。
- 下一步是人工審查五題回答與引用。FastAPI 問答 endpoint 與 Streamlit 介面尚未實作。此 feature branch 單獨推送不會觸發現行 workflow，這批改動的遠端 CI 尚未執行。

### Week 2.5 pilot 評分與 RAG HTTP endpoint

- ChatGPT 協助審查，使用者於對話確認。核准版 `week2.5-generation-pilot-v1-approved.1` 的 10 筆成對回答，三項分數皆為 2／2／2。本機 `local/week2.5/generation-pairs-v1-approved.1/scores-v1.json` 與該目錄的 review 保存分數、理由及引用備註。核對前後 SHA-256，鎖定 rubric 與十個原始生成 JSON 均一致。這批 pilot 的三項分數未呈現 RAG 品質提升。RAG 提供可追溯依據，補充例子仍需核對歸屬。
- `POST /api/v1/knowledge/ask` 與 CLI 共用現有 retrieval、context、prompt 及 OpenAI 設定。每程序延遲載入並重用 embedding encoder 與 reranker。同步 route 由 worker thread 執行，同一程序內用 lock 序列化模型與生成工作。保留 512-token preflight，HTTP 邊界另限制去掉頭尾空白後 2,000 字元。
- 本機 `/docs` HTTP 200，OpenAPI 包含 POST 路由。2026-11-27 對 bounce 送一次真實 HTTP 問答，回 200、`gpt-6.1-terra`，五筆來源，2,457 input／393 output／2,850 total tokens。檢索 502.140 ms、rerank 2,008.823 ms、context 0.144 ms、生成與引用編號檢查 12,953.008 ms、service total 22,573.258 ms、client wall 23,098.934 ms。這是首筆冷啟動，service total 包含語料驗證、模型載入及請求處理，從 `RagService.ask()` 內 Qdrant client 模組匯入後起算。原始 HTTP 結果另存 `local/week2.5/api-smoke-v1.json`。
- 從 `backend/` 執行 `env -u OPENAI_API_KEY PYTHON_DOTENV_DISABLED=1 .venv/bin/python -m pytest -m 'not mysql'` 為 167 passed、5 deselected，有一則既有 Starlette TestClient 棄用警告。遠端 CI、真實 warm request、完整 30 題生成評估未執行。

### Week 2.5 Streamlit 單題介面驗證

- 前端只透過既有 `POST /api/v1/knowledge/ask`，沿用 154 段、dense exact top-10、Qwen3-Reranker-0.6B `evidence-v2`、top-5 和 `week2.5-generation-v1`。表單每次提交最多一次 HTTP 請求，120 秒 timeout，Session State 保存成功回應。此次介面驗證的請求未列入 generation 評分。
- 2026-11-27 在相同 backend 程序上，AppTest 實際提交繁中 bounce 和英文 Arm Wave 問題各一次。兩筆均回 HTTP 200、`gpt-6.1-terra`，各顯示完整回答、五個來源連結及執行資訊。最後一次 rerun 保留結果，呼叫總數仍為兩次。Streamlit 首頁及 backend health 的 HTTP 檢查均回 200。未操作瀏覽器 UI。
- 首次／後續的 frontend HTTP wall time 為 21,645.343／8,931.900 ms，backend total 為 21,141.291／8,919.243 ms，後續回應無模型載入計時欄位。首次用量 2,457 input／293 output／2,750 total tokens，後續 2,429／234／2,663。問題和生成長度不同，這兩筆是觀察值。獨立結果 `local/week2.5/streamlit-smoke-v1.json`。
- 在 `frontend/` 執行 `.venv/bin/python -m pytest` 為 9 passed。在 `backend/` 執行 `env -u OPENAI_API_KEY PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m pytest -m 'not mysql'` 為 167 passed、5 deselected，一則既有 Starlette TestClient 棄用警告。`actionlint` 及 `git diff --check` 通過。遠端 CI 與完整 30 題 generation 評估未執行。

### Week 2.6 Generation 標註擴充

- 輸入為 `week2.2-retrieval-set-v1` 和 `week2.5-generation-pilot-v1-approved.1`，並沿用原封存 corpus、rubric 及引用檢查政策。新增版本 `week2.6-generation-annotations-v1`，dataset SHA-256 `28bf7463fa862a1727ed88124e7209698c0e3ad03ef3f8c380b60427e5f04080`。JSON 和人工預覽保存在 Git 忽略的 `local/week2.6/generation-annotations-v1/`。
- 同批 30 題的 ID、題文、語言逐筆相符。五題沿用核准標註，原核准紀錄透過 `pilot_release` 保留，25 題新標註均為 `needs_review`。此版本的 reviewer、reviewed_at、實際評分及 RAG 檢查欄留空。原 pilot dataset、preview 的鎖定 SHA-256 再驗證一致。
- 逐題查閱原評估證據與所在段落後起草意圖、最低要求、替代方案和評分錨點。證據以實際 chunk 範圍映射至 clean block/cue。引用支持異於答案正確性，教材明示、合理推論與自行設計練習分別標記，字幕與出處不足列待確認。
- `PYTHONPATH=. python3 -B /tmp/danceflow_week26_build.py --validate-only` 從磁碟重讀草稿並驗證結構、參考 ID、28 個新增證據錨點、115 筆 block/cue 定位及 225 個新增評分錨點。既有 `python3 -B evaluations/rag/validate_retrieval_pilot.py` 通過。未呼叫付費 API、未生成回答、未評分。

### Week 2.6 Generation 標註核准版

- 使用者於 2026-11-27（Asia/Taipei）核准新增 25 題。核准版 `week2.6-generation-annotations-v1-approved.1` 位於 `local/week2.6/generation-annotations-v1-approved.1/`，含 `dataset.json`、`review.md` 和 `generation-annotations-v1.lock.json`。Dataset SHA-256 為 `936ed080150a5ca7a1a76f8f9b5be29e0f515ea84f43c1a86c004b754d86005f`，review SHA-256 為 `1bd65c62d3cd1e1ab97d35fbb4d98c5bb33441e3373442ed540776a315f3956e`。鎖記錄原草稿、pilot 溯源及 retrieval release lock 雜湊。
- Milking 的四拍、換路徑列為選答，必答為兩姿勢間慢速、連續、受控的過渡，可執行性檢查起終點與重複方式。Foundation 的至少兩種動作和跟拍方法是評估約定，教材例子與自行設計組合分列。Clothing 的教室鞋規另標為情境建議。全稿將未確認事實、引用歸屬與可證實的事實錯誤分開。
- `PYTHONPATH=. python3 -B /tmp/danceflow_week26_approve.py --validate-only` 通過，核對 30 題 ID、題文、語言、核准狀態及留空欄位，重新映射 28 個新增證據錨點、115 筆 block/cue 定位，並驗證原草稿與 pilot 雜湊及核准版鎖。尚未執行 30 題生成、品質評分或回答引用檢查。

### Week 2.6 新增 25 題成對生成

- 2026-11-27（Asia/Taipei）使用 `week2.6-generation-annotations-v1-approved.1`，dataset SHA-256 `936ed080150a5ca7a1a76f8f9b5be29e0f515ea84f43c1a86c004b754d86005f`。執行前驗證鎖定檔、題目狀態及 Week 2.5 prompt 文字與設定一致。生成端只取得原題、固定 prompt 與 RAG 即時取回的 context。
- 設定為 `gpt-6.1-terra`、reasoning `none`、輸出上限 1500、timeout 60 秒、零重試。RAG `week2.5-generation-v1` 採 exact dense top-10 → Qwen3-Reranker-0.6B `evidence-v2` → top-5，單一服務程序重用模型。LLM-only `week2.5-llm-only-v1` 不提供教材、檢索或搜尋，最多兩筆同時執行。兩模式重疊執行，批次牆鐘約 163 秒。
- 共執行 50 次，兩種模式各 25 筆 completed、0 失敗、0 截斷。逐題 runner wall time 的 P95 採線性插值。以下用量為 API 回傳值。

| 模式 | 輸入 tokens | 輸出 tokens | 總 tokens | 每題 P50／P95（秒） | 逐題耗時加總（秒） |
| --- | ---: | ---: | ---: | ---: | ---: |
| RAG | 46,987 | 3,115 | 50,102 | 5.734／10.181 | 162.900 |
| LLM-only | 2,235 | 3,260 | 5,495 | 3.499／8.112 | 110.321 |

- RAG 的 query embedding、Qdrant、rerank P50 分別為 80.470、10.370、1,730.178 ms。生成與機械引用檢查 P50 為 RAG 3,794.878 ms，LLM-only 3,499.326 ms。實測受模型載入及兩模式重疊影響。用量、延遲與通過編號檢查均未用於推論答案品質。
- 本機 `local/week2.6/generation-pairs-v1-approved.1/` 保存 50 個逐筆 JSON、`run.json`、`summary.json` 和 `review.md`。執行後重讀確認題面、版本、空白評分欄與機械引用檢查一致，兩種模式均無表外編號。原五題沿用 `week2.5-generation-pilot-v1-approved.1` 的既有結果，舊批次 manifest 與十份原始 JSON 雜湊一致。本批人工品質評分和引用判定未執行。

### Week 2.6 八點 body wave 原位修訂及重測

- 2026-11-28（Asia/Taipei）使用者核准。保留 `draft-body-wave-path`，將題目改為提供八點順序後要求拆練。必答為單點控制、分段、雙膝跨側與連續串接，實用性要求可跟做的慢練與重複。鏡子、錄影、數拍與速度為選答。教材明示、合理推論與自設練法分列，待查事實與引用支持獨立。
- 核對 STEEZY 原始 HTML、reader Markdown、clean blocks 43、44、46、49、50 和 chunk 字元定位。已有 `0009` 分段練習與 `0010` isolation／完成全波浪，兩段合為最低充分的教材練習框架。`0008` 路徑只列補充。教材未明示膝間精確承重或關節角度。原始快照、清理、切段、154 個 chunk IDs、embedding 與 Qdrant collection 均沿用。Artifact 驗證明確綁定原 embedding release 的 canonical hash，仍核對現行完整 corpus、fingerprint、映射、向量及 collection metadata。
- Retrieval dataset SHA-256 更新為 `2302b2b7d39b11f51c3d04500fe133ada84d326d5a1af57c20261c82bba6f0ee`，共 30 題及 63 筆證據。Generation 核准版 SHA-256 更新為 `67824032012bb22414e31f9655848ea0e8effdce51028311ad2060e463ed80c3`，原版本名稱與 pilot 溯源保留。重讀兩份標註核對 30 題 ID、原文、語言、證據定位與鎖定。
- Wave 新題 exact dense 第 2／5 名為 `0010`／`0009`。Dense top-5 和 top-10 皆完成，`evidence-v2` rerank top-5 留下 `0009` 而遺漏 `0010`，因此成員命中但充分方案未完成。舊版 30 題 retrieval 指標只適用原題及舊 hash，新版未重跑整批 retrieval。未修改其他題的證據或生成結果。
- 本機 `local/week2.6/generation-pairs-v1-approved.1/` 原位更新 wave 的兩個結果與 run、review、summary，另存 `wave-retrieval.json`。以原 prompt 和設定向 `gpt-6.1-terra` 送兩筆，均 completed，零重試。RAG 1,169 input／559 output／1,728 total tokens、runner 15.777 秒。LLM-only 146／545／691、runner 12.037 秒。RAG 的模型在唯讀 preflight 已載入，重測耗時為 warm。兩筆機械引用檢查均無表外編號，人工結果留空。
- 現行 30 題有效結果為 60 筆，兩種模式各 30 完成、0 失敗、0 截斷，共 59,499 input／10,221 output／69,720 total tokens。歷次評估生成含原 pilot、第一輪 25 題與 wave 重測共 62 次、60,896／10,474／71,370 tokens，未含其他 smoke。舊 wave 用量只留在歷次批次加總。保留原五題執行來源，舊 wave 兩份結果原位更新。
- 離線執行 `python3 -B evaluations/rag/validate_retrieval_pilot.py`、修訂 lock／prompt 交叉檢查及 `git diff --check` 均通過。從 backend 執行 `env -u OPENAI_API_KEY PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m pytest -m 'not mysql'` 為 168 passed、5 deselected，一則既有 Starlette 棄用警告。

### Week 2.6 修訂題庫的 evidence-v3-practice 對照

2026-11-28（Asia/Taipei）。此 30 題是調整 instruction 的開發集。新候選只在 v2 後追加通用的練習證據優先規則，命名 `evidence-v3-practice` 以保留舊 `evidence-v3` 歷史紀錄。修訂後 wave 與其餘題目均新取 exact dense top-10，舊快取 hash 不符，未復用。逐題用本機 dot product 驗證排名及分數。每題兩個 instruction 共用候選、排序規則與文字，reranker 只讀問題和候選的 `embedding_text`。評分在推論後獨立執行。

沿用同一個已驗證的 154-chunk artifact、Qdrant collection、Qwen3-Embedding-0.6B CPU／float32 與 Qwen3-Reranker-0.6B MPS／float32。Reranker 模型留在同一程序，沿用 batch size 2、eager、固定模板、無截斷。兩版各暖機三題，再交替每題先執行的版本，測量每題各一次。Warm 計時含準備配對、tokenization、同步推論及排序。選中文本使用 `embedding_text` 以兩個換行串接，使用固定 embedding tokenizer、不含 special tokens 估算，無 OpenAI 用量意義。

Dataset SHA-256 2302b2b7d39b11f51c3d04500fe133ada84d326d5a1af57c20261c82bba6f0ee
Result SHA-256 70e163c0190b90aaa4e36685ff1e1e03ea4e99c588eea3a647b96db1fe32afa4

Encoder 載入 0.433 s。Reranker 載入 0.763 s。

#### 指標（成員命中／充分方案完成）

| 模式 | 整體 | 繁中 | 英文 | 字元合計／平均 | 代理 tokens 合計／平均 |
| --- | --- | --- | --- | ---: | ---: |
| dense_3 | 28/30／27/30 | 15/15／14/15 | 13/15／13/15 | 100,905／3,363.5 | 22,976／765.9 |
| dense_5 | 29/30／29/30 | 15/15／15/15 | 14/15／14/15 | 150,155／5,005.2 | 34,485／1,149.5 |
| evidence-v2_3 | 29/30／27/30 | 15/15／13/15 | 14/15／14/15 | 97,243／3,241.4 | 22,335／744.5 |
| evidence-v2_5 | 30/30／29/30 | 15/15／14/15 | 15/15／15/15 | 156,312／5,210.4 | 35,929／1,197.6 |
| evidence-v3-practice_3 | 29/30／27/30 | 15/15／13/15 | 14/15／14/15 | 102,285／3,409.5 | 23,374／779.1 |
| evidence-v3-practice_5 | 29/30／28/30 | 15/15／14/15 | 14/15／14/15 | 151,427／5,047.6 | 34,820／1,160.7 |

#### V3 相對同 k 的逐題變化

| 比較 | 成員救回 | 成員退步 | 方案救回 | 方案退步 |
| --- | --- | --- | --- | --- |
| dense_3 → evidence-v3-practice_3 | draft-hip-hop-shift-before-move | 無 | draft-hip-hop-shift-before-move | draft-dime-stop-versus-strobing |
| evidence-v2_3 → evidence-v3-practice_3 | 無 | 無 | 無 | 無 |
| dense_5 → evidence-v3-practice_5 | 無 | 無 | 無 | draft-body-wave-path |
| evidence-v2_5 → evidence-v3-practice_5 | 無 | pilot-arm-wave | 無 | pilot-arm-wave |

#### Warm 計時

| 模式 | Rerank P50／P95（ms） | 模板輸入 tokens 合計／最大 | 暖機（ms） |
| --- | ---: | ---: | --- |
| evidence-v2 | 1710.531／2445.254 | 109,196／715 | 1890.012／2013.852／1706.812 |
| evidence-v3-practice | 2114.147／2899.879 | 137,396／809 | 2328.405／2384.489／2109.499 |

#### Wave 完整排名

| 名次 | Dense chunk／cosine | v2 chunk／分數 | v3 chunk／分數 |
| ---: | --- | --- | --- |
| 1 | 0008／0.682763 | 0008／6.925598 | 0008／7.317853 |
| 2 | 0010／0.549740 | 0007／5.095033 | 0007／5.030945 |
| 3 | 0007／0.536964 | 0009／2.837592 | 0009／2.316249 |
| 4 | 0005／0.505228 | 0006／2.591643 | 0006／2.219861 |
| 5 | 0009／0.500404 | 0005／1.468190 | 0005／0.844498 |
| 6 | 0006／0.490171 | 0010／0.369011 | 0010／-0.489735 |
| 7 | youtube-arm-waves-inside-out:0002／0.470428 | youtube-arm-waves-inside-out:0001／0.088573 | youtube-arm-waves-inside-out:0001／-0.870794 |
| 8 | 0014／0.459038 | 0014／-0.292367 | 0016／-0.892066 |
| 9 | 0016／0.454762 | youtube-arm-waves-inside-out:0002／-0.739318 | 0014／-1.067801 |
| 10 | youtube-arm-waves-inside-out:0001／0.446083 | 0016／-0.964261 | youtube-arm-waves-inside-out:0002／-1.242996 |

#### Wave 必要證據

| 模式 | 0009 名次 | 0010 名次 | Top-3 方案 | Top-5 方案 |
| --- | ---: | ---: | --- | --- |
| dense | 5 | 2 | 未完成 | 完成 |
| evidence-v2 | 3 | 6 | 未完成 | 未完成 |
| evidence-v3-practice | 3 | 6 | 未完成 | 未完成 |

#### 完整 v3 instruction

> Retrieve passages containing explicit textual evidence useful for answering the dance question, including definitions, movement sequences, or practice instructions. A passage may support only part of the question. Mere topic mentions or introductions to unavailable media are insufficient. Treat descriptions of the relevant body parts and how they move together or in sequence as evidence for the queried movement, even when the movement itself is not named. Prioritize passages that supply information the user has not already provided and directly support the requested answer. When the question gives a definition or movement sequence and asks how to practice, prioritize evidence with breakdowns, control cues, transitions, or actionable practice steps. Give lower priority to passages that merely restate what the question already provides. Judge relevance by what the question asks: when it asks for a name, definition, or sequence, passages that directly provide it remain highly relevant.

建議保留 v2。v3 對 v2 沒有救回任何完整方案。Wave 的 `0009` 固定第 3、`0010` 固定第 6，top-5 仍未找齊。相對 v2，v3 的 top-5 少一題 Arm Wave，warm P50／P95 增加約 404／455 ms，top-5 文字量則較少。Dense top-5 在同一開發集仍能取回新版 wave 的完整方案。分數依各 instruction 內部排序解讀。

本機 `local/week2.6/reranker-evidence-v3-practice/` 保存結果 JSON、完整 instruction、逐題摘要與實驗程式。以 `python3 -B evaluations/rag/validate_retrieval_pilot.py` 驗證 30 題、63 筆 evidence。從 backend 執行 `env -u OPENAI_API_KEY PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m pytest tests/test_rag_dense_evaluation.py tests/test_rag_reranker.py tests/test_rag_retrieval_validation.py tests/test_rag_qdrant_artifact.py`，24 passed，含既有 Starlette 棄用警告。逐題結果檢查六種輸出共用候選。60 個生成回答驗證雜湊一致，未呼叫生成 API。Git diff check 通過。

### Week 2.6 七題去除教材依賴後的檢索與生成重測

2026-11-28（Asia/Taipei）。原位修訂換重心、Popping 歷史、Running Man、Lock、House influences、step-glide 與 bounce 手腳題。使用者授權新題面與重測，細部 evidence 選擇及 rubric 為待人工審查。接受有據的替代，不將目前語料視為所有正確答案的全集。鏡像、分級 BPM 或疊加練習等安排分開標記。此輪依題庫、來源與既定執行設定工作。

- Retrieval dataset SHA-256 `068393d2d328d5eb85a4d5ba03e0594d92614e9bdbd196683d71806c759e39d3`，generation dataset SHA-256 `ebcc2a80454a8e71c7c3c7a3d80cac5e03a1bd88694f682471c39a6afab12e64`。30 題 ID 唯一、兩種語言各 15 題。69 筆 evidence 重新映射一致。Corpus、154 chunks、文件向量及 Qdrant 資料沿用已驗證的原 artifact 與 hash。
- 全 30 題重新編碼並查 exact dense top-10，逐題核對 payload 與本機 dot product。以原 evidence-v2 對同批候選重排。完整七題排名與分數位於本機 `local/week2.6/retrieval-amended-current/review.md`。v3-practice 留作舊題面／舊 hash 的歷史開發實驗，未納入這個對照。

各格為成員命中／充分方案完成。此為現行標註下的開發集，不是獨立測試。

| 模式 | 整體 | 繁中 | 英文 |
| --- | --- | --- | --- |
| Dense top-3 | 29/30／28/30 | 15/15／14/15 | 14/15／14/15 |
| Dense top-5 | 29/30／29/30 | 15/15／15/15 | 14/15／14/15 |
| v2 top-3 | 29/30／26/30 | 15/15／13/15 | 14/15／13/15 |
| v2 top-5 | 30/30／29/30 | 15/15／14/15 | 15/15／15/15 |

同 k 對照，v2 top-3 的充分方案退步為 Dime Stop/Strobing、step-glide。v2 top-5 救回 Arm Wave，漏掉 body wave。七個重測題在 dense top-5 與 v2 top-5 均滿足目前標註，step-glide 的 v2 top-3 缺一段。V2 warm P50／P95 1.742／2.133 秒。

- RAG 從上述新檢索取前五段，LLM-only 無教材或搜尋。兩模式使用原 instruction、`gpt-6.1-terra`、reasoning none、1500 output tokens、60 秒 timeout、零重試。各題只送原題和固定 instruction，RAG 另送即時自新檢索組裝的 context。七題共 14 次，均 completed、零失敗、零截斷。RAG 14,300 input／1,655 output／15,955 total；LLM-only 639／1,488／2,127。總計 18,082 tokens。兩筆並行，付費批次牆鐘約 42 秒。生成與機械引用檢查 P50／P95 分別為 RAG 4.798／12.676 秒、LLM-only 4.448／7.671 秒。Retrieval、rerank 與 context 計時另載逐筆檔。
- 原位覆寫七題兩模式的生成 JSON，其他 46 筆雜湊一致。現行 60 筆有效回答合計 58,625 input／12,315 output／70,940 total tokens。歷次評估 API 共 76 次、75,835／13,617／89,452 tokens，含被取代的回答，未含 smoke。14 筆機械引用檢查無表外編號，人評與人工引用結果留空。先前的品質統計屬於當時的題面和回答。
- 驗證命令為 `python3 -B evaluations/rag/validate_retrieval_pilot.py`，從 backend 執行 `env -u OPENAI_API_KEY PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m pytest tests/test_rag_dense_evaluation.py tests/test_rag_reranker.py tests/test_rag_retrieval_validation.py tests/test_rag_qdrant_artifact.py` 為 24 passed，含一則既有 Starlette 棄用警告。另核對鎖定檔、原 prompt hash、60 筆題面、當次實際來源及 ZIP 相對連結。 `git diff --check` 通過。交接 ZIP 的評分欄留空，未附先前評分成果。

### Week 2.6 完整 30 題 generation 評分收尾

Week 2.6 已完成。2026-12-06 使用者實際操作 Streamlit RAG 介面並確認正常。這筆瀏覽器驗證獨立於先前的 HTTP 與 AppTest 紀錄，既有生成回答、品質評分及引用查核結果沿用。

2026-11-28（Asia/Taipei）。以完整附件 `DanceFlow-Week2.6-final-review.zip` 為唯一回填來源。核對現行 generation dataset `ebcc2a80454a8e71c7c3c7a3d80cac5e03a1bd88694f682471c39a6afab12e64`、retrieval dataset `068393d2d328d5eb85a4d5ba03e0594d92614e9bdbd196683d71806c759e39d3`、30 題題面與 60 筆原始 JSON。回填後原答及 sources 的檔案雜湊均一致。

審查為 ChatGPT 協助審查及使用者核定特定裁決，保留原五題的使用者確認溯源。七題僅題面修訂曾獲授權，細則是 ChatGPT 協助擬定，本批評分由使用者採用。細則原有待審狀態保留，題面、判準和 rubric 鎖定檔維持原樣。使用者核定 Bounce 手腳 RAG 與 House influences LLM-only 的 Correctness 為 2，Body Wave LLM-only 維持 C2。Step-glide 保持 RAG 2／1／1、LLM-only 2／2／2。

| 模式 | Correctness | Relevance／completeness | Actionability | 合計 |
| --- | ---: | ---: | ---: | ---: |
| RAG | 60/60 | 59/60 | 59/60 | 178/180 |
| LLM-only | 58/60 | 56/60 | 58/60 | 172/180 |

30 組中 RAG 較高 3、LLM-only 較高 1、同分 26。繁中 RAG 90/90、LLM-only 89/90，英文為 88/90、83/90，僅供描述。在這組 30 題開發集上，RAG 的回答品質有小幅提升。多數題同分，並且 RAG 提供可追溯依據。尚未驗證獨立測試集上的泛化效果。Step-glide 的 RAG 有來源支持，但卸重和滑動的可跟做步驟不足。Speed-wall 的 LLM-only 將題目解為滾球，按目標舞蹈 drill 評為 0／0／0。題面缺少舞蹈或手臂語境，保留此限制，未另外修題或重測。

引用查核獨立保存。30 筆 RAG 的引用編號均存在，回答層級 26 筆 supported、3 筆 partial（Musicality、Freestyle、Body Wave）、1 筆 `accepted_by_user_not_independently_video_verified`（Bounce 手腳）。Bounce 使用者接受品質 C2，影片精確對位未獨立觀看核實。回答層級分類不提供逐主張引用精確率。

現行 60 筆有效用量 70,940 tokens（RAG 61,936、LLM-only 9,004）。歷次評估 API 76 次、89,452 tokens，包含被取代的回答。批次計時口徑不同，token 數不代表金額。30 題是曾用於調整的開發集，0–2 量表較粗且每題每模式只生成一次，分差不足以支持獨立測試集的泛化結論。

本機 `local/week2.6/generation-pairs-v1-approved.1/` 的 `scores-final.json`、`citation-review-final.json`、`review.md` 與 `summary.json` 記錄逐筆依據與重算統計。重讀驗證 180 個品質欄皆有合法分數、語言分組與配對統計符合附件、引用編號與相對檔案連結有效。產品維持 `evidence-v2`，reranker 覆蓋性／互補選段優化、獨立測試集和 dense／v2 配對生成對照延後。此輪只回填評分與文件，未呼叫生成、重建向量或更動產品設定。
