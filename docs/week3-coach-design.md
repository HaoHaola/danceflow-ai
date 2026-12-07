# DanceFlow AI — Week 3 Coach 設計決策

更新日期：2026-12-08（Asia/Taipei）

狀態：對話已確認的設計基準；已對照本機 repository；下列實作進度以 progress 為準。

用途：保留本 thread 的決策與原因，供後續 Codex 檢查現有程式、拆分任務及實作。本文不是完成報告。

## 1. 目標與範圍

Week 3 建立一個 Coach Agent，根據使用者背景、目標、可用時間、訓練歷史及回饋，結合現有 dance knowledge RAG，產生一週訓練計畫。

這週就建立長期追蹤的資料基礎：保存每週正式計畫、各次預定練習、實際完成狀況與回饋，供下次安排使用。新使用者沒有歷史紀錄也能開始。

能力判斷先依使用者回報；完成練習不等於掌握動作。完成狀況、實際時間、難度自評及文字回饋應分開記錄。影片判讀、複雜能力分數與趨勢分析留待後續。

教學與開發維持：先解釋概念和設計原因，再提出具體實作任務，檢查結果後繼續。

## 2. 一週計畫的必要資訊

| 資料 | 最小內容 | 來源 |
| --- | --- | --- |
| 背景 | 舞風、經驗程度、偏好 | 個人資料；不足時追問 |
| 目標 | 想學的動作、想改善的問題 | 本次對話 |
| 時間 | 計畫起始日、每週次數、每次可用分鐘 | 對話或既有設定，需確認本週適用 |
| 歷史 | 近期計畫、實際練習與完成項目 | MySQL |
| 回饋 | 難度自評、困難與心得 | MySQL 及本次對話 |
| 知識 | 動作要點與練習方法、可回溯來源 | RAG |

輸出每次 session 的目標、時間分配、練習步驟與自我檢查標準，並說明整週安排原因。

## 3. 資料模型：三個概念、三張 tables

以下是目標模型，欄位與命名須先對照既有 SQLAlchemy models、Pydantic schemas、migration 及 API，能沿用就沿用，不盲目新增重複 tables。

### training_plans：每週正式計畫

| 欄位 | 型別示意 | 意義 |
| --- | --- | --- |
| id | INT PK | 計畫 ID |
| user_id | INT FK | 計畫歸屬 |
| start_date | DATE | 使用者選擇的起始日 |
| goals | JSON | 沿用既有目標清單 |
| rationale | TEXT | 安排理由 |
| status | VARCHAR | active / completed / cancelled，確切轉換待實作定義 |
| created_at | DATETIME | 建立時間 |

沿用現有 `users`、`training_plans` 與 `training_sessions`、整數 PK/FK、`goals`、`position`、`day_of_week`、`duration_minutes`、`focus`、`instructions`。`rationale` 可空；活動、指定日期與實際回報延至相應階段。新計畫必須有 `start_date`；日期區間為起始日到第七天（含首尾）。舊計畫沒有起始日，保留 NULL 且不參與區間判定，不根據建立時間推算。新計畫狀態由後端初始化為 active；此階段尚無狀態變更 API。

建立時，交易內先對對應 users 列執行 SELECT FOR UPDATE，再以該交易第一次一致性讀取檢查該使用者所有有日期且未取消的相交計畫（含 completed）。相交回 409；相鄰區間可建立。建立 service 使用尚未開始交易的 Session，以確保 MySQL 的讀取快照在取得使用者列鎖後建立。計畫及 sessions 一起提交。未來修改日期或取消計畫也須沿用同一把使用者列鎖。原 API 路徑保留；POST 可省略舊 user_id，若有提供只能與 actor 相符。跨使用者讀取回 404。此階段本機 actor 僅在明確設定 `DANCEFLOW_ENV=development` 與 `DANCEFLOW_DEV_USER_ID` 時啟用；無 actor 時拒絕正式計畫 API。
### training_sessions：預定練習

| 欄位 | 型別示意 | 意義 |
| --- | --- | --- |
| id | INT PK | Session ID |
| plan_id | INT FK | 所屬計畫 |
| position | INT | 沿用既有 0-based 順序 |
| day_of_week | INT | 既有必要欄位，星期一為 1 |
| scheduled_date | DATE，可空 | 日期與僅依順序安排的相容規格待定 |
| focus | VARCHAR | 練習主題 |
| duration_minutes | INT | 預定總分鐘數 |
| activities | JSON | 項目、時間、步驟、檢查標準及支持來源 |

activities 各項包含穩定的 activity_id、name、minutes、instructions、success_criteria、source_chunk_ids。來源只標註實際支持內容的 chunks。先用 JSON 保持 MVP 彈性；若之後需要大量跨項目統計，再考慮正規化為 activity table。

### training_records：實際練習

| 欄位 | 型別示意 | 意義 |
| --- | --- | --- |
| id | INT PK | 紀錄 ID |
| training_session_id | INT FK | 對應安排 |
| performed_at | DATETIME | 實際練習時間 |
| actual_minutes | INT | 本次實際分鐘數 |
| activity_results | JSON | activity_id 與 completed / partial 等結果 |
| perceived_difficulty | INT，可空 | 難度自評，例如 1–5 |
| feedback | TEXT，可空 | 困難與心得 |
| created_at | DATETIME | 回報時間 |

關係：一個 plan 有多個 planned sessions；一個 session 有零至多筆 records，以支援分次練習及補練。紀錄的歸屬沿 session → plan → dancer 驗證。

不要只保存完成百分比。保留原始結果，之後再明確定義完成度計算方式，避免補練重複計數或把練滿時間視為能力提升。正式計畫開始執行後應保留項目對應，不能任意修改 activity IDs 使舊紀錄失去意義；具體正式計畫修訂機制待後續設計，不等同草稿版本號。

## 4. Graph：五個主要 nodes

| Node | 職責 | 方式 |
| --- | --- | --- |
| Coach Agent | 理解需求、追問、選擇 tools、決定是否制定計畫 | LLM |
| Tools | 執行資料查詢及 RAG，回傳結果 | Python |
| Generate Plan | 產生結構化草稿並驗證 | LLM + Pydantic / Python |
| Review Plan | 等待確認、修改或取消 | 程式控制與 interrupt |
| Save Plan | 驗證歸屬、草稿版本與操作有效性，儲存 | 共用 service |

```mermaid
flowchart TD
    S([開始本輪]) --> A[Coach Agent]
    A -->|需要資料| T[Tools]
    T --> A
    A -->|追問或直接回答| E([回覆並等待下一則訊息])
    A -->|資訊齊全且需要計畫| G[Generate Plan]
    G --> R[Review Plan]
    R -->|修改| A
    R -->|確認| P[Save Plan]
    R -->|取消| E
    P --> E
```

- Agent ↔ Tools 是收集資訊迴圈；單一 Tools node 可執行多個不同 tools。
- 程式檢查必要資訊，不僅依賴模型宣稱「齊全」。
- Generate Plan 驗證次數、分鐘數、必要欄位及來源 ID；失敗時有限次修正，不能無限重試。
- 一般追問以 END 結束本次 graph invocation。使用者回覆時以相同 thread_id 再從入口執行，載入既有 state。
- Review 使用 interrupt 暫停，收到回覆後 resume；等待使用者時不需要維持一個阻塞中的 Python 任務。恢復時節點可能重新執行，因此寫入不放在會被重跑的確認前段。
- 計畫儲存失敗不得宣稱成功；衝突或過期草稿需明確回覆。

## 5. Tools 的初步介面與邊界

| Tool | 輸入 | 結果 |
| --- | --- | --- |
| get_my_profile | 無使用者 ID 參數 | 背景、程度、偏好及設定 |
| get_my_training_history | 日期範圍 | 近期計畫、練習與回饋 |
| get_my_training_plan | plan_id | 該計畫的 sessions、activities 及完成狀況 |
| search_dance_knowledge | query | retrieval / rerank 段落、來源及 chunk IDs |
| submit_training_record | session_id、實際時間、項目結果、自評與回饋 | 寫入結果及 record ID |

前四個是建立計畫的讀取工具。RAG tool 優先沿用現有 retrieval / rerank，回傳 evidence，交由 Generate Plan 組織計畫。

submit_training_record 是回報流程的寫入能力：先整理回報內容、讓使用者確認，後端檢查後才寫入；不能直接當成未受控的普通讀取 tool。先完成核心計畫 graph，再接回報分支，具體節點配置待細化，但訓練紀錄屬 Week 3 範圍。

Generate Plan 採獨立 node；save_training_plan 採確認後的 service 操作，不需要暴露為可由模型任意呼叫的 tool。確認不能只是 LLM 自行填 confirmed=True。

## 6. CoachState 與 runtime context

| State 欄位 | 內容與更新者 |
| --- | --- |
| messages | 使用者、Agent、Tool 訊息；使用適合 messages 的 reducer 累積與更新 |
| requirements | goal、level、start_date、sessions_per_week、minutes_per_session；Agent 整理、程式驗證 |
| profile | Profile tool 取得的背景 |
| training_history | History tool 取得的近期紀錄 |
| evidence | RAG 段落及來源 |
| plan_draft | Generate Plan 產生的目前草稿 |
| draft_version | 草稿每次修改後遞增的版本號 |
| review_decision | 本次確認、修改或取消；由可信任的請求處理流程提供 |
| saved_plan_id | 成功建立的正式計畫 ID |

不保留 confirmed_version，不另外保存確認歷史。expected_draft_version 是確認請求輸入，不必作為永久 state 欄位。

requirements 等巢狀物件的部分更新需明確合併，避免改時間時清掉目標。需求改變後，先使原草稿失效，重建後重新展示並等待確認，不沿用舊確認。

身分、DB session、RAG client 等放 runtime context / 後端依賴，不讓 LLM 透過可修改 state 決定權限。資料庫連線物件不應序列化進 checkpoint。

## 7. 身分與共用權限檢查

- 登入憑證經 FastAPI 驗證後，後端取得 actor（user_id）並提供執行上下文。
- LLM 選擇 get_my_profile() 時，tool 從上下文取得 user_id，不要求模型指定身分。
- 對 plan_id、session_id、thread_id 均驗證歸屬；知道 ID 不代表有權存取。
- API 與 Agent tools 都呼叫共用的 service，service 層執行權限檢查及業務規則。
- Agent 與 FastAPI 在同個 backend 時，可直接呼叫 Python services，不必繞 HTTP 呼叫自己的 API。
- Prompt 中的限制不是授權機制。
- 若登入尚未實作，可暫以固定開發身分驗證本機流程；正式身分來源仍待選定。開發身分不可宣稱已完成登入或正式授權。

## 8. Thread、checkpoint 與長期資料

- 前端記住 active_thread_id，送訊息時附上 ID；後端驗證 owner 後才操作 graph。
- 進入 Coach 預設開啟最近的 thread；沒有 thread 時建立。提供「新增對話」。
- 不同分頁可能開啟同一個最近 thread，也可能選擇不同 thread；瀏覽器分頁、login session、LangGraph thread 不等同。
- 後端保存使用者與 threads 的歸屬及必要列表資訊。具體 metadata table 欄位待對照現有實作。
- Checkpoint 保存 thread state 與執行進度；MySQL 業務 tables 保存正式計畫及長期訓練歷史。
- InMemorySaver 僅用於快速練習，同一實例可跨 invocation 使用，但 Python process 結束或 backend reload 就會消失。
- 若支援重啟後回到最近對話，必須使用持久化 checkpointer；具體 backend 選型仍待決定，不因業務資料用 MySQL 就假設現成 checkpointer 已可用。
- Checkpointer 掛在 graph.compile，呼叫帶 thread_id。一般新一輪 invoke 從入口重新執行，與 interrupt/resume 接續暫停流程不同。

## 9. 草稿版本：防止確認錯誤內容

已確認保留 draft_version，但不建立草稿版本歷史功能，也不保留 confirmed_version / 獨立確認紀錄。

例：分頁 A 顯示 v1（30 分鐘），分頁 B 對同一 thread 修改成 v2（20 分鐘）。A 確認 v1 時，不可默默儲存目前的 v2。

規則：

1. 後端維護 draft_version；每次修改草稿遞增，不能讓 LLM 任意指定。
2. 前端確認請求附上其展示的 expected_draft_version。
3. 後端比對目前 draft_version；不同則拒絕寫入，提示重新查看與確認。
4. 版本比對和儲存受同一個併發控制保護。同一 thread 的修改與確認依序處理；具體鎖定/序列化實作待選型，若多 workers，不能只靠單 process 的鎖。
5. 修改後重新等待確認。

Checkpoint 可能保存歷次 state 快照，這不等於產品需要提供每版草稿的檢視或復原功能。

## 10. 重複寫入：兩層防護

| 問題 | 防護 |
| --- | --- |
| 同一次確認連點、timeout 後重試 | Idempotency key：同一次操作沿用同一 key，回傳相同結果 |
| 不同 threads 替同一人建立相交區間 | 交易內鎖定 users 列後檢查相交區間 |

- 起始日是使用者選擇的日曆日期。區間固定為連續七天。
- 不能只先查再新增：並行請求可能都查到沒有。使用者列鎖與取得鎖後建立的讀取快照讓同一使用者的建立操作依序檢查。
- 已有相交計畫時，回傳既有 plan ID 並提示查看或明確修改；不自動覆蓋，也不把別份計畫說成新草稿已儲存。
- saved_plan_id 只協助 thread 記住結果，無法代替跨 thread 的資料庫交易保護。
- Idempotency 的保存位置、key 綁定使用者與操作、payload 不一致時處理，以及 plan/session 寫入交易邊界需在實作規格細化；checkpoint 不取代資料庫 transaction。
- 不保留確認歷史，不代表可以移除必要的 idempotency 執行結果。

## 11. Week 4 的延伸位置

這週先建立：actor context、共用 services / ownership 檢查、提案→確認→寫入、checkpoint 與重複寫入防護。

Week 4 再加入 crew membership roles、availability、deterministic scheduling service、candidate-slot ranking、event proposal/confirmation。API 與 tool paths 都檢查 membership 與角色；測試 Crew A 無法讀取、提出寫入或修改 Crew B 資源，且未確認操作不能執行。MCP 先限概念，有時間再暴露一個 read-only scheduling tool。

## 12. 實作與驗收清單

先讀取最新 repo 的 AGENTS、README、progress、roadmap、report、models、schemas、services、routes、tests 與 CI；驗收項目依各階段實作及測試更新。

- [x] 對照既有資料表與 API，列出沿用、新增及 migration 範圍。
- [x] MySQL 驗證：交易內使用者列鎖、含首尾的七天交集、相鄰區間、取消與完成狀態、舊資料及跨使用者隔離。
- [ ] 新使用者能經追問產生一週草稿；舊使用者能使用近期紀錄調整。
- [ ] 資訊齊全檢查、結構化輸出、分鐘數及來源驗證可重現。
- [ ] 同一 thread 跨輪延續；持久化方案能在重啟後延續。
- [ ] 修改草稿後需重新確認；舊分頁確認遭拒絕。
- [ ] 同 thread 並行修改與確認不會儲存未確認內容。
- [ ] 同操作重試不重複建立；不同 threads 並行建立相交計畫也僅一筆；相鄰日期可建立。
- [ ] Plan 與 sessions 原子寫入，失敗不留下半份資料。
- [ ] A 使用者不能經 API 或 tools 讀寫 B 的計畫、紀錄與 thread。
- [ ] Training record 可分次回報，保存時間、項目結果與回饋。
- [ ] 工具失敗、迴圈上限、驗證失敗均有可理解的結果。
- [ ] 增加適當離線與 MySQL 整合測試，按變更範圍沿用 CI。

目前仍待決定：persistent checkpointer backend、正式登入接法、精確 API / migration、thread 併發機制、idempotency schema、完成度彙總方式、正式計畫修訂方式，以及回報紀錄分支細節。上述待定項目不能當成已實作功能。


## 13. 第二階段落地：離線可測的 Coach 草稿

- 內部 Python 入口為 `app.coach.graph.run_turn(graph, actor, thread_id, update)`。這一階段由可信任的呼叫端傳入結構化局部更新，自由文字需求擷取與 Agent 自行選 tool 留待後續。必填欄位包括舞風、目標、程度、自由起始日、場次與每次分鐘上限。未填時回傳缺欄清單與追問，同一 actor/thread 下一輪可補欄位。
- Graph 路由為 Intake → Tools → Generate Plan → END。欄位不足、輸入無效、工具或生成失敗都會停止本輪。資料更新後清掉上一份草稿。新草稿驗證成功才遞增版號。InMemorySaver 的 thread key 包含可信任 actor，僅供內部單程序、依序呼叫，持久化、thread 註冊、同 thread 並行控制與確認／寫入留待第三階段。
- 歷史工具以既有 plan service 讀取最近五份計畫。現有 users 只有識別與 email，profile 工具只確認使用者存在，沒有把 email 或推測出的程度交給模型。實際訓練和回饋尚無讀取來源。教材工具沿用 RagService 的 retrieval-only 路徑，保留 evidence-v2 和實際來源全文。
- `CoachDraft` 分別驗證活動時間總和、session 數、可用時間上限、可選日期是否在七天內、session 內活動 ID 及證據編號。沒有直接支持的自設安排可使用空來源清單。來源 ID 比對只驗證存在性。一份不合規的回覆最多修正一次；上游錯誤直接回報。
- 不新增 API、DB schema 或寫入操作。離線測試使用 fake／mock 替換資料庫 service、RAG 與 OpenAI。真實 Coach 生成與真實檢索整合未執行。

### Coach 真實 smoke CLI

從 repo 根目錄以具備 RAG 模型依賴與 backend requirements 的 Python 執行：

```sh
PYTHONPATH=backend HF_HUB_CACHE="$PWD/evaluations/rag/local/hf-cache" HF_HUB_OFFLINE=1 \
  evaluations/rag/local/.embedding-venv/bin/python -m app.coach.smoke \
  --artifact <locked-artifact-directory> \
  --output evaluations/rag/local/week3/coach-smoke.json
```

先啟動已有索引的本機 Qdrant、設定 OpenAI，以及連線至已套用 Alembic head 的專用 MySQL 資料庫 `danceflow_week3_test`。CLI 建立合成測試使用者，使用單一 graph 跑三輪。JSON 保留實際來源全文、草稿、各輪耗時與生成次數。輸出路徑須為新檔。測試程序只讀取訓練計畫資料，會寫入合成使用者，正式計畫不會儲存。

### 第二階段補充：自由文字需求擷取

`run_turn()` 現在接受結構化更新或自由文字。文字先由 Responses API 擷取本輪明確指定的更新和仍有歧義的欄位，再由 Intake 驗證並合併。未提及的欄位保留。歧義欄保留在本 thread，直到收到明確值；即使已有舊值，也先追問並暫停取證、生成。日期必須明確含年、月、日。擷取時只提供本輪文字和既有需求，工具證據仍由目前的 Tools node 查詢。改目標後重新以新目標查詢，不沿用此前的證據。

自由文字 smoke 使用同一 CLI 加 `--text`，依序驗證缺欄、完整需求、歧義、單欄更新與目標更新。仍屬草稿流程，工具由 graph 固定路由，Review Plan 與 Save Plan 尚未接入。

## 14. 第三階段：Review Plan、Save Plan 與持久化

- `open_coach_workflow(..., checkpoint_path)` 開啟 SQLite saver。每個 thread 先在 MySQL 建立 owner 記錄，才可讀取狀態、送出修改、取消或確認。SQLite 檔需放在私有且持久的本機磁碟，所有同時服務該資料庫的 Coach 程序必須共用同一檔案。MVP 支援單主機重啟恢復，多主機部署及 checkpoint 備份與保留政策另行設計。
- 產草稿後進入 Review Plan 的 `interrupt`。修改、取消及確認以 `Command(resume=...)` 接續。待澄清、取消及舊版草稿不可首次確認。確認只來自可信任的後端操作，帶 `expected_draft_version` 和同一次操作重用的 `idempotency_key`。相同 thread 的鍵不可用於其他版。
- 同 thread 操作使用 MySQL `GET_LOCK`，五秒內未取得時回傳 busy。鎖持有到 graph 操作結束，包含版本核對與保存。使用 advisory lock 避免外層 thread 列鎖阻塞另一交易插入有 thread 外鍵的確認結果。正式計畫交易繼續鎖使用者列，以七天日期交集阻止不同 threads 或 API 建立重疊計畫。
- Save Plan 重用 `create_plan()`。同一交易儲存 plan、sessions、結構化 activities 和 receipt。未排日期的 session 保留空日期，既有 `day_of_week` 使用開始日星期作為相容值，session 順序仍依 `position`。已提交的 receipt 是重試時的保存依據。提交後 checkpoint 未完成時，重試回傳同一 plan ID，並嘗試完成 Save Plan checkpoint。
- 這階段入口為後端 `CoachWorkflow`，尚未新增公開的 Coach HTTP endpoint 或介面。來源 ID 驗證沿用草稿規則，內容支持仍需獨立查核。Training record 留到第四階段。

## 15. 第四階段：自主讀取與實際練習回報

- 持久化入口 `open_coach_workflow()` 開啟自主讀取模式。Tools node 以 LangChain `bind_tools()` 提供正式計畫、實際回報與舞蹈知識三個讀取工具。模型可選零個工具、一次多個工具或看過 `ToolMessage` 後再查。每輪上限為 4 次工具選擇模型呼叫與 6 個工具呼叫。擷取、草稿驗證和 Review／Save routing 仍由程式控制。原草稿 smoke 保留固定讀取以重現歷史流程。
- `CoachWorkflow.report(actor, thread_id, message)` 為自由文字回報入口。沿用正式 session 與 activity IDs。若 session 不確定，模型可查候選，使用者須明確選 session ID。跨輪合併實際日期、分鐘與逐項狀態。每筆代表單次練習，不把分次紀錄的項目狀態加總成能力或累計完成率。難度與文字心得均為選填自述。
- 候選、歸屬、實際日期／分鐘與所有 activity IDs 驗證通過後才展示回報草稿。沿用確認、修改、取消、版本與 thread 鎖。確認在 MySQL 同一交易保存回報與 receipt。計畫內任一場已有回報後，共用更新 service 拒絕更改 activities。舊 API 仍可讀正式計畫，沒有活動修改 HTTP 入口。
- 後續計畫生成分別接收正式計畫、實際回報與教材來源。真實工具 trace 和生成輸入可從 owner-scoped thread state 檢查。使用者要求依歷史調整時，模型可選歷史工具。回饋用於練法編排，明確限制仍由原有草稿 schema 驗證，存在不相容需求時先追問。
- 本階段維持單主機 SQLite checkpoint。Coach 功能目前由內部 workflow 呼叫，沒有新增登入或公開 HTTP/UI。真實 smoke 可在隔離 MySQL 用既有 CLI 加 `--records` 執行。只有合成測試資料，不使用實際個資。


## 16. 第四階段補測與驗收紀錄

2026-12-08 補上 22 個回歸案例。回報測試涵蓋缺欄、模糊值、錯誤 ID、切換 session 與舊草稿失效。自主工具測試涵蓋累計上限、無效參數、全選填工具的空參數、錯誤 ToolMessage 及例外停止。MySQL 測試驗證歷史查詢的 owner 隔離、回報前後正式活動不變、receipt 失敗回滾，以及 checkpoint 寫入失敗後回傳同一 record ID。

場次辨識接受 `session 20`、`session ID 20`、`場次 20`、`練習 #20`、`練習 ID 20`。`練習` 需要 `#` 或 `ID` 標記，避免把「練習 10 或 15 分鐘」中的分鐘數當成場次。

- **先前四輪真實 smoke 的自動驗收**。確認模型主動查正式計畫並產生候選、待確認時零筆回報、確認重試後只有一筆、已存回報的 ID 進入新草稿的 `generation_input.actual_history`，以及新草稿遵守 12 分鐘上限。成功紀錄保存在 Git 忽略的本機 `evaluations/rag/local/week3/coach-record-smoke-diagnostic.json`。
- **先前草稿的人工品質判讀**。人工閱讀確認，草稿針對 8 分鐘、部分完成及難度 5 的自述，安排 8 分鐘雙腳 Bounce 並暫緩換重心，符合這次限制。這是單一 smoke 草稿的判讀，未做自動品質評分。
- **本輪回歸**。離線 224 passed／19 deselected。MySQL 19 passed／224 deselected。`git diff --check` 通過。語意擷取以 mock 模擬，未重跑真實 LLM。
- **接續**。現有驗收入口為內部 `CoachWorkflow`，下次接 Coach API 與完整 HTTP 流程。Coach UI 待接入，Week 3 尚在進行。
