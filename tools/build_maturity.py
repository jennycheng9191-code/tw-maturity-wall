#!/usr/bin/env python3
"""產生台債到期牆：index.html（單一檔案）與 data/maturity_monthly.csv。不連網。

用法: python3 tools/build_maturity.py
"""
import collections, csv, json, os, re
import maturity as M
import snapshot_tbills as T

ISSUE_FROM = '2025-01'   # 更早的發行會少算：官方名單只有還沒到期的券
KINDS = ['公債', '公司債', '金融債', '地方債', '國庫券']

def short(note): return re.sub(r'\s+', ' ', M.html.unescape(M.html.unescape(note))).strip()

def merge_names(rows):
    """官方同一家常有不同寫法（高銀／高雄銀）。同機構代碼＝同一家，用最近一次發行的名稱。回傳 ({代碼: 名稱}, {名稱: [其他寫法]})"""
    seen = collections.defaultdict(dict)
    for r in rows: seen[r['issuer_code']][r['issuer']] = max(r['issue_date'], seen[r['issuer_code']].get(r['issuer'], ''))
    name = {c: max(v, key=lambda n: (v[n], n)).rstrip('*') for c, v in seen.items()}
    return name, {name[c]: sorted(set(v) - {name[c]}) for c, v in sorted(seen.items()) if set(v) - {name[c]}}

def build():
    with open(os.path.join(M.ROOT, 'data', 'runs.csv'), encoding='utf-8', newline='') as f:
        asof = max(r['data_date'] for r in csv.DictReader(f) if r['source'].startswith('bond_ISSBD'))
    bonds, pays, issues, perp, flags = [], [], [], collections.Counter(), collections.Counter()
    rows = M.load(); name, alias = merge_names(rows)
    for r in rows:
        issuer = name[r['issuer_code']]
        k = M.kind(r); sub = int(r['guaranteed_code'] in ('5', '6'))
        i = len(bonds)
        bonds.append([r['bond_id'] or '未編號', r['bond_name'], issuer, KINDS.index(k), sub, r['coupon_pct'],
                      r['bond_rating'] or r['guarantor_rating'] or r['issuer_rating'], r['issue_date'], r['maturity_date'], r['tenor_y']])
        if r['issue_date'][:7] >= ISSUE_FROM: issues.append([r['issue_date'], round(float(r['issue_twd100m']), 4), i])
        if r['removed_on']: continue
        p, flag = M.schedule(r, asof); flags[flag] += 1
        if flag == 'perpetual': perp[(KINDS.index(k), sub, issuer)] += float(r['outstanding_twd100m'] or 0); continue
        whole = len(M.months_and_shares(r['repayment_note']) or [1]) if r['repayment_code'] == '2' else 1
        for j, (d, a) in enumerate(p): pays.append([d, round(a, 4), i, whole - len(p) + j + 1, whole, flag])
    # 國庫券：貼現發行、到期一次還本，利率欄放得標貼現率
    for b in T.load():
        i = len(bonds); a = float(b['issue_twd100m'])
        bonds.append([b['bill_id'], f"國庫券{b['days']}天", '中央政府', 4, 0, b['discount_pct'], '', b['issue_date'], b['maturity_date'], '%.3g' % (int(b['days']) / 365)])
        if b['issue_date'][:7] >= ISSUE_FROM: issues.append([b['issue_date'], a, i])
        if b['maturity_date'] > asof: pays.append([b['maturity_date'], a, i, 1, 1, 'bill'])
    pays.sort(key=lambda x: (x[0], bonds[x[2]][0])); issues.sort(key=lambda x: (x[0], bonds[x[2]][0]))
    return dict(asof=asof, kinds=KINDS, alias=alias, bonds=bonds, pays=pays, issues=issues, perp=[[k, s, round(a, 4), n] for (k, s, n), a in sorted(perp.items())]), flags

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
