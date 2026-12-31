#!/usr/bin/env python3
"""每天存官方 OpenAPI 快照：櫃買中心債券發行資料。

用法: python3 tools/snapshot_openapi.py [--out 資料夾]
官方 API 只給當天的樣子，到期的券會消失，所以每天存。只存變動，不存整份。
只連官方 OpenAPI，不下載網站上的日報檔。單一來源失敗不影響其他來源，但最後會以錯誤碼結束（Actions 會寄信）。
輸出在 data/。
"""
import argparse, csv, datetime as dt, json, os, re, subprocess, sys, time

TPEX = 'https://www.tpex.org.tw/openapi/v1/'
BONDS = [('公債', 'bond_ISSBD1_data'), ('金融債', 'bond_ISSBD3_data'), ('公司債', 'bond_ISSBD4_data')]
# 輸出欄名 -> API 欄名
TEXT = {'bond_id': 'BondCode', 'bond_name': 'ShortName', 'issuer_code': 'IssuerCode', 'issuer': 'IssuerName', 'series': 'SeriesNumber',
        'tranche': 'TrancheNumber', 'currency': 'Currency', 'bond_rating_agency': 'BondRatingAgency', 'bond_rating': 'BondRating',
        'issuer_rating_agency': 'IssuerRatingAgency', 'issuer_rating': 'IssuerRating', 'guarantor_rating_agency': 'GuarantorRatingAgency',
        'guarantor_rating': 'GuarantorRating', 'guaranteed_code': 'Guaranteed', 'guarantee_note': 'GuaranteeDescription',
        'repayment_code': 'PrincipalRepayment', 'repayment_note': 'PrincipalRepaymentDescription', 'underwriter': 'Underwriter', 'trustee': 'Trustee'}
DAY = {'issue_date': 'IssueDate', 'maturity_date': 'MaturityDate'}
YI = {'issue_twd100m': 'IssueAmount', 'outstanding_twd100m': 'OutstandingAmount'}
COLS = ['bond_type', 'bond_id', 'bond_name', 'issuer_code', 'issuer', 'series', 'tranche', 'issue_date', 'maturity_date', 'tenor_y', 'coupon_pct',
        'coupon_freq', 'currency', 'issue_twd100m', 'outstanding_twd100m', 'bond_rating_agency', 'bond_rating', 'issuer_rating_agency', 'issuer_rating',
        'guarantor_rating_agency', 'guarantor_rating', 'guaranteed_code', 'guarantee_note', 'repayment_code', 'repayment_note', 'underwriter', 'trustee',
        'first_seen', 'removed_on']
TRACK = COLS[1:-2]
KEY = ['bond_type', 'issuer_code', 'series', 'tranche', 'issue_date', 'maturity_date', 'coupon_pct']
CHG = ['date', 'bond_type', 'bond_id', 'bond_name', 'issuer', 'event', 'field', 'old', 'new']
RUN = ['source', 'data_date', 'rows', 'kept']
MAX_AGE = 14   # 資料日超過幾天沒更新就報錯（要能跨過農曆年假）

def get(url):
    err = ''
    for i in range(3):
        p = subprocess.run(['curl', '-sSL', '--compressed', '-m', '180', url], capture_output=True)
        try:
            d = json.loads(p.stdout.decode('utf-8-sig'))
            if isinstance(d, list) and d: return [{k.strip(): v for k, v in x.items()} for x in d]
            err = '空資料'
        except ValueError: err = p.stderr.decode(errors='replace')[:150] or '不是 JSON：' + p.stdout[:80].decode(errors='replace')
        time.sleep(5 * (i + 1))
    raise RuntimeError(err)

def one(s): return re.sub(r'\s+', ' ', str(s if s is not None else '')).strip()
def day(s):
    s = one(s); return f'{s[:4]}-{s[4:6]}-{s[6:]}' if re.fullmatch(r'[12]\d{7}', s) else ''
def num(s, k=1):
    try: return '%.10g' % (float(s) * k)
    except ValueError: return ''

def load(p):
    if not os.path.exists(p): return []
    with open(p, encoding='utf-8', newline='') as f: return list(csv.DictReader(f))
def save(p, cols, rows):
    with open(p + '.tmp', 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, cols, lineterminator='\n'); w.writeheader(); w.writerows(rows)
    os.replace(p + '.tmp', p)

def fresh(d, today):
    if not d: raise RuntimeError('沒有資料日期，格式可能改了')
    if (today - dt.date.fromisoformat(d)).days > MAX_AGE: raise RuntimeError(f'資料停在 {d}')

def parse_bond(kind, x):
    r = {c: '' for c in COLS} | {'bond_type': kind}
    r |= {c: one(x[a]) for c, a in TEXT.items()} | {c: day(x[a]) for c, a in DAY.items()} | {c: num(x[a], 1e-8) for c, a in YI.items()}
    r['coupon_pct'] = num(x['CouponRate']); r['coupon_freq'] = one(x['CouponFrequency']) + '/' + one(x['PaidFrequency'])
    r['tenor_y'] = num(float(one(x['TenorYear']) or 0) + float(one(x['TenorMonth']) or 0) / 12)
    return r

def key(r): return tuple(r[c] for c in KEY)

def merge_bonds(kind, api, master, asof):
    """回傳 (新主檔, 變動)。master 只含這個 kind。"""
    now = {}
    for x in api:
        if one(x['ListingStatus']) == '5': continue            # 私募債不收
        r = parse_bond(kind, x); k = key(r)
        if k in now: raise RuntimeError(f'主鍵重複 {k}')
        now[k] = r
    active = [r for r in master if not r['removed_on']]
    if len(now) < len(active) * 0.9: raise RuntimeError(f'只拿到 {len(now)} 檔，原本 {len(active)} 檔，疑似不完整，不寫入')
    old = {key(r): r for r in master}
    # 主鍵欄位被官方更正時（例如票面定案），用債券代號接回同一檔
    byid = {r['bond_id']: k for k, r in old.items() if r['bond_id'] and not r['removed_on'] and k not in now}
    out, chg = dict(old), []
    def log(r, ev, f='', a='', b=''): chg.append(dict(zip(CHG, (asof, kind, r['bond_id'], r['bond_name'], r['issuer'], ev, f, a, b))))
    for k, r in now.items():
        p = out.get(k)
        if p is None and r['bond_id'] in byid: p = out.pop(byid.pop(r['bond_id']))
        if p is None:
            r['first_seen'] = asof
            if master: log(r, 'new')
        else:
            r['first_seen'] = p['first_seen']
            if p['removed_on']: log(r, 'back')
            for c in TRACK:
                if p[c] != r[c]: log(r, 'change', c, p[c], r[c])
        out[k] = r
    for k, r in out.items():
        if k not in now and not r['removed_on']:
            r['removed_on'] = asof
            log(r, 'matured' if r['maturity_date'] and r['maturity_date'] <= asof else 'removed')
    return sorted(out.values(), key=lambda r: (r['bond_id'] or '~', r['issue_date'], key(r))), chg

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data'))
    out = ap.parse_args().out; os.makedirs(out, exist_ok=True)
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)).date()
    P = {n: os.path.join(out, n + '.csv') for n in ('issuance_master', 'issuance_changes', 'runs')}
    master, changes, runs, bad = load(P['issuance_master']), load(P['issuance_changes']), load(P['runs']), []
    done = {(r['source'], r['data_date']): r for r in runs}
    def ran(src, d, n, k): done[(src, d)] = dict(zip(RUN, (src, d, n, k)))

    for kind, name in BONDS:
        try:
            api = get(TPEX + name); d = max(day(x['Date']) for x in api); fresh(d, today)
            mine, chg = merge_bonds(kind, api, [r for r in master if r['bond_type'] == kind], d)
            master = [r for r in master if r['bond_type'] != kind] + mine; changes += chg
            n = sum(not r['removed_on'] for r in mine); ran(name, d, len(api), n)
            print(f'{kind}：資料日 {d}，收 {n} 檔，變動 {len(chg)} 筆')
        except Exception as e: bad.append(name); print(f'✗ {kind} {name}：{type(e).__name__} {e}')
    order = {k: i for i, (k, _) in enumerate(BONDS)}
    save(P['issuance_master'], COLS, sorted(master, key=lambda r: order[r['bond_type']]))
    save(P['issuance_changes'], CHG, changes)
    save(P['runs'], RUN, sorted(done.values(), key=lambda r: (r['data_date'], r['source'])))
    if bad: print('失敗來源：', '、'.join(bad))
    return 1 if bad else 0

if __name__ == '__main__': sys.exit(main())
