#!/usr/bin/env python3
"""國庫券解析的離線測試。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snapshot_tbills as T
H = '年度,月份,期別,天期,發行數額_新臺幣億元,得標利率_%,發行日,到期日\n'
assert T.parse_nta(H + '115,11,-,-,-,-,-,-\n115,12,財115-7,364,300,1.495,1151217,1161216\n') == [
    dict(bill_id='財115-7', days='364', issue_date='2026-12-17', maturity_date='2027-12-16', issue_twd100m='300', discount_pct='1.495')]
assert T.parse_nta(H) == [] and T.roc('115.02.11') == '2026-02-11'
for bad in ('a,b\n1,2\n', H + '115,12,財115-7,364,300,1.495,1151217,1171216\n'):
    try: T.parse_nta(bad)
    except ValueError: continue
    raise AssertionError('應該要擋下')
print('OK')
