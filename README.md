# 週末小探險｜182 個主機、185 個網址自動更新

每天台灣時間 **08:00** 自動執行，也能在 Actions 手動觸發。平日會查接下來的週六日，週末會查當週六日。GitHub 排程可能延後啟動。

## 檔案

| 檔案 | 用途 |
|---|---|
| `.github/workflows/update.yml` | 掃描、生成、commit、push，再以 GitHub Actions artifact 部署 GitHub Pages |
| `research/activity-sources.json` | 從原站匯入台南、高雄、屏東各 100 筆來源設定 |
| `sources.py` | 網址去重、活動入口探索、來源結果紀錄 |
| `main.py` | gpt-4o-mini 結構化整理、去重、Playwright 圖卡輸出 |
| `templates/card.html` | 圖卡 HTML/CSS，可改版型 |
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

候選頁優先依週末日期線索排序，最多交 60 頁給 OpenAI，分批整理，控制成本。最終活動會連回原始公告。圖卡精選前三項，瀏覽者可在活動列表看到其他項目。Actions 的 source-audit 會列出 185 筆各自的狀態、讀取頁數及候選數，另有總候選數、送模型數、上架數。網站資料應以主辦方原文為準。

## 既有網站與備援

獨立 HTML 保留「週末小探險」標題、配色及地區篩選。放在同一個 GitHub Pages 目錄時將 `PAGES_BASE` 留空。若要放在其他主機，將它設定為你的 Pages 專案根網址，包含尾端斜線。圖卡帶 `?t=${Date.now()}`，JSON 使用 `fetch` 的 `no-store`。跨來源使用時，請確認瀏覽器 CORS 和宿主的 CSP 允許讀取。

本專案是獨立 Pages 版本。原有 ChatGPT Sites 的年齡、日期、時段篩選與回饋功能仍在原站。若要將這個頁面加進原站，請使用獨立路由，並將內嵌 CSS、JS 拆成原 Worker CSP 允許的同源檔案，加入 Worker 的建置路由，讓 `connect-src` 與 `img-src` 允許你的 Pages 主機。

全部來源無法讀取、OpenAI 請求失敗或渲染失敗時，會保留上一個部署版本。如果來源有讀取成功而合法候選為零，會發布空清單，避免把舊活動當成本週。前端讀取失敗時顯示內建場館公告，JSON 成功但圖片失敗時仍可讀活動列表。Pages 產物只放可公開分享的內容。

### 驗收方式

使用 Actions 的「來源可讀性稽核」可單獨測試，不需要 OpenAI 金鑰，也不會發布網站。稽核會先上傳逐站 JSON。執行摘要會顯示可讀站數及 182 站目標是否達標。平常部分站點讀取失敗只標示警告。手動執行時勾選「要求 182 站全部可讀」，可把未達標視為工作流程失敗。計算主機時忽略 www 前綴，保留其他子網域。日期線索只是活動候選，實際活動數須以整理後的資料為準。

如果更新流程回報 OpenAI HTTP 429，請依日誌中的錯誤碼處理。遇到暫時限流，會延遲重試至多三次。若回報額度或用量上限，請到 OpenAI API 平台檢查金鑰所屬組織及專案的 Billing、Limits 設定。更新失敗時保留現有網站產物。

來源清單保留原有場館，補入美濃、麻豆、萬丹區域農會及官田農會的食農教育頁面。南紡、壽山更換為現行官網入口。research/alternate-entries.json 提供同站備選頁；網站禁止抓取或暫時無法讀取 robots.txt 時，程式保留失敗狀態。
