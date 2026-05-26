# 臺北市學校載具三源稽核

> 整合 3 份原始資料、一眼看出哪些學校的「實際上線數 / 自填數 / 精進配發數」對不起來的稽核網頁。

🌐 線上：<https://norason666.github.io/tp-devices-audit/>

## 功能

- KPI bar：總校數、填報率、🟢🟡🔴⚫ 燈號分布 — 點即套對應 filter
- 設備分類總量 bar：iPad / Android / Chromebook / Windows / Mac 的自填 vs 上線
- 主表 270 校：公私 × 學別 × 燈號 × 是否有精進配發、四維過濾
- 搜尋：學校名 / 代碼即時 filter
- 點任一列展開：該校廠牌占比、Top 型號、最後同步時間分布、精進配發細節
- 匯出當前 filter 結果為 CSV
- 深淺主題切換

## 燈號定義

對每校算「相對誤差」：

```
err = |(自填 + 精進) − 上線| / max(自填+精進, 上線, 1)
worst = max(err for all 5 device categories)
```

| 燈號 | 條件 |
|---|---|
| 🟢 良好 | worst ≤ 5% |
| 🟡 注意 | 5% < worst ≤ 20% |
| 🔴 待核 | worst > 20% |
| ⚫ 未填 | 未填 教育局調查表 |

## 資料來源

| 檔案 | 時點 | 視角 |
|---|---|---|
| 計畫載具清單 | 2026-05-11 | MDM 同步、實際上線設備 |
| 教育局調查表 | 115-05-04 | 各校自填數量（非精進方案）|
| 精進方案私校清冊 | 114-07-31 | 14 私立國中小配發紀錄 |

## 去識別化

公開展示前已清除：
- 設備序號（serial number）
- 學校最後同步 IP
- 填表者姓名
- 財產編號

僅保留 **校級彙總** 數字 + 廠牌/型號分布。原始 xlsx/ods 不進 git（見 `.gitignore`）。

## 資料更新流程

```bash
# 1. 原始檔放 etl/source/（同時雙存到 GDrive 01待辦/）
cp ~/Desktop/新版資料/*.xlsx etl/source/

# 2. 跑 ETL
python etl/build.py

# 3. 確認 data/*.json diff 合理
git diff data/

# 4. push
git add data/ && git commit -m "data: refresh YYYY-MM-DD" && git push
```

## 開發

```bash
# 本機預覽
python -m http.server 8911

# 開啟 http://localhost:8911
```

依賴：Python 3.12+, pandas, openpyxl, odfpy（ETL）。前端純 HTML/JS/CSS、無 build step。

## 範疇外

- 設備層級的個別追蹤（隱私風險）
- 跨年度比較（目前只有單一時點）
- 後端 / 資料庫 / 帳號登入
- 行動裝置最佳化（first cut 桌面用）

## 委託

二股股長委託、Nora 整合，2026-05-26。
本頁僅供內部稽核參考，數據時點與真實同步狀況可能有差。
