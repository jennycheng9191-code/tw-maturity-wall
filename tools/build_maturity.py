#!/usr/bin/env python3
"""產生台債到期牆：index.html（單一檔案）與 data/maturity_monthly.csv。不連網。

用法: python3 tools/build_maturity.py
"""
import collections, csv, json, os, re
import maturity as M

ISSUE_FROM = '2025-01'   # 更早的發行會少算：官方名單只有還沒到期的券
KINDS = ['公債', '公司債', '金融債', '地方債']

def short(note): return re.sub(r'\s+', ' ', M.html.unescape(M.html.unescape(note))).strip()

def build():
    with open(os.path.join(M.ROOT, 'data', 'runs.csv'), encoding='utf-8', newline='') as f:
        asof = max(r['data_date'] for r in csv.DictReader(f) if r['source'].startswith('bond_ISSBD'))
    bonds, pays, issues, perp, flags = [], [], [], collections.Counter(), collections.Counter()
    for r in M.load():
        k = M.kind(r); sub = int(r['guaranteed_code'] in ('5', '6'))
        i = len(bonds)
        bonds.append([r['bond_id'] or '未編號', r['bond_name'], r['issuer'], KINDS.index(k), sub, r['coupon_pct'],
                      r['bond_rating'] or r['guarantor_rating'] or r['issuer_rating'], r['issue_date'], r['maturity_date'], r['tenor_y']])
        if r['issue_date'][:7] >= ISSUE_FROM: issues.append([r['issue_date'], round(float(r['issue_twd100m']), 4), i])
        if r['removed_on']: continue
        p, flag = M.schedule(r, asof); flags[flag] += 1
        if flag == 'perpetual': perp[(KINDS.index(k), sub)] += float(r['outstanding_twd100m'] or 0); continue
        whole = len(M.months_and_shares(r['repayment_note']) or [1]) if r['repayment_code'] == '2' else 1
        for j, (d, a) in enumerate(p): pays.append([d, round(a, 4), i, whole - len(p) + j + 1, whole, flag])
    pays.sort(key=lambda x: (x[0], bonds[x[2]][0])); issues.sort(key=lambda x: (x[0], bonds[x[2]][0]))
    return dict(asof=asof, kinds=KINDS, bonds=bonds, pays=pays, issues=issues, perp=[[k, s, round(a, 2)] for (k, s), a in sorted(perp.items())]), flags

def main():
    d, flags = build()
    # 每筆一行，git 每天只記差異
    lines = lambda v: '[\n' + ',\n'.join(json.dumps(x, ensure_ascii=False, separators=(',', ':')) for x in v) + '\n]'
    js = '{' + ',\n'.join(f'"{k}":' + (lines(v) if k in ('bonds', 'pays', 'issues') else json.dumps(v, ensure_ascii=False)) for k, v in d.items()) + '}'
    with open(os.path.join(M.ROOT, 'tools', 'maturity_template.html'), encoding='utf-8') as f: t = f.read()
    assert t.count('/*DATA*/null') == 1
    with open(os.path.join(M.ROOT, 'index.html'), 'w', encoding='utf-8', newline='\n') as f: f.write(t.replace('/*DATA*/null', js.replace('</', '<\\/')))
    s = collections.Counter()
    for day, a, i, *_ in d['pays']: s[(day[:7], d['bonds'][i][3])] += a
    with open(os.path.join(M.ROOT, 'data', 'maturity_monthly.csv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n'); w.writerow(['month', 'bond_type', 'maturing_twd100m'])
        w.writerows([m, KINDS[k], '%.10g' % round(a, 2)] for (m, k), a in sorted(s.items()))
    print(f"資料日 {d['asof']}｜還本 {len(d['pays'])} 筆｜發行 {len(d['issues'])} 檔｜標記 {dict(flags)}")

if __name__ == '__main__': main()
