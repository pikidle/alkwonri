# 알권리 · 자동 갱신 스크립트 (GitHub Actions가 매일 실행)
# 하는 일
#  1. 현직 국회의원 명단·정당·선거구·상임위·당선 횟수 갱신 (새 의원 추가, 그만둔 의원 제외)
#  2. 의원별 법률안 발의·통과 건수와 최근 발의 법안 갱신, 공약에 연결된 법안의 처리 상태 갱신
#  3. 최근 본회의 표결 400건 기준 의원별 표결 참여율 갱신 + 쟁점 법안(votes.json) 생성
#  4. 국회의원 공식 사진(photos/의원ID.jpg) 내려받기
#  5. 앱 화면의 '○○ 기준' 날짜 갱신
# 안전장치: 받아 온 자료가 비정상(의원 수 280명 미만 등)이면 아무 파일도 바꾸지 않고 종료함
# 자동으로 바뀌지 않는 것: 공약 문장, 선관위 재산·병역·전과·납세, 정치자금, 단체장·국무위원 정보

import os, re, io, json, time, sys
from collections import Counter, defaultdict
import requests

KEY = os.environ.get('ASSEMBLY_KEY', '').strip()
if not KEY:
    sys.exit('ASSEMBLY_KEY 비밀값이 없음 → 저장소 Settings > Secrets 에 등록 필요')
BASE = 'https://open.assembly.go.kr/portal/openapi/'
S = requests.Session(); S.headers.update({'User-Agent': 'Mozilla/5.0 (alkwonri-bot)'})
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)
PASS = ('원안가결', '수정가결', '대안반영폐기', '수정안반영폐기')
VOTE_SAMPLE = 400


def api(ep, **p):
    rows, page, fail = [], 1, 0
    while True:
        q = dict(KEY=KEY, Type='json', pIndex=page, pSize=1000, **p)
        try:
            d = S.get(BASE + ep, params=q, timeout=40).json()
        except Exception as e:
            fail += 1
            if fail > 5: raise
            print('  다시 시도', e); time.sleep(3); continue
        if ep not in d:
            res = d.get('RESULT', {})
            if page == 1 and res.get('CODE') not in (None, 'INFO-200'):
                print('  응답:', res)
                if res.get('CODE') == 'ERROR-290':
                    sys.exit('인증키가 유효하지 않음 → ASSEMBLY_KEY 비밀값 확인')
            return rows
        body = d[ep][1].get('row', [])
        total = d[ep][0]['head'][0]['list_total_count']
        rows += body
        if len(rows) >= total or not body:
            return rows
        page += 1; time.sleep(0.15)


def rlabel(res):
    return '가결·반영' if res in PASS else ('계류' if not res else res)


def main():
    members = json.load(open(P('members.json'), encoding='utf-8'))
    old = {m['id']: m for m in members}

    # ── 1. 현직 명단 ─────────────────────────────
    print('① 현직 의원 명단')
    cur = api('nwvrqwxyaytdsfvhu')
    print(f'   {len(cur)}명')
    if len(cur) < 280:
        sys.exit(f'의원 수 비정상({len(cur)}명) → 갱신 중단')
    new_list, added = [], []
    for r in cur:
        mid = r['MONA_CD']
        m = dict(old.get(mid) or {})
        if not m:
            added.append(r['HG_NM'])
            m = {'id': mid, 'hanja': r.get('HJ_NM'), 'birth': (r.get('BTH_DATE') or '')[:4], 'sex': r.get('SEX_GBN_NM'),
                 'edu': None, 'career': [], 'pledges': None, 'nec': None, 'pf': None, 'news': [],
                 'speaker': False, 'demo': False,
                 'bills': {'proposed': 0, 'passed': 0, 'cosp': 0, 'recent': []},
                 'votes': {'rate': None, 'total': 0, 'yes': 0, 'no': 0, 'abst': 0, 'absent': 0, 'recent': []}}
        m['name'] = r['HG_NM']
        m['party'] = r.get('POLY_NM') or m.get('party')
        orig = (r.get('ORIG_NM') or '').strip()
        if orig: m['district'] = orig
        if r.get('REELE_GBN_NM'): m['reelect'] = r['REELE_GBN_NM']
        if r.get('CMIT_NM'): m['committee'] = r['CMIT_NM'].split(',')[0].strip()
        new_list.append(m)
    gone = [old[k]['name'] for k in old if k not in {m['id'] for m in new_list}]
    print(f'   새 의원 {added or "없음"} · 제외 {gone or "없음"}')

    names = Counter(m['name'] for m in new_list)
    by_name = {m['name']: m for m in new_list if names[m['name']] == 1}
    by_id = {m['id']: m for m in new_list}

    # ── 2. 법률안 ─────────────────────────────
    print('② 제22대 법률안')
    bills = api('nzmimeepazxkubdpn', AGE=22)
    print(f'   {len(bills)}건')
    if len(bills) < 1000:
        sys.exit('법률안 수 비정상 → 갱신 중단')
    rep = defaultdict(list); cosp = Counter(); status = {}
    for b in bills:
        nm = b.get('BILL_NAME') or ''
        res = b.get('PROC_RESULT') or ''
        rec = {'n': nm, 'r': rlabel(res), 'd': (b.get('PROPOSE_DT') or '')[:10], 'pass': res in PASS}
        tgt = by_id.get(b.get('RST_MONA_CD') or '') or by_name.get((b.get('RST_PROPOSER') or '').strip())
        if tgt: rep[tgt['id']].append(rec)
        for pn in re.split(r'[,\s]+', b.get('PUBL_PROPOSER') or ''):
            if pn and pn in by_name: cosp[by_name[pn]['id']] += 1
        status[nm] = rlabel(res)
    has_cd = any(b.get('RST_MONA_CD') for b in bills[:200])
    for m in new_list:
        if names[m['name']] > 1 and not has_cd:
            continue  # 동명이인은 대표발의자 코드가 없으면 기존 값 유지
        L = rep.get(m['id'], [])
        L.sort(key=lambda x: x['d'], reverse=True)
        m['bills'] = {'proposed': len(L), 'passed': sum(x['pass'] for x in L),
                      'cosp': cosp.get(m['id'], m['bills'].get('cosp', 0)),
                      'recent': [{'n': x['n'], 'r': x['r'], 'd': x['d']} for x in L[:3]]}
        # 공약에 연결된 법안 상태 갱신
        P_ = m.get('pledges')
        if P_:
            for it in P_['items']:
                for lb in it.get('b', []):
                    if lb['n'] in status: lb['r'] = status[lb['n']]
                rs = [lb['r'] for lb in it.get('b', [])]
                it['s'] = 'passed' if '가결·반영' in rs else ('pending' if '계류' in rs else it.get('s', 'none'))

    # ── 3. 본회의 표결 ─────────────────────────────
    print(f'③ 최근 본회의 표결 {VOTE_SAMPLE}건')
    voted = [b for b in bills if (b.get('PROC_RESULT') or '') in ('원안가결', '수정가결', '부결')]
    voted.sort(key=lambda b: b.get('PROC_DT') or b.get('PROPOSE_DT') or '', reverse=True)
    voted = voted[:VOTE_SAMPLE]
    per = defaultdict(Counter); recent = defaultdict(list); issues = []
    for i, b in enumerate(voted, 1):
        rows = api('nojepdqqaweusdfbi', AGE=22, BILL_ID=b['BILL_ID'])
        if not rows: continue
        v, c = {}, Counter()
        date = (rows[0].get('VOTE_DATE') or b.get('PROC_DT') or '')[:8].replace('-', '')
        for r in rows:
            mid = r.get('MONA_CD'); res = r.get('RESULT_VOTE_MOD') or '불참'
            if not mid: continue
            per[mid][res] += 1
            if len(recent[mid]) < 3: recent[mid].append({'n': b.get('BILL_NAME'), 'd': date, 'r': res})
            code = {'찬성': 'Y', '반대': 'N', '기권': 'A'}.get(res)
            if code: v[mid] = code; c[code] += 1
        issues.append({'id': b['BILL_ID'], 'n': b.get('BILL_NAME'), 'd': date,
                       'r': '부결' if b.get('PROC_RESULT') == '부결' else '가결',
                       'c': [c['Y'], c['N'], c['A']], 'v': v, 'link': b.get('DETAIL_LINK')})
        if i % 100 == 0: print(f'   {i}/{len(voted)}')
        time.sleep(0.1)
    if len(issues) < VOTE_SAMPLE * 0.5:
        sys.exit('표결 자료 수집 부족 → 갱신 중단')
    for m in new_list:
        c = per.get(m['id'])
        if not c: continue
        tot = sum(c.values()); part = c['찬성'] + c['반대'] + c['기권']
        m['votes'] = {'rate': round(part / tot * 100, 1) if tot else None, 'total': tot,
                      'yes': c['찬성'], 'no': c['반대'], 'abst': c['기권'], 'absent': tot - part,
                      'recent': recent[m['id']]}
    top = sorted([x for x in issues if x['c'][1] + x['c'][2] >= 10], key=lambda x: (-(x['c'][1] + x['c'][2]), x['d']))[:60]
    top.sort(key=lambda x: x['d'], reverse=True)
    asof = time.strftime('%Y.%m.%d', time.gmtime(time.time() + 9 * 3600))
    votes = {'asof': asof, 'checked': len(issues),
             'rule': f'최근 본회의 표결 법안 {len(issues)}건 중 반대·기권이 10표 이상인 법안을 반대·기권 수가 많은 순으로 최대 60건', 'bills': top}

    # ── 4. 공식 사진 ─────────────────────────────
    print('④ 공식 사진')
    have = []
    try:
        from PIL import Image
        allm = api('ALLNAMEMBER')
        pk = 'NAAS_PIC' if allm and 'NAAS_PIC' in allm[0] else None
        if pk:
            pics = defaultdict(list)
            for r in allm:
                if r.get(pk): pics[r.get('NAAS_NM')].append(r)
            norm = lambda s: re.sub(r'[\s·,()]', '', s or '')
            for m in new_list:
                fp = P('photos', m['id'] + '.jpg')
                if os.path.exists(fp): have.append(m['id']); continue
                cs = pics.get(m['name'], [])
                if len(cs) > 1:
                    cs = [r for r in cs if norm(m.get('district')) in norm(str(r.get('ELECD_NM', '')))] or cs[:1]
                if not cs: continue
                try:
                    img = Image.open(io.BytesIO(S.get(cs[0][pk], timeout=20).content)).convert('RGB')
                    img.thumbnail((300, 400)); img.save(fp, 'JPEG', quality=85); have.append(m['id'])
                except Exception as e:
                    print('   사진 실패', m['name'], e)
                time.sleep(0.05)
        else:
            print('   사진 항목 없음 · 건너뜀')
    except Exception as e:
        print('   사진 단계 건너뜀', e)
        keep = {m['id'] for m in new_list}
    for f in os.listdir(P('photos')):   # 그만둔 의원 사진만 삭제 (직접 올린 대통령·단체장 등 사진은 유지)
        if f.endswith('.jpg') and f[:-4] in old and f[:-4] not in by_id: os.remove(P('photos', f))
    have = sorted(f[:-4] for f in os.listdir(P('photos')) if f.endswith('.jpg'))
    print(f'   사진 {len(have)}명 (직접 올린 사진 포함)')
    # ── 5. 저장 ─────────────────────────────
    new_list.sort(key=lambda m: m['name'])
    json.dump(new_list, open(P('members.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(votes, open(P('votes.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(sorted(have), open(P('photos', 'index.json'), 'w'))
    y, mo, d = asof.split('.')
    html = open(P('index.html'), encoding='utf-8').read()
    html = re.sub(r"BASE='[^']*',BASEF='[^']*'", f"BASE='{int(mo)}.{int(d)}',BASEF='{y}.{int(mo)}.{int(d)}'", html, count=1)
    open(P('index.html'), 'w', encoding='utf-8').write(html)
    print(f'✅ 완료 · 기준일 {asof} · 의원 {len(new_list)}명 · 쟁점 법안 {len(top)}건')


if __name__ == '__main__':
    main()
