#!/usr/bin/env python3
"""每天抓國庫券發行明細（財政部國庫署，data.gov.tw 41148），累積到 data/tbills.csv。

用法: python3 tools/snapshot_tbills.py [--backfill]
國庫署檔案只有當年度，所以逐期累積、不刪舊列。--backfill 用央行標售概況（data.gov.tw 7235）補歷史，只需手動跑一次。
"""
import csv, datetime as dt, io, os, re, subprocess, sys

NTA = 'https://nss.nta.gov.tw/nss/files/opendata/D3-20F.csv'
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

def parse_nta(text):
    c = ['期別', '天期', '發行日', '到期日', '發行數額_新臺幣億元', '得標利率_%']
    return [row(*(x[k] for k in c)) for x in table(text, c) if x['期別'].strip() not in ('', '-')]   # 「-」＝該月沒發行

def parse_cbc(text):
    c = ['期別', '天期', '發行日期', '到期日', '實際發行額', '最高得標貼現率']
    return [row(*(x[k] for k in c)) for x in table(text, c) if x['期別'].startswith('財1') and roc(x['發行日期']) >= SINCE]

def get(url):
    p = subprocess.run(['curl', '-sSfL', '--retry', '3', '--retry-all-errors', '-m', '60', url], capture_output=True)
    if p.returncode: raise RuntimeError(p.stderr.decode(errors='replace')[:200])
    return p.stdout.decode('utf-8-sig')

def load():
    if not os.path.exists(OUT): return []
    with open(OUT, encoding='utf-8', newline='') as f: return list(csv.DictReader(f))

def main():
    all_ = {r['bill_id']: r for r in load()}; n = len(all_)
    if '--backfill' in sys.argv:
        for r in parse_cbc(get(CBC)): all_.setdefault(r['bill_id'], r)
    got = parse_nta(get(NTA))
    all_.update({r['bill_id']: r for r in got})
    with open(OUT, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, COLS, lineterminator='\n'); w.writeheader(); w.writerows(sorted(all_.values(), key=lambda r: (r['issue_date'], r['bill_id'])))
    print(f'國庫券：國庫署 {len(got)} 期，新增 {len(all_) - n} 期，累積 {len(all_)} 期')

if __name__ == '__main__': main()
