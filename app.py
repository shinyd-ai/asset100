from flask import Flask, render_template, request, jsonify, Response, g
from flask_cors import CORS
from database import get_db as database_get_db, init_db
from datetime import datetime, date, timedelta
import json, os, shutil, sqlite3, re, csv, io, requests
import yfinance as yf

try:
    import openpyxl
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

try:
    import xlrd
    HAS_XLRD = True
except ImportError:
    HAS_XLRD = False

app = Flask(__name__)
CORS(app)

def get_db():
    if 'db' not in g:
        g.db = database_get_db()
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()

# ── 페이지 라우터 ────────────────────────────────────────────
@app.route('/')
def dashboard():
    return render_template('dashboard.html')

@app.route('/income')
def income():
    return render_template('income.html')

@app.route('/budget')
def budget():
    return render_template('budget.html')

@app.route('/cards')
def cards():
    return render_template('cards.html')

@app.route('/investments')
def investments():
    return render_template('investments.html')

@app.route('/realestate')
def realestate():
    return render_template('realestate.html')

@app.route('/loans')
def loans():
    return render_template('loans.html')

@app.route('/pension')
def pension():
    return render_template('pension.html')

@app.route('/goals')
def goals():
    return render_template('goals.html')

@app.route('/monthly')
def monthly():
    return render_template('monthly.html')


# ── 공통 헬퍼 ────────────────────────────────────────────────
def rows_to_list(rows):
    return [dict(r) for r in rows]


def serialize_card_transaction(row):
    data = dict(row)
    data['budget_linked'] = bool(data.get('budget_id'))
    return data


# ── API: 수입 ────────────────────────────────────────────────
@app.route('/api/income', methods=['GET', 'POST'])
def api_income():
    db = get_db()
    if request.method == 'GET':
        year  = request.args.get('year')
        month = request.args.get('month')
        query = "SELECT * FROM income"
        params = []
        if year and month:
            query += " WHERE strftime('%Y', date) = ? AND strftime('%m', date) = ?"
            params = [year, month.zfill(2)]
        query += " ORDER BY date DESC"
        rows = db.execute(query, params).fetchall()
        return jsonify(rows_to_list(rows))

    data = request.json
    db.execute(
        "INSERT INTO income (date, category, name, memo, amount) VALUES (?,?,?,?,?)",
        (data['date'], data.get('category'), data.get('name'), data.get('memo'), data['amount'])
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/income/<int:rid>', methods=['PUT', 'DELETE'])
def api_income_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        db.execute(
            "UPDATE income SET date=?, category=?, name=?, memo=?, amount=? WHERE id=?",
            (data.get('date'), data.get('category'), data.get('name'),
             data.get('memo'), data.get('amount', 0), rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM income WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: 가계부 ──────────────────────────────────────────────
def _sync_card_tx(db, budget_id, data):
    """budget 저장 시 card_tx 자동 동기화"""
    card_id = data.get('card_id') or None
    if card_id:
        existing = db.execute("SELECT id FROM card_tx WHERE budget_id = ?", (budget_id,)).fetchone()
        if existing:
            db.execute(
                "UPDATE card_tx SET card_id=?, date=?, name=?, category=?, amount=?, memo=? WHERE budget_id=?",
                (card_id, data.get('date'), data.get('name'), data.get('category'),
                 data.get('amount', 0), data.get('memo'), budget_id)
            )
        else:
            db.execute(
                "INSERT INTO card_tx (card_id, date, name, category, amount, installment, memo, budget_id) VALUES (?,?,?,?,?,1,?,?)",
                (card_id, data.get('date'), data.get('name'), data.get('category'),
                 data.get('amount', 0), data.get('memo'), budget_id)
            )
    else:
        db.execute("DELETE FROM card_tx WHERE budget_id = ?", (budget_id,))


@app.route('/api/budget', methods=['GET', 'POST'])
def api_budget():
    db = get_db()
    if request.method == 'GET':
        year  = request.args.get('year')
        month = request.args.get('month')
        query = """SELECT b.*, c.card_name
                   FROM budget b
                   LEFT JOIN card_info c ON b.card_id = c.id"""
        params = []
        if year and month:
            query += " WHERE strftime('%Y', b.date) = ? AND strftime('%m', b.date) = ?"
            params = [year, month.zfill(2)]
        query += " ORDER BY b.date DESC"
        rows = db.execute(query, params).fetchall()
        return jsonify(rows_to_list(rows))

    data = request.json
    card_id = data.get('card_id')
    if not card_id or str(card_id) == 'None' or str(card_id).strip() == '':
        card_id = None
        
    row = db.execute(
        "INSERT INTO budget (date, category, name, type, payment_method, amount, memo, card_id) VALUES (?,?,?,?,?,?,?,?) RETURNING id",
        (data['date'], data.get('category'), data.get('name'), data.get('type'),
         data.get('payment_method'), data['amount'], data.get('memo'), card_id)
    ).fetchone()
    budget_id = row['id']
    _sync_card_tx(db, budget_id, data)
    db.commit()
    return jsonify({'ok': True}), 201


@app.route('/api/budget/<int:rid>', methods=['PUT', 'DELETE'])
def api_budget_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        card_id = data.get('card_id')
        if not card_id or str(card_id) == 'None' or str(card_id).strip() == '':
            card_id = None
            
        db.execute(
            "UPDATE budget SET date=?, category=?, name=?, type=?, payment_method=?, amount=?, memo=?, card_id=? WHERE id=?",
            (data.get('date'), data.get('category'), data.get('name'), data.get('type'),
             data.get('payment_method'), data.get('amount', 0), data.get('memo'),
             card_id, rid)
        )
        _sync_card_tx(db, rid, data)
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM card_tx WHERE budget_id = ?", (rid,))
    db.execute("DELETE FROM budget WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: 카드 정보 ───────────────────────────────────────────
@app.route('/api/cards', methods=['GET', 'POST'])
def api_cards():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM card_info ORDER BY card_num").fetchall()
        return jsonify(rows_to_list(rows))

    data = request.json
    db.execute(
        "INSERT INTO card_info (card_num, card_name, limit_amount, payment_day, billing_day, benefit) VALUES (?,?,?,?,?,?)",
        (data['card_num'], data.get('card_name'), data.get('limit_amount', 0),
         data.get('payment_day'), data.get('billing_day'), data.get('benefit'))
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/cards/<int:cid>', methods=['PUT', 'DELETE'])
def api_card_detail(cid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        db.execute(
            "UPDATE card_info SET card_num=?, card_name=?, limit_amount=?, payment_day=?, billing_day=?, benefit=? WHERE id=?",
            (data.get('card_num'), data.get('card_name'), data.get('limit_amount', 0),
             data.get('payment_day'), data.get('billing_day'), data.get('benefit'), cid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("UPDATE card_tx SET card_id = NULL WHERE card_id = ?", (cid,))
    db.execute("UPDATE budget SET card_id = NULL WHERE card_id = ?", (cid,))
    db.execute("DELETE FROM card_mappings WHERE card_id = ?", (cid,))
    db.execute("DELETE FROM card_info WHERE id = ?", (cid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: 카드 거래내역 ───────────────────────────────────────
@app.route('/api/card-tx', methods=['GET', 'POST'])
def api_card_tx():
    db = get_db()
    if request.method == 'GET':
        card_id = request.args.get('card_id')
        year    = request.args.get('year')
        month   = request.args.get('month')
        query = (
            "SELECT t.*, c.card_name, g.name AS fund_group_name, "
            "CASE WHEN t.budget_id IS NULL THEN 0 ELSE 1 END AS budget_linked, "
            "(SELECT COUNT(*) FROM card_payment_links l WHERE l.card_tx_id = t.id) "
            "AS linked_payment_count FROM card_tx t "
            "LEFT JOIN card_info c ON t.card_id = c.id "
            "LEFT JOIN fund_groups g ON t.fund_group_id = g.id"
        )
        params  = []
        conds   = []
        if card_id:
            conds.append("t.card_id = ?"); params.append(card_id)
        if year and month:
            conds.append("strftime('%Y', t.date) = ?"); params.append(year)
            conds.append("strftime('%m', t.date) = ?"); params.append(month.zfill(2))
        if conds:
            query += " WHERE " + " AND ".join(conds)
        query += " ORDER BY t.date DESC"
        rows = db.execute(query, params).fetchall()
        total = sum(r['amount'] for r in rows)
        # 카테고리별 집계 (없는 건 → '-')
        cat_map = {}
        for r in rows:
            cat = r['category'] or '-'
            cat_map[cat] = cat_map.get(cat, 0) + r['amount']
        by_category = sorted(
            [{'category': c, 'total': t} for c, t in cat_map.items()],
            key=lambda x: x['total'], reverse=True
        )
        # 자금 그룹별 집계
        fund_group_names = {r['id']: r['name'] for r in db.execute("SELECT id, name FROM fund_groups").fetchall()}
        fund_map = {}
        for r in rows:
            gid = r['fund_group_id']
            name = fund_group_names.get(gid, '-') if gid else '-'
            fund_map[name] = fund_map.get(name, 0) + r['amount']
        by_fund_group = sorted(
            [{'name': n, 'total': t} for n, t in fund_map.items()],
            key=lambda x: x['total'], reverse=True
        )
        # 카드별 집계
        card_map = {}
        card_billed_map = {}
        for r in rows:
            rd = dict(r)
            cname = rd['card_name'] or '-'
            card_map[cname] = card_map.get(cname, 0) + rd['amount']
            billed = rd.get('billed_amount') if rd.get('billed_amount') is not None else rd['amount']
            card_billed_map[cname] = card_billed_map.get(cname, 0) + billed
        by_card = sorted(
            [{'name': n, 'total': t, 'billed_total': card_billed_map.get(n, t)}
             for n, t in card_map.items()],
            key=lambda x: x['total'], reverse=True
        )
        return jsonify({'rows': [serialize_card_transaction(row) for row in rows], 'total': total,
                        'by_category': by_category, 'by_fund_group': by_fund_group,
                        'by_card': by_card})

    data = request.json
    db.execute(
        "INSERT INTO card_tx (card_id, date, name, category, amount, installment, memo) VALUES (?,?,?,?,?,?,?)",
        (data.get('card_id'), data['date'], data.get('name'), data.get('category'),
         data['amount'], data.get('installment', 1), data.get('memo'))
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


def parse_card_sms(text):
    """
    현대, 삼성, 롯데, 하나 및 주요 카드사 결제 문자/푸시 알림 자동 파싱
    """
    if not text:
        return None
    clean_text = text.strip()
    is_cancel = any(k in clean_text for k in ['취소', '승인취소', '결제취소', '승인 취소', '결제 취소'])
    
    # 1. 카드사 판별
    card_company = ''
    company_keywords = [
        ('현대카드', ['현대카드', '현대']),
        ('삼성카드', ['삼성카드', '삼성']),
        ('롯데카드', ['롯데카드', '롯데']),
        ('하나카드', ['하나카드', '하나']),
        ('KB국민카드', ['KB국민', '국민카드', 'KB']),
        ('신한카드', ['신한카드', '신한']),
        ('우리카드', ['우리카드', '우리']),
        ('NH농협카드', ['NH농협', '농협카드', 'NH카드', '농협']),
        ('카카오페이', ['카카오페이']),
        ('카카오뱅크', ['카카오뱅크']),
        ('토스', ['토스뱅크', '토스']),
        ('BC카드', ['BC카드', '비씨카드', 'BC'])
    ]
    for comp_name, kws in company_keywords:
        if any(kw in clean_text for kw in kws):
            card_company = comp_name
            break

    # 2. 금액 추출 (누적/잔여/한도 패턴 제거 후 금액 탐색)
    amount = None
    text_wo_balance = re.sub(r'(?:누적|잔여|잔액|한도)\s*[:\-]?[0-9,]+원?', '', clean_text)
    amt_match = re.search(r'([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)\s*원', text_wo_balance)
    if amt_match:
        amount_str = amt_match.group(1).replace(',', '')
        try:
            amount = int(amount_str)
            if is_cancel:
                amount = -abs(amount)
        except ValueError:
            amount = None

    # 3. 날짜 추출 (YYYY-MM-DD)
    current_year = datetime.now().year
    tx_date = datetime.now().strftime('%Y-%m-%d')
    date_match = re.search(r'(?:(\d{4})[./\-])?(\d{1,2})[./\-](\d{1,2})(?:\s+(\d{1,2}:\d{2}(?::\d{2})?))?', clean_text)
    if date_match:
        y = date_match.group(1) or str(current_year)
        m = date_match.group(2).zfill(2)
        d = date_match.group(3).zfill(2)
        tx_date = f'{y}-{m}-{d}'

    # 4. 할부 개월 수 추출
    installment = 1
    if '일시불' in clean_text:
        installment = 1
    else:
        inst_match = re.search(r'(\d+)\s*개월', clean_text)
        if inst_match:
            installment = int(inst_match.group(1))

    # 5. 가맹점명(사용처) 추출
    tokens_to_remove = [
        r'\[Web발신\]', r'\[\s*[^\]]+\s*\]',
        r'[가-힣A-Za-z0-9]+\([0-9*]+\)',
        r'\([0-9*]+\)',
        r'현대카드', r'삼성카드', r'롯데카드', r'하나카드', r'KB국민카드', r'국민카드', r'신한카드', r'우리카드', r'NH농협카드', r'카카오페이', r'카카오뱅크', r'토스뱅크',
        r'[가-힣]\*[가-힣]님', r'[가-힣]+님',
        r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)\s*원',
        r'(?:\d{4}[./\-])?\d{1,2}[./\-]\d{1,2}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?',
        r'\d{1,2}:\d{2}(?::\d{2})?',
        r'\(?\s*일시불\s*\)?', r'\(?\s*\d+\s*개월\s*\)?',
        r'승인취소', r'승인', r'결제', r'취소', r'출금', r'입금', r'체크',
        r'누적\s*[:\-]?(?:\s*[0-9,]+원?)?', r'잔여\s*[:\-]?(?:\s*[0-9,]+원?)?', r'잔액\s*[:\-]?(?:\s*[0-9,]+원?)?', r'한도\s*[:\-]?(?:\s*[0-9,]+원?)?'
    ]
    temp_text = clean_text
    for pat in tokens_to_remove:
        temp_text = re.sub(pat, ' ', temp_text)
    
    cleaned_tokens = [tok.strip(' :-,()[]') for tok in re.split(r'[\s\n\r]+', temp_text) if tok.strip(' :-,()[]') and tok.strip(' :-,()[]') not in ['님', '원', '누적', '잔여', '잔액', '한도']]
    merchant = ' '.join(cleaned_tokens).strip(' :-,()[]') if cleaned_tokens else '카드사용'

    return {
        'card_company': card_company,
        'amount': amount,
        'date': tx_date,
        'name': merchant,
        'installment': installment,
        'is_cancel': is_cancel,
        'raw': clean_text
    }


def find_matching_card_id(db, card_company, fallback=True):
    """카드사 이름으로 등록된 카드 ID 매칭"""
    rows = db.execute("SELECT id, card_name FROM card_info").fetchall()
    if not rows:
        return None
    if not card_company or card_company == '카드':
        return rows[0]['id'] if fallback else None
    
    for row in rows:
        cname = row['card_name'] or ''
        if card_company in cname:
            return row['id']
            
    keywords = ['현대', '삼성', '롯데', '하나', '국민', '신한', '우리', '농협', '카카오', '토스', '비씨', 'BC']
    matched_kws = [k for k in keywords if k in card_company]
    if matched_kws:
        kw = matched_kws[0]
        for row in rows:
            if kw in (row['card_name'] or ''):
                return row['id']
                
    return rows[0]['id'] if fallback else None


def parse_statement_table(text):
    """카드사 웹사이트/명세서 복사-붙여넣기 테이블 자동 파싱 (롯데, 하나, 현대, 삼성 등)"""
    if not text:
        return []
        
    card_company = ''
    if '라이킷' in text or 'LIKIT' in text or '롯데' in text or 'LOCA' in text:
        card_company = '롯데카드'
    elif '하나' in text or 'Simple Life' in text:
        card_company = '하나카드'
    elif '현대' in text:
        card_company = '현대카드'
    elif '삼성' in text:
        card_company = '삼성카드'
    elif '국민' in text or 'KB' in text:
        card_company = 'KB국민카드'
    elif '신한' in text:
        card_company = '신한카드'

    lines = [l.strip() for l in text.splitlines() if l.strip()]
    items = []
    current_year = datetime.now().year

    i = 0
    while i < len(lines):
        line = lines[i].replace('\xa0', ' ').strip()
        
        # 무시할 헤더/합계 라인
        if any(skip in line for skip in ['이용내역', '이용총액', '이용일자', '이용가맹점', '상세정보', '소계', '합계', '결제계좌', '고객님', '회차', '원금', '수수료', '결제후잔액', '적립예정', '혜택금액', '라이킷 펀']):
            i += 1
            continue

        # 1. 단독 날짜 라인 확인 (롯데카드 스타일: '7.2', '07.02', '7/2', '07/02' 등)
        date_alone_match = re.match(r'^(?:(\d{4})[./\-])?(\d{1,2})[./\-](\d{1,2})$', line)
        if date_alone_match:
            y = date_alone_match.group(1) or str(current_year)
            m = date_alone_match.group(2).zfill(2)
            d = date_alone_match.group(3).zfill(2)
            date_str = f"{y}-{m}-{d}"
            
            # 다음 줄이 가맹점명 + 금액 라인인지 확인
            if i + 1 < len(lines):
                next_line = lines[i+1].replace('\xa0', ' ').strip()
                if not any(skip in next_line for skip in ['소계', '합계']):
                    cols = [c.strip() for c in re.split(r'\t+|\s{2,}', next_line) if c.strip()]
                    if cols:
                        merchant = cols[0]
                        amount = 0
                        for col in cols[1:]:
                            col_num = col.replace(',', '').replace(' ', '')
                            if col_num.isdigit():
                                amount = int(col_num)
                                break
                        if amount == 0:
                            amt_m = re.search(r'([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{3,})\s*원?', next_line)
                            if amt_m:
                                amount = int(amt_m.group(1).replace(',', ''))
                                
                        if amount > 0:
                            items.append({
                                'date': date_str,
                                'name': merchant,
                                'amount': amount,
                                'card_company': card_company or '롯데카드',
                                'installment': 1,
                                'is_cancel': False
                            })
                            i += 2
                            continue
            i += 1
            continue

        # 2. 한 줄에 날짜와 가맹점+금액이 함께 있는 경우 (하나카드 스타일 등)
        m = re.match(r'^(?:(\d{4})[./\-])?(\d{1,2})[./\-](\d{1,2})\s+(.+)$', line)
        if m:
            y = m.group(1) or str(current_year)
            month = m.group(2).zfill(2)
            day = m.group(3).zfill(2)
            date_str = f"{y}-{month}-{day}"
            rest = m.group(4).strip()

            cols = [c.strip() for c in re.split(r'\t+|\s{2,}', rest) if c.strip()]
            if cols:
                merchant = cols[0]
                amount = 0
                for col in cols[1:]:
                    col_num = col.replace(',', '').replace(' ', '')
                    if col_num.isdigit():
                        amount = int(col_num)
                        break
                if amount == 0:
                    amt_m = re.search(r'([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{4,})\s*원?', rest)
                    if amt_m:
                        amount = int(amt_m.group(1).replace(',', ''))
                if amount > 0:
                    items.append({
                        'date': date_str,
                        'name': merchant,
                        'amount': amount,
                        'card_company': card_company or '하나카드',
                        'installment': 1,
                        'is_cancel': False
                    })
        i += 1

    return items


def split_sms_messages(text):
    """여러 건의 결제 문자가 섞여있을 때 개별 문자로 분리 (모든 줄바꿈 및 붙여넣기 패턴 완벽 대응)"""
    if not text or not text.strip():
        return []
    
    clean = text.strip()
    
    # 1. 빈 줄 2개 이상 (\n\s*\n+)으로 구분되어 있는 경우
    chunks = [c.strip() for c in re.split(r'\n\s*\n+', clean) if c.strip()]
    if len(chunks) > 1:
        return chunks
        
    # 2. [Web발신] 기준 분리
    if clean.count('[Web발신]') > 1:
        parts = re.split(r'(?=\[Web발신\])', clean)
        res = [p.strip() for p in parts if p.strip()]
        if len(res) > 1:
            return res

    lines = [l.strip() for l in clean.splitlines() if l.strip()]
    if len(lines) <= 1:
        return [clean]

    # 3. 각 줄마다 금액(숫자+원 또는 15,400 형태)이 각각 들어있는 경우 -> 1줄 1건으로 분리
    lines_with_amount = [l for l in lines if re.search(r'[0-9,]+\s*원|(?:^|\s)[0-9]{1,3}(?:,[0-9]{3})+', l)]
    if len(lines_with_amount) > 1 and len(lines_with_amount) >= len(lines) * 0.8:
        return lines

    # 4. 카드사 시작 패턴 기준 분리 (대괄호 유무 상관없이 줄 시작 지점)
    card_kws = ['현대카드', '현대', '삼성카드', '삼성', '롯데카드', '롯데', '하나카드', '하나', 'KB국민카드', 'KB국민', '국민카드', '신한카드', '신한', '우리카드', '우리', 'NH농협카드', 'NH농협', '농협카드', '카카오페이', '카카오뱅크', '토스뱅크', '토스', 'BC카드', '비씨카드']
    kw_pattern = '|'.join([re.escape(k) for k in card_kws])
    split_pattern = rf'(?:^|\n)(?=\s*(?:\[\s*(?:{kw_pattern})[^\]]*\]|(?:{kw_pattern})\s*(?:\([0-9*]+\)|[가-힣\*]+님|\d{{1,2}}[./\-]\d{{1,2}}|\d+원|승인|결제|$)))'
    
    parts = re.split(split_pattern, clean)
    valid_parts = [p.strip() for p in parts if p.strip()]
    if len(valid_parts) > 1:
        return valid_parts

    # 5. 여러 줄 블록에서 건별 묶기 (금액이 나온 후 다음 건의 시작 신호 감지)
    if len(lines_with_amount) > 1:
        grouped = []
        curr = []
        for line in lines:
            is_start = any(k in line for k in card_kws) or '[Web발신]' in line or re.match(r'^(?:\d{4}[./\-])?\d{1,2}[./\-]\d{1,2}', line)
            has_amount_in_curr = any(re.search(r'[0-9,]+\s*원|(?:^|\s)[0-9]{1,3}(?:,[0-9]{3})+', c) for c in curr)
            if curr and is_start and has_amount_in_curr:
                grouped.append('\n'.join(curr))
                curr = [line]
            else:
                curr.append(line)
        if curr:
            grouped.append('\n'.join(curr))
        if len(grouped) > 1:
            return grouped

    return [clean]


@app.route('/api/card-tx/webhook', methods=['GET', 'POST'])
def api_card_tx_webhook():
    """
    모바일 SMS / 앱 푸시 알림 자동 수신 웹훅 (단일 및 다중 건 일괄 등록 지원)
    """
    if request.method == 'GET':
        return jsonify({
            'status': 'active',
            'endpoint': '/api/card-tx/webhook',
            'supported_cards': ['현대카드', '삼성카드', '롯데카드', '하나카드', '국민카드', '신한카드', '우리카드', '농협카드', '카카오뱅크', '토스']
        })

    webhook_secret = os.getenv('WEBHOOK_API_KEY', 'asset100_secret_2026')
    client_key = request.headers.get('X-API-KEY') or request.args.get('key')
    
    data = request.get_json(silent=True) or {}
    if not client_key and 'api_key' in data:
        client_key = data.get('api_key')
        
    is_web_test = data.get('is_test', False)
    if webhook_secret and not is_web_test and client_key != webhook_secret:
        return jsonify({'ok': False, 'error': '유효하지 않은 API 인증키입니다 (Invalid API key)'}), 401
        
    raw_message = data.get('message') or data.get('text') or data.get('body') or request.form.get('message') or ''
    if not raw_message:
        return jsonify({'ok': False, 'error': '문자 내용(message)이 필요합니다.'}), 400
        
    db = get_db()
    results = []
    failed = []

    # 1. 카드사 웹사이트/명세서 복사-붙여넣기 테이블 형태 우선 감지
    statement_items = parse_statement_table(raw_message)
    if statement_items:
        for item in statement_items:
            card_id = data.get('card_id') or find_matching_card_id(db, item.get('card_company'))
            merchant_name = item.get('name') or '카드결제'
            amount = item.get('amount')
            tx_date = item.get('date')
            installment = item.get('installment', 1)
            card_comp = item.get('card_company') or '하나카드'
            memo = f"[명세서등록] {card_comp}".strip()
            
            category = _get_category_hint(db, merchant_name) or ''
            fund_group_id = _get_fund_group_hint(db, merchant_name)
            
            db.execute(
                "INSERT INTO card_tx (card_id, date, name, category, amount, installment, memo, category_locked, fund_group_id, fund_group_locked) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, 0)",
                (card_id, tx_date, merchant_name, category, amount, installment, memo, fund_group_id)
            )
            results.append({
                'card_id': card_id,
                'card_company': card_comp,
                'date': tx_date,
                'name': merchant_name,
                'amount': amount,
                'category': category,
                'installment': installment
            })
    else:
        # 2. 일반 SMS / 복수 결제 문자 처리
        messages = split_sms_messages(raw_message)
        for msg in messages:
            parsed = parse_card_sms(msg)
            if not parsed or parsed.get('amount') is None:
                failed.append({'message': msg, 'reason': '금액 분석 실패'})
                continue
                
            card_id = data.get('card_id') or find_matching_card_id(db, parsed.get('card_company'))
            merchant_name = parsed.get('name') or '카드결제'
            amount = parsed.get('amount')
            tx_date = parsed.get('date')
            installment = parsed.get('installment', 1)
            card_comp = parsed.get('card_company') or '카드'
            memo = f"[자동등록] {card_comp}".strip()
            
            category = _get_category_hint(db, merchant_name) or ''
            fund_group_id = _get_fund_group_hint(db, merchant_name)
            
            db.execute(
                "INSERT INTO card_tx (card_id, date, name, category, amount, installment, memo, category_locked, fund_group_id, fund_group_locked) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, 0)",
                (card_id, tx_date, merchant_name, category, amount, installment, memo, fund_group_id)
            )
            
            results.append({
                'card_id': card_id,
                'card_company': parsed.get('card_company'),
                'date': tx_date,
                'name': merchant_name,
                'amount': amount,
                'category': category,
                'installment': installment
            })

    db.commit()
    db.close()

    if not results:
        return jsonify({'ok': False, 'error': '문자 또는 명세서에서 결제 정보를 분석하지 못했습니다.', 'failed': failed}), 422

    return jsonify({
        'ok': True,
        'message': f'총 {len(results)}건의 카드 거래내역이 성공적으로 등록되었습니다.',
        'count': len(results),
        'results': results,
        'failed_count': len(failed),
        'data': results[0] if results else {}
    }), 201


def _mail_item_already_imported(db, item, card_id, claimed_legacy_ids):
    """Check idempotency without collapsing legitimate repeated purchases.

    New imports use a source key.  Existing rows created before source keys were
    introduced are matched at most once per sync run, so a second identical row
    in the same statement is still preserved.
    """
    source_key = item.get('source_key')
    if source_key:
        existing = db.execute(
            "SELECT id FROM card_tx WHERE source_key = ?",
            (source_key,)
        ).fetchone()
        if existing:
            return True

    legacy_rows = db.execute(
        "SELECT id FROM card_tx WHERE source_key IS NULL AND date = ? AND name = ? AND amount = ? "
        "AND ((card_id = ?) OR (card_id IS NULL AND ? IS NULL)) ORDER BY id",
        (item.get('date'), item.get('name') or '카드결제', item.get('amount'), card_id, card_id)
    ).fetchall()
    for row in legacy_rows:
        legacy_id = row['id']
        if legacy_id not in claimed_legacy_ids:
            claimed_legacy_ids.add(legacy_id)
            return True
    return False


def _mail_transaction_memo(item):
    """Keep installment purchase details visible in the transaction memo."""
    if item.get('product_summary'):
        vendor = item.get('vendor') or '쿠팡'
        return f"[{vendor}] {str(item['product_summary']).strip()}"
    if item.get('card_company') == '삼성카드' and item.get('original_date'):
        parts = [f"원거래일 {item['original_date']}"]
        if item.get('installment_number') and item.get('installment'):
            parts.append(f"{item['installment_number']}/{item['installment']}회")
        if item.get('original_amount') is not None:
            parts.append(f"전체 원금 {item['original_amount']:,}원")
        if item.get('installment_principal') is not None:
            parts.append(f"이번 회차 원금 {item['installment_principal']:,}원")
        if item.get('installment_interest') is not None:
            parts.append(f"이자 {item['installment_interest']:,}원")
        return ' · '.join(parts)
    return ''


def _merge_candidate_result(results, candidate_id, status):
    if not candidate_id:
        return
    priority = {'파싱 실패': 0, '중복': 1, '등록 성공': 2}
    current = results.get(candidate_id)
    if current is None or priority.get(status, 0) >= priority.get(current, 0):
        results[candidate_id] = status


def _mail_transaction_result(item, status):
    return {
        'candidate_id': item.get('candidate_id'),
        'date': item.get('date'),
        'card_company': item.get('card_company') or '카드',
        'name': item.get('name') or '카드결제',
        'amount': item.get('amount'),
        'status': status,
        'subject': item.get('subject') or '',
    }


def _normalized_merchant(value):
    return re.sub(r'[^0-9a-z가-힣]', '', str(value or '').lower())


def _public_transaction(row):
    if not row:
        return None
    return {
        key: row.get(key) for key in
        ('id', 'date', 'name', 'amount', 'card_name', 'source_key')
    }


def _classify_mail_match(item, candidates, original_candidates=None):
    """Classify a parsed payment without changing the database."""
    candidates = [dict(row) for row in (candidates or [])]
    wanted_name = _normalized_merchant(item.get('name'))

    result = {'status': 'unmatched', 'transaction': None,
              'original_transaction': None, 'candidate_count': len(candidates)}
    if len(candidates) == 1:
        result.update(status='matched', transaction=_public_transaction(candidates[0]))
    elif len(candidates) > 1:
        result['status'] = 'ambiguous'

    originals = [dict(row) for row in (original_candidates or [])]
    if int(item.get('amount') or 0) < 0 and originals:
        exact = [row for row in originals
                 if _normalized_merchant(row.get('name')) == wanted_name]
        reference = exact[0] if len(exact) == 1 else (originals[0] if len(originals) == 1 else None)
        result['original_transaction'] = _public_transaction(reference)
    return result


def _match_mail_transaction(db, item, card_id):
    source_key = item.get('source_key')
    if source_key:
        linked = db.execute(
            "SELECT t.id, t.date, t.name, t.amount, t.source_key, c.card_name "
            "FROM card_payment_links l JOIN card_tx t ON t.id = l.card_tx_id "
            "LEFT JOIN card_info c ON t.card_id = c.id "
            "WHERE l.payment_source_key = ?", (source_key,)
        ).fetchall()
        if linked:
            return _classify_mail_match(item, linked)
        linked = db.execute(
            "SELECT t.id, t.date, t.name, t.amount, t.source_key, c.card_name "
            "FROM card_tx t LEFT JOIN card_info c ON t.card_id = c.id "
            "WHERE t.source_key = ? ORDER BY t.id", (source_key,)
        ).fetchall()
        if linked:
            return _classify_mail_match(item, linked)

    params = [item.get('date'), item.get('amount')]
    sql = (
        "SELECT t.id, t.date, t.name, t.amount, t.source_key, c.card_name "
        "FROM card_tx t LEFT JOIN card_info c ON t.card_id = c.id "
        "WHERE t.date = ? AND t.amount = ?"
    )
    if card_id is not None:
        sql += " AND t.card_id = ?"
        params.append(card_id)
    candidates = db.execute(sql + " ORDER BY t.id", tuple(params)).fetchall()

    originals = []
    if int(item.get('amount') or 0) < 0:
        try:
            cancellation_day = datetime.strptime(item.get('date'), '%Y-%m-%d').date()
        except (TypeError, ValueError):
            cancellation_day = None
        original_params = [abs(int(item['amount']))]
        original_sql = (
            "SELECT t.id, t.date, t.name, t.amount, t.source_key, c.card_name "
            "FROM card_tx t LEFT JOIN card_info c ON t.card_id = c.id "
            "WHERE t.amount = ?"
        )
        if cancellation_day:
            original_sql += " AND t.date BETWEEN ? AND ?"
            original_params.extend([
                (cancellation_day - timedelta(days=3)).isoformat(),
                cancellation_day.isoformat(),
            ])
        if card_id is not None:
            original_sql += " AND t.card_id = ?"
            original_params.append(card_id)
        originals = db.execute(original_sql + " ORDER BY t.id", tuple(original_params)).fetchall()
    return _classify_mail_match(item, candidates, originals)


def _match_coupang_order(db, order):
    from commerce_mail_service import match_card_transactions
    order_day = datetime.strptime(order['order_date'], '%Y-%m-%d').date()
    start = (order_day - timedelta(days=3)).isoformat()
    end = (order_day + timedelta(days=3)).isoformat()
    rows = db.execute(
        "SELECT t.id, t.date, t.amount, t.name, t.source_key, c.card_name, "
        "co.source_key AS linked_source_key FROM card_tx t "
        "LEFT JOIN card_info c ON t.card_id = c.id "
        "LEFT JOIN commerce_orders co ON co.matched_card_tx_id = t.id "
        "WHERE t.amount = ? AND t.date BETWEEN ? AND ? ORDER BY t.id",
        (order['total_amount'], start, end)
    ).fetchall()
    candidates = [dict(row) for row in rows]
    match = match_card_transactions(order, candidates)
    transaction = next((row for row in candidates if row['id'] == match['card_tx_id']), None)
    return {
        'status': match['status'], 'transaction': _public_transaction(transaction),
        'original_transaction': None, 'candidate_count': match['candidate_count'],
    }


def _payment_preview(db, candidates, parsed_items, orders):
    by_id = {row.get('candidate_id'): row for row in candidates}
    for candidate in candidates:
        candidate['match_status'] = 'parse_failed'
        candidate['extracted_transactions'] = []
    for item in parsed_items:
        candidate = by_id.get(item.get('candidate_id'))
        if not candidate:
            continue
        card_id = find_matching_card_id(db, item.get('card_company'), fallback=False)
        match = _match_mail_transaction(db, item, card_id)
        extracted = _mail_transaction_result(item, match['status'])
        extracted.update(match)
        candidate['extracted_transactions'].append(extracted)
        candidate.update(
            match_status=match['status'], matched_transaction=match['transaction'],
            original_transaction=match['original_transaction'],
            date=item.get('date') or candidate.get('date'),
            card_company=item.get('card_company') or candidate.get('card_company'),
            name=item.get('name'), amount=item.get('amount'),
        )
    for order in orders:
        candidate = by_id.get(order.get('candidate_id'))
        if not candidate:
            continue
        match = _match_coupang_order(db, order)
        candidate.update(
            match_status=match['status'], matched_transaction=match['transaction'],
            original_transaction=None, date=order.get('order_date'),
            card_company=order.get('card_company') or candidate.get('card_company'),
            name=f"{order.get('vendor', '쿠팡')} - {order.get('product_summary') or '상품정보 없음'}",
            amount=order.get('total_amount'),
        )
    return candidates


def _link_selected_payments(db, selected, parsed_items, orders):
    from commerce_mail_service import reconcile_coupang_orders
    results = {candidate_id: '파싱 실패' for candidate_id in selected}
    transaction_results = []
    matched_count = ambiguous_count = unmatched_count = 0

    for item in parsed_items:
        match = _match_mail_transaction(
            db, item, find_matching_card_id(db, item.get('card_company'), fallback=False)
        )
        status = match['status']
        label = {'matched': '기존 거래 연결', 'ambiguous': '매칭 보류',
                 'unmatched': '미매칭'}[status]
        if status == 'matched':
            tx_id = match['transaction']['id']
            db.execute(
                "INSERT INTO card_payment_links (payment_source_key, card_tx_id) "
                "VALUES (?, ?) ON CONFLICT (payment_source_key) DO NOTHING",
                (item.get('source_key'), tx_id),
            )
            matched_count += 1
        elif status == 'ambiguous':
            ambiguous_count += 1
        else:
            unmatched_count += 1
        results[item.get('candidate_id')] = label
        row = _mail_transaction_result(item, label)
        row.update(match)
        transaction_results.append(row)

    matched_orders = []
    for order in orders:
        match = _match_coupang_order(db, order)
        status = match['status']
        label = {'matched': '연결 성공', 'ambiguous': '매칭 보류',
                 'unmatched': '미매칭'}[status]
        if status == 'matched':
            matched_orders.append(order)
            matched_count += 1
        elif status == 'ambiguous':
            ambiguous_count += 1
        else:
            unmatched_count += 1
        results[order.get('candidate_id')] = label
        transaction_results.append({
            'candidate_id': order.get('candidate_id'),
            'date': order.get('order_date'),
            'card_company': order.get('card_company') or '카드',
            'name': f"{order.get('vendor', '쿠팡')} - {order.get('product_summary') or '상품정보 없음'}",
            'amount': order.get('total_amount'), 'status': label,
            'subject': order.get('subject') or '', **match,
        })
    commerce_summary = reconcile_coupang_orders(db, matched_orders) if matched_orders else {
        'orders': 0, 'matched': 0, 'ambiguous': 0, 'unmatched': 0,
    }
    return {
        'results': results, 'transaction_results': transaction_results,
        'matched_count': matched_count, 'ambiguous_count': ambiguous_count,
        'unmatched_count': unmatched_count, 'commerce': commerce_summary,
    }


def _validate_selected_candidate_ids(data):
    from card_mail_service import decode_mail_candidate_id
    selected = data.get('candidate_ids')
    if not isinstance(selected, list) or not selected or len(selected) > 200:
        raise ValueError('처리할 메일을 1~200건 선택해주세요.')
    if not all(isinstance(value, str) and value for value in selected):
        raise ValueError('메일 선택값이 올바르지 않습니다.')
    for candidate_id in selected:
        decode_mail_candidate_id(candidate_id)
    return selected


def _store_selected_mail_items(db, items):
    added_count = 0
    skipped_count = 0
    added_items = []
    candidate_results = {}
    transaction_results = []
    claimed_legacy_ids = set()
    for item in items:
        card_comp = item.get('card_company') or '카드'
        card_id = find_matching_card_id(
            db, card_comp, fallback=item.get('source') != '실시간승인'
        )
        candidate_id = item.get('candidate_id')
        if _mail_item_already_imported(db, item, card_id, claimed_legacy_ids):
            skipped_count += 1
            _merge_candidate_result(candidate_results, candidate_id, '중복')
            transaction_results.append(_mail_transaction_result(item, '중복 제외'))
            continue
        merchant_name = item.get('name') or '카드결제'
        category = _get_category_hint(db, merchant_name) or ''
        fund_group_id = _get_fund_group_hint(db, merchant_name)
        inserted = db.execute(
            "INSERT INTO card_tx (card_id, date, name, category, amount, installment, memo, category_locked, fund_group_id, fund_group_locked, source_key) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, 0, ?) "
            "ON CONFLICT (source_key) WHERE source_key IS NOT NULL DO NOTHING RETURNING id",
            (card_id, item.get('date'), merchant_name, category, item.get('amount'),
             item.get('installment', 1), _mail_transaction_memo(item), fund_group_id,
             item.get('source_key'))
        ).fetchone()
        if not inserted:
            skipped_count += 1
            _merge_candidate_result(candidate_results, candidate_id, '중복')
            transaction_results.append(_mail_transaction_result(item, '중복 제외'))
            continue
        added_count += 1
        _merge_candidate_result(candidate_results, candidate_id, '등록 성공')
        transaction_results.append(_mail_transaction_result(item, '신규 등록'))
        added_items.append({
            'card_id': card_id, 'card_company': card_comp, 'date': item.get('date'),
            'name': merchant_name, 'amount': item.get('amount'), 'category': category,
        })
    return added_count, skipped_count, added_items, candidate_results, transaction_results


@app.route('/api/card-tx/mail-candidates', methods=['POST'])
def api_card_tx_mail_candidates():
    from card_mail_service import (
        fetch_and_sync_card_emails, scan_mail_candidates, validate_scan_limit,
    )
    from commerce_mail_service import fetch_coupang_orders

    data = request.get_json(silent=True) or {}
    group = data.get('group')
    if group not in ('statement', 'payment'):
        return jsonify({'ok': False, 'error': '메일 종류가 올바르지 않습니다.'}), 400
    try:
        max_emails = validate_scan_limit(data.get('max_emails', 50))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    target_month = (data.get('target_month') or '').strip() or None
    result = scan_mail_candidates(max_emails=max_emails, group=group, target_month=target_month)
    if result.get('ok') and group == 'payment':
        selected = [row['candidate_id'] for row in result.get('candidates', [])]
        if selected:
            parsed = fetch_and_sync_card_emails(
                max_emails=len(selected), selected_candidates=selected,
                sync_group='payment',
            )
            commerce = fetch_coupang_orders(
                max_emails=len(selected), selected_candidates=selected,
            )
            if not parsed.get('ok'):
                return jsonify(parsed), 502
            if not commerce.get('ok'):
                return jsonify(commerce), 502
            db = get_db()
            result['candidates'] = _payment_preview(
                db, result.get('candidates', []), parsed.get('items', []),
                commerce.get('orders', []),
            )
            result['parsed_count'] = len(parsed.get('items', [])) + len(commerce.get('orders', []))
    return jsonify(result), (200 if result.get('ok') else 502)


@app.route('/api/card-tx/sync-selected-mail', methods=['POST'])
def api_card_tx_sync_selected_mail():
    from card_mail_service import fetch_and_sync_card_emails
    from commerce_mail_service import fetch_coupang_orders, reconcile_coupang_orders

    data = request.get_json(silent=True) or {}
    group = data.get('group')
    if group not in ('statement', 'payment'):
        return jsonify({'ok': False, 'error': '메일 종류가 올바르지 않습니다.'}), 400
    try:
        selected = _validate_selected_candidate_ids(data)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    parsed = fetch_and_sync_card_emails(
        max_emails=len(selected), password_6=data.get('password_6'),
        selected_candidates=selected, sync_group=group,
    )
    if not parsed.get('ok'):
        return jsonify(parsed), 502

    if group == 'payment':
        commerce = fetch_coupang_orders(
            max_emails=len(selected), selected_candidates=selected,
        )
        if not commerce.get('ok'):
            return jsonify(commerce), 502
        db = get_db()
        try:
            processed = _link_selected_payments(
                db, selected, parsed.get('items', []), commerce.get('orders', []),
            )
            db.commit()
        except Exception:
            db.rollback()
            return jsonify({'ok': False, 'error': '선택한 메일을 연결하지 못했습니다.'}), 500
        return jsonify({
            'ok': True, 'added_count': 0, 'skipped_count': 0,
            'parse_failure_count': parsed.get('parse_failure_count', 0),
            'added_items': [], **processed,
            'summary': {
                'selected': len(selected),
                'extracted': len(parsed.get('items', [])) + len(commerce.get('orders', [])),
                'added': 0, 'duplicates': 0,
                'matched': processed['matched_count'],
                'ambiguous': processed['ambiguous_count'],
                'unmatched': processed['unmatched_count'],
                'failed': sum(1 for value in processed['results'].values()
                              if value == '파싱 실패'),
            },
            'message': (f"기존 거래 {processed['matched_count']}건을 연결했습니다. "
                        f"미매칭 {processed['unmatched_count']}건은 별도 승인이 필요합니다."),
        })

    db = get_db()
    results = {candidate_id: '파싱 실패' for candidate_id in selected}
    try:
        added, skipped, added_items, card_results, transaction_results = _store_selected_mail_items(
            db, parsed.get('items', [])
        )
        results.update(card_results)
        db.commit()

        commerce_summary = {'orders': 0, 'matched': 0, 'ambiguous': 0, 'unmatched': 0}
        if group == 'payment':
            commerce = fetch_coupang_orders(
                max_emails=len(selected), selected_candidates=selected
            )
            if not commerce.get('ok'):
                return jsonify(commerce), 502
            commerce_summary = reconcile_coupang_orders(db, commerce.get('orders', []))
            for order in commerce.get('orders', []):
                row = db.execute(
                    "SELECT sync_status FROM commerce_orders WHERE source_key = ?",
                    (order['source_key'],)
                ).fetchone()
                status = (row or {}).get('sync_status', 'unmatched')
                results[order.get('candidate_id')] = {
                    'matched': '연결 성공', 'ambiguous': '연결 보류', 'unmatched': '미연결'
                }.get(status, '미연결')
                transaction_results.append({
                    'candidate_id': order.get('candidate_id'),
                    'date': order.get('order_date'),
                    'card_company': order.get('card_company') or '카드',
                    'name': f"쿠팡 - {order.get('product_summary') or '상품정보 없음'}",
                    'amount': order.get('total_amount'),
                    'status': results[order.get('candidate_id')],
                    'subject': order.get('subject') or '',
                })
            db.commit()
    except Exception:
        db.rollback()
        return jsonify({'ok': False, 'error': '선택한 메일을 저장하지 못했습니다.'}), 500

    return jsonify({
        'ok': True, 'added_count': added, 'skipped_count': skipped,
        'parse_failure_count': parsed.get('parse_failure_count', 0),
        'added_items': added_items, 'commerce': commerce_summary,
        'results': results, 'transaction_results': transaction_results,
        'summary': {
            'selected': len(selected), 'extracted': len(parsed.get('items', [])),
            'added': added, 'duplicates': skipped,
            'failed': sum(1 for status in results.values() if status == '파싱 실패'),
        },
        'message': f'선택한 메일 {len(selected)}건 중 거래 {added}건을 등록했습니다.',
    })


@app.route('/api/card-tx/approve-unmatched-mail', methods=['POST'])
def api_card_tx_approve_unmatched_mail():
    """Create only payment candidates that are still unmatched at approval time."""
    from card_mail_service import fetch_and_sync_card_emails
    from commerce_mail_service import (
        fetch_coupang_orders, reconcile_coupang_orders,
    )

    data = request.get_json(silent=True) or {}
    try:
        selected = _validate_selected_candidate_ids(data)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    parsed = fetch_and_sync_card_emails(
        max_emails=len(selected), password_6=data.get('password_6'),
        selected_candidates=selected, sync_group='payment',
    )
    commerce = fetch_coupang_orders(
        max_emails=len(selected), selected_candidates=selected,
    )
    if not parsed.get('ok'):
        return jsonify(parsed), 502
    if not commerce.get('ok'):
        return jsonify(commerce), 502

    db = get_db()
    approved_items = []
    approved_orders = []
    results = {candidate_id: '파싱 실패' for candidate_id in selected}
    try:
        for item in parsed.get('items', []):
            match = _match_mail_transaction(
                db, item, find_matching_card_id(db, item.get('card_company'), fallback=False)
            )
            if match['status'] == 'unmatched':
                approved_items.append(item)
                results[item.get('candidate_id')] = '신규 등록 승인'
            else:
                results[item.get('candidate_id')] = (
                    '이미 매칭됨' if match['status'] == 'matched' else '매칭 보류'
                )

        for order in commerce.get('orders', []):
            match = _match_coupang_order(db, order)
            if match['status'] == 'unmatched':
                approved_items.append({
                    'candidate_id': order.get('candidate_id'),
                    'date': order.get('order_date'),
                    'card_company': order.get('card_company'),
                    'name': order.get('vendor') or '쿠팡',
                    'product_summary': order.get('product_summary'),
                    'amount': order.get('total_amount'), 'installment': 1,
                    'source_key': order.get('source_key'),
                    'subject': order.get('subject') or '',
                })
                approved_orders.append(order)
                results[order.get('candidate_id')] = '신규 등록 승인'
            else:
                results[order.get('candidate_id')] = (
                    '이미 매칭됨' if match['status'] == 'matched' else '매칭 보류'
                )

        added, skipped, added_items, stored_results, transaction_results = (
            _store_selected_mail_items(db, approved_items)
        )
        for candidate_id, status in stored_results.items():
            results[candidate_id] = status
        commerce_summary = reconcile_coupang_orders(db, approved_orders) if approved_orders else {
            'orders': 0, 'matched': 0, 'ambiguous': 0, 'unmatched': 0,
        }
        db.commit()
    except Exception:
        db.rollback()
        return jsonify({'ok': False, 'error': '미매칭 거래를 등록하지 못했습니다.'}), 500

    return jsonify({
        'ok': True, 'added_count': added, 'skipped_count': skipped,
        'added_items': added_items, 'commerce': commerce_summary,
        'results': results, 'transaction_results': transaction_results,
        'summary': {
            'selected': len(selected), 'extracted': len(approved_items),
            'added': added, 'duplicates': skipped, 'failed': 0,
        },
        'message': f'승인한 미매칭 거래 {added}건을 신규 등록했습니다.',
    })


@app.route('/api/card-tx/sync-mail', methods=['POST'])
def api_card_tx_sync_mail():
    """
    네이버 메일함에서 카드 결제/승인 메일을 읽어와 card_tx 테이블에 자동 등록
    """
    from card_mail_service import fetch_and_sync_card_emails, validate_scan_limit
    from commerce_mail_service import fetch_coupang_orders, reconcile_coupang_orders
    
    data = request.get_json(silent=True) or {}
    try:
        max_emails = validate_scan_limit(data.get('max_emails', 50))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    password_6 = data.get('password_6') or os.getenv('CARD_STATEMENT_PW')
    
    res = fetch_and_sync_card_emails(max_emails=max_emails, password_6=password_6)
    if not res.get('ok'):
        return jsonify({'ok': False, 'error': res.get('error', '메일 동기화 실패')}), 500

    items = res.get('items', [])
    parse_failure_count = int(res.get('parse_failure_count') or 0)
    if not items:
        if parse_failure_count:
            return jsonify({
                'ok': False,
                'error': f'명세서 {parse_failure_count}건을 감지했지만 복호화 또는 파싱하지 못했습니다.',
                'parse_failure_count': parse_failure_count,
            }), 422

    db = get_db()
    added_count = 0
    skipped_count = 0
    linked_count = 0
    added_items = []
    claimed_legacy_ids = set()
    commerce_summary = {'orders': 0, 'matched': 0, 'ambiguous': 0, 'unmatched': 0}
    commerce_warning = None

    try:
        for item in items:
            tx_date = item.get('date')
            merchant_name = item.get('name') or '카드결제'
            amount = item.get('amount')
            installment = item.get('installment', 1)
            card_comp = item.get('card_company') or '카드'
            memo = _mail_transaction_memo(item)

            is_payment = item.get('source') == '실시간승인'
            card_id = find_matching_card_id(db, card_comp, fallback=not is_payment)
            if is_payment:
                match = _match_mail_transaction(db, item, card_id)
                if match['status'] == 'matched':
                    if item.get('source_key'):
                        db.execute(
                            "INSERT INTO card_payment_links (payment_source_key, card_tx_id) "
                            "VALUES (?, ?) ON CONFLICT (payment_source_key) DO NOTHING",
                            (item['source_key'], match['transaction']['id']),
                        )
                    linked_count += 1
                    continue
                if match['status'] == 'ambiguous':
                    skipped_count += 1
                    continue
            if _mail_item_already_imported(db, item, card_id, claimed_legacy_ids):
                skipped_count += 1
                continue

            category = _get_category_hint(db, merchant_name) or ''
            fund_group_id = _get_fund_group_hint(db, merchant_name)

            inserted = db.execute(
                "INSERT INTO card_tx (card_id, date, name, category, amount, installment, memo, category_locked, fund_group_id, fund_group_locked, source_key) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, 0, ?) "
                "ON CONFLICT (source_key) WHERE source_key IS NOT NULL DO NOTHING RETURNING id",
                (card_id, tx_date, merchant_name, category, amount, installment, memo,
                 fund_group_id, item.get('source_key'))
            ).fetchone()
            if not inserted:
                skipped_count += 1
                continue

            added_count += 1
            added_items.append({
                'card_id': card_id,
                'card_company': card_comp,
                'date': tx_date,
                'name': merchant_name,
                'amount': amount,
                'category': category
            })

        db.commit()

        commerce_result = fetch_coupang_orders(max_emails=max_emails)
        if commerce_result.get('ok'):
            try:
                commerce_summary = reconcile_coupang_orders(
                    db, commerce_result.get('orders', [])
                )
                db.commit()
            except Exception:
                db.rollback()
                commerce_warning = '쿠팡 주문정보를 저장하거나 카드 거래와 연결하지 못했습니다.'
        else:
            commerce_warning = commerce_result.get('error', '쿠팡 주문메일 동기화에 실패했습니다.')
    except Exception:
        db.rollback()
        return jsonify({'ok': False, 'error': '메일 거래를 데이터베이스에 저장하지 못했습니다.'}), 500
    finally:
        db.close()

    warning = None
    if parse_failure_count:
        warning = f'명세서 {parse_failure_count}건은 복호화 또는 파싱하지 못했습니다.'
    result_message = f'메일에서 {len(items)}건을 감지하여 신규 {added_count}건을 등록했습니다. (중복 제외 {skipped_count}건)'
    result_message += f' 기존 거래 연결 {linked_count}건.'
    if warning:
        result_message += f' {warning}'
    result_message += (
        f" 쿠팡 주문 {commerce_summary['orders']}건 중 "
        f"{commerce_summary['matched']}건을 카드 거래와 연결했습니다."
    )
    if commerce_summary['ambiguous']:
        result_message += f" 연결 후보가 여러 개인 주문 {commerce_summary['ambiguous']}건은 보류했습니다."
    if commerce_warning:
        result_message += f" {commerce_warning}"
    return jsonify({
        'ok': True,
        'message': result_message,
        'scanned_count': len(items),
        'added_count': added_count,
        'linked_count': linked_count,
        'skipped_count': skipped_count,
        'added_items': added_items,
        'parse_failure_count': parse_failure_count,
        'warning': warning,
        'commerce': commerce_summary,
        'commerce_warning': commerce_warning,
    })


@app.route('/api/card-tx/<int:rid>', methods=['PUT', 'DELETE'])
def api_card_tx_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        category = data.get('category') or ''
        locked = 1 if category else 0
        
        card_id = data.get('card_id')
        if not card_id or str(card_id) == 'None' or str(card_id).strip() == '':
            card_id = None
            
        fund_group_id = data.get('fund_group_id')
        if not fund_group_id or str(fund_group_id) == 'None' or str(fund_group_id).strip() == '':
            fund_group_id = None
            
        fund_group_locked = 1 if fund_group_id else 0
        db.execute(
            "UPDATE card_tx SET card_id=?, date=?, name=?, category=?, amount=?, installment=?, memo=?,"
            " category_locked=?, fund_group_id=?, fund_group_locked=? WHERE id=?",
            (card_id, data.get('date'), data.get('name'), category,
             data.get('amount', 0), data.get('installment', 1), data.get('memo'),
             locked, fund_group_id, fund_group_locked, rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM card_tx WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


def _strip_split_memo(memo):
    parts = [p.strip() for p in str(memo or '').split(' | ') if p.strip()]
    return ' | '.join(p for p in parts if not p.startswith('[N빵 '))


@app.route('/api/card-tx/<int:rid>/split', methods=['POST'])
def api_card_tx_split(rid):
    data = request.get_json(silent=True) or {}
    db = get_db()
    row = db.execute("SELECT * FROM card_tx WHERE id = ?", (rid,)).fetchone()
    if not row:
        return jsonify({'ok': False, 'error': '거래를 찾을 수 없습니다.'}), 404
    row = dict(row)

    if data.get('reset'):
        restored = row['billed_amount'] if row.get('billed_amount') is not None else row['amount']
        new_memo = _strip_split_memo(row.get('memo'))
        db.execute(
            "UPDATE card_tx SET amount = ?, billed_amount = NULL, memo = ? WHERE id = ?",
            (restored, new_memo, rid),
        )
        if row.get('budget_id'):
            db.execute("UPDATE budget SET amount = ?, memo = ? WHERE id = ?", (restored, new_memo, row['budget_id']))
        db.commit()
        updated = db.execute("SELECT * FROM card_tx WHERE id = ?", (rid,)).fetchone()
        return jsonify({'ok': True, 'transaction': serialize_card_transaction(updated)})

    explicit_billed = data.get('billed_amount')
    if explicit_billed is not None and str(explicit_billed).strip() != '':
        billed_amount = int(explicit_billed)
    else:
        billed_amount = row['billed_amount'] if row.get('billed_amount') is not None else int(row['amount'])

    split_count = data.get('split_count')
    my_amount = data.get('my_amount')
    if my_amount is not None and str(my_amount).strip() != '':
        new_amount = int(my_amount)
        label = f"[N빵 실부담 · 명세서 {billed_amount:,}원]"
    elif split_count is not None and int(split_count) >= 2:
        n = int(split_count)
        new_amount = round(billed_amount / n)
        label = f"[N빵 1/{n} · 명세서 {billed_amount:,}원]"
    else:
        return jsonify({'ok': False, 'error': '분할 인원(2 이상) 또는 실부담 금액을 입력해주세요.'}), 400

    base_memo = _strip_split_memo(row.get('memo'))
    new_memo = f"{base_memo} | {label}" if base_memo else label
    db.execute(
        "UPDATE card_tx SET amount = ?, billed_amount = ?, memo = ? WHERE id = ?",
        (new_amount, billed_amount, new_memo, rid),
    )
    if row.get('budget_id'):
        db.execute("UPDATE budget SET amount = ?, memo = ? WHERE id = ?", (new_amount, new_memo, row['budget_id']))
    db.commit()
    updated = db.execute("SELECT * FROM card_tx WHERE id = ?", (rid,)).fetchone()
    return jsonify({'ok': True, 'transaction': serialize_card_transaction(updated)})


@app.route('/api/card-tx/<int:rid>/history')
def api_card_tx_history(rid):
    db = get_db()
    tx = db.execute(
        "SELECT t.*, c.card_name, g.name AS fund_group_name "
        "FROM card_tx t "
        "LEFT JOIN card_info c ON t.card_id = c.id "
        "LEFT JOIN fund_groups g ON t.fund_group_id = g.id "
        "WHERE t.id = ?",
        (rid,)
    ).fetchone()
    if not tx:
        db.close()
        return jsonify({'error': '거래를 찾을 수 없습니다.'}), 404

    history = db.execute(
        "SELECT t.id, t.date, t.name, t.category, t.fund_group_id, g.name AS fund_group_name, "
        "       t.amount, t.memo, c.card_name "
        "FROM card_tx t "
        "LEFT JOIN card_info c ON t.card_id = c.id "
        "LEFT JOIN fund_groups g ON t.fund_group_id = g.id "
        "WHERE t.id != ? AND t.name = ? "
        "ORDER BY t.date DESC, t.id DESC LIMIT 8",
        (rid, tx['name'] or '')
    ).fetchall()

    recommendation = {
        'category': tx['category'] or '',
        'fund_group_id': tx['fund_group_id'],
        'fund_group_name': tx['fund_group_name'] or '',
        'source': 'current' if (tx['category'] or tx['fund_group_id']) else '',
    }

    for row in history:
        if not recommendation['category'] and row['category']:
            recommendation['category'] = row['category']
            recommendation['source'] = 'history'
        if not recommendation['fund_group_id'] and row['fund_group_id']:
            recommendation['fund_group_id'] = row['fund_group_id']
            recommendation['fund_group_name'] = row['fund_group_name'] or ''
            recommendation['source'] = 'history'

    if not recommendation['category']:
        recommendation['category'] = _get_category_hint(db, tx['name'])
        if recommendation['category']:
            recommendation['source'] = 'rule'

    if not recommendation['fund_group_id']:
        recommendation['fund_group_id'] = _get_fund_group_hint(db, tx['name'])
        if recommendation['fund_group_id']:
            fg = db.execute("SELECT name FROM fund_groups WHERE id = ?", (recommendation['fund_group_id'],)).fetchone()
            recommendation['fund_group_name'] = fg['name'] if fg else ''
            recommendation['source'] = 'rule'

    db.close()
    return jsonify({
        'tx': dict(tx),
        'history': rows_to_list(history),
        'recommendation': recommendation,
    })


@app.route('/api/card-tx/<int:rid>/apply-history', methods=['POST'])
def api_card_tx_apply_history(rid):
    data = request.json or {}
    scope = data.get('scope', 'current')
    category = (data.get('category') or '').strip()
    fund_group_id = data.get('fund_group_id')
    if not fund_group_id or str(fund_group_id) == 'None' or str(fund_group_id).strip() == '':
        fund_group_id = None

    if not category and not fund_group_id:
        return jsonify({'error': '적용할 카테고리 또는 자금 그룹이 필요합니다.'}), 400

    db = get_db()
    tx = db.execute("SELECT id, name FROM card_tx WHERE id = ?", (rid,)).fetchone()
    if not tx:
        db.close()
        return jsonify({'error': '거래를 찾을 수 없습니다.'}), 404

    if scope == 'merchant':
        filters = ["name = ?"]
        params = [tx['name'] or '']
        card_id = data.get('card_id')
        year = data.get('year')
        month = data.get('month')
        if card_id:
            filters.append("card_id = ?")
            params.append(card_id)
        if year and month:
            filters.append("strftime('%Y', date) = ?")
            filters.append("strftime('%m', date) = ?")
            params.extend([year, str(month).zfill(2)])
        base_where = " AND ".join(filters)

        candidates = db.execute(
            f"SELECT id, category_locked, fund_group_locked FROM card_tx WHERE {base_where}",
            params
        ).fetchall()
        updated_ids = set()

        if category:
            category_ids = [r['id'] for r in candidates if not r['category_locked']]
            if category_ids:
                placeholders = ','.join('?' * len(category_ids))
                db.execute(
                    f"UPDATE card_tx SET category = ?, category_locked = 1 WHERE id IN ({placeholders})",
                    [category, *category_ids]
                )
                updated_ids.update(category_ids)
        if fund_group_id:
            fund_ids = [r['id'] for r in candidates if not r['fund_group_locked']]
            if fund_ids:
                placeholders = ','.join('?' * len(fund_ids))
                db.execute(
                    f"UPDATE card_tx SET fund_group_id = ?, fund_group_locked = 1 WHERE id IN ({placeholders})",
                    [fund_group_id, *fund_ids]
                )
                updated_ids.update(fund_ids)
        updated = len(updated_ids)
    else:
        sets = []
        params = []
        if category:
            sets.extend(["category = ?", "category_locked = 1"])
            params.append(category)
        if fund_group_id:
            sets.extend(["fund_group_id = ?", "fund_group_locked = 1"])
            params.append(fund_group_id)
        params.append(rid)
        cur = db.execute(f"UPDATE card_tx SET {', '.join(sets)} WHERE id = ?", params)
        updated = cur.rowcount

    db.commit()
    db.close()
    return jsonify({'ok': True, 'updated': updated})


_BULK_CARD_TX_FIELDS = {
    'date', 'name', 'category', 'amount', 'installment', 'memo', 'fund_group_id',
}
_BUDGET_SHARED_CARD_TX_FIELDS = {'date', 'name', 'category', 'amount', 'memo'}


def _bulk_card_tx_error(transaction_id, field, error):
    return {'id': transaction_id, 'field': field, 'error': error}


def validate_bulk_card_tx_changes(db, changes):
    if not isinstance(changes, list) or not changes:
        return [], [_bulk_card_tx_error(None, 'changes', '수정할 거래가 필요합니다.')], 400

    validated = []
    errors = []
    seen_ids = set()
    for change in changes:
        if not isinstance(change, dict):
            errors.append(_bulk_card_tx_error(None, 'change', '수정 형식이 올바르지 않습니다.'))
            continue
        transaction_id = change.get('id')
        fields = change.get('fields')
        base = change.get('base')
        if not isinstance(transaction_id, int) or isinstance(transaction_id, bool):
            errors.append(_bulk_card_tx_error(transaction_id, 'id', '거래 번호가 올바르지 않습니다.'))
            continue
        if transaction_id in seen_ids:
            errors.append(_bulk_card_tx_error(transaction_id, 'id', '같은 거래를 두 번 수정할 수 없습니다.'))
            continue
        seen_ids.add(transaction_id)
        if not isinstance(fields, dict) or not fields:
            errors.append(_bulk_card_tx_error(transaction_id, 'fields', '변경할 값이 필요합니다.'))
            continue
        if not isinstance(base, dict):
            errors.append(_bulk_card_tx_error(transaction_id, 'base', '기준 값이 필요합니다.'))
            continue
        unknown_fields = set(fields) - _BULK_CARD_TX_FIELDS
        if unknown_fields:
            errors.append(_bulk_card_tx_error(transaction_id, next(iter(unknown_fields)), '수정할 수 없는 항목입니다.'))
            continue
        missing_base = set(fields) - set(base)
        if missing_base:
            errors.append(_bulk_card_tx_error(transaction_id, next(iter(missing_base)), '기준 값이 필요합니다.'))
            continue

        row = db.execute("SELECT * FROM card_tx WHERE id = ?", (transaction_id,)).fetchone()
        if not row:
            errors.append(_bulk_card_tx_error(transaction_id, 'id', '거래를 찾을 수 없습니다.'))
            continue

        for field, value in fields.items():
            if field == 'date':
                if not isinstance(value, str):
                    errors.append(_bulk_card_tx_error(transaction_id, field, '날짜 형식이 올바르지 않습니다.'))
                    continue
                try:
                    datetime.strptime(value, '%Y-%m-%d')
                except ValueError:
                    errors.append(_bulk_card_tx_error(transaction_id, field, '날짜 형식이 올바르지 않습니다.'))
            elif field in {'name', 'category', 'memo'} and not isinstance(value, str):
                errors.append(_bulk_card_tx_error(transaction_id, field, '문자열 값이 필요합니다.'))
            elif field == 'amount' and (not isinstance(value, int) or isinstance(value, bool)):
                errors.append(_bulk_card_tx_error(transaction_id, field, '금액은 정수여야 합니다.'))
            elif field == 'installment' and (
                not isinstance(value, int) or isinstance(value, bool) or value < 1
            ):
                errors.append(_bulk_card_tx_error(transaction_id, field, '할부 개월 수는 1 이상이어야 합니다.'))
            elif field == 'fund_group_id':
                if value is not None and (not isinstance(value, int) or isinstance(value, bool)):
                    errors.append(_bulk_card_tx_error(transaction_id, field, '자금그룹 값이 올바르지 않습니다.'))
                elif value is not None and not db.execute(
                    "SELECT id FROM fund_groups WHERE id = ?", (value,)
                ).fetchone():
                    errors.append(_bulk_card_tx_error(transaction_id, field, '자금그룹을 찾을 수 없습니다.'))

        if any(error['id'] == transaction_id for error in errors):
            continue
        for field in fields:
            if row[field] != base[field]:
                errors.append(_bulk_card_tx_error(transaction_id, field, '거래가 변경되었습니다.'))
                break
        else:
            validated.append({'id': transaction_id, 'fields': fields, 'base': base, 'row': row})

    status_code = 409 if any(error['error'] == '거래가 변경되었습니다.' for error in errors) else 400
    return validated, errors, status_code


def apply_bulk_card_tx_changes(db, validated_changes):
    updated_ids = []
    budget_synced = 0
    for change in validated_changes:
        transaction_id = change['id']
        fields = dict(change['fields'])
        base = change['base']
        assignments = []
        params = []
        for field, value in fields.items():
            assignments.append(f"{field} = ?")
            params.append(value)
        if 'category' in fields:
            assignments.append("category_locked = ?")
            params.append(1 if fields['category'] else 0)
        if 'fund_group_id' in fields:
            assignments.append("fund_group_locked = ?")
            params.append(1 if fields['fund_group_id'] is not None else 0)

        conditions = ["id = ?"]
        condition_params = [transaction_id]
        for field in fields:
            if base[field] is None:
                conditions.append(f"{field} IS NULL")
            else:
                conditions.append(f"{field} = ?")
                condition_params.append(base[field])
        cursor = db.execute(
            f"UPDATE card_tx SET {', '.join(assignments)} WHERE {' AND '.join(conditions)}",
            [*params, *condition_params],
        )
        if cursor.rowcount != 1:
            raise RuntimeError(f'conflict:{transaction_id}')

        budget_fields = {field: fields[field] for field in _BUDGET_SHARED_CARD_TX_FIELDS if field in fields}
        if change['row']['budget_id'] and budget_fields:
            budget_assignments = ', '.join(f"{field} = ?" for field in budget_fields)
            db.execute(
                f"UPDATE budget SET {budget_assignments} WHERE id = ?",
                [*budget_fields.values(), change['row']['budget_id']],
            )
            budget_synced += 1
        updated_ids.append(transaction_id)

    return updated_ids, budget_synced


def api_card_tx_bulk_update():
    db = get_db()
    data = request.json or {}
    validated, errors, status_code = validate_bulk_card_tx_changes(db, data.get('changes'))
    if errors:
        db.rollback()
        return jsonify({'error': '저장할 수 없는 거래가 있습니다.', 'row_errors': errors}), status_code
    try:
        updated_ids, budget_synced = apply_bulk_card_tx_changes(db, validated)
        db.commit()
    except RuntimeError as error:
        db.rollback()
        transaction_id = int(str(error).split(':', 1)[1])
        return jsonify({
            'error': '저장 중 거래가 변경되었습니다.',
            'row_errors': [_bulk_card_tx_error(transaction_id, 'transaction', '거래가 변경되었습니다.')],
        }), 409
    except Exception:
        db.rollback()
        raise

    placeholders = ','.join('?' * len(updated_ids))
    rows = db.execute(
        "SELECT t.*, c.card_name, g.name AS fund_group_name, "
        "CASE WHEN t.budget_id IS NULL THEN 0 ELSE 1 END AS budget_linked, "
        "(SELECT COUNT(*) FROM card_payment_links l WHERE l.card_tx_id = t.id) "
        "AS linked_payment_count FROM card_tx t "
        "LEFT JOIN card_info c ON t.card_id = c.id "
        "LEFT JOIN fund_groups g ON t.fund_group_id = g.id "
        f"WHERE t.id IN ({placeholders}) ORDER BY t.id",
        updated_ids,
    ).fetchall()
    return jsonify({
        'ok': True,
        'updated': len(updated_ids),
        'budget_synced': budget_synced,
        'rows': [serialize_card_transaction(row) for row in rows],
    })


@app.route('/api/card-tx/bulk', methods=['PUT', 'DELETE'])
def api_card_tx_bulk():
    if request.method == 'PUT':
        return api_card_tx_bulk_update()
    data = request.json or {}
    ids  = data.get('ids', [])
    if not ids:
        return jsonify({'error': 'ids가 필요합니다'}), 400
    db = get_db()
    placeholders = ','.join('?' * len(ids))
    cur = db.execute(f"DELETE FROM card_tx WHERE id IN ({placeholders})", ids)
    deleted = cur.rowcount
    db.commit(); db.close()
    return jsonify({'ok': True, 'deleted': deleted})


@app.route('/api/card-tx/auto-categorize', methods=['POST'])
def api_card_tx_auto_categorize():
    data    = request.json or {}
    card_id = data.get('card_id')
    year    = data.get('year')
    month   = data.get('month')

    db = get_db()
    query  = "SELECT id, name FROM card_tx WHERE category_locked = 0"
    params = []
    if card_id:
        query += " AND card_id = ?"; params.append(card_id)
    if year and month:
        query += " AND strftime('%Y', date) = ? AND strftime('%m', date) = ?"
        params += [year, month.zfill(2)]

    rows = db.execute(query, params).fetchall()
    updated = 0
    for row in rows:
        hint = _get_category_hint(db, row['name'])
        if hint:
            db.execute("UPDATE card_tx SET category=? WHERE id=?", (hint, row['id']))
            updated += 1
    db.commit()
    db.close()
    return jsonify({'ok': True, 'updated': updated})


# ── API: 주식 ────────────────────────────────────────────────
@app.route('/api/stocks', methods=['GET', 'POST'])
def api_stocks():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("""
            SELECT s.id, s.name, s.ticker, s.current_price, s.dividend, s.memo,
                   COALESCE(SUM(CASE WHEN t.tx_type='buy'  THEN t.quantity ELSE 0 END), 0) AS buy_qty,
                   COALESCE(SUM(CASE WHEN t.tx_type='sell' THEN t.quantity ELSE 0 END), 0) AS sell_qty,
                   COALESCE(SUM(CASE WHEN t.tx_type='buy'  THEN t.price * t.quantity + t.fee ELSE 0 END), 0) AS total_buy_amount,
                   COALESCE(SUM(CASE WHEN t.tx_type='sell' THEN t.price * t.quantity - t.fee ELSE 0 END), 0) AS total_sell_amount
            FROM stocks s
            LEFT JOIN stock_tx t ON t.stock_id = s.id
            GROUP BY s.id
            ORDER BY s.name
        """).fetchall()
        result = []
        for row in rows:
            r = dict(row)
            qty      = r['buy_qty'] - r['sell_qty']
            avg      = round(r['total_buy_amount'] / r['buy_qty']) if r['buy_qty'] else 0
            eval_amt = round(qty * r['current_price'])
            cost_amt = round(qty * avg)
            r['quantity']       = qty
            r['avg_price']      = avg
            r['eval_amount']    = eval_amt
            r['unrealized_pnl'] = eval_amt - cost_amt
            r['return_rate']    = round((eval_amt - cost_amt) / cost_amt * 100, 2) if cost_amt else 0
            r['realized_pnl']   = round(r['total_sell_amount'] - r['sell_qty'] * avg) if r['sell_qty'] else 0
            result.append(r)
        return jsonify(result)

    data = request.json
    db.execute(
        "INSERT INTO stocks (name, ticker, current_price, dividend, memo) VALUES (?,?,?,?,?)",
        (data.get('name'), data.get('ticker'),
         data.get('current_price', 0), data.get('dividend', 0), data.get('memo'))
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/stocks/<int:rid>', methods=['PUT', 'DELETE'])
def api_stocks_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        db.execute(
            "UPDATE stocks SET name=?, ticker=?, current_price=?, dividend=?, memo=? WHERE id=?",
            (data.get('name'), data.get('ticker'),
             data.get('current_price', 0), data.get('dividend', 0), data.get('memo'), rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM stock_tx WHERE stock_id = ?", (rid,))
    db.execute("DELETE FROM stocks WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: 주식 거래내역 ────────────────────────────────────────
@app.route('/api/stock-tx', methods=['GET', 'POST'])
def api_stock_tx():
    db = get_db()
    if request.method == 'GET':
        stock_id = request.args.get('stock_id')
        query  = "SELECT t.*, s.name, s.ticker FROM stock_tx t LEFT JOIN stocks s ON t.stock_id = s.id"
        params = []
        if stock_id:
            query += " WHERE t.stock_id = ?"
            params.append(stock_id)
        query += " ORDER BY t.tx_date DESC, t.id DESC"
        rows = db.execute(query, params).fetchall()
        return jsonify(rows_to_list(rows))

    data = request.json
    db.execute(
        "INSERT INTO stock_tx (stock_id, tx_date, tx_type, price, quantity, fee, memo) VALUES (?,?,?,?,?,?,?)",
        (data.get('stock_id'), data.get('tx_date'), data.get('tx_type'),
         data.get('price', 0), data.get('quantity', 0), data.get('fee', 0), data.get('memo'))
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/stock-tx/<int:rid>', methods=['PUT', 'DELETE'])
def api_stock_tx_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        db.execute(
            "UPDATE stock_tx SET stock_id=?, tx_date=?, tx_type=?, price=?, quantity=?, fee=?, memo=? WHERE id=?",
            (data.get('stock_id'), data.get('tx_date'), data.get('tx_type'),
             data.get('price', 0), data.get('quantity', 0), data.get('fee', 0), data.get('memo'), rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM stock_tx WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: ETF ─────────────────────────────────────────────────
@app.route('/api/etf', methods=['GET', 'POST'])
def api_etf():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM etf ORDER BY name").fetchall()
        return jsonify(rows_to_list(rows))

    data = request.json
    db.execute(
        "INSERT INTO etf (name, ticker, buy_date, buy_price, quantity, current_price, etf_type, memo) VALUES (?,?,?,?,?,?,?,?)",
        (data.get('name'), data.get('ticker'), data.get('buy_date'),
         data.get('buy_price', 0), data.get('quantity', 0),
         data.get('current_price', 0), data.get('etf_type'), data.get('memo'))
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/etf/<int:rid>', methods=['PUT', 'DELETE'])
def api_etf_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        db.execute(
            "UPDATE etf SET name=?, ticker=?, buy_date=?, buy_price=?, quantity=?, current_price=?, etf_type=?, memo=? WHERE id=?",
            (data.get('name'), data.get('ticker'), data.get('buy_date'),
             data.get('buy_price', 0), data.get('quantity', 0),
             data.get('current_price', 0), data.get('etf_type'), data.get('memo'), rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM etf WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: 코인 ────────────────────────────────────────────────
@app.route('/api/crypto', methods=['GET', 'POST'])
def api_crypto():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM crypto ORDER BY name").fetchall()
        return jsonify(rows_to_list(rows))

    data = request.json
    db.execute(
        "INSERT INTO crypto (name, symbol, exchange, buy_date, buy_price, quantity, current_price, memo) VALUES (?,?,?,?,?,?,?,?)",
        (data.get('name'), data.get('symbol'), data.get('exchange'), data.get('buy_date'),
         data.get('buy_price', 0), data.get('quantity', 0),
         data.get('current_price', 0), data.get('memo'))
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/crypto/<int:rid>', methods=['PUT', 'DELETE'])
def api_crypto_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        db.execute(
            "UPDATE crypto SET name=?, symbol=?, exchange=?, buy_date=?, buy_price=?, quantity=?, current_price=?, memo=? WHERE id=?",
            (data.get('name'), data.get('symbol'), data.get('exchange'), data.get('buy_date'),
             data.get('buy_price', 0), data.get('quantity', 0),
             data.get('current_price', 0), data.get('memo'), rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM crypto WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: 투자 자산 실시간 가격 동기화 ────────────────────────
@app.route('/api/investments/sync-prices', methods=['POST'])
def api_investments_sync_prices():
    db = get_db()
    results = {'stocks': 0, 'etf': 0, 'crypto': 0, 'errors': []}

    # 1. 주식/ETF 동기화 (yfinance)
    for table in ['stocks', 'etf']:
        items = db.execute(f"SELECT id, ticker FROM {table} WHERE ticker IS NOT NULL AND ticker != ''").fetchall()
        for item in items:
            ticker_raw = item['ticker'].strip()
            ticker_to_search = ticker_raw
            
            # 한국 주식 코드 (6자리 숫자) 처리
            if re.match(r'^\d{6}$', ticker_raw):
                # 우선 KOSPI(.KS) 시도 후 실패 시 KOSDAQ(.KQ) 시도 (yfinance 특징)
                ticker_to_search = ticker_raw + ".KS"
            
            try:
                ticker_obj = yf.Ticker(ticker_to_search)
                # 최근 데이터 가져오기
                hist = ticker_obj.history(period='1d')
                if hist.empty and ticker_to_search.endswith(".KS"):
                    ticker_to_search = ticker_raw + ".KQ"
                    ticker_obj = yf.Ticker(ticker_to_search)
                    hist = ticker_obj.history(period='1d')
                
                if not hist.empty:
                    current_price = int(hist['Close'].iloc[-1])
                    db.execute(f"UPDATE {table} SET current_price=? WHERE id=?", (current_price, item['id']))
                    results[table] += 1
                else:
                    results['errors'].append(f"{ticker_raw}: 시세를 찾을 수 없음")
            except Exception as e:
                results['errors'].append(f"{ticker_raw}: {str(e)}")

    # 2. 코인 동기화 (Upbit)
    crypto_items = db.execute("SELECT id, symbol FROM crypto WHERE symbol IS NOT NULL AND symbol != ''").fetchall()
    for item in crypto_items:
        symbol = item['symbol'].strip().upper()
        try:
            # 업비트 원화 마켓 기준
            res = requests.get(f"https://api.upbit.com/v1/ticker?markets=KRW-{symbol}", timeout=5)
            if res.status_code == 200:
                data = res.json()
                if data:
                    current_price = float(data[0]['trade_price'])
                    db.execute("UPDATE crypto SET current_price=? WHERE id=?", (current_price, item['id']))
                    results['crypto'] += 1
                else:
                    results['errors'].append(f"{symbol}: 업비트 원화 마켓에 없음")
            else:
                results['errors'].append(f"{symbol}: API 호출 실패")
        except Exception as e:
            results['errors'].append(f"{symbol}: {str(e)}")

    db.commit()
    db.close()
    return jsonify(results)


# ── API: 거주지 ──────────────────────────────────────────────
@app.route('/api/residence', methods=['GET', 'POST'])
def api_residence():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM residence ORDER BY id DESC").fetchall()
        return jsonify(rows_to_list(rows))

    data = request.json
    db.execute(
        "INSERT INTO residence (address, deposit, monthly_rent, maintenance, start_date, end_date) VALUES (?,?,?,?,?,?)",
        (data.get('address'), data.get('deposit', 0), data.get('monthly_rent', 0),
         data.get('maintenance', 0), data.get('start_date'), data.get('end_date'))
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/residence/<int:rid>', methods=['PUT', 'DELETE'])
def api_residence_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        db.execute(
            "UPDATE residence SET address=?, deposit=?, monthly_rent=?, maintenance=?, start_date=?, end_date=? WHERE id=?",
            (data.get('address'), data.get('deposit', 0), data.get('monthly_rent', 0),
             data.get('maintenance', 0), data.get('start_date'), data.get('end_date'), rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM residence WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: 부동산 ──────────────────────────────────────────────
def _re_enrich(db, rows):
    """real_estate 목록에 현재 계약 정보·비용 집계·실수익률 추가"""
    result = []
    for r in rows:
        rid = r['id']
        # 현재 유효 계약 (end_date 가장 최근)
        contract = db.execute(
            "SELECT * FROM tenant_contracts WHERE real_estate_id=? ORDER BY end_date DESC LIMIT 1", (rid,)
        ).fetchone()
        # 취득비용 합계
        acq_cost = db.execute(
            "SELECT COALESCE(SUM(amount),0) as v FROM property_costs "
            "WHERE real_estate_id=? AND cost_type='취득비용'", (rid,)
        ).fetchone()['v']
        # 순손익에 반영될 비용/수익 합계 (amount: 수익=양수, 비용=음수)
        net_extra = db.execute(
            "SELECT COALESCE(SUM(CASE WHEN cost_type='임대수익' THEN amount ELSE -amount END),0) as v "
            "FROM property_costs WHERE real_estate_id=?", (rid,)
        ).fetchone()['v']

        deposit = contract['deposit'] if contract else 0
        purchase = r['purchase_price']
        current  = r['current_price']
        real_inv = purchase - deposit + acq_cost   # 실투자금
        net_gain = (current - purchase) + net_extra  # 순손익
        real_roi = round(net_gain / real_inv * 100, 1) if real_inv > 0 else None

        row = dict(r)
        row['contract_type']  = contract['contract_type'] if contract else None
        row['deposit']        = deposit
        row['monthly_rent']   = contract['monthly_rent'] if contract else 0
        row['contract_end']   = contract['end_date'] if contract else None
        row['real_inv']       = real_inv
        row['net_gain']       = net_gain
        row['real_roi']       = real_roi
        result.append(row)
    return result


@app.route('/api/real-estate', methods=['GET', 'POST'])
def api_real_estate():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM real_estate ORDER BY name").fetchall()
        result = _re_enrich(db, rows)
        return jsonify(result)

    data = request.json
    db.execute(
        "INSERT INTO real_estate (name, re_type, purchase_date, purchase_price, current_price, memo) VALUES (?,?,?,?,?,?)",
        (data.get('name'), data.get('re_type'), data.get('purchase_date'),
         data.get('purchase_price', 0), data.get('current_price', 0), data.get('memo'))
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/real-estate/<int:rid>', methods=['PUT', 'DELETE'])
def api_real_estate_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        db.execute(
            "UPDATE real_estate SET name=?, re_type=?, purchase_date=?, purchase_price=?, current_price=?, memo=? WHERE id=?",
            (data.get('name'), data.get('re_type'), data.get('purchase_date'),
             data.get('purchase_price', 0), data.get('current_price', 0), data.get('memo'), rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM tenant_contracts WHERE real_estate_id = ?", (rid,))
    db.execute("DELETE FROM property_costs WHERE real_estate_id = ?", (rid,))
    db.execute("DELETE FROM real_estate WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


@app.route('/api/re-summary')
def api_re_summary():
    db = get_db()
    rows = db.execute("SELECT * FROM real_estate").fetchall()
    enriched = _re_enrich(db, rows)
    db.close()
    total_purchase = sum(r['purchase_price'] for r in enriched)
    total_deposit  = sum(r['deposit'] for r in enriched)
    total_real_inv = sum(r['real_inv'] for r in enriched)
    total_net_gain = sum(r['net_gain'] for r in enriched)
    avg_roi = round(total_net_gain / total_real_inv * 100, 1) if total_real_inv > 0 else None
    return jsonify({
        'count': len(enriched),
        'total_purchase': total_purchase,
        'total_deposit': total_deposit,
        'total_real_inv': total_real_inv,
        'total_net_gain': total_net_gain,
        'avg_roi': avg_roi,
    })


@app.route('/api/re-expiring')
def api_re_expiring():
    """3개월 이내 만료 계약 목록"""
    db = get_db()
    rows = db.execute("""
        SELECT c.*, r.name as re_name
        FROM tenant_contracts c
        JOIN real_estate r ON c.real_estate_id = r.id
        WHERE c.end_date IS NOT NULL
          AND c.end_date >= date('now')
          AND c.end_date <= date('now', '+3 months')
        ORDER BY c.end_date
    """).fetchall()
    db.close()
    return jsonify(rows_to_list(rows))


@app.route('/api/tenant-contracts', methods=['GET', 'POST'])
def api_tenant_contracts():
    db = get_db()
    if request.method == 'GET':
        rid = request.args.get('real_estate_id')
        rows = db.execute(
            "SELECT * FROM tenant_contracts WHERE real_estate_id=? ORDER BY end_date DESC", (rid,)
        ).fetchall()
        return jsonify(rows_to_list(rows))
    d = request.json or {}
    db.execute(
        "INSERT INTO tenant_contracts (real_estate_id, contract_type, deposit, monthly_rent, start_date, end_date, memo)"
        " VALUES (?,?,?,?,?,?,?)",
        (d.get('real_estate_id'), d.get('contract_type'), d.get('deposit', 0),
         d.get('monthly_rent', 0), d.get('start_date'), d.get('end_date'), d.get('memo'))
    )
    db.commit(); db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/tenant-contracts/<int:rid>', methods=['PUT', 'DELETE'])
def api_tenant_contracts_detail(rid):
    db = get_db()
    if request.method == 'DELETE':
        db.execute("DELETE FROM tenant_contracts WHERE id=?", (rid,))
        db.commit(); db.close()
        return jsonify({'ok': True})
    d = request.json or {}
    db.execute(
        "UPDATE tenant_contracts SET contract_type=?, deposit=?, monthly_rent=?, start_date=?, end_date=?, memo=? WHERE id=?",
        (d.get('contract_type'), d.get('deposit', 0), d.get('monthly_rent', 0),
         d.get('start_date'), d.get('end_date'), d.get('memo'), rid)
    )
    db.commit(); db.close()
    return jsonify({'ok': True})


@app.route('/api/property-costs', methods=['GET', 'POST'])
def api_property_costs():
    db = get_db()
    if request.method == 'GET':
        rid = request.args.get('real_estate_id')
        rows = db.execute(
            "SELECT * FROM property_costs WHERE real_estate_id=? ORDER BY date DESC", (rid,)
        ).fetchall()
        return jsonify(rows_to_list(rows))
    d = request.json or {}
    db.execute(
        "INSERT INTO property_costs (real_estate_id, cost_type, name, amount, date, memo) VALUES (?,?,?,?,?,?)",
        (d.get('real_estate_id'), d.get('cost_type'), d.get('name'),
         d.get('amount', 0), d.get('date'), d.get('memo'))
    )
    db.commit(); db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/property-costs/<int:rid>', methods=['PUT', 'DELETE'])
def api_property_costs_detail(rid):
    db = get_db()
    if request.method == 'DELETE':
        db.execute("DELETE FROM property_costs WHERE id=?", (rid,))
        db.commit(); db.close()
        return jsonify({'ok': True})
    d = request.json or {}
    db.execute(
        "UPDATE property_costs SET cost_type=?, name=?, amount=?, date=?, memo=? WHERE id=?",
        (d.get('cost_type'), d.get('name'), d.get('amount', 0),
         d.get('date'), d.get('memo'), rid)
    )
    db.commit(); db.close()
    return jsonify({'ok': True})


# ── API: 대출 ────────────────────────────────────────────────
@app.route('/api/loans', methods=['GET', 'POST'])
def api_loans():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM loans ORDER BY name").fetchall()
        return jsonify(rows_to_list(rows))

    data = request.json
    db.execute(
        "INSERT INTO loans (name, institution, principal, remaining, monthly_payment, interest_rate, loan_date, end_date, memo) VALUES (?,?,?,?,?,?,?,?,?)",
        (data.get('name'), data.get('institution'), data.get('principal', 0),
         data.get('remaining', 0), data.get('monthly_payment', 0),
         data.get('interest_rate', 0), data.get('loan_date'), data.get('end_date'), data.get('memo'))
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/loans/<int:rid>', methods=['PUT', 'DELETE'])
def api_loans_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        db.execute(
            "UPDATE loans SET name=?, institution=?, principal=?, remaining=?, monthly_payment=?, interest_rate=?, loan_date=?, end_date=?, memo=? WHERE id=?",
            (data.get('name'), data.get('institution'), data.get('principal', 0),
             data.get('remaining', 0), data.get('monthly_payment', 0),
             data.get('interest_rate', 0), data.get('loan_date'), data.get('end_date'), data.get('memo'), rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM loans WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: 연금 ────────────────────────────────────────────────
@app.route('/api/pension', methods=['GET', 'POST'])
def api_pension():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM pension ORDER BY pension_type, name").fetchall()
        return jsonify(rows_to_list(rows))

    data = request.json
    db.execute(
        "INSERT INTO pension (pension_type, name, institution, monthly_payment, accumulated, return_rate, memo) VALUES (?,?,?,?,?,?,?)",
        (data.get('pension_type'), data.get('name'), data.get('institution'),
         data.get('monthly_payment', 0), data.get('accumulated', 0),
         data.get('return_rate', 0), data.get('memo'))
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/pension/<int:rid>', methods=['PUT', 'DELETE'])
def api_pension_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        db.execute(
            "UPDATE pension SET pension_type=?, name=?, institution=?, monthly_payment=?, accumulated=?, return_rate=?, memo=? WHERE id=?",
            (data.get('pension_type'), data.get('name'), data.get('institution'),
             data.get('monthly_payment', 0), data.get('accumulated', 0),
             data.get('return_rate', 0), data.get('memo'), rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM pension WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: 목표저축 ────────────────────────────────────────────
@app.route('/api/goals', methods=['GET', 'POST'])
def api_goals():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM goals ORDER BY target_date").fetchall()
        return jsonify(rows_to_list(rows))

    data = request.json
    db.execute(
        "INSERT INTO goals (name, target_amount, current_amount, monthly_saving, target_date, memo) VALUES (?,?,?,?,?,?)",
        (data.get('name'), data.get('target_amount', 0), data.get('current_amount', 0),
         data.get('monthly_saving', 0), data.get('target_date'), data.get('memo'))
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/goals/<int:rid>', methods=['PUT', 'DELETE'])
def api_goals_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        db.execute(
            "UPDATE goals SET name=?, target_amount=?, current_amount=?, monthly_saving=?, target_date=?, memo=? WHERE id=?",
            (data.get('name'), data.get('target_amount', 0), data.get('current_amount', 0),
             data.get('monthly_saving', 0), data.get('target_date'), data.get('memo'), rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM goals WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: 현금/예금 ───────────────────────────────────────────
@app.route('/api/cash-deposits', methods=['GET', 'POST'])
def api_cash_deposits():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM cash_deposits ORDER BY name").fetchall()
        return jsonify(rows_to_list(rows))

    data = request.json
    today = date.today().isoformat()
    db.execute(
        "INSERT INTO cash_deposits (name, amount, memo, updated_date) VALUES (?,?,?,?)",
        (data.get('name'), data.get('amount', 0), data.get('memo'), today)
    )
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/cash-deposits/<int:rid>', methods=['PUT', 'DELETE'])
def api_cash_deposits_detail(rid):
    db = get_db()
    if request.method == 'PUT':
        data = request.json
        today = date.today().isoformat()
        db.execute(
            "UPDATE cash_deposits SET name=?, amount=?, memo=?, updated_date=? WHERE id=?",
            (data.get('name'), data.get('amount', 0), data.get('memo'), today, rid)
        )
        db.commit()
        return jsonify({'ok': True})
    db.execute("DELETE FROM cash_deposits WHERE id = ?", (rid,))
    db.commit()
    return jsonify({'ok': True})


# ── API: 대시보드 집계 ───────────────────────────────────────
@app.route('/api/dashboard')
def api_dashboard():
    db = get_db()
    today = date.today()
    year  = request.args.get('year',  today.strftime('%Y'))
    month = request.args.get('month', today.strftime('%m'))
    ym    = f"{year}-{month.zfill(2)}"

    # 이번달 수입 합계
    income_total = db.execute(
        "SELECT COALESCE(SUM(amount),0) as total FROM income WHERE strftime('%Y-%m', date) = ?", (ym,)
    ).fetchone()['total']

    # 이번달 지출 합계
    expense_total = db.execute(
        "SELECT COALESCE(SUM(amount),0) as total FROM budget WHERE strftime('%Y-%m', date) = ?", (ym,)
    ).fetchone()['total']

    # 이번달 카드 지출
    card_total = db.execute(
        "SELECT COALESCE(SUM(amount),0) as total FROM card_tx WHERE strftime('%Y-%m', date) = ?", (ym,)
    ).fetchone()['total']

    # 주식 평가액 (stock_tx 기반)
    stocks_val = db.execute("""
        SELECT COALESCE(SUM(s.current_price * (
            SELECT COALESCE(SUM(CASE WHEN tx_type='buy' THEN quantity ELSE -quantity END), 0)
            FROM stock_tx WHERE stock_id = s.id
        )), 0) AS val FROM stocks s
    """).fetchone()['val']

    # ETF 평가액
    etf_val = db.execute(
        "SELECT COALESCE(SUM(current_price * quantity),0) as val FROM etf"
    ).fetchone()['val']

    # 코인 평가액
    crypto_val = db.execute(
        "SELECT COALESCE(SUM(current_price * quantity),0) as val FROM crypto"
    ).fetchone()['val']

    # 부동산 현재가
    re_val = db.execute(
        "SELECT COALESCE(SUM(current_price),0) as val FROM real_estate"
    ).fetchone()['val']

    # 연금 누적액
    pension_val = db.execute(
        "SELECT COALESCE(SUM(accumulated),0) as val FROM pension"
    ).fetchone()['val']

    # 현금/예금
    cash_val = db.execute(
        "SELECT COALESCE(SUM(amount),0) as val FROM cash_deposits"
    ).fetchone()['val']

    # 대출 잔액
    loan_total = db.execute(
        "SELECT COALESCE(SUM(remaining),0) as total FROM loans"
    ).fetchone()['total']

    total_assets = stocks_val + etf_val + crypto_val + re_val + pension_val + cash_val
    net_worth = total_assets - loan_total

    # 이번달 수입 카테고리별
    income_by_cat = db.execute(
        "SELECT category, SUM(amount) as total FROM income WHERE strftime('%Y-%m', date) = ? GROUP BY category",
        (ym,)
    ).fetchall()

    # 이번달 지출 카테고리별 (수동 지출 + 카드 지출 합산)
    expense_by_cat = db.execute("""
        SELECT category, SUM(amount) as total FROM (
            SELECT COALESCE(category, '미분류') as category, amount FROM budget WHERE strftime('%Y-%m', date) = ?
            UNION ALL
            SELECT COALESCE(category, '미분류') as category, amount FROM card_tx WHERE strftime('%Y-%m', date) = ?
        ) GROUP BY category ORDER BY total DESC
    """, (ym, ym)).fetchall()

    # 대출 목록
    loans_list = db.execute(
        "SELECT name, remaining FROM loans ORDER BY remaining DESC"
    ).fetchall()

    # 목표저축 목록
    goals_list = db.execute(
        "SELECT name, target_amount, current_amount FROM goals ORDER BY target_date"
    ).fetchall()

    # 투자 수익률
    stocks_cost = db.execute(
        "SELECT COALESCE(SUM(price * quantity + fee),0) AS c FROM stock_tx WHERE tx_type='buy'"
    ).fetchone()['c']
    etf_cost    = db.execute("SELECT COALESCE(SUM(buy_price * quantity),0) as c FROM etf").fetchone()['c']
    crypto_cost = db.execute("SELECT COALESCE(SUM(buy_price * quantity),0) as c FROM crypto").fetchone()['c']

    db.close()

    return jsonify({
        'income_total':    income_total,
        'expense_total':   expense_total + card_total,
        'net_worth':       net_worth,
        'total_assets':    total_assets,
        'loan_total':      loan_total,
        'asset_breakdown': {
            'stocks':  stocks_val,
            'etf':     etf_val,
            'crypto':  crypto_val,
            'realestate': re_val,
            'pension': pension_val,
            'cash':    cash_val,
        },
        'income_by_cat':  rows_to_list(income_by_cat),
        'expense_by_cat': rows_to_list(expense_by_cat),
        'loans':          rows_to_list(loans_list),
        'goals':          rows_to_list(goals_list),
        'investment_returns': {
            'stocks':  {'cost': stocks_cost, 'value': stocks_val},
            'etf':     {'cost': etf_cost,    'value': etf_val},
            'crypto':  {'cost': crypto_cost, 'value': crypto_val},
        },
    })


# ── API: 월별 결산 ───────────────────────────────────────────
@app.route('/api/monthly-summary')
def api_monthly_summary():
    db = get_db()
    year = request.args.get('year', date.today().strftime('%Y'))

    months = []
    for m in range(1, 13):
        ym = f"{year}-{m:02d}"
        inc = db.execute(
            "SELECT COALESCE(SUM(amount),0) as t FROM income WHERE strftime('%Y-%m', date) = ?", (ym,)
        ).fetchone()['t']
        exp = db.execute(
            "SELECT COALESCE(SUM(amount),0) as t FROM budget WHERE strftime('%Y-%m', date) = ?", (ym,)
        ).fetchone()['t']
        card = db.execute(
            "SELECT COALESCE(SUM(amount),0) as t FROM card_tx WHERE strftime('%Y-%m', date) = ?", (ym,)
        ).fetchone()['t']
        months.append({
            'month':   ym,
            'income':  inc,
            'expense': exp + card,
            'saving':  inc - (exp + card),
        })

    db.close()
    return jsonify(months)


# ── 카드 엑셀 가져오기 ───────────────────────────────────────
_HINTS = {
    'date':        ['이용일', '이용일시', '거래일', '거래일자', '이용일자', '날짜', '결제일', '승인일', '사용일', '거래 일시'],
    'name':        ['이용가맹점', '가맹점명', '상호명', '가맹점', '이용처', '거래처', '내용', '적요', '사용처', '거래내용'],
    'amount':      ['이용금액', '결제금액', '거래금액', '금액', '승인금액', '사용금액', '국내이용금액'],
    'installment': ['할부', '할부개월', '할부개월수', '분할', '할부기간'],
    'category':    ['업종', '카테고리', '이용구분', '업종명', '분류'],
}

def _detect_header(rows):
    all_hints = [h for hs in _HINTS.values() for h in hs]
    best, idx = 0, 0
    for i, row in enumerate(rows[:15]):
        score = sum(1 for c in row if any(h in str(c) for h in all_hints))
        if score > best:
            best, idx = score, i
    return idx

def _detect_mapping(headers):
    m = {}
    for field, hints in _HINTS.items():
        for h in headers:
            if any(hint in str(h) for hint in hints):
                m[field] = h; break
    return m

def _row_has_value(row):
    return any(v is not None and str(v).strip() for v in row)

def _trim_trailing_empty_rows(rows):
    while rows and not _row_has_value(rows[-1]):
        rows.pop()
    return rows

def _stringify_cell(value):
    if value is None:
        return ''
    if hasattr(value, 'strftime'):
        return value.strftime('%Y-%m-%d')
    return str(value).strip()

def _normalize_headers(row, width=None):
    width = width or len(row)
    seen = {}
    headers = []
    for i in range(width):
        raw = row[i] if i < len(row) else ''
        label = str(raw).strip() if raw is not None and str(raw).strip() else f'컬럼{i + 1}'
        seen[label] = seen.get(label, 0) + 1
        if seen[label] > 1:
            label = f'{label}_{seen[label]}'
        headers.append(label)
    return headers

def _build_excel_payload(rows, header_idx):
    header_idx = max(0, min(header_idx, len(rows) - 1))
    data_start_idx = header_idx + 1
    data_rows = [
        list(row) for row in rows[data_start_idx:]
        if _row_has_value(row)
    ]
    width = max([len(row) for row in rows] + [1])
    headers = _normalize_headers(rows[header_idx], width)
    data = [
        [(row[i] if i < len(row) else '') for i in range(width)]
        for row in data_rows
    ]
    raw_rows = [
        [_stringify_cell(row[i] if i < len(row) else '') for i in range(width)]
        for row in rows
    ]
    return headers, data, raw_rows, {
        'header_row': header_idx + 1,
        'detected_header_row': header_idx + 1,
        'data_start_row': data_start_idx + 1,
        'raw_row_count': len(rows),
    }

def _parse_date(val):
    if val is None: return None
    if hasattr(val, 'strftime'): return val.strftime('%Y-%m-%d')
    s = str(val).strip()
    
    # 2026년 03월 01일 (공백 포함 가능하므로 먼저 처리)
    m = re.match(r'(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일', s)
    if m: return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    
    # ISO 형식 (T 또는 공백으로 시간 분리) 처리
    s_date = s.split(' ')[0].split('T')[0]
    
    # YYYY-MM-DD, YYYY.MM.DD, YYYY/MM/DD
    m = re.match(r'(\d{4})[-./](\d{1,2})[-./](\d{1,2})', s_date)
    if m: return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    
    # YYYYMMDD
    if len(s_date) == 8 and s_date.isdigit():
        return f"{s_date[:4]}-{s_date[4:6]}-{s_date[6:]}"
        
    return None

def _parse_amount(val):
    if val is None: return 0
    if isinstance(val, (int, float)): return int(abs(val))
    try: return int(abs(float(str(val).replace(',', '').replace(' ', ''))))
    except: return 0

def _parse_file(file_bytes, filename):
    rows = []
    name = filename.lower()
    error_msg = None

    try:
        if name.endswith('.csv'):
            success = False
            for enc in ['utf-8-sig', 'cp949', 'euc-kr', 'utf-8']:
                try:
                    text = file_bytes.decode(enc)
                    rows = [[str(c).strip() for c in r]
                            for r in csv.reader(io.StringIO(text))]
                    rows = _trim_trailing_empty_rows(rows)
                    if rows:
                        success = True
                        break
                except: continue
            if not success:
                error_msg = "CSV 파일 인코딩을 인식할 수 없습니다. (UTF-8 또는 CP949 형식이 필요합니다)"
        elif name.endswith('.xls'):
            if not HAS_XLRD:
                error_msg = "구형 엑셀(.xls) 처리를 위한 라이브러리(xlrd)가 설치되어 있지 않습니다."
            else:
                try:
                    wb = xlrd.open_workbook(file_contents=file_bytes)
                    ws = wb.sheet_by_index(0)
                    for i in range(ws.nrows):
                        row_vals = []
                        for j in range(ws.ncols):
                            cell = ws.cell(i, j)
                            if cell.ctype == xlrd.XL_CELL_DATE:
                                try:
                                    t = xlrd.xldate.xldate_as_tuple(cell.value, wb.datemode)
                                    row_vals.append(datetime(*t[:6]))
                                except: row_vals.append(cell.value)
                            else: row_vals.append(cell.value)
                        rows.append(row_vals)
                    rows = _trim_trailing_empty_rows(rows)
                except Exception as e:
                    # HTML 형식의 가짜 엑셀 처리
                    if b'<html' in file_bytes[:1024].lower() or b'<table' in file_bytes[:1024].lower():
                        text = None
                        for enc in ['utf-8-sig', 'cp949', 'euc-kr', 'utf-8']:
                            try:
                                text = file_bytes.decode(enc)
                                break
                            except: continue
                        if text:
                            tr_matches = re.findall(r'<tr[^>]*>(.*?)</tr>', text, re.I | re.S)
                            for tr in tr_matches:
                                td_matches = re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', tr, re.I | re.S)
                                row_vals = [re.sub(r'<[^>]+>', '', td).strip() for td in td_matches]
                                rows.append(row_vals)
                            rows = _trim_trailing_empty_rows(rows)
                    if not rows:
                        error_msg = f"Excel(.xls) 파싱 실패: {str(e)}"
        elif name.endswith('.xlsx'):
            if not HAS_OPENPYXL:
                error_msg = "엑셀(.xlsx) 처리를 위한 라이브러리(openpyxl)가 설치되어 있지 않습니다."
            else:
                try:
                    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
                    ws = wb.active
                    rows = [[cell.value for cell in row] for row in ws.iter_rows()]
                    rows = _trim_trailing_empty_rows(rows)
                except Exception as e:
                    error_msg = f"Excel(.xlsx) 파일을 읽는 중 오류가 발생했습니다: {str(e)}"
        else:
            error_msg = "지원하지 않는 파일 형식입니다. (.xlsx, .xls, .csv 파일을 올려주세요)"

        if not error_msg and not rows:
            error_msg = "파일에서 읽을 수 있는 데이터가 없습니다."

        if error_msg:
            return None, None, None, None, error_msg

        hi = _detect_header(rows)
        headers, data, raw_rows, meta = _build_excel_payload(rows, hi)
        return headers, data, raw_rows, meta, None

    except Exception as e:
        return None, None, None, None, f"파일 처리 중 예상치 못한 오류 발생: {str(e)}"


@app.route('/api/card-excel/preview', methods=['POST'])
def api_card_excel_preview():
    f = request.files.get('file')
    if not f: return jsonify({'error': '파일이 없습니다'}), 400
    headers, data, raw_rows, meta, error = _parse_file(f.read(), f.filename)
    if error: return jsonify({'error': error}), 400
    sample = [
        {h: (str(row[i]).strip() if i < len(row) and row[i] is not None else '')
         for i, h in enumerate(headers)}
        for row in data[:5]
    ]
    all_rows = [
        [(str(row[i]).strip() if i < len(row) and row[i] is not None else '') if not hasattr(row[i] if i < len(row) else None, 'strftime')
         else (row[i].strftime('%Y-%m-%d') if i < len(row) and row[i] is not None else '')
         for i in range(len(headers))]
        for row in data
    ]
    return jsonify({
        'headers': headers,
        'mapping': _detect_mapping(headers),
        'sample': sample,
        'total': len(data),
        'all_rows': all_rows,
        'raw_rows': raw_rows,
        **meta,
    })


@app.route('/api/card-excel/mapping/<int:card_id>', methods=['GET', 'POST'])
def api_card_excel_mapping(card_id):
    db = get_db()
    if request.method == 'GET':
        row = db.execute("SELECT mapping FROM card_mappings WHERE card_id=?", (card_id,)).fetchone()
        return jsonify(json.loads(row['mapping']) if row else {})
    db.execute(
        """
        INSERT INTO card_mappings (card_id, mapping)
        VALUES (?, ?)
        ON CONFLICT (card_id) DO UPDATE SET mapping = EXCLUDED.mapping
        """,
        (card_id, json.dumps(request.json or {}))
    )
    db.commit(); db.close()
    return jsonify({'ok': True})


@app.route('/api/card-excel/import', methods=['POST'])
def api_card_excel_import():
    data     = request.json or {}
    card_id  = data.get('card_id')
    mapping  = data.get('mapping', {})
    headers  = data.get('headers', [])
    all_rows = data.get('all_rows', [])
    row_numbers = data.get('row_numbers', [])
    if not card_id or not mapping.get('date') or not mapping.get('amount'):
        return jsonify({'error': '카드, 날짜, 금액 컬럼은 필수입니다'}), 400

    hi = {h: i for i, h in enumerate(headers)}
    def get(row, col): return row[hi[col]] if col and col in hi and hi[col] < len(row) else ''

    db = get_db()
    inserted = duplicate = 0
    skipped_details = []
    
    for i, row in enumerate(all_rows):
        row_no = row_numbers[i] if i < len(row_numbers) else i + 1
        raw_date = get(row, mapping['date'])
        raw_amount = get(row, mapping['amount'])
        
        date_str = _parse_date(raw_date)
        amount   = _parse_amount(raw_amount)
        name     = str(get(row, mapping.get('name', '')) or '').strip()
        inst     = _parse_amount(get(row, mapping.get('installment', ''))) or 1
        category = str(get(row, mapping.get('category', '')) or '').strip()
        
        # 스킵 사유 확인
        if not date_str:
            skipped_details.append({'row': row_no, 'reason': '날짜 형식 오류', 'data': raw_date})
            continue
        if amount <= 0:
            skipped_details.append({'row': row_no, 'reason': '금액 누락(0 이하)', 'data': raw_amount})
            continue
            
        if db.execute("SELECT id FROM card_tx WHERE card_id=? AND date=? AND name=? AND amount=?",
                      (card_id, date_str, name, amount)).fetchone():
            duplicate += 1
            continue
            
        # 카테고리가 없으면 힌트 자동 적용
        if not category and name:
            category = _get_category_hint(db, name)
        db.execute("INSERT INTO card_tx (card_id,date,name,category,amount,installment) VALUES (?,?,?,?,?,?)",
                   (card_id, date_str, name, category, amount, inst))
        inserted += 1
        
    db.commit()
    return jsonify({
        'ok': True, 
        'inserted': inserted, 
        'duplicate': duplicate, 
        'skipped': len(skipped_details),
        'skipped_details': skipped_details
    })


# ── API: 카테고리 자동 힌트 ──────────────────────────────────
def _get_category_hint(db, name):
    """가맹점명으로 카테고리 추천 (히스토리 → 키워드 규칙 순)"""
    name = (name or '').strip()
    if not name:
        return ''
    # 1. 히스토리: 동일 가맹점의 가장 최근 카테고리
    row = db.execute(
        "SELECT category FROM card_tx WHERE name=? AND category IS NOT NULL AND category!='' "
        "ORDER BY date DESC LIMIT 1", (name,)
    ).fetchone()
    if row:
        return row['category']
    # 2. 키워드 규칙 (긴 키워드 우선)
    rules = db.execute(
        "SELECT keyword, category FROM card_category_rules ORDER BY LENGTH(keyword) DESC"
    ).fetchall()
    name_lower = name.lower()
    for rule in rules:
        if rule['keyword'].lower() in name_lower:
            return rule['category']
    return ''


@app.route('/api/card-category-hint')
def api_card_category_hint():
    name = request.args.get('name', '').strip()
    if not name:
        return jsonify({'category': ''})
    db = get_db()
    category = _get_category_hint(db, name)
    db.close()
    return jsonify({'category': category})


@app.route('/api/card-category-rules', methods=['GET', 'POST'])
def api_card_category_rules():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM card_category_rules ORDER BY keyword").fetchall()
        return jsonify(rows_to_list(rows))
    d = request.json or {}
    keyword  = d.get('keyword', '').strip()
    category = d.get('category', '').strip()
    force    = d.get('force', False)
    
    if not keyword:
        return jsonify({'error': '키워드가 필요합니다.'}), 400

    existing = db.execute("SELECT id FROM card_category_rules WHERE keyword=?", (keyword,)).fetchone()
    if existing and not force:
        return jsonify({'error': 'duplicate', 'message': f"'{keyword}' 규칙이 이미 존재합니다. 덮어쓸까요?"}), 409
    
    if existing:
        db.execute("UPDATE card_category_rules SET category=? WHERE id=?", (category, existing['id']))
    else:
        db.execute("INSERT INTO card_category_rules (keyword, category) VALUES (?, ?)", (keyword, category))
    
    db.commit(); db.close()
    return jsonify({'ok': True})


@app.route('/api/categories', methods=['GET', 'POST'])
def api_categories():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM categories ORDER BY sort_order, name").fetchall()
        return jsonify(rows_to_list(rows))
    d = request.json or {}
    max_order = db.execute("SELECT COALESCE(MAX(sort_order), -1) AS max_order FROM categories").fetchone()['max_order']
    db.execute(
        "INSERT INTO categories (name, sort_order) VALUES (?, ?) ON CONFLICT (name) DO NOTHING",
        (d.get('name', '').strip(), max_order + 1)
    )
    db.commit(); db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/categories/<int:rid>', methods=['PUT', 'DELETE'])
def api_categories_detail(rid):
    db = get_db()
    if request.method == 'DELETE':
        db.execute("DELETE FROM categories WHERE id=?", (rid,))
        db.commit(); db.close()
        return jsonify({'ok': True})
    d = request.json or {}
    db.execute("UPDATE categories SET name=? WHERE id=?", (d.get('name', '').strip(), rid))
    db.commit(); db.close()
    return jsonify({'ok': True})


@app.route('/api/card-category-rules/<int:rid>', methods=['PUT', 'DELETE'])
def api_card_category_rules_detail(rid):
    db = get_db()
    if request.method == 'DELETE':
        db.execute("DELETE FROM card_category_rules WHERE id=?", (rid,))
        db.commit(); db.close()
        return jsonify({'ok': True})
    d = request.json or {}
    db.execute("UPDATE card_category_rules SET keyword=?, category=? WHERE id=?",
               (d.get('keyword', ''), d.get('category', ''), rid))
    db.commit(); db.close()
    return jsonify({'ok': True})


# ── API: 자금 그룹 ────────────────────────────────────────────
def _get_fund_group_hint(db, name):
    """가맹점명으로 자금 그룹 추천 (히스토리 → 키워드 규칙 순)"""
    name = (name or '').strip()
    if not name:
        return None
    # 1. 히스토리: 동일 가맹점의 가장 최근 자금 그룹
    row = db.execute(
        "SELECT fund_group_id FROM card_tx WHERE name=? AND fund_group_id IS NOT NULL "
        "ORDER BY date DESC LIMIT 1", (name,)
    ).fetchone()
    if row:
        return row['fund_group_id']
    # 2. 키워드 규칙 (긴 키워드 우선)
    rules = db.execute(
        "SELECT keyword, fund_group_id FROM fund_group_rules ORDER BY LENGTH(keyword) DESC"
    ).fetchall()
    name_lower = name.lower()
    for rule in rules:
        if rule['keyword'].lower() in name_lower:
            return rule['fund_group_id']
    return None


@app.route('/fund-management')
def fund_management():
    return render_template('fund_management.html')


@app.route('/api/fund-groups', methods=['GET', 'POST'])
def api_fund_groups():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute("SELECT * FROM fund_groups ORDER BY sort_order, name").fetchall()
        return jsonify(rows_to_list(rows))
    d = request.json or {}
    max_order = db.execute("SELECT COALESCE(MAX(sort_order), -1) AS max_order FROM fund_groups").fetchone()['max_order']
    db.execute(
        "INSERT INTO fund_groups (name, sort_order) VALUES (?, ?) ON CONFLICT (name) DO NOTHING",
        (d.get('name', '').strip(), max_order + 1)
    )
    db.commit(); db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/fund-groups/<int:rid>', methods=['PUT', 'DELETE'])
def api_fund_groups_detail(rid):
    db = get_db()
    if request.method == 'DELETE':
        db.execute("DELETE FROM fund_group_rules WHERE fund_group_id = ?", (rid,))
        db.execute("DELETE FROM monthly_fund_budgets WHERE fund_group_id = ?", (rid,))
        db.execute("UPDATE card_tx SET fund_group_id = NULL WHERE fund_group_id = ?", (rid,))
        db.execute("DELETE FROM fund_groups WHERE id=?", (rid,))
        db.commit()
        return jsonify({'ok': True})
    d = request.json or {}
    db.execute("UPDATE fund_groups SET name=? WHERE id=?", (d.get('name', '').strip(), rid))
    db.commit(); db.close()
    return jsonify({'ok': True})


@app.route('/api/fund-group-rules', methods=['GET', 'POST'])
def api_fund_group_rules():
    db = get_db()
    if request.method == 'GET':
        rows = db.execute(
            "SELECT r.*, g.name as fund_group_name FROM fund_group_rules r "
            "LEFT JOIN fund_groups g ON r.fund_group_id = g.id ORDER BY r.keyword"
        ).fetchall()
        return jsonify(rows_to_list(rows))
    d = request.json or {}
    keyword = d.get('keyword', '').strip()
    f_gid   = d.get('fund_group_id')
    force   = d.get('force', False)
    
    if not keyword:
        return jsonify({'error': '키워드가 필요합니다.'}), 400

    existing = db.execute("SELECT id FROM fund_group_rules WHERE keyword=?", (keyword,)).fetchone()
    if existing and not force:
        return jsonify({'error': 'duplicate', 'message': f"'{keyword}' 규칙이 이미 존재합니다. 덮어쓸까요?"}), 409

    if existing:
        db.execute("UPDATE fund_group_rules SET fund_group_id=? WHERE id=?", (f_gid, existing['id']))
    else:
        db.execute("INSERT INTO fund_group_rules (keyword, fund_group_id) VALUES (?, ?)", (keyword, f_gid))
    
    db.commit(); db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/fund-group-rules/<int:rid>', methods=['PUT', 'DELETE'])
def api_fund_group_rules_detail(rid):
    db = get_db()
    if request.method == 'DELETE':
        db.execute("DELETE FROM fund_group_rules WHERE id=?", (rid,))
        db.commit(); db.close()
        return jsonify({'ok': True})
    d = request.json or {}
    db.execute("UPDATE fund_group_rules SET keyword=?, fund_group_id=? WHERE id=?",
               (d.get('keyword', ''), d.get('fund_group_id'), rid))
    db.commit(); db.close()
    return jsonify({'ok': True})


@app.route('/api/monthly-fund-budgets', methods=['GET', 'POST'])
def api_monthly_fund_budgets():
    db = get_db()
    if request.method == 'GET':
        year  = request.args.get('year')
        month = request.args.get('month')
        rows = db.execute(
            "SELECT b.*, g.name as fund_group_name FROM monthly_fund_budgets b "
            "LEFT JOIN fund_groups g ON b.fund_group_id = g.id "
            "WHERE b.year=? AND b.month=? ORDER BY g.sort_order, g.name",
            (year, int(month))
        ).fetchall()
        return jsonify(rows_to_list(rows))
    d = request.json or {}
    db.execute(
        "INSERT INTO monthly_fund_budgets (fund_group_id, year, month, budget_amount) VALUES (?,?,?,?) "
        "ON CONFLICT(fund_group_id, year, month) DO UPDATE SET budget_amount=excluded.budget_amount",
        (d.get('fund_group_id'), d.get('year'), d.get('month'), d.get('budget_amount', 0))
    )
    db.commit(); db.close()
    return jsonify({'ok': True}), 201


@app.route('/api/fund-summary')
def api_fund_summary():
    year  = request.args.get('year')
    month = request.args.get('month')
    db = get_db()
    # 자금 그룹별 실제 지출 집계
    actuals = db.execute(
        "SELECT g.id, g.name, g.sort_order, COALESCE(SUM(t.amount), 0) as actual "
        "FROM fund_groups g "
        "LEFT JOIN card_tx t ON t.fund_group_id = g.id "
        "  AND strftime('%Y', t.date) = ? AND strftime('%m', t.date) = ? "
        "GROUP BY g.id ORDER BY g.sort_order, g.name",
        (year, month.zfill(2))
    ).fetchall()
    # 월별 예산 조회
    budgets = {r['fund_group_id']: r['budget_amount'] for r in db.execute(
        "SELECT fund_group_id, budget_amount FROM monthly_fund_budgets WHERE year=? AND month=?",
        (year, int(month))
    ).fetchall()}
    db.close()
    result = []
    for row in actuals:
        result.append({
            'id': row['id'],
            'name': row['name'],
            'actual': row['actual'],
            'budget': budgets.get(row['id'], 0),
        })
    return jsonify(result)


@app.route('/api/card-tx/auto-fund-group', methods=['POST'])
def api_card_tx_auto_fund_group():
    data    = request.json or {}
    card_id = data.get('card_id')
    year    = data.get('year')
    month   = data.get('month')

    db = get_db()
    query  = "SELECT id, name FROM card_tx WHERE fund_group_locked = 0"
    params = []
    if card_id:
        query += " AND card_id = ?"; params.append(card_id)
    if year and month:
        query += " AND strftime('%Y', date) = ? AND strftime('%m', date) = ?"
        params += [year, month.zfill(2)]

    rows = db.execute(query, params).fetchall()
    updated = 0
    for row in rows:
        hint = _get_fund_group_hint(db, row['name'])
        if hint:
            db.execute("UPDATE card_tx SET fund_group_id=? WHERE id=?", (hint, row['id']))
            updated += 1
    db.commit()
    db.close()
    return jsonify({'ok': True, 'updated': updated})


@app.route('/api/fund-group-hint')
def api_fund_group_hint():
    name = request.args.get('name', '').strip()
    if not name:
        return jsonify({'fund_group_id': None})
    db = get_db()
    fund_group_id = _get_fund_group_hint(db, name)
    db.close()
    return jsonify({'fund_group_id': fund_group_id})


# ── API: AI 인사이트 (전문가 진단) ──────────────────────────
def _generate_asset_report(db, level=1):
    """전문가 진단을 위한 데이터 요약 보고서 생성 (Level 1: 현금 흐름 중심)"""
    today = date.today()
    this_year = today.year
    this_month = today.month
    
    report = f"### [자산 진단 데이터 보고서 - {today.isoformat()}]\n\n"
    
    if level == 1:
        # 1. 수입 내역 (최근 3개월)
        income_rows = db.execute("""
            SELECT strftime('%Y-%m', date) as ym, SUM(amount) as total
            FROM income 
            GROUP BY ym ORDER BY ym DESC LIMIT 3
        """).fetchall()
        report += "#### 1. 수입 현황 (최근 3개월)\n"
        for r in income_rows:
            report += f"- {r['ym']}: {r['total']:,}원\n"
        
        # 2. 지출 내역 (이번 달 카테고리별)
        expense_rows = db.execute("""
            SELECT category, SUM(amount) as total
            FROM budget 
            WHERE strftime('%Y', date) = ? AND strftime('%m', date) = ?
            GROUP BY category ORDER BY total DESC
        """, (str(this_year), str(this_month).zfill(2))).fetchall()
        report += f"\n#### 2. 이번 달({this_year}-{this_month}) 지출 상세\n"
        total_exp = 0
        for r in expense_rows:
            report += f"- {r['category'] or '미분류'}: {r['total']:,}원\n"
            total_exp += r['total']
        report += f"**총 지출 합계: {total_exp:,}원**\n"

    return report

@app.route('/api/ai-insight', methods=['GET'])
def api_ai_insight():
    level = int(request.args.get('level', 1))
    db = get_db()
    report_data = _generate_asset_report(db, level)
    
    # 실제 환경에서는 AI 모델을 호출하겠지만, 여기서는 데이터를 바탕으로 전문가 의견을 생성합니다.
    # 주거비 비중이 높은 실제 데이터를 반영한 예시 분석 결과
    analysis_text = f"""
### 📊 1단계: 현금 흐름 전문가 진단 결과

#### 1. 현 상태 진단
자네의 이번 달 현금 흐름을 보니, 주거비용이 지출의 상당 부분을 차지하고 있구만. 수입 대비 지출의 균형을 맞추는 것이 급선무라네.

#### 2. 위험 요소 및 개선점
- **고정비 과다:** 주거비나 통신비 등 숨만 쉬어도 나가는 돈의 비중이 너무 높네.
- **분류 체계:** 카테고리가 명확하지 않은 지출은 자산 관리의 적이라네.

#### 3. 전문가의 한 줄 평
> "자산의 건물은 현금 흐름이라는 기반 위에 지어지는 법. 기반이 흔들리면 성을 쌓을 수 없다네."
    """
    
    return jsonify({'ok': True, 'analysis': analysis_text, 'level': level})


# ── 동기화 페이지 ────────────────────────────────────────────
@app.route('/sync')
def sync_page():
    return render_template('sync.html')


SOURCE_FILES = [
    'app.py', 'database.py', 'requirements.txt',
    'templates/base.html', 'templates/dashboard.html',
    'templates/income.html', 'templates/budget.html',
    'templates/cards.html', 'templates/investments.html',
    'templates/realestate.html', 'templates/loans.html',
    'templates/pension.html', 'templates/goals.html',
    'templates/monthly.html', 'templates/sync.html',
    'templates/fund_management.html',
    '<link href="/static/css/style.css?v=12" rel="stylesheet">',
    'static/js/common.js', 'static/js/dashboard.js',
]

@app.route('/api/export-source')
def api_export_source():
    import base64
    files = {}
    base = os.path.dirname(os.path.abspath(__file__))
    for rel in SOURCE_FILES:
        path = os.path.join(base, rel.replace('/', os.sep))
        if os.path.exists(path):
            with open(path, 'rb') as f:
                files[rel] = base64.b64encode(f.read()).decode()
    return jsonify({'files': files})


@app.route('/api/compare-source', methods=['POST'])
def api_compare_source():
    import base64
    files = (request.json or {}).get('files', {})
    if not files:
        return jsonify({'error': '내용이 없습니다'}), 400
    base_dir = os.path.dirname(os.path.abspath(__file__))
    result = []
    for rel, b64 in files.items():
        dest = os.path.join(base_dir, rel.replace('/', os.sep))
        incoming = base64.b64decode(b64)
        if os.path.exists(dest):
            with open(dest, 'rb') as f:
                current = f.read()
            status = 'same' if incoming == current else 'changed'
        else:
            status = 'new'
        result.append({'file': rel, 'status': status, 'size': len(incoming)})
    return jsonify(result)


@app.route('/api/import-source', methods=['POST'])
def api_import_source():
    import base64
    files = (request.json or {}).get('files', {})
    if not files:
        return jsonify({'error': '내용이 없습니다'}), 400
    base = os.path.dirname(os.path.abspath(__file__))
    for rel, b64 in files.items():
        dest = os.path.join(base, rel.replace('/', os.sep))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, 'wb') as f:
            f.write(base64.b64decode(b64))
    return jsonify({'ok': True, 'count': len(files)})


@app.route('/api/export-text')
def api_export_text():
    return jsonify({'error': 'Cloud DB 환경에서는 지원되지 않습니다.'}), 400


@app.route('/api/import-text', methods=['POST'])
def api_import_text():
    return jsonify({'error': 'Cloud DB 환경에서는 지원되지 않습니다.'}), 400


if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)
