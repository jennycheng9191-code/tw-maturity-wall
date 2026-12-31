# 台債到期牆

台灣公債、公司債、金融債、地方債、國庫券未來各年各月的到期金額，分期還本已拆開。

網站：https://jennycheng9191-code.github.io/tw-maturity-wall/

- 每天由 GitHub Actions 自動更新兩次（台北約 10:23、20:23，可能延遲）
- `index.html` 與 `data/` 由程式產生，不要手動改；版面改 `tools/maturity_template.html`
- 本機重做：`python tools/snapshot_openapi.py`、`python tools/snapshot_tbills.py`，再 `python tools/build_maturity.py`

## 資料出處

金融監督管理委員會證券期貨局／證券櫃檯買賣中心「[公債](https://data.gov.tw/dataset/11402)、[金融債](https://data.gov.tw/dataset/11404)、[普通債](https://data.gov.tw/dataset/11405)發行資料下載」，依[政府資料開放授權條款第 1 版](https://data.gov.tw/license)使用，經櫃買中心 OpenAPI 取得。國庫券用中央銀行「[國庫券標售概況表](https://data.gov.tw/dataset/7235)」，央行尚未更新的最新期別用財政部國庫署「國庫券標售結果」（依該署[資料開放宣告](https://www.nta.gov.tw/singlehtml/232)）。

到期時程與加總為自行計算，非官方數字。僅供參考，不是投資建議。
