#!/usr/bin/env python3
"""國庫券解析的離線測試。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snapshot_tbills as T
want = dict(bill_id='財115-7', days='364', issue_date='2026-12-17', maturity_date='2027-12-16', issue_twd100m='300', discount_pct='1.495')
H = '期別,發行日期,天期,到期日,實際發行額,最高得標貼現率\n'
assert T.parse_cbc(H + '財115-7,115.12.17,364,116.12.16,300,1.495\n') == [want]
for f, bad in ((T.parse_cbc, 'a,b\n1,2\n'), (T.parse_cbc, H + '財115-7,115.12.17,364,117.12.16,300,1.495\n')):
    try: f(bad)
    except ValueError: continue
    raise AssertionError('應該要擋下')
print('OK')
