#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NST 회신 도우미 (Python / tkinter 버전)

실행:  python nst_app.py
필요:  Python 3.8+ (tkinter 포함 버전, 별도 설치 패키지 없음)
로그:  이 파일과 같은 폴더의 nst_reply_logs.json 에 저장됩니다.
       (웹 버전에서 내보낸 JSON 백업과 형식이 같아 서로 가져오기/내보내기가 됩니다.)
"""
import csv
import json
import math
import os
import re
import sys
from datetime import datetime, timezone

try:
    import tkinter as tk
    from tkinter import ttk, messagebox, filedialog
    import tkinter.font as tkfont
except ImportError:  # 계산/회신지 로직만 쓰는 경우(테스트)에는 tkinter 없이도 import 가능
    tk = None

# ======================================================================
# 데이터
# ======================================================================
D = __DATA__

BLANK = '선택 안 함'
NAN = float('nan')
FAM = {
    'NTS': {'pre': 'NTSEF', 'sizes': [[5, 506], [10, 1012]]},
    'SMOK': {'pre': 'SMOK', 'sizes': [[10, 986], [15, 1477], [20, 1970]]},
    'SMKP': {'pre': 'SMKP', 'sizes': [[12, 1206], [15, 1448], [19, 1904]]},
    'OLN': {'pre': 'OLN', 'sizes': [[10, 1000], [15, 1500]]},
    'POPE': {'pre': 'POPE', 'sizes': [[10, 1000], [15, 1500]]},
    'OMAPLP': {'pre': 'OMAPLP5'}, 'C10': {'pre': 'C10'}, 'CP11': {'pre': 'CP11'}, 'WNP2': {'pre': 'WNP2'},
    '디펩티벤': {'pre': 'DP1'}, '토파뉴솔': {'pre': '10TP5'}, '파미솔': {'pre': 'PL5'}, '네프리솔': {'pre': 'NE2.5'},
    '스모프20%': {'pre': 'D20SMOF5', 'plain': True}, '5% 포도당': {'pre': '5DW', 'plain': True},
}
PERI = ['SMKP', 'POPE', 'CP11', 'WNP2', 'OMAPLP']
CENT = ['NTS', 'SMOK', 'OLN', 'C10']
RTH = {'일반': '일반(RTH)', 'DM': 'DM솔루션(RTH)', '장솔루션': '장솔루션(RTH)', '고단백': '고단백(RTH)'}
MEALS = {'일반밥': [2000, 90], '일반죽': [1800, 85], '일반미음': [1200, 45]}
MEAL_TYPES = ['일반밥', '일반죽', '일반미음', '기타']
TPLS = [('npo', 'NPO'), ('npo_ld', 'LD 예정'), ('oral', 'oral diet'), ('enpn', 'EN+PN'),
        ('kim', '김석중교수님'), ('obgy', '산부인과'), ('rec_npo', 'NPO 추천제형'), ('rec_oral', 'oral diet 추천제형')]
BASIS_KEYS = ['hb', 'mif', 'ibw25', 'ibw30']
IND = ' ' * 16
CEFTXT = ('*DW-CTR2GJ 투여되고 있습니다. ceftriaxone은 칼슘을 함유하는 TPN과 Y-site incompatible하므로 '
          'ceftriaxone 투여중에는 TPN투여 중지하시고 ceftriaxone 투여 전후로 flushing을 권장합니다.')
LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'nst_reply_logs.json')


# ======================================================================
# 숫자/문자열 유틸 (JavaScript 동작과 동일하게 맞춤)
# ======================================================================
def isfinite(x):
    return isinstance(x, (int, float)) and math.isfinite(x)


def rnd(n, d=0):
    """JS Math.round 방식(반올림, .5는 위로)."""
    f = 10 ** d
    return math.floor(n * f + 0.5) / f


def fmt(x):
    """JS String(number) 처럼: 정수면 소수점 없이."""
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


def b1(n, d=0):
    return fmt(rnd(n, d)) if isfinite(n) else ''


def show(n, d=0):
    return fmt(rnd(n, d)) if isfinite(n) else '–'


def num(s):
    try:
        v = float(str(s).strip())
        return v if math.isfinite(v) else NAN
    except (ValueError, TypeError):
        return NAN


def numz(s):
    """JS: num(x) || 0"""
    v = num(s)
    return v if isfinite(v) and v != 0 else 0.0


def stamp(ts):
    try:
        d = datetime.fromisoformat(ts.replace('Z', '+00:00')).astimezone()
        return d.strftime('%Y-%m-%d %H:%M')
    except Exception:
        return str(ts)


def now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def find(lst, name):
    for x in lst:
        if x['name'] == name:
            return x
    return None


# ======================================================================
# 계산
# ======================================================================
def compute(S):
    """S: 화면 입력값(문자열) 딕셔너리 -> 계산 결과 딕셔너리"""
    sex = S['sex']
    age, h, w = num(S['age']), num(S['ht']), num(S['wt'])
    af = num(S['af'])
    if not isfinite(af) or af == 0:
        af = 1.2
    ok_hw = h > 0 and w > 0
    ibw_raw = h * h * (22 if sex == 'M' else 21) * 1e-4 if h > 0 else NAN
    bmi = w / (h * h * 1e-4) if ok_hw else NAN
    ok_age = isfinite(age) and ok_hw
    if ok_age:
        if sex == 'M':
            hb = (66.4 + 13.7 * w + 5 * h - 6.8 * age) * af
            mif = (10 * w + 6.25 * h - 5 * age + 5) * af
        else:
            hb = (655.1 + 9.6 * w + 1.85 * h - 4.78 * age) * af
            mif = (10 * w + 6.25 * h - 5 * age - 161) * af
    else:
        hb = mif = NAN
    ibw25 = rnd(ibw_raw * 25 / 100) * 100 if isfinite(ibw_raw) else NAN
    ibw30 = rnd(ibw_raw * 30 / 100) * 100 if isfinite(ibw_raw) else NAN
    ibw = rnd(ibw_raw, 1) if isfinite(ibw_raw) else NAN
    bases = {
        'ibw25': {'label': 'IBW ×25', 'val': ibw25, 'sentence': 'IBW 를 기준으로 계수법(*25)을 적용하면'},
        'ibw30': {'label': 'IBW ×30', 'val': ibw30, 'sentence': 'IBW 를 기준으로 계수법(*30)을 적용하면'},
        'hb': {'label': 'Harris-Benedict ×AF', 'val': hb, 'sentence': 'Harris-Benedict eq(Activity Factor 적용)로 계산하면'},
        'mif': {'label': 'Mifflin ×AF', 'val': mif, 'sentence': 'Mifflin eq(Activity Factor 적용)로 계산하면'},
    }
    basis = S['basis']
    if basis != 'manual':
        v = bases[basis]['val']
        tcn = rnd(v) if isfinite(v) else NAN
    else:
        tcn = num(S['tcn'])
    en_item = find(D['en'], S['enSel'])
    en_ml = numz(S['enMl'])
    if en_item:
        en = {'kcal': en_item['cal'] * en_ml / 1000, 'prot': en_item['prot'] * en_ml / 1000,
              'lip': en_item['lip'] * en_ml / 1000, 'ml': en_ml}
    else:
        en = {'kcal': 0, 'prot': 0, 'lip': 0, 'ml': 0}

    def pn_calc(sel, ml_s):
        it = find(D['pn'], sel)
        ml = numz(ml_s)
        if it:
            return {'kcal': it['cal'] / it['ml'] * ml, 'prot': it['prot'] / it['ml'] * ml,
                    'lip': it['lip'] / it['ml'] * ml, 'ml': ml}
        return {'kcal': 0, 'prot': 0, 'lip': 0, 'ml': 0}

    pn1 = pn_calc(S['pn1Sel'], S['pn1Ml'])
    pn2 = pn_calc(S['pn2Sel'], S['pn2Ml'])
    total = {k: en[k] + pn1[k] + pn2[k] for k in ('kcal', 'prot', 'lip')}
    ref_kind = S['refW']
    ref_wt = ibw if ref_kind == 'IBW' else w
    pct = total['kcal'] / tcn * 100 if tcn > 0 else NAN
    gkg = total['prot'] / ref_wt if ref_wt > 0 else NAN
    return dict(sex=sex, age=age, h=h, w=w, af=af, ibw=ibw, ibw_raw=ibw_raw, bmi=bmi, bases=bases, tcn=tcn,
                en=en, pn1=pn1, pn2=pn2, sum=total, pct=pct, gkg=gkg, ref_kind=ref_kind, ref_wt=ref_wt)


def bmi_hint(bmi):
    if not isfinite(bmi):
        return ''
    i = 0 if bmi < 18.5 else 1 if bmi < 23 else 2 if bmi < 25 else 3 if bmi < 30 else 4
    return D['bmiHint'][i]


def supply_sentence(c):
    p = []
    if c['en']['ml'] > 0:
        p.append('EN')
    if c['pn1']['ml'] > 0 or c['pn2']['ml'] > 0:
        p.append('PN')
    lab = '+'.join(p)
    if not lab:
        return ''
    g = '(%sg/kg)' % show(c['gkg'], 2) if isfinite(c['gkg']) else ''
    return '현재 %s으로 공급중인 열량 %skcal/d, 단백질 %sg%s 입니다.' % (
        lab, show(c['sum']['kcal']), show(c['sum']['prot'], 1), g)


def need_sentence(c, basis):
    if not c['tcn'] > 0:
        return ''
    if basis == 'manual':
        return '환자의 하루 필요열량은 %skcal입니다.' % fmt(rnd(c['tcn']))
    return '환자의 하루 필요열량은 %s %skcal입니다.' % (c['bases'][basis]['sentence'], fmt(rnd(c['tcn'])))


# ======================================================================
# 회신지 생성
# ======================================================================
def pn_code(name, ml_day):
    f = FAM.get(name)
    if not f:
        return name
    code = f['pre']
    if 'sizes' in f:
        best = f['sizes'][0]
        for z in f['sizes']:
            if abs(z[1] - ml_day) < abs(best[1] - ml_day):
                best = z
        code = f['pre'] + str(best[0])
    return ('' if f.get('plain') else 'DAM-') + code


def rate_of(name, ml):
    return '1bag' if (name == 'OMAPLP' and abs(ml - 500) < 1) else '%scc/hr' % b1(ml / 24, 1)


def multi(arr):
    if len(arr) <= 1:
        return arr[0] if arr else ''
    return ('\n' + IND).join('%d) %s' % (i + 1, l) for i, l in enumerate(arr))


def rec_item(sel, hr_s):
    it = find(D['pn'], sel)
    hr = num(hr_s)
    if not it or not hr > 0:
        return None
    ml = hr * 24
    return {'name': sel, 'ml': ml, 'kcal': it['cal'] / it['ml'] * ml, 'prot': it['prot'] / it['ml'] * ml,
            'code': pn_code(sel, ml), 'rate': '%scc/hr' % b1(hr, 1)}


def meal_base(S):
    n = S['mealType']
    if n == '기타':
        return [num(S['mealBaseK']), num(S['mealBaseP'])]
    return MEALS.get(n) or MEALS['일반밥']


def build_extra(S):
    """'기타' 블럭: 일반수액 5DS 문구 + ceftriaxone 문구"""
    hr = num(S['d5hr'])
    L = []
    if hr > 0:
        g = hr * 24 * 0.05
        L.append('*D5DS10B-A %scc/hr: glucose %sg (%skcal)' % (b1(hr, 1), b1(g, 1), b1(g * 3.4, 1)))
    if S.get('cef'):
        L.append(CEFTXT)
    return '\n'.join(L)


def build_reply(S):
    tpl = S['tpl']
    if not tpl:
        return ''
    c = compute(S)
    tcn = b1(c['tcn'], 0)
    w = c['ref_wt']

    def gk_of(p):
        return b1(p / w, 2) if w > 0 else ''

    from_g, to_g = num(S['rpFrom']), num(S['rpTo'])
    pr_req = ''
    if w > 0 and from_g > 0:
        pr_req = ('%s-%s' % (b1(w * from_g, 1), b1(w * to_g, 1))) if (to_g > 0 and to_g != from_g) else b1(w * from_g, 1)

    # 공급
    pn_items = []
    for sel, k in (('pn1Sel', 'pn1'), ('pn2Sel', 'pn2')):
        name, o = S[sel], c[k]
        if name and o['ml'] > 0:
            pn_items.append({'name': name, 'ml': o['ml'], 'kcal': o['kcal'], 'prot': o['prot']})
    pn_lines = ['%s %s: 열량 %skcal, 단백질 %sg' % (pn_code(p['name'], p['ml']), rate_of(p['name'], p['ml']),
                                                  b1(p['kcal'], 0), b1(p['prot'], 2)) for p in pn_items]
    supply = multi(pn_lines)
    pn_rates = ' + '.join(rate_of(p['name'], p['ml']) for p in pn_items)
    en_name = S['enSel']
    en_on = bool(en_name) and c['en']['ml'] > 0
    en_label = RTH.get(en_name, en_name)
    d5hr = num(S['d5hr'])
    d5on = d5hr > 0
    d5g = d5hr * 24 * 0.05 if d5on else 0
    d5k = d5g * 3.4
    d5part = ' 및 일반수액 (5DS %scc/hr)' % b1(d5hr, 1) if d5on else ''
    d5foot = '*D5DS10B-B %scc/hr: glucose %sg (%skcal)' % (b1(d5hr, 1), b1(d5g, 1), b1(d5k, 1)) if d5on else ''
    letter = '' if S['pnPath'] == 'auto' else S['pnPath']
    if not letter and pn_items:
        if pn_items[0]['name'] in PERI:
            letter = 'p'
        elif pn_items[0]['name'] in CENT:
            letter = 'c'
    tpn_word = '%s–TPN' % letter if letter else 'TPN'
    kc_all = c['sum']['kcal'] + d5k
    pr_all = c['sum']['prot']
    kc, pr, gk = b1(kc_all, 0), b1(pr_all, 2), gk_of(pr_all)

    # 식사
    meal_name = S['mealType']
    M = meal_base(S)
    pct = num(S['mealPct'])
    meal_k = M[0] * pct / 100 if pct > 0 else 0
    meal_p = M[1] * pct / 100 if pct > 0 else 0
    meal_table = ['%d) %d%% 섭취: 열량 %skcal, 단백질 %sg' % (i + 1, p, b1(M[0] * p / 100, 0), b1(M[1] * p / 100, 1))
                  for i, p in enumerate((30, 50, 70, 100))]
    pct_s = fmt(pct) if pct > 0 else ''
    mk_s = b1(meal_k, 0) if pct > 0 else ''
    mp_s = b1(meal_p, 1) if pct > 0 else ''

    # 추천
    r1, r2 = rec_item(S['rec1Sel'], S['rec1Hr']), rec_item(S['rec2Sel'], S['rec2Hr'])
    recs = [r for r in (r1, r2) if r]

    def rec_line(r):
        return '%s %s: 열량 %skcal, 단백질 %sg' % (r['code'], r['rate'], b1(r['kcal'], 0), b1(r['prot'], 2))

    rec_text = multi([rec_line(r) for r in recs])

    def sig(a):
        return '+'.join(sorted(x['name'] for x in a))

    rk = rnd(sum(r['ml'] / 24 for r in recs) * 10)
    sk = rnd(sum(x['ml'] / 24 for x in pn_items) * 10)
    if not recs:
        direction = 'keep'
    elif rk > sk:
        direction = 'up'
    elif rk < sk:
        direction = 'down'
    else:
        direction = 'chg' if sig(recs) != sig(pn_items) else 'keep'
    t = 'npo_' + direction if tpl == 'npo' else tpl
    rec_tag = ' + '.join('%s %s' % (r['code'], r['rate']) for r in recs)
    r1_tag = '%s %s' % (r1['code'], r1['rate']) if r1 else ''

    def hdr(rec):
        return ['[ 요구량 ] 열량 %skcal, 단백질 %sg' % (tcn, pr_req), '[ 공급량 ] %s' % supply, '[ 추천량 ] %s' % rec]

    VIT = '- Commercial TPN에는 vitamin이 포함되어 있지 않습니다. 금식 유지하는 동안 multivitamin 보충투여 고려해주십시오.'
    kab = S['pn1Sel'] == 'C10' or S['pn2Sel'] == 'C10'
    KABBST = ('- 중심정맥용 콤비플렉스는 dextrose 고함량제형 (250g/bag) 입니다. '
              'TPN 투여 시 BST를 체크하여 180mg/dL이하로 유지하시기 바랍니다.')
    BST = KABBST if kab else '- BST를 체크하여 180mg/dL이하로 유지하시기 바랍니다.'
    cur = '- 현재 %s%s으로 공급 중인 열량 %skcal/d, 단백량 %sg(%sg/kg)' % (tpn_word, d5part, kc, pr, gk)
    verb = {'up': '증량', 'down': '감량', 'chg': '변경'}
    state_txt = {'up': '으로 요구량 미만으로 공급 중입니다.', 'down': '으로 과량 공급 중입니다.'}
    L = []

    if t == 'npo_keep':
        L = hdr('TPN 현 용량 유지') + ['', cur + '입니다. NPO state 입니다. Diet 시작 전까지 TPN은 현 용량 유지해주시기 바랍니다.',
                                    '', VIT, '', BST]
    elif t == 'npo_up':
        L = hdr(rec_text) + ['', cur + '으로 요구량 미만으로 공급 중입니다. NPO state입니다.', '',
                             '- 곧 식이 재개 예정이라면 TPN 현 용량 유지하셔도 되겠으나, NPO 지속될 예정이라면 좀 더 충분한 영양 공급 위하여 '
                             '<%s> 으로 증량 고려해보시기 바랍니다.' % r1_tag,
                             ('*%s %s: 열량 %skcal, 단백질 %sg(%sg/kg)' % (r1['code'], r1['rate'], b1(r1['kcal'], 0), b1(r1['prot'], 2), gk_of(r1['prot'])))
                             if r1 else '*(g/kg)', '',
                             '- TPN 증량 시 환자 수분요구량에 맞추어 기타 fluid 공급량 조절해주십시오.', '', VIT, '', BST]
    elif t == 'npo_chg':
        L = hdr(rec_text) + ['', cur + '입니다. NPO state 입니다.', '',
                             '- TPN은 <%s>로 변경 고려해보십시오.' % rec_tag] + \
            ['*%s(%sg/kg)' % (rec_line(r), gk_of(r['prot'])) for r in recs] + ['', VIT, '', BST]
    elif t == 'npo_down':
        L = hdr(rec_text) + ['', cur + '으로 과량 공급 중입니다. TPN은 <%s>로 감량하셔도 충분하겠습니다.' % (r1_tag if r1 else 'cc/hr'), '',
                             '- 과도한 열량공급은 hepatic steatosis, cholestasis, hypercapnia를 유발할 수 있습니다.', '',
                             '- TPN 감량 시 환자 수분요구량에 맞추어 기타 fluid 공급량 조절해주십시오.', '', VIT, '', BST]
    elif t == 'npo_ld':
        L = hdr('TPN 현 용량 유지') + ['', cur + '입니다. 오늘 LD 시작 예정입니다. TPN은 현 용량 유지하시다가 식이 진행에 따라 단계적으로 감량 계획해주십시오.', '',
                                    '- 미음식이의 경우 단백질 함량 부족합니다. 가능하다면 LD → SD → TD로 식이 이행 계획해주십시오.', '', BST]
    elif t == 'oral':
        kc_o, pr_o = kc_all + meal_k, pr_all + meal_p
        if direction == 'keep':
            tpn_txt = 'TPN은 현 용량 유지하시며'
        else:
            tpn_txt = 'TPN은 <%s>로 %s하시며' % (rec_tag, verb[direction])
        L = ['[ 요구량 ] 열량 %skcal, 단백질 %sg' % (tcn, pr_req),
             '[ 식사량 ] %s%% (약 %skcal, 단백질 %sg)' % (pct_s, mk_s, mp_s),
             '[ 공급량 ] %s' % supply,
             '[ 추천량 ] %s' % ('TPN 현 제형 유지' if direction == 'keep' else rec_text), '',
             '- 경구 섭취 및 TPN으로 제공되는 열량 약 %skcal, 단백량 %sg(%sg/kg)%s %s 가능한 만큼 경구섭취 독려해주시기 바랍니다.' % (
                 b1(kc_o, 0), b1(pr_o, 2), gk_of(pr_o), state_txt.get(direction, ' 입니다.'), tpn_txt), '',
             '- 식사량에 따른 열량, 단백질 제공량 (%s, 1일 기준)' % meal_name] + meal_table + [
            '', '- 식이 진행에 문제 없다면 식사량 증가함에 따라 TPN은 단계적으로 감량 계획해주십시오.', '', BST]
    elif t == 'enpn':
        en_item = find(D['en'], en_name)
        list_txt = ['%d) %s%dcc: 열량 %skcal, 단백질 %sg' % (
            i + 1, en_label + ' ' if en_label else '', v,
            b1(en_item['cal'] * v / 1000, 0) if en_item else '', b1(en_item['prot'] * v / 1000, 2) if en_item else '')
            for i, v in enumerate((300, 500, 600, 800, 900, 1200, 1500))]
        if direction == 'keep':
            tpn_txt = 'TPN은 현 용량 유지해주시고,'
        else:
            tpn_txt = 'TPN은 <%s>로 %s해주시고,' % (rec_tag, verb[direction])
        tail = '증량된다면 TPN tapering' if direction == 'up' else '증량 된다면 TPN 중단'
        L = ['[ 요구량 ] 열량 %skcal, 단백질 %sg' % (tcn, pr_req),
             '[ EN 공급량 ] 열량 %skcal, 단백질 %sg' % (b1(c['en']['kcal'], 0) if en_on else '', b1(c['en']['prot'], 2) if en_on else ''),
             '[ PN 공급량 ] %s' % supply,
             '[ PN 추천량 ] %s' % ('TPN 현 제형 유지' if direction == 'keep' else rec_text), '',
             '- IBW*25=%skcal, IBW*30=%skcal' % (b1(c['bases']['ibw25']['val'], 0), b1(c['bases']['ibw30']['val'], 0)), '',
             '- EN+PN으로 제공되는 열량 약 %skcal, 단백량 %sg(%sg/kg)%s %s 이후 경장영양 더 %s 고려해주십시오.' % (
                 kc, pr, gk, state_txt.get(direction, ' 입니다.'), tpn_txt, tail), '',
             '- EN, PN 공급 열량, 단백질'] + list_txt + ['', BST]
    elif t == 'kim':
        L = hdr('현 제형 유지') + ['', '- 오늘 pre fluid TPN 으로 공급 예정인 열량 %skcal, 단백량 %sg(%sg/kg) 입니다. 저녁 이후 금식 예정입니다.' % (kc, pr, gk), '',
                                 '- TPN은 현 용량 유지하시다가 식이 진행에 따라 단계적으로 감량해주십시오.', '', BST]
    elif t == 'obgy':
        L = hdr('현 제형 유지') + ['', '- 금일 수술 후 main %scc/hr + tpn %s 으로 공급 예정인 열량 %skcal/d, 단백량 %sg(%sg/kg)입니다. NPO state입니다.' % (
            b1(d5hr, 1) if d5on else '', pn_rates or 'cc/hr', kc, pr, gk), '',
                                 '- Diet 시작 전까지 TPN은 현 용량 유지해주시기 바랍니다.', '', BST]
        if d5foot:
            L.append(d5foot)
    elif t == 'rec_npo':
        rec_hdr = multi([rec_line(r) for r in recs]) if len(recs) > 1 else (rec_line(r1) if r1 else '')
        L = ['[ 요구량 ] 열량 %skcal, 단백질 %sg' % (tcn, pr_req), '[ 추천량 ] %s' % rec_hdr, '',
             '- IBW*25=%skcal, IBW*30=%skcal' % (b1(c['bases']['ibw25']['val'], 0), b1(c['bases']['ibw30']['val'], 0)), '',
             '- 금식 기간 동안 적절한 영양 공급 위해 <%s> 고려해보시기 바랍니다.' % r1_tag]
        if r1:
            L.append('*' + rec_line(r1))
        if r2:
            L += ['', '- 2주 이상 TPN 투여 예정이라면 정맥염 등 예방 위해 ★PICC insertion 후★ <%s %s> 고려해보십시오.' % (r2['code'], r2['rate']),
                  '*' + rec_line(r2)]
        L += ['', VIT, '', BST]
    elif t == 'rec_oral':
        has_nts = any(r['name'] == 'NTS' for r in recs)
        L = ['[ 요구량 ] 열량 %skcal, 단백질 %sg' % (tcn, pr_req),
             '[ 식사량 ] %s%% (약 %skcal, 단백질 %sg)' % (pct_s, mk_s, mp_s),
             '[ 추천량 ] %s' % rec_text, '',
             '- 오늘 아침, 점심 %s%% 섭취했습니다. %s 하루 평균 %s%% 섭취 시 제공되는 열량 %skcal, 단백량 %sg입니다.' % (
                 pct_s, meal_name, pct_s, mk_s, mp_s), '']
        if has_nts:
            L += ['- DAM-NTSEF 는 고단백 제형이나, electrolytes free 제형으로 Na 제한 필요 시 고려해보실 수 있겠습니다.', '']
        L += ['- 식이 진행에 문제 없다면 식사량 증가함에 따라 TPN은 단계적으로 감량 계획해주십시오.', '', BST]
    return '\n'.join(L)


# ======================================================================
# 로그 저장소
# ======================================================================
def load_all():
    try:
        with open(LOG_FILE, encoding='utf-8') as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_all(logs):
    with open(LOG_FILE, 'w', encoding='utf-8') as f:
        json.dump(logs, f, ensure_ascii=False, indent=1)


def prod_text(p):
    return '%s %sml' % (p['name'], fmt(p['ml'])) if p and p.get('name') and (p.get('ml') or 0) > 0 else ''


# ======================================================================
# GUI (tkinter)
# ======================================================================
BG, SURFACE, INK, MUTED, LINE = '#EEF2F1', '#FFFFFF', '#16282C', '#5A6C70', '#D3DCDA'
ACCENT, ACCENT_SOFT, SEL, WARN = '#0E6A64', '#D9EEEB', '#FFF2C9', '#A8501A'

_APP_BASE = tk.Tk if tk else object


class App(_APP_BASE):
    def __init__(self):
        super().__init__()
        self.title('NST 회신 도우미')
        self.geometry('1500x960')
        self.configure(bg=BG)
        self.mute = False
        self.basis = 'ibw25'
        self.tpl = None
        self.dirty = False
        self._prog = False
        self.loaded_for = None
        self.picks = self._new_picks()
        self._toast_job = None
        self.chips = {}      # (group, idx) -> label widget
        self.status_chips = {}
        self.tpl_chips = {}
        self.basis_w = {}
        self._setup_font()
        self._setup_vars()
        self._build()
        self.recalc()
        self.refresh_ids()
        self.render_hist()
        self.render_extra()

    # ---------- 기본 ----------
    @staticmethod
    def _new_picks():
        return {'doctor': None, 'dietitian': None, 'nurse': None, 'monitor': [], 'status': None, 'reply': None}

    def _setup_font(self):
        fams = set(tkfont.families())
        fam = next((f for f in ('Malgun Gothic', '맑은 고딕', 'Apple SD Gothic Neo', 'Noto Sans CJK KR', 'NanumGothic') if f in fams), None)
        for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont', 'TkFixedFont'):
            try:
                f = tkfont.nametofont(name)
                f.configure(size=10)
                if fam:
                    f.configure(family=fam)
            except tk.TclError:
                pass
        self.bold = tkfont.nametofont('TkDefaultFont').copy()
        self.bold.configure(weight='bold')
        self.small = tkfont.nametofont('TkDefaultFont').copy()
        self.small.configure(size=9)
        style = ttk.Style(self)
        try:
            style.theme_use('clam')
        except tk.TclError:
            pass
        style.configure('TNotebook', background=BG)
        style.configure('TCombobox', padding=3)

    def _sv(self, name, value='', cb=None):
        v = tk.StringVar(value=value)
        v.trace_add('write', cb or self._on_change)
        self.v[name] = v
        return v

    def _setup_vars(self):
        self.v = {}
        self._sv('pid', '', self._on_pid)
        self._sv('sex', 'M')
        for n, val in (('age', ''), ('ht', ''), ('wt', ''), ('af', '1.2'), ('enMl', ''), ('pn1Ml', ''), ('pn2Ml', ''),
                       ('d5hr', ''), ('rpFrom', '1.2'), ('rpTo', '1.5'), ('mealPct', ''), ('mealBaseK', ''),
                       ('mealBaseP', ''), ('rec1Hr', ''), ('rec2Hr', '')):
            self._sv(n, val)
        for n in ('enSel', 'pn1Sel', 'pn2Sel', 'rec1Sel', 'rec2Sel'):
            self._sv(n, BLANK)
        self._sv('tcn', '', self._on_tcn)
        self._sv('refW', 'CBW')
        self._sv('rpRef', 'CBW', self._on_rpref)
        self._sv('pnPath', 'auto')
        self._sv('mealType', '일반밥')
        v = tk.BooleanVar(value=False)
        v.trace_add('write', lambda *a: self.render_extra())
        self.v['cef'] = v

    def state(self):
        g = lambda k: self.v[k].get()
        sel = lambda k: '' if g(k) == BLANK else g(k)
        S = {k: g(k) for k in ('sex', 'age', 'ht', 'wt', 'af', 'enMl', 'pn1Ml', 'pn2Ml', 'tcn', 'refW', 'd5hr', 'pnPath',
                               'rpFrom', 'rpTo', 'mealType', 'mealPct', 'mealBaseK', 'mealBaseP', 'rec1Hr', 'rec2Hr')}
        for k in ('enSel', 'pn1Sel', 'pn2Sel', 'rec1Sel', 'rec2Sel'):
            S[k] = sel(k)
        S['basis'] = self.basis
        S['tpl'] = self.tpl
        S['cef'] = bool(g('cef'))
        return S

    # ---------- 이벤트 ----------
    def _on_change(self, *a):
        if not self.mute:
            self.recalc()

    def _on_tcn(self, *a):
        if self.mute:
            return
        self.basis = 'manual'
        self.recalc()

    def _on_rpref(self, *a):
        if self.mute:
            return
        self.mute = True
        self.v['refW'].set(self.v['rpRef'].get())
        self.mute = False
        self.recalc()

    def _on_pid(self, *a):
        if not self.mute:
            self.on_pid(False)

    def toast(self, msg):
        self.toast_lbl.config(text=msg)
        if self._toast_job:
            self.after_cancel(self._toast_job)
        self._toast_job = self.after(2400, lambda: self.toast_lbl.config(text=''))

    def copy_text(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.update()
        return True

    # ---------- UI 조립 ----------
    def _card(self, parent, title=None):
        f = tk.Frame(parent, bg=SURFACE, highlightbackground=LINE, highlightthickness=1, padx=12, pady=10)
        if title:
            tk.Label(f, text=title, bg=SURFACE, fg=INK, font=self.bold).pack(anchor='w', pady=(0, 6))
        return f

    def _chip(self, parent, text, cmd, width=None, wraplength=0):
        lb = tk.Label(parent, text=text, bg=BG, fg=INK, relief='solid', bd=1, padx=10, pady=5, cursor='hand2',
                      width=width or 0, wraplength=wraplength, font=self.bold)
        lb.bind('<Button-1>', lambda e: cmd())
        return lb

    def _set_chip(self, lb, on):
        lb.config(bg=SEL if on else BG)

    def _btn(self, parent, text, cmd, primary=False):
        return tk.Button(parent, text=text, command=cmd, bg=ACCENT if primary else SURFACE,
                         fg='white' if primary else INK, activebackground=ACCENT_SOFT, relief='solid', bd=1,
                         padx=12, pady=3, cursor='hand2')

    def _entry(self, parent, var, width=8, **kw):
        return tk.Entry(parent, textvariable=var, width=width, relief='solid', bd=1, bg=BG, fg=INK,
                        highlightthickness=0, **kw)

    def _combo(self, parent, var, values, width=12):
        return ttk.Combobox(parent, textvariable=var, values=values, width=width, state='readonly')

    def _labeled(self, parent, text, widget_factory):
        f = tk.Frame(parent, bg=SURFACE)
        tk.Label(f, text=text, bg=SURFACE, fg=MUTED, font=self.small).pack(anchor='w')
        w = widget_factory(f)
        w.pack(anchor='w')
        return f

    def _build(self):
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill='both', expand=True)
        self.tab_work = tk.Frame(self.nb, bg=BG)
        self.tab_log = tk.Frame(self.nb, bg=BG)
        self.nb.add(self.tab_work, text='  회신 작성  ')
        self.nb.add(self.tab_log, text='  환자 로그  ')
        self.nb.bind('<<NotebookTabChanged>>', lambda e: self.on_tab())
        self.toast_lbl = tk.Label(self, text='', bg=INK, fg='white', padx=10)
        self.toast_lbl.pack(fill='x', side='bottom')
        self._build_work()
        self._build_log()

    def _scroll_area(self, parent):
        canvas = tk.Canvas(parent, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(parent, orient='vertical', command=canvas.yview)
        inner = tk.Frame(canvas, bg=BG)
        win = canvas.create_window((0, 0), window=inner, anchor='nw')
        inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda e: canvas.itemconfig(win, width=e.width))
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)

        def wheel(e):
            if isinstance(e.widget, tk.Text) or isinstance(e.widget, ttk.Combobox):
                return
            if self.nb.index(self.nb.select()) != 0:
                return
            if e.num == 4:
                canvas.yview_scroll(-3, 'units')
            elif e.num == 5:
                canvas.yview_scroll(3, 'units')
            else:
                canvas.yview_scroll(int(-e.delta / 120) if abs(e.delta) >= 120 else (-1 if e.delta > 0 else 1), 'units')
        self.bind_all('<MouseWheel>', wheel)
        self.bind_all('<Button-4>', wheel)
        self.bind_all('<Button-5>', wheel)
        return inner

    # ----- 회신 작성 탭 -----
    def _build_work(self):
        root = self._scroll_area(self.tab_work)
        root.columnconfigure(0, weight=5, uniform='c')
        root.columnconfigure(1, weight=6, uniform='c')
        left = tk.Frame(root, bg=BG)
        right = tk.Frame(root, bg=BG)
        left.grid(row=0, column=0, sticky='nsew', padx=(12, 6), pady=10)
        right.grid(row=0, column=1, sticky='nsew', padx=(6, 12), pady=10)
        bottom = tk.Frame(root, bg=BG)
        bottom.grid(row=1, column=0, columnspan=2, sticky='ew', padx=12, pady=(0, 12))

        self._build_patient(left)
        self._build_info(left)
        self._build_result(left)
        self._build_supply(left)
        self._build_suggestions(right)
        self._build_reply(bottom)

    def _build_patient(self, parent):
        c = self._card(parent, '환자')
        c.pack(fill='x', pady=(0, 8))
        top = tk.Frame(c, bg=SURFACE)
        top.pack(fill='x')
        tk.Label(top, text='환자 등록번호', bg=SURFACE, fg=MUTED, font=self.small).pack(anchor='w')
        row = tk.Frame(c, bg=SURFACE)
        row.pack(fill='x')
        self.pid_cb = ttk.Combobox(row, textvariable=self.v['pid'], width=22)
        self.pid_cb.pack(side='left')
        self.pid_cb.bind('<Return>', lambda e: self.on_pid(True))
        self.pid_cb.bind('<<ComboboxSelected>>', lambda e: self.on_pid(True))
        self._btn(row, '저장', self.save_log, True).pack(side='right')
        self._btn(row, '초기화', self.reset_all).pack(side='right', padx=6)
        self.recent_box = tk.Frame(c, bg=SURFACE)
        self.recent_box.pack(fill='x', pady=(6, 0))
        self.banner = tk.Label(c, text='', bg=ACCENT_SOFT, fg=INK, anchor='w', justify='left', wraplength=520, padx=8, pady=4)

    def _build_info(self, parent):
        c = self._card(parent, '환자 정보')
        c.pack(fill='x', pady=(0, 8))
        row = tk.Frame(c, bg=SURFACE)
        row.pack(fill='x')

        def col(text):
            f = tk.Frame(row, bg=SURFACE)
            f.pack(side='left', padx=(0, 10))
            tk.Label(f, text=text, bg=SURFACE, fg=MUTED, font=self.small).pack(anchor='w')
            return f
        f = col('성별')
        sx = tk.Frame(f, bg=SURFACE)
        sx.pack()
        for txt, val in (('남', 'M'), ('여', 'F')):
            tk.Radiobutton(sx, text=txt, value=val, variable=self.v['sex'], bg=SURFACE, activebackground=SURFACE).pack(side='left')
        for text, key, w in (('나이', 'age', 5), ('키 (cm)', 'ht', 6), ('체중 (kg)', 'wt', 6), ('Activity Factor', 'af', 6)):
            self._entry(col(text), self.v[key], w).pack()
        self.ibw_lbl = tk.Label(col('IBW'), text='–', bg=SURFACE, fg=INK, font=self.bold)
        self.ibw_lbl.pack(anchor='w')
        self.bmi_lbl = tk.Label(col('BMI'), text='–', bg=SURFACE, fg=INK, font=self.bold)
        self.bmi_lbl.pack(anchor='w')

    def _build_result(self, parent):
        c = self._card(parent, '계산 결과 - 필요열량 기준 (누르면 TCN에 적용)')
        c.pack(fill='x', pady=(0, 8))
        row = tk.Frame(c, bg=SURFACE)
        row.pack(fill='x')
        self.basis_val = {}
        for k in BASIS_KEYS:
            cell = tk.Frame(row, bg=SURFACE, highlightbackground=LINE, highlightthickness=1, padx=4, pady=4)
            cell.pack(side='left', expand=True, fill='x', padx=2)
            lb = tk.Label(cell, text=k, bg=SURFACE, fg=INK, cursor='hand2', font=self.bold)
            lb.pack(fill='x')
            lb.bind('<Button-1>', lambda e, key=k: self.set_basis(key))
            vl = tk.Label(cell, text='', bg=SURFACE, fg=INK, anchor='e')
            vl.pack(fill='x')
            self.basis_w[k] = lb
            self.basis_val[k] = vl
        self.hint_lbl = tk.Label(c, text='', bg=SURFACE, fg=MUTED, font=self.small, anchor='w')
        self.hint_lbl.pack(fill='x', pady=(6, 0))

    def _build_supply(self, parent):
        c = self._card(parent, '공급 영양')
        c.pack(fill='x', pady=(0, 8))
        g = tk.Frame(c, bg=SURFACE)
        g.pack(fill='x')
        heads = ['', 'EN', 'PN 1 (TPN)', 'PN 2 (추가)', '합계', '%', '목표']
        for i, h in enumerate(heads):
            tk.Label(g, text=h, bg=SURFACE, fg=MUTED, font=self.small).grid(row=0, column=i, padx=3, pady=2)
        en_vals = [BLANK] + [x['name'] for x in D['en']]
        pn1_vals = [BLANK] + [x['name'] for x in D['pn'][:9]]
        pn2_vals = [BLANK] + [x['name'] for x in D['pn'][9:]]
        self._combo(g, self.v['enSel'], en_vals, 10).grid(row=1, column=1, padx=3, pady=2)
        self._combo(g, self.v['pn1Sel'], pn1_vals, 10).grid(row=1, column=2, padx=3, pady=2)
        self._combo(g, self.v['pn2Sel'], pn2_vals, 10).grid(row=1, column=3, padx=3, pady=2)
        tk.Label(g, text='ml', bg=SURFACE).grid(row=2, column=0, sticky='w')
        for i, k in enumerate(('enMl', 'pn1Ml', 'pn2Ml')):
            self._entry(g, self.v[k], 10).grid(row=2, column=i + 1, padx=3, pady=2)
        self.out = {}
        for r, (name, key) in enumerate((('kcal', 'kcal'), ('protein', 'prot'), ('lipid', 'lip')), start=3):
            tk.Label(g, text=name, bg=SURFACE).grid(row=r, column=0, sticky='w')
            for i, col in enumerate(('en', 'pn1', 'pn2', 'sum')):
                lb = tk.Label(g, text='', bg=SURFACE, font=self.bold if col == 'sum' else None, anchor='e')
                lb.grid(row=r, column=i + 1, sticky='e', padx=6)
                self.out[(col, key)] = lb
        self.pct_lbl = tk.Label(g, text='–', bg=SURFACE, anchor='e')
        self.pct_lbl.grid(row=3, column=5, sticky='e', padx=6)
        self.gkg_lbl = tk.Label(g, text='–', bg=SURFACE, anchor='e')
        self.gkg_lbl.grid(row=4, column=5, sticky='e', padx=6)
        self.tcn_entry = self._entry(g, self.v['tcn'], 8)
        self.tcn_entry.grid(row=3, column=6, padx=3)
        rw = tk.Frame(g, bg=SURFACE)
        rw.grid(row=4, column=6, padx=3)
        self._combo(rw, self.v['refW'], ['CBW', 'IBW'], 6).pack(side='left')
        self.refkg_lbl = tk.Label(rw, text='', bg=SURFACE, fg=MUTED, font=self.small)
        self.refkg_lbl.pack(side='left', padx=4)
        tools = tk.Frame(c, bg=SURFACE)
        tools.pack(fill='x', pady=(8, 0))
        self._btn(tools, '현재 공급 문구 복사', self.cp_supply).pack(side='left')
        self._btn(tools, '필요열량 문구 복사', self.cp_need).pack(side='left', padx=6)
        tk.Label(c, text='제형 1은 TPN 제품(NTS~WNP2), 제형 2는 추가 투여 제품(디펩티벤~5% 포도당)입니다. 1병 기준 용량·열량·단백질·지질 값을 '
                         'ml/day에 비례해 계산합니다. 목표 칸의 TCN은 직접 입력하거나 계산 결과의 기준을 눌러 적용합니다.',
                 bg=SURFACE, fg=MUTED, font=self.small, wraplength=560, justify='left').pack(anchor='w', pady=(6, 0))

    def _build_suggestions(self, parent):
        # 의사
        c = self._card(parent, '의사 제언')
        c.pack(fill='x', pady=(0, 8))
        self._group(c, 'doctor')
        # 영양사
        c = self._card(parent, '영양사 제언')
        c.pack(fill='x', pady=(0, 8))
        tk.Label(c, text='영양상태를 누르면 그 문구가 복사되고, 아래 NPO·식이 문구의 따옴표 안에 자동으로 들어갑니다.',
                 bg=SURFACE, fg=MUTED, font=self.small, wraplength=600, justify='left').pack(anchor='w')
        st = tk.Frame(c, bg=SURFACE)
        st.pack(fill='x', pady=4)
        for s in D['status']:
            lb = self._chip(st, s, lambda s=s: self.on_status(s))
            lb.config(font=self.small, padx=5, pady=3)
            lb.pack(side='left', padx=2)
            self.status_chips[s] = lb
        self._group(c, 'dietitian')
        # 간호사
        c = self._card(parent, '간호사 제언')
        c.pack(fill='x', pady=(0, 8))
        self._group(c, 'nurse')
        # 모니터링 (나란히)
        c = self._card(parent, '모니터링 항목')
        c.pack(fill='x', pady=(0, 8))
        row = tk.Frame(c, bg=SURFACE)
        row.pack(fill='x')
        row.columnconfigure((0, 1), weight=1, uniform='m')
        for i, item in enumerate(D['monitor']):
            f = tk.Frame(row, bg=SURFACE)
            f.grid(row=0, column=i, sticky='nw', padx=4)
            lb = self._chip(f, item['label'], lambda i=i: self.on_copy('monitor', i))
            lb.pack(anchor='w')
            self.chips[('monitor', i)] = lb
            tk.Label(f, text=item['text'], bg=SURFACE, justify='left', anchor='w', wraplength=270).pack(anchor='w', pady=4)

    def _group(self, parent, group):
        self.txt_lbl = getattr(self, 'txt_lbl', {})
        for i, item in enumerate(D[group]):
            row = tk.Frame(parent, bg=SURFACE)
            row.pack(fill='x', pady=4)
            lb = self._chip(row, item['label'], lambda g=group, i=i: self.on_copy(g, i), width=9)
            lb.pack(side='left', anchor='n')
            self.chips[(group, i)] = lb
            t = tk.Label(row, text=self.text_for(group, item), bg=SURFACE, justify='left', anchor='w', wraplength=520)
            t.pack(side='left', padx=10, fill='x', expand=True)
            self.txt_lbl[(group, i)] = t

    def text_for(self, group, item):
        if group == 'dietitian':
            return item['text'].replace('""', '"%s"' % (self.picks['status'] or ''))
        return item['text']

    def on_copy(self, group, i):
        item = D[group][i]
        self.copy_text(self.text_for(group, item))
        if group == 'monitor':
            if item['label'] not in self.picks['monitor']:
                self.picks['monitor'].append(item['label'])
        else:
            self.picks[group] = item['label']
        self.mark_picks()
        msg = '복사됨: %s %s' % ({'doctor': '의사', 'dietitian': '영양사', 'nurse': '간호사', 'monitor': '모니터링'}[group], item['label'])
        if group == 'dietitian' and not self.picks['status']:
            msg += ' (영양상태 미선택: 빈칸으로 복사)'
        self.toast(msg)

    def on_status(self, s):
        self.picks['status'] = s
        self.mark_picks()
        self.refresh_dietitian()
        self.copy_text(s)
        self.toast('복사됨: ' + s)

    def refresh_dietitian(self):
        for i, item in enumerate(D['dietitian']):
            self.txt_lbl[('dietitian', i)].config(text=self.text_for('dietitian', item))

    def mark_picks(self):
        for (g, i), lb in self.chips.items():
            item = D[g][i]
            on = item['label'] in self.picks['monitor'] if g == 'monitor' else self.picks[g] == item['label']
            self._set_chip(lb, on)
        for s, lb in self.status_chips.items():
            self._set_chip(lb, self.picks['status'] == s)

    # ----- 회신지 -----
    def _build_reply(self, parent):
        c = self._card(parent)
        c.pack(fill='x')
        head = tk.Frame(c, bg=SURFACE)
        head.pack(fill='x')
        tk.Label(head, text='회신지', bg=SURFACE, fg=INK, font=self.bold).pack(side='left')
        self._btn(head, '회신지 복사', self.cp_reply, True).pack(side='right')
        self.regen_btn = self._btn(head, '다시 채우기', lambda: self.render_reply(True))
        # 템플릿 칩
        tb = tk.Frame(c, bg=SURFACE)
        tb.pack(fill='x', pady=6)
        for tid, label in TPLS:
            lb = self._chip(tb, label, lambda tid=tid, label=label: self.pick_tpl(tid, label))
            lb.pack(side='left', padx=3)
            self.tpl_chips[tid] = lb
        # 입력 행
        row = tk.Frame(c, bg=SURFACE)
        row.pack(fill='x', pady=4)

        def col(text, w):
            f = tk.Frame(row, bg=SURFACE)
            f.pack(side='left', padx=(0, 14), anchor='n')
            tk.Label(f, text=text, bg=SURFACE, fg=MUTED, font=self.small).pack(anchor='w')
            return f
        self._entry(col('일반수액 5DS (cc/hr)', 0), self.v['d5hr'], 9).pack(anchor='w')
        f = col('TPN 경로', 0)
        self._combo(f, self.v['pnPath'], ['auto', 'p', 'c'], 6).pack(anchor='w')
        f = col('단백질 요구량', 0)
        pr = tk.Frame(f, bg=SURFACE)
        pr.pack(anchor='w')
        self._combo(pr, self.v['rpRef'], ['CBW', 'IBW'], 5).pack(side='left')
        self._entry(pr, self.v['rpFrom'], 5).pack(side='left', padx=(4, 0))
        tk.Label(pr, text='~', bg=SURFACE).pack(side='left')
        self._entry(pr, self.v['rpTo'], 5).pack(side='left')
        f = col('식사 종류 / 섭취량 (%)', 0)
        mr = tk.Frame(f, bg=SURFACE)
        mr.pack(anchor='w')
        for m in MEAL_TYPES:
            tk.Radiobutton(mr, text=m, value=m, variable=self.v['mealType'], indicatoron=False, bg=BG,
                           selectcolor=ACCENT, activebackground=ACCENT_SOFT, padx=8, pady=2, bd=1, relief='solid',
                           command=self.on_meal).pack(side='left')
        self.meal_other = tk.Frame(mr, bg=SURFACE)
        self.meal_k = self._entry(self.meal_other, self.v['mealBaseK'], 8)
        self.meal_k.pack(side='left', padx=(6, 2))
        tk.Label(self.meal_other, text='kcal', bg=SURFACE, fg=MUTED, font=self.small).pack(side='left')
        self.meal_p = self._entry(self.meal_other, self.v['mealBaseP'], 8)
        self.meal_p.pack(side='left', padx=(6, 2))
        tk.Label(self.meal_other, text='g', bg=SURFACE, fg=MUTED, font=self.small).pack(side='left')
        self.meal_other_anchor = tk.Frame(mr, bg=SURFACE)
        self._entry(mr, self.v['mealPct'], 6).pack(side='left', padx=(8, 2))
        tk.Label(mr, text='%', bg=SURFACE, fg=MUTED).pack(side='left')
        # 추천 제형
        row2 = tk.Frame(c, bg=SURFACE)
        row2.pack(fill='x', pady=4)
        rec_vals = [BLANK] + [x['name'] for x in D['pn'][:9]]
        for n, (sel, hr) in enumerate((('rec1Sel', 'rec1Hr'), ('rec2Sel', 'rec2Hr')), start=1):
            f = tk.Frame(row2, bg=SURFACE)
            f.pack(side='left', padx=(0, 20))
            tk.Label(f, text='추천 제형 %d (제품 / cc/hr)' % n, bg=SURFACE, fg=MUTED, font=self.small).pack(anchor='w')
            r = tk.Frame(f, bg=SURFACE)
            r.pack(anchor='w')
            self._combo(r, self.v[sel], rec_vals, 12).pack(side='left')
            self._entry(r, self.v[hr], 8).pack(side='left', padx=4)
        # 본문
        self.reply_text = tk.Text(c, height=24, wrap='word', relief='solid', bd=1, bg=BG, fg=INK, padx=10, pady=8, undo=True)
        self.reply_text.pack(fill='both', expand=True, pady=(8, 2))
        self.reply_text.bind('<<Modified>>', self._on_text_mod)
        tk.Label(c, text='빈칸은 위 입력값과 계산 결과로 채워집니다. 내용을 직접 고치면 자동 채움이 멈추고 "다시 채우기"가 나타납니다. '
                         '값이 없는 칸은 원본 문구처럼 비어 있습니다.', bg=SURFACE, fg=MUTED, font=self.small,
                 wraplength=1300, justify='left').pack(anchor='w')
        # 기타 블럭
        ec = self._card(parent)
        ec.pack(fill='x', pady=(10, 0))
        eh = tk.Frame(ec, bg=SURFACE)
        eh.pack(fill='x')
        tk.Label(eh, text='기타', bg=SURFACE, fg=INK, font=self.bold).pack(side='left')
        tk.Checkbutton(eh, text='ceftriaxone', variable=self.v['cef'], bg=SURFACE, activebackground=SURFACE).pack(side='left', padx=12)
        self._btn(eh, '문구 복사', self.cp_extra, True).pack(side='right')
        self.extra_text = tk.Text(ec, height=4, wrap='word', relief='solid', bd=1, bg=BG, fg=INK, padx=10, pady=8)
        self.extra_text.pack(fill='x', pady=(6, 0))
        self.sync_meal()

    def _on_text_mod(self, e=None):
        if self.reply_text.edit_modified():
            if not self._prog:
                self.dirty = True
                if self.tpl:
                    self.regen_btn.pack(side='right', padx=6)
            self.reply_text.edit_modified(False)

    def set_text(self, widget, text):
        self._prog = True
        widget.delete('1.0', 'end')
        widget.insert('1.0', text)
        widget.edit_modified(False)
        self._prog = False

    def on_meal(self):
        self.sync_meal()
        self.render_reply(False)

    def sync_meal(self):
        if self.v['mealType'].get() == '기타':
            if not self.meal_other.winfo_ismapped():
                self.meal_other.pack(side='left', before=None)
        else:
            self.meal_other.pack_forget()

    def render_reply(self, force):
        self.sync_meal()
        if not self.tpl:
            self.set_text(self.reply_text, '')
            self.regen_btn.pack_forget()
            return
        if self.dirty and not force:
            self.regen_btn.pack(side='right', padx=6)
            return
        self.set_text(self.reply_text, build_reply(self.state()))
        self.dirty = False
        self.regen_btn.pack_forget()

    def render_extra(self):
        self.set_text(self.extra_text, build_extra(self.state()))

    def pick_tpl(self, tid, label):
        self.tpl = tid
        self.picks['reply'] = label
        for k, lb in self.tpl_chips.items():
            self._set_chip(lb, k == tid)
        self.render_reply(True)

    def cp_reply(self):
        t = self.reply_text.get('1.0', 'end-1c')
        if not t.strip():
            self.toast('회신지 종류를 먼저 선택하세요')
            return
        self.copy_text(t)
        self.toast('복사됨: 회신지')

    def cp_extra(self):
        t = self.extra_text.get('1.0', 'end-1c')
        if not t.strip():
            self.toast('일반수액 5DS(cc/hr)를 먼저 입력하세요')
            return
        self.copy_text(t)
        self.toast('복사됨: 기타 문구')

    def cp_supply(self):
        t = supply_sentence(compute(self.state()))
        if not t:
            self.toast('EN/PN 제형과 용량을 먼저 입력하세요')
            return
        self.copy_text(t)
        self.toast('복사됨: 현재 공급 문구')

    def cp_need(self):
        t = need_sentence(compute(self.state()), self.basis)
        if not t:
            self.toast('필요열량(TCN)을 먼저 계산하세요')
            return
        self.copy_text(t)
        self.toast('복사됨: 필요열량 문구')

    # ---------- 계산 반영 ----------
    def set_basis(self, key):
        self.basis = key
        self.recalc()

    def recalc(self):
        if self.mute:
            return
        S = self.state()
        c = compute(S)
        self.mute = True
        if self.basis != 'manual':
            self.v['tcn'].set(str(int(c['tcn'])) if isfinite(c['tcn']) else '')
        self.v['rpRef'].set(self.v['refW'].get())
        self.mute = False
        for col in ('en', 'pn1', 'pn2', 'sum'):
            src = c[col] if col != 'sum' else c['sum']
            self.out[(col, 'kcal')].config(text=show(src['kcal']))
            self.out[(col, 'prot')].config(text=show(src['prot'], 1))
            self.out[(col, 'lip')].config(text=show(src['lip'], 1))
        self.pct_lbl.config(text=show(c['pct']) + '%' if isfinite(c['pct']) else '–',
                            fg=WARN if isfinite(c['pct']) and c['pct'] < 70 else INK)
        self.gkg_lbl.config(text=show(c['gkg'], 2) + ' g/kg' if isfinite(c['gkg']) else '–')
        self.refkg_lbl.config(text=show(c['ref_wt'], 1) + ' kg' if isfinite(c['ref_wt']) else '')
        self.ibw_lbl.config(text=show(c['ibw'], 1) + ' kg' if isfinite(c['ibw']) else '–')
        self.bmi_lbl.config(text=show(c['bmi'], 1) if isfinite(c['bmi']) else '–')
        for k in BASIS_KEYS:
            self.basis_w[k].config(text=c['bases'][k]['label'], bg=SEL if self.basis == k else SURFACE)
            self.basis_val[k].config(text='%s kcal' % show(c['bases'][k]['val']))
        self.hint_lbl.config(text='원본 시트 BMI 구간 참고: %s' % (bmi_hint(c['bmi']) or '–'))
        self.render_reply(False)

    # ---------- 로그 ----------
    def snapshot(self):
        S = self.state()
        c = compute(S)
        return {
            'id': self.v['pid'].get().strip(), 'ts': now_iso(),
            'sex': c['sex'], 'age': c['age'] if isfinite(c['age']) else None,
            'ht': c['h'] if isfinite(c['h']) else None, 'wt': c['w'] if isfinite(c['w']) else None, 'af': c['af'],
            'basis': self.basis, 'tcn': int(rnd(c['tcn'])) if isfinite(c['tcn']) else None, 'refW': c['ref_kind'],
            'en': {'name': S['enSel'], 'ml': numz(S['enMl'])},
            'pn1': {'name': S['pn1Sel'], 'ml': numz(S['pn1Ml'])},
            'pn2': {'name': S['pn2Sel'], 'ml': numz(S['pn2Ml'])},
            'picks': json.loads(json.dumps(self.picks)),
            'res': {'kcal': rnd(c['sum']['kcal']), 'prot': rnd(c['sum']['prot'], 1), 'lip': rnd(c['sum']['lip'], 1),
                    'pct': rnd(c['pct']) if isfinite(c['pct']) else None,
                    'gkg': rnd(c['gkg'], 2) if isfinite(c['gkg']) else None,
                    'bmi': rnd(c['bmi'], 1) if isfinite(c['bmi']) else None,
                    'ibw': c['ibw'] if isfinite(c['ibw']) else None},
        }

    def fill_form(self, s):
        self.mute = True
        self.v['sex'].set(s.get('sex') or 'M')

        def sv(k, val):
            self.v[k].set('' if val is None else fmt(val) if isinstance(val, float) else str(val))
        sv('age', s.get('age'))
        sv('ht', s.get('ht'))
        sv('wt', s.get('wt'))
        sv('af', s.get('af') if s.get('af') is not None else 1.2)
        for key, sel, ml in (('en', 'enSel', 'enMl'), ('pn1', 'pn1Sel', 'pn1Ml'), ('pn2', 'pn2Sel', 'pn2Ml')):
            d = s.get(key) or {}
            self.v[sel].set(d.get('name') or BLANK)
            v = d.get('ml')
            sv(ml, v if v else '')
        self.basis = s.get('basis') or 'ibw25'
        self.v['refW'].set(s.get('refW') or 'CBW')
        if self.basis == 'manual' and s.get('tcn'):
            self.v['tcn'].set(str(s['tcn']))
        self.mute = False
        self.recalc()

    @staticmethod
    def latest_for(pid):
        logs = sorted((l for l in load_all() if l.get('id') == pid), key=lambda l: l['ts'], reverse=True)
        return logs[0] if logs else None

    def refresh_ids(self):
        logs = load_all()
        last = {}
        for l in logs:
            if l['id'] not in last or l['ts'] > last[l['id']]:
                last[l['id']] = l['ts']
        ids = sorted(last, key=lambda i: last[i], reverse=True)
        self.pid_cb.config(values=ids)
        for w in self.recent_box.winfo_children():
            w.destroy()
        for i in ids[:8]:
            lb = tk.Label(self.recent_box, text=i, bg=BG, relief='solid', bd=1, padx=8, pady=2, cursor='hand2')
            lb.pack(side='left', padx=2)
            lb.bind('<Button-1>', lambda e, i=i: self.pick_id(i))
        self.hist_ids = ids
        self.hist_cb.config(values=['%s (%d건)' % (i, sum(1 for l in logs if l['id'] == i)) for i in ids])
        return ids

    def pick_id(self, i):
        self.mute = True
        self.v['pid'].set(i)
        self.mute = False
        self.on_pid(True)

    def set_banner(self, msg, new=False):
        if not msg:
            self.banner.pack_forget()
            return
        self.banner.config(text=msg, bg=BG if new else ACCENT_SOFT, fg=MUTED if new else INK)
        self.banner.pack(fill='x', pady=(8, 0))

    def on_pid(self, force):
        pid = self.v['pid'].get().strip()
        if not pid:
            self.loaded_for = None
            self.set_banner('')
            return
        if not force and pid == self.loaded_for:
            return
        l = self.latest_for(pid)
        if l:
            self.loaded_for = pid
            self.fill_form(l)
            self.set_banner('직전 로그(%s)를 불러왔습니다. 달라진 값만 수정하세요.' % stamp(l['ts']))
        elif self.loaded_for and self.loaded_for != pid:
            self.set_banner('저장된 로그가 없는 환자입니다. 앞서 불러온 %s 환자의 값이 남아 있으니 필요하면 초기화 후 입력하세요.' % self.loaded_for, True)
        else:
            self.set_banner('저장된 로그가 없는 환자입니다. 새로 입력 후 저장하세요.', True)

    def reset_all(self):
        self.mute = True
        self.v['pid'].set('')
        self.mute = False
        self.loaded_for = None
        self.set_banner('')
        self.fill_form({'sex': 'M', 'af': 1.2, 'basis': 'ibw25', 'refW': 'CBW'})
        self.picks = self._new_picks()
        self.mute = True
        self.tpl = None
        self.dirty = False
        for k, val in (('d5hr', ''), ('mealPct', ''), ('rec1Hr', ''), ('rec2Hr', ''), ('mealBaseK', ''), ('mealBaseP', ''),
                       ('rec1Sel', BLANK), ('rec2Sel', BLANK), ('pnPath', 'auto'), ('rpFrom', '1.2'), ('rpTo', '1.5'),
                       ('mealType', '일반밥')):
            self.v[k].set(val)
        self.v['cef'].set(False)
        self.mute = False
        for lb in self.tpl_chips.values():
            self._set_chip(lb, False)
        self.refresh_dietitian()
        self.mark_picks()
        self.render_extra()
        self.render_reply(True)
        self.toast('초기화했습니다')

    def save_log(self):
        s = self.snapshot()
        if not s['id']:
            self.toast('환자 등록번호를 입력하세요')
            return
        try:
            logs = load_all()
            logs.append(s)
            save_all(logs)
        except OSError as e:
            messagebox.showerror('저장 실패', str(e))
            return
        self.loaded_for = s['id']
        self.refresh_ids()
        self.render_hist()
        self.set_banner('%s 로그를 저장했습니다 (%s).' % (s['id'], stamp(s['ts'])))
        self.toast('저장했습니다')

    # ----- 로그 탭 -----
    def _build_log(self):
        c = self._card(self.tab_log, '환자별 저장 로그')
        c.pack(fill='both', expand=True, padx=12, pady=12)
        bar = tk.Frame(c, bg=SURFACE)
        bar.pack(fill='x')
        tk.Label(bar, text='환자 등록번호', bg=SURFACE, fg=MUTED).pack(side='left')
        self.hist_var = tk.StringVar()
        self.hist_cb = ttk.Combobox(bar, textvariable=self.hist_var, width=26, state='readonly')
        self.hist_cb.pack(side='left', padx=6)
        self.hist_cb.bind('<<ComboboxSelected>>', lambda e: self.render_hist())
        self._btn(bar, '직전 로그 불러오기', self.load_latest).pack(side='left', padx=4)
        self._btn(bar, '선택 로그 불러오기', self.load_selected).pack(side='left', padx=4)
        self._btn(bar, '선택 로그 삭제', self.del_selected).pack(side='left', padx=4)
        self._btn(bar, '이 환자 로그 전체 삭제', self.del_patient).pack(side='left', padx=4)
        cols = ('ts', 'sexage', 'ht', 'wt', 'bmi', 'tcn', 'sup', 'kcal', 'prot', 'picks')
        heads = ('저장일시', '성별/나이', '키 cm', '체중 kg', 'BMI', 'TCN', '공급 제형', '열량 kcal', '단백질 g (g/kg)', '선택한 제언')
        widths = (130, 80, 55, 85, 50, 55, 240, 110, 110, 420)
        self.tree = ttk.Treeview(c, columns=cols, show='headings', height=16)
        for col, h, w in zip(cols, heads, widths):
            self.tree.heading(col, text=h)
            self.tree.column(col, width=w, anchor='w')
        self.tree.pack(fill='both', expand=True, pady=10)
        bk = self._card(self.tab_log, '백업')
        bk.pack(fill='x', padx=12, pady=(0, 12))
        tk.Label(bk, text='로그는 이 프로그램과 같은 폴더의 nst_reply_logs.json 에 저장됩니다. 다른 PC로 옮길 때는 내보내기·가져오기를 사용하세요.',
                 bg=SURFACE, fg=MUTED).pack(anchor='w')
        row = tk.Frame(bk, bg=SURFACE)
        row.pack(anchor='w', pady=6)
        self._btn(row, 'JSON 내보내기', self.export_json).pack(side='left', padx=(0, 6))
        self._btn(row, 'CSV 내보내기', self.export_csv).pack(side='left', padx=6)
        self._btn(row, 'JSON 가져오기', self.import_json).pack(side='left', padx=6)
        self.hist_ids = []

    def on_tab(self):
        if self.nb.index(self.nb.select()) == 1:
            ids = self.refresh_ids()
            pid = self.v['pid'].get().strip()
            if pid in ids:
                self.hist_cb.current(ids.index(pid))
            elif ids and not self.hist_var.get():
                self.hist_cb.current(0)
            self.render_hist()

    def cur_hist_id(self):
        i = self.hist_cb.current()
        return self.hist_ids[i] if 0 <= i < len(self.hist_ids) else ''

    def render_hist(self):
        self.tree.delete(*self.tree.get_children())
        pid = self.cur_hist_id()
        if not pid:
            return
        logs = sorted((l for l in load_all() if l['id'] == pid), key=lambda l: l['ts'], reverse=True)
        for i, l in enumerate(logs):
            prev = logs[i + 1] if i + 1 < len(logs) else None
            d = ''
            if prev and l.get('wt') is not None and prev.get('wt') is not None:
                x = rnd(l['wt'] - prev['wt'], 1)
                d = '' if x == 0 else ' (%s%s)' % ('+' if x > 0 else '', fmt(x))
            sup = ' / '.join(filter(None, [('EN ' + prod_text(l.get('en'))) if (l.get('en') or {}).get('ml', 0) > 0 else '',
                                          ('PN ' + prod_text(l.get('pn1'))) if prod_text(l.get('pn1')) else '',
                                          ('PN ' + prod_text(l.get('pn2'))) if prod_text(l.get('pn2')) else ''])) or '–'
            p = l.get('picks') or {}
            pk = ' / '.join(filter(None, [('영양상태: ' + p['status']) if p.get('status') else '',
                                         ('의사: ' + p['doctor']) if p.get('doctor') else '',
                                         ('영양사: ' + p['dietitian']) if p.get('dietitian') else '',
                                         ('간호사: ' + p['nurse']) if p.get('nurse') else '',
                                         ('모니터링: ' + ', '.join(p['monitor'])) if p.get('monitor') else '',
                                         ('회신지: ' + p['reply']) if p.get('reply') else ''])) or '–'
            r = l.get('res') or {}
            na = lambda v: '–' if v is None else fmt(v) if isinstance(v, float) else str(v)
            self.tree.insert('', 'end', iid=l['ts'], values=(
                stamp(l['ts']), '%s %s세' % ('여' if l.get('sex') == 'F' else '남', na(l.get('age'))), na(l.get('ht')),
                na(l.get('wt')) + d, na(r.get('bmi')), na(l.get('tcn')), sup,
                na(r.get('kcal')) + (' (%s%%)' % na(r['pct']) if r.get('pct') is not None else ''),
                na(r.get('prot')) + (' (%s)' % na(r['gkg']) if r.get('gkg') is not None else ''), pk))

    def _load_log(self, l):
        self.mute = True
        self.v['pid'].set(l['id'])
        self.mute = False
        self.loaded_for = l['id']
        self.fill_form(l)
        self.set_banner('%s 로그를 불러왔습니다.' % stamp(l['ts']))
        self.nb.select(0)
        self.toast('불러왔습니다')

    def load_latest(self):
        pid = self.cur_hist_id()
        l = pid and self.latest_for(pid)
        if not l:
            self.toast('불러올 로그가 없습니다')
            return
        self._load_log(l)

    def load_selected(self):
        sel = self.tree.selection()
        pid = self.cur_hist_id()
        l = next((x for x in load_all() if x['id'] == pid and sel and x['ts'] == sel[0]), None)
        if not l:
            self.toast('불러올 로그를 선택하세요')
            return
        self._load_log(l)

    def del_selected(self):
        sel = self.tree.selection()
        pid = self.cur_hist_id()
        if not sel or not messagebox.askyesno('삭제', '선택한 로그 %d건을 삭제할까요?' % len(sel)):
            return
        save_all([x for x in load_all() if not (x['id'] == pid and x['ts'] in sel)])
        self.refresh_ids()
        self.render_hist()
        self.toast('삭제했습니다')

    def del_patient(self):
        pid = self.cur_hist_id()
        if not pid:
            return
        n = sum(1 for l in load_all() if l['id'] == pid)
        if not messagebox.askyesno('삭제', '%s 환자의 로그 %d건을 모두 삭제할까요?' % (pid, n)):
            return
        save_all([l for l in load_all() if l['id'] != pid])
        self.refresh_ids()
        self.hist_var.set('')
        self.render_hist()
        self.toast('삭제했습니다')

    # ----- 백업 -----
    def export_json(self):
        path = filedialog.asksaveasfilename(defaultextension='.json', initialfile='NST_logs_%s.json' % datetime.now().strftime('%Y%m%d'),
                                            filetypes=[('JSON', '*.json')])
        if path:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(load_all(), f, ensure_ascii=False, indent=1)
            self.toast('내보냈습니다')

    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension='.csv', initialfile='NST_logs_%s.csv' % datetime.now().strftime('%Y%m%d'),
                                            filetypes=[('CSV', '*.csv')])
        if not path:
            return
        cols = ['등록번호', '저장일시', '성별', '나이', '키', '체중', 'BMI', 'TCN', 'EN', 'PN1', 'PN2', '열량', 'TCN대비%',
                '단백질g', '단백질g/kg', '영양상태', '의사', '영양사', '간호사', '모니터링']
        with open(path, 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f, quoting=csv.QUOTE_ALL)
            w.writerow(cols)
            for l in sorted(load_all(), key=lambda x: (x['id'], x['ts'])):
                p, r = l.get('picks') or {}, l.get('res') or {}
                g = lambda v: '' if v is None else fmt(v) if isinstance(v, float) else v
                w.writerow([l['id'], stamp(l['ts']), l.get('sex'), g(l.get('age')), g(l.get('ht')), g(l.get('wt')), g(r.get('bmi')),
                            g(l.get('tcn')), prod_text(l.get('en')), prod_text(l.get('pn1')), prod_text(l.get('pn2')),
                            g(r.get('kcal')), g(r.get('pct')), g(r.get('prot')), g(r.get('gkg')), p.get('status') or '',
                            p.get('doctor') or '', p.get('dietitian') or '', p.get('nurse') or '', ' '.join(p.get('monitor') or [])])
        self.toast('내보냈습니다')

    def import_json(self):
        path = filedialog.askopenfilename(filetypes=[('JSON', '*.json')])
        if not path:
            return
        try:
            with open(path, encoding='utf-8') as f:
                incoming = json.load(f)
            if not isinstance(incoming, list):
                raise ValueError('형식 오류')
        except (OSError, ValueError):
            self.toast('가져오기 실패: 올바른 JSON 백업 파일이 아닙니다')
            return
        cur = load_all()
        seen = {(l['id'], l['ts']) for l in cur}
        n = 0
        for l in incoming:
            if isinstance(l, dict) and l.get('id') and l.get('ts') and (l['id'], l['ts']) not in seen:
                cur.append(l)
                seen.add((l['id'], l['ts']))
                n += 1
        save_all(cur)
        self.refresh_ids()
        self.render_hist()
        self.toast('%d건을 가져왔습니다' % n)


def main():
    if tk is None:
        sys.exit('tkinter 를 불러올 수 없습니다. tkinter 가 포함된 Python 을 설치하세요.')
    App().mainloop()


if __name__ == '__main__':
    main()
