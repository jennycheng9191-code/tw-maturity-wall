#!/usr/bin/env python3
"""每天更新國庫券發行明細，累積到 data/tbills.csv。

用法: python3 tools/snapshot_tbills.py（需要 pdftotext，套件 poppler-utils）
1. 央行「國庫券標售概況表」（data.gov.tw 7235）：主來源，約每月更新一次。
2. 國庫署主站「國庫券標售結果」PDF：補央行還沒更新的最新幾期；央行更新後以央行為準。
國庫署也有現成 CSV（data.gov.tw 41148），但那台主機擋 GitHub 的連線，只能在本機抓，所以不用。
"""
import csv, datetime as dt, io, os, re, subprocess, sys, tempfile

NTA = 'https://www.nta.gov.tw'
CBC = 'https://www.cbc.gov.tw/public/data/OpenData/%E5%9C%8B%E5%BA%AB%E5%B1%80/%E5%82%B5%E5%88%B8%E7%A7%91/Bill-Auction-Results.csv'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'tbills.csv')
COLS = ['bill_id', 'days', 'issue_date', 'maturity_date', 'issue_twd100m', 'discount_pct']
SINCE = '2025-01-01'

def roc(s):
    """1150114、115.01.14 -> 2026-01-14"""
    m = re.fullmatch(r'(\d{2,3})\.?(\d{2})\.?(\d{2})', s.strip())
    if not m: raise ValueError(f'日期看不懂：{s!r}')
    return dt.date(int(m[1]) + 1911, int(m[2]), int(m[3])).isoformat()

def row(no, days, iss, mat, amt, rate):
    r = dict(zip(COLS, (no.strip(), str(int(days)), roc(iss), roc(mat), '%.10g' % float(amt), '%.10g' % float(rate))))
    gap = (dt.date.fromisoformat(r['maturity_date']) - dt.date.fromisoformat(r['issue_date'])).days
    if abs(gap - int(days)) > 10 or float(amt) <= 0: raise ValueError(f'天期或金額不合理：{r}')
    return r

def table(text, need):
    d = csv.DictReader(io.StringIO(text))
    d.fieldnames = [f.strip() for f in d.fieldnames or []]
    if not set(need) <= set(d.fieldnames): raise ValueError(f'欄位改了：{d.fieldnames}')
    return d

def parse_pdf(text, no):
    """「…於115年12月16日標售，12月17日發行「財115-7期」364天期國庫券新臺幣300億元，決標貼現利率為1.495%。」"""
    s = re.sub(r'\s', '', text)
    d = re.search(r'於(\d+)年(\d+)月(\d+)日標售，(?:\d+年)?(\d+)月(\d+)日發行', s)
    m = re.search(rf'「財{re.escape(no)}期」(\d+)天期國庫券新臺幣([\d,.]+)億元，決標貼現利率為([\d.]+)[%％]', s)
    if not m or not d: raise ValueError(f'財{no} 的 PDF 格式看不懂')
    y, m1, d1, m2, d2 = map(int, d.groups())   # 發行月比標售月小＝跨年
    sold, iss = dt.date(y + 1911, m1, d1), dt.date(y + 1911 + (m2 < m1), m2, d2)
    if not 0 <= (iss - sold).days <= 10: raise ValueError(f'財{no} 發行日不合理：標售 {sold}、發行 {iss}')
    tw = lambda x: f'{x.year - 1911}{x:%m%d}'
    return row('財' + no, m[1], tw(iss), tw(iss + dt.timedelta(days=int(m[1]))), m[2].replace(',', ''), m[3])

def parse_cbc(text):
    c = ['期別', '天期', '發行日期', '到期日', '實際發行額', '最高得標貼現率']
    return [row(*(x[k] for k in c)) for x in table(text, c) if x['期別'].startswith('財1') and roc(x['發行日期']) >= SINCE]

def get(url):
    p = subprocess.run(['curl', '-sSfL', '--retry', '2', '-m', '30', url], capture_output=True)
    if p.returncode: raise RuntimeError(p.stderr.decode(errors='replace')[:200])
    return p.stdout

def nta_new(have):
    """國庫署主站上還沒收錄的期別。"""
    pages = re.findall(r'href="(/singlehtml/17\?cntId=\w+)"[^>]*>\s*(?:<[^>]+>\s*)*\d+年度國庫券標售結果', get(NTA + '/multiplehtml/17').decode())
    for page in pages:
        files = re.findall(r'href="(/download/\w+)"[^>]*>\s*(?:<[^>]+>\s*)*財(\d+-\d+)', get(NTA + page).decode())
        if not files: raise ValueError('標售結果頁找不到附件，格式可能改了')
        for url, no in files:
            if '財' + no in have: continue
            with tempfile.TemporaryDirectory() as tmp:
                pdf = os.path.join(tmp, 'r.pdf')
                with open(pdf, 'wb') as f: f.write(get(NTA + url))
                p = subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', pdf, '-'], capture_output=True, check=True)
            yield parse_pdf(p.stdout.decode(errors='replace'), no)

def load():
    if not os.path.exists(OUT): return []
    with open(OUT, encoding='utf-8', newline='') as f: return list(csv.DictReader(f))

def main():
    all_ = {r['bill_id']: r for r in load()}; n, bad = len(all_), []
    try:
        cbc = parse_cbc(get(CBC).decode('utf-8-sig'))
        if not cbc: raise ValueError('央行表沒有資料')
        all_.update({r['bill_id']: r for r in cbc}); print(f'央行 {len(cbc)} 期，最新 {cbc[-1]["bill_id"]}')
    except Exception as e: bad.append('央行'); print(f'✗ 央行：{type(e).__name__} {e}')
    try:
        for r in nta_new(all_): all_[r['bill_id']] = r; print('國庫署補：', r)
    except Exception as e: bad.append('國庫署'); print(f'✗ 國庫署：{type(e).__name__} {e}')
    with open(OUT, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, COLS, lineterminator='\n'); w.writeheader(); w.writerows(sorted(all_.values(), key=lambda r: (r['issue_date'], r['bill_id'])))
    print(f'國庫券：新增 {len(all_) - n} 期，累積 {len(all_)} 期')
    return 1 if bad else 0

if __name__ == '__main__': sys.exit(main())
