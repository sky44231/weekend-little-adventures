# 週末小探險｜南高屏來源自動稽核與核驗發布

每天台灣時間 **08:00** 自動執行，也能在 Actions 手動觸發。平日會查接下來的週六日，週末會查當週六日。GitHub 排程可能延後啟動。

## 檔案

| 檔案 | 用途 |
|---|---|
| `.github/workflows/update.yml` | 候選探索與核驗發布分離；只有已核驗資料才部署 GitHub Pages |
| `research/activity-sources.json` | 從原站匯入台南、高雄、屏東各 100 筆來源設定 |
| `sources.py` | 網址去重、活動入口探索、來源結果紀錄 |
| `main.py` | gpt-4o-mini 結構化整理待核對候選，不寫公開資料 |
| `publish_verified.py` | 核驗已審查清單，並同步產出 JSON 與圖卡 |
| `docs/index.html` | 完整前端 HTML，載入同目錄或指定 GitHub Pages 的 JSON 和圖卡 |
| `docs/data.json`、`docs/latest_card.png` | 第一次成功執行後產生 |
| `source-audit.json` | 每次在 Actions 的工作產物下載，供追查來源表現 |

## 設定

1. 把解壓後的檔案放在 GitHub 儲存庫預設分支的根目錄。
2. 在 **Settings → Secrets and variables → Actions → Secrets** 新增 `OPENAI_API_KEY`。
3. 圖卡預設 1080 × 1080。要改 1200 × 630，在同一頁的 **Variables** 設定 `CARD_WIDTH=1200`、`CARD_HEIGHT=630`。
4. Facebook 是選用補充來源。如果要讀一個已知的公開粉專或公開社團，在 **Secrets** 加 `APIFY_TOKEN`，在 **Variables** 加 `FB_SOURCE_URL`。公開社團請填 `https://www.facebook.com/groups/…` 原始連結。只有這個補充來源使用 Apify，每次最多 5 則。
5. 設定 **Settings → Pages → Build and deployment → Source → GitHub Actions**。從 **Actions → 更新週末小探險 → Run workflow** 選預設分支。儲存庫規則須允許 workflow 的 `GITHUB_TOKEN` push 生成檔，且 `github-pages` 環境須允許預設分支部署。
6. 成功後可從 **Settings → Pages → Visit site** 檢查首頁、`data.json` 和 `latest_card.png`。GitHub Pages 必須用同一個 workflow 部署，因為以 `GITHUB_TOKEN` push 不會觸發分支式 Pages 建置。

可選填 Repository Secret `BRAVE_SEARCH_API_KEY`。當入口無候選時，搜尋同一站最多兩個其他頁面，逐頁檢查 robots 並讀取內文。只跑來源稽核可使用 `python audit.py`，結果在 source-audit.json。

## 185 個網址如何使用

原表有 232 筆帶網址，依網址位址去重後是 185 個直接入口。其餘 68 筆只有名稱，完整保留在 JSON；尚無網址者另行計數。共用網址讀取一次，保留對應縣市和來源名稱。沒有設定 Facebook 補充變數也能跑完整的網站清單。

每次對每個網址嘗試讀取首頁或指定入口，並跟進最多 4 個同網域、名稱像活動或行事曆的連結。尊重 robots.txt，使用低並行、單頁大小限制和連線逾時。登入頁、HTTP 錯誤、圖片海報、須用 JavaScript 載入的內容都可能造成漏抓。「讀到但沒有候選」僅指本次沒有從已讀頁面抽到含日期的文字。

候選頁優先依週末日期線索排序，全部交給 OpenAI，每批最多 12 頁；不再限制每頁或每批活動筆數。模型輸出上限為 8000 tokens，未完整輸出時拆分批次重試；單頁仍未完整則停止，保留上一版。最終活動會連回原始公告。圖卡各縣市最多精選一項，瀏覽者可在活動列表看到其他項目。Actions 的 source-audit 會列出 185 筆各自的狀態、讀取頁數及候選數，另有總候選數、送模型數、上架數。網站資料應以主辦方原文為準。

## 既有網站與備援

獨立 HTML 保留「週末小探險」標題、配色及地區篩選。放在同一個 GitHub Pages 目錄時將 `PAGES_BASE` 留空。若要放在其他主機，將它設定為你的 Pages 專案根網址，包含尾端斜線。圖卡帶 `?t=${Date.now()}`，JSON 使用 `fetch` 的 `no-store`。跨來源使用時，請確認瀏覽器 CORS 和宿主的 CSP 允許讀取。

本專案是獨立 Pages 版本。原有 ChatGPT Sites 的年齡、日期、時段篩選與回饋功能仍在原站。若要將這個頁面加進原站，請使用獨立路由，並將內嵌 CSS、JS 拆成原 Worker CSP 允許的同源檔案，加入 Worker 的建置路由，讓 `connect-src` 與 `img-src` 允許你的 Pages 主機。

沒有本週核驗檔或渲染失敗時會保留上一個部署版本，並以資料日期明示已過期的場次。前端讀取失敗時顯示內建場館公告，JSON 成功但圖片失敗時仍可讀活動列表。Pages 產物只放可公開分享的內容。

### 驗收方式

使用 Actions 的「來源可讀性稽核」可單獨測試，不需要 OpenAI 金鑰，也不會發布網站。稽核會先上傳逐站 JSON。執行摘要會顯示可讀站數及 182 站目標是否達標。平常部分站點讀取失敗只標示警告。手動執行時勾選「要求 182 站全部可讀」，可把未達標視為工作流程失敗。計算主機時忽略 www 前綴，保留其他子網域。日期線索只是活動候選，實際活動數須以整理後的資料為準。

如果更新流程回報 OpenAI HTTP 429，請依日誌中的錯誤碼處理。遇到暫時限流，會延遲重試至多三次。若回報額度或用量上限，請到 OpenAI API 平台檢查金鑰所屬組織及專案的 Billing、Limits 設定。更新失敗時保留現有網站產物。

來源清單保留原有場館，補入美濃、麻豆、萬丹區域農會及官田農會的食農教育頁面。南紡、壽山更換為現行官網入口。research/alternate-entries.json 提供同站備選頁；網站禁止抓取或暫時無法讀取 robots.txt 時，程式保留失敗狀態。

## 編輯核驗及發布（新版）
- 發布來源只有 `research/verified-weekends/YYYY-MM-DD.json`，日期是週六台灣日期。每個活動要核對活動專屬公告、完整名稱、行政區及具體場次；有分場時逐一列出日期、開始時間、各場原始連結。未公告的結束時間不填，不代判尚有名額。請勿把 AI 候選檔改名當作核驗檔。
- 觸及核驗檔會重建並發布，不消耗 OpenAI 額度。原定 08:00 候選探索仍可執行，與公開產物分離；不會把模型整理結果直接發布。人工觸發時可以額外選候選探索，或使用獨立的來源可讀性稽核。
- 編輯應確認來源頁的名稱、地點及場次，不是只確認連結可開。發布程式拒收區域矛盾、場次缺漏、重複、不在該週末、或首頁式連結。沒有核驗檔或核驗／圖卡失敗時保留上一個部署，前端會標示過期。JSON 完整列出所有核驗項目，圖卡各縣市最多精選一項。

## 維護補充
- 來源清單現有 344 筆（台南 110、高雄 114、屏東 120）；實際唯一網址與主機數以每次稽核為準，上文 185 為歷史基準。
- source-audit.json 的 catalog_rows 逐一對應來源 ID（縣市加原編號），含類型、網址、原始狀態及原因。success_candidate 僅代表候選；no_new_activity_detected 不證明站上沒有活動；restricted 含缺網址、robots、登入或內容限制。
- 每日排程及手動預設掃描；手動可取消 discover 只發布。缺少本週核驗檔現在明確失敗，不再以成功但跳過部署呈現。仍保留人工核驗閘門，禁止直接發布模型候選。
- GitHub Issues 異常追蹤：掃描或發布失敗、部署跳過時建立或更新同一 Issue；需啟用 Issues 及 issues:write。通知是否送達個人信箱依 GitHub 訂閱設定。
- 本機測試：pip install -r requirements.txt；python -m unittest test_publish_verified.py test_source_report.py；核驗檔存在時執行 python publish_verified.py 再執行 python validate_release.py。後者驗證序列化 JSON 與核驗檔一致、時間戳及 PNG 尺寸，不代替人工查核原文。
- 回復：在 GitHub revert 修改 commit；若須恢復公開產物，還原已確認的 data.json 與 latest_card.png 成對版本，再由具 Pages 權限的維護者部署；不要將候選檔當作核驗檔。

## 全量分析與自動核驗
- 每次分析全部已取得的候選網頁，而非全部網路頁面；來源探索仍有原本的抓取深度及文字截取限制。
- `auto_verify.py` 二次讀取活動公告，核對原文證據與場次，僅通過者可建立當週核驗檔。已有核驗檔目前不覆蓋。零項通過且無既有核驗檔時，發布失敗並保留上一版。
- `verification-audit` artifact 記錄核驗結果及拒絕原因。全量分析及二次核驗增加 API 用量，應留意專案額度。

## V2.1 核驗
- AI 選擇重新讀取原文的區塊 ID，不再重新產生逐字引文；共同證據可供多場次引用，場次日期及時間各自核對，並檢查相鄰區塊、名稱、場地與縣市。
- 官網首頁或行事曆只有在活動本身通過核驗時才可發布，以文字片段連結指向活動名稱。未通過仍不可發布。
- 來源 HTTP 500/502/503/504 最多重試兩次，仍失敗則記錄。原有完整日期、場次、去重與舊版保護保留。
- 回歸測試：`python -m unittest test_verify_evidence.py`（先安裝 requirements.txt）。

## 主機可讀性改善
- 連線與讀取逾時上限 10/20 秒；暫時連線錯誤及 HTTP 500/502/503/504 最多重試兩次。DNS/TLS 等故障可嘗試同一網域的 www/非 www 公開入口；不關閉 TLS 驗證、不繞過 robots 或 403/429。
- 掃描入口及每次重新導向均檢查 robots；薄頁只沿合法活動連結探索，實際讀到正文才列為可讀。獨立稽核使用與正式掃描一致的 BeautifulSoup 解析器。
- `research/replacement-entries.json` 為經人工確認的其他官方入口。原 URL、原主機分母與失敗原因保留，替代入口另列 `replacement_readable_sources`，不得計入原主機可讀率。替代活動仍須通過既有發布核驗。
- 回歸測試 `python -m unittest test_source_recovery.py`；驗收以來源可讀性稽核的實際逐站 JSON 為準。

## V2.3 逐站修復（2026-12-18）
- `research/source-repair-v23.json` 保存 28 個 DNS 失敗及 5 個跨網域重新導向的原始網址、查證來源及處置；可掃描的官方／主辦／合作入口加入 replacement-entries.json，靜態名錄僅備查，不視為已恢復活動來源。原網址不刪除，原主機成功率不得因其他網域替代而增加。
- 屏東補充 7 筆原無網址的來源及 3 筆新來源；主機分母可能增加，原始 206 主機基線須另行比較。來源尚須實際稽核，非聲稱已讀。排除已知反機器人挑戰頁，禁止繞過限制。
- 其他仍失敗的屏東官方入口及未有可信網址項目保留待查。獨立稽核不消耗 OpenAI API 額度。

## V2.4 多通道擷取（第一階段）
- 文化部親子活動 JSON（政府開放資料 https://data.gov.tw/dataset/6014，政府資料開放授權條款第1版），每日獨立擷取；僅類別4、指定週末明確場次、南高屏地址與行政區、無取消文字且通過發布規則才成為結構化核驗列。以單筆官方 API URL 及文化部來源標示。多日區間、缺時與非親子類別不自動推定。
- 原有 AI 原文核驗仍執行。新增標示 automatic 的核驗檔可刷新；未標示的既有檔及人工檔保留。若無合格活動，不覆蓋上一版。
- 5個既有薄頁來源可在 robots 許可、HTTP 200、非驗證頁且同源 GET 條件下使用 Chromium；不啟用於403、429、登入、CAPTCHA等。獨立稽核及正式工作流程都安裝 Chromium。
- DNS 診斷以 Runner 實測 getaddrinfo 狀態為準；不等同於台灣 ISP 測試。原始主機、替代來源、結構化活動各別計數。
- `research/source-backlog-v24.json` 保存未補齊來源；未確認的 API、RSS、社群權限及其他 403 不直接繞過。新增來源需逐筆核對與實測。
- 回歸測試 `python -m unittest test_v24.py test_source_recovery.py test_verify_evidence.py`。還需核對實際稽核與發布紀錄；回復可 revert 本次 commit。

## 週次、場次與公開格式
- workflow 啟動時固定台灣日期。來源探索、文化部資料、核驗與發版使用相同週次，跨午夜也沿用該週次。手動點選 `Run workflow` 的既有選項不變。
- 爬蟲優先節錄目標週六日附近的多段正文。自動核驗要求候選與原文活動名稱對應，並從主辦公告回查親子可參加的活動內容或條件。年齡未公告與缺少固定親子字詞不影響核驗。核驗與探索共用公開頁面讀取規則。測試可執行 `python -m unittest discover`。
- 當輪有合格新結果時，只沿用同一週、來源網址明確發生暫時網路錯誤的舊場次。已重新核實的活動優先。來源受限、內文證據不足和未巡查分別處理。沿用項目可在 verification-audit 的 retained_unreachable 狀態追查。
- `data.json` 保留既有欄位並增加 `card_sha256`。發版前驗證它與同一個圖卡相符。清單可按地區、日期和時段過濾，圖卡在展開後載入。


## 逐場保留人工核對與跨日活動
- 新版逐場保留 `reviewed: true` 的修正，同週新核對活動可合併。舊的 `reviewed` 檔第一次全量更新時會自動為舊場次加上標記。已知過期或矛盾的舊資料 URL 可寫入 `superseded_sources`。
- 若官方公告載明展期與固定開放日，可計算對應週末場次。遇到例外敘述時優先採用明列單日的公告。時間未公告使用 `null`，活動仍出現在日期清單，時段篩選略過該場。
- 人工核對檔可指定同週的 `recheck_run_id`，新版全量更新會下載該次核驗紀錄並用新規則重核當時被退回的來源。成功合併後會移除一次性的重核欄位。指定 `recheck_only: true` 可在推送時只重核前輪候選，節省重掃來源的時間。
