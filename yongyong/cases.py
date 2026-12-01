#!/usr/bin/env python3
"""제휴 상담(메일 접수·현금 결제) 고객 관리. 데이터: data/cases.json, 제휴 코드·수수료율: data/affiliate.json
흐름: 접수 → 안내발송 → 계약대기 → 입금대기 → 입금완료 → 착수 → 해결 (또는 착수 6개월 뒤 미해결이면 결제액 30% 환불)
6개월은 '착수일'(입금 + 필요 자료를 다 받은 날)부터. 고객 귀책(자료 미제출·연락두절·임의 진행 등)이면 환불 제외.
금액: amount = 공급가액(부가세 별도). 입금액 = 공급가액 + 부가세 10%. 30% 환불은 입금액(부가세 포함) 기준, 수수료는 공급가액 기준.
  python3 cases.py list [상태]                       고객 목록 (상태: 진행 = 해결·종료 빼고 전부)
  python3 cases.py show 번호                         한 고객 자세히
  python3 cases.py new 이름 이메일 [코드]            새 고객 (메일 분석은 용용이가 자동으로)
  python3 cases.py set 번호 항목 값                  고치기 (항목: name company biz_no email phone platform account issue code amount(공급가) status note receipt(세금계산서/현금영수증 발행))
  python3 cases.py paid 번호 입금액 [YYYY-MM-DD]     입금 확인 (부가세 포함해서 받은 금액)
  python3 cases.py start 번호 [YYYY-MM-DD]           착수 (6개월 보장 시작)
  python3 cases.py resolve 번호 [YYYY-MM-DD]         해결 (계정 정상화)
  python3 cases.py refund 번호 [고객귀책사유]         6개월 미해결 → 30% 환불 대상으로 (사유를 쓰면 환불 제외로 기록)
  python3 cases.py due                               보장 기간이 30일 안 남았거나 지난 미해결 고객
  python3 cases.py rate 코드 수수료율% [제휴사이름]    제휴 코드 수수료율 (아직 미정이면 안 써도 됨)
  python3 cases.py report [YYYY-MM]                  코드별 정산표 엑셀 (다운로드 폴더)"""
import calendar
import datetime as dt
import json
import os
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "cases.json"
AFFILIATE = HERE / "data" / "affiliate.json"
GUARANTEE_MONTHS = 6
REFUND_RATE = 0.30
VAT_RATE = 0.10


def vat(supply):
    return round(supply * VAT_RATE)


def total(c):
    """받을(받은) 돈 = 공급가액 + 부가세."""
    return c.get("amount", 0) + vat(c.get("amount", 0))
STATUSES = ["접수", "안내발송", "계약대기", "입금대기", "입금완료", "착수", "해결", "환불대상", "환불완료", "종료"]
FIELDS = ["name", "company", "biz_no", "email", "phone", "platform", "account", "issue", "code", "amount", "status", "note", "receipt", "draft"]
_lock = threading.Lock()


def _load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return json.loads(json.dumps(default))


def _save(path, data):
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)  # 반쯤 쓴 파일을 다른 쪽이 읽지 않게


def load():
    return _load(DATA, {"next": 1, "cases": {}})


def affiliates():
    return _load(AFFILIATE, {"codes": {}})


def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def today():
    return dt.date.today()


def new(name, email="", code="", **extra):
    with _lock:
        data = load()
        cid = f"C{today():%y%m}-{data['next']:03d}"
        data["next"] += 1
        case = {f: "" for f in FIELDS} | {"name": name, "email": email, "code": code.upper(), "status": "접수",
                                          "created": today().isoformat(), "amount": 0, "log": []}
        case.update({k: v for k, v in extra.items() if k in FIELDS and v})
        case["log"].append(f"{today()} 접수")
        data["cases"][cid] = case
        _save(DATA, data)
        return cid


def find(key):
    """번호, 이름, 회사명, 이메일 일부로 찾기 (하나일 때만)."""
    cases = load()["cases"]
    if key in cases:
        return key
    hits = [cid for cid, c in cases.items() if key and any(key.lower() in str(c.get(f, "")).lower()
                                                            for f in ("name", "company", "email", "account"))]
    return hits[0] if len(hits) == 1 else None


def update(cid, log=None, **fields):
    with _lock:
        data = load()
        c = data["cases"][cid]
        for k, v in fields.items():
            c[k] = int(str(v).replace(",", "").replace("원", "")) if k == "amount" else v
        if log:
            c["log"].append(f"{today()} {log}")
        _save(DATA, data)
        return c


def deadline(c):
    return add_months(dt.date.fromisoformat(c["started"]), GUARANTEE_MONTHS) if c.get("started") else None


def commission(c):
    """제휴 수수료 (수수료율 미정이면 None). 30% 환불되면 수수료도 그만큼 줄어듦."""
    info = affiliates()["codes"].get(c.get("code", ""), {})
    rate = info.get("rate")
    if not c.get("code") or rate is None or not c.get("paid_at"):
        return None
    supply = c.get("amount", 0) * ((1 - REFUND_RATE) if c.get("status") == "환불완료" else 1)  # 수수료는 공급가액 기준
    return round(supply * rate / 100)


def describe(cid):
    c = load()["cases"][cid]
    lines = [f"[{cid}] {c['name']}" + (f" ({c['company']})" if c.get("company") else "") + f" — {c['status']}",
             f"연락처: {c.get('email') or '-'} / {c.get('phone') or '-'}",
             f"건: {c.get('platform') or '-'} {c.get('account') or ''} {('· ' + c['issue']) if c.get('issue') else ''}".rstrip(),
             f"제휴 코드: {c.get('code') or '없음'}"]
    if c.get("amount"):
        lines.append(f"금액: 공급가 {c['amount']:,}원 + 부가세 {vat(c['amount']):,}원 = 입금액 {total(c):,}원"
                     + (f" (입금 {c['paid_at']}, 증빙: {c.get('receipt') or '발행 전'})" if c.get("paid_at") else " (입금 전)"))
    if c.get("started"):
        d = deadline(c)
        left = (d - today()).days
        lines.append(f"착수 {c['started']} → 6개월 보장 {d}까지" +
                     ("" if c["status"] in ("해결", "환불완료", "종료") else (f" ({left}일 남음)" if left >= 0 else f" ({-left}일 지남)")))
    if c["status"] in ("환불대상", "환불완료"):
        lines.append(f"30% 환불: {c.get('refund_amount', 0):,}원" + (" (지급 완료)" if c["status"] == "환불완료" else " (지급 예정)"))
    if c.get("no_refund_reason"):
        lines.append(f"환불 제외 사유(고객 귀책): {c['no_refund_reason']}")
    fee = commission(c)
    if c.get("code"):
        lines.append("제휴 수수료: " + (f"{fee:,}원" if fee is not None else "수수료율 미정"))
    if c.get("note"):
        lines.append(f"메모: {c['note']}")
    return "\n".join(lines)


def listing(status=""):
    cases = load()["cases"]
    rows = [(cid, c) for cid, c in cases.items()
            if not status or c["status"] == status or (status == "진행" and c["status"] not in ("해결", "환불완료", "종료"))]
    if not rows:
        return "해당하는 고객이 없어요."
    out = []
    for cid, c in sorted(rows, key=lambda x: x[0]):
        extra = ""
        if c.get("started") and c["status"] == "착수":
            extra = f" · 보장 {(deadline(c) - today()).days}일 남음"
        out.append(f"{cid} {c['name']}{'(' + c['company'] + ')' if c.get('company') else ''} — {c['status']}"
                   f"{' · ' + format(c['amount'], ',') + '원' if c.get('amount') else ''}{' · ' + c['code'] if c.get('code') else ''}{extra}")
    return "\n".join(out)


def due(days=30):
    """보장 기간이 days 일 안 남았거나 지난 미해결 고객."""
    out = []
    for cid, c in load()["cases"].items():
        if c["status"] == "착수" and c.get("started"):
            left = (deadline(c) - today()).days
            if left <= days:
                out.append((left, cid, c))
    return sorted(out)


def report(month=None):
    """월별 코드별 정산표 엑셀 → 다운로드 폴더."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    month = month or f"{today():%Y-%m}"
    cases = load()["cases"]
    codes = affiliates()["codes"]
    wb = Workbook()
    ws = wb.active
    ws.title = f"{month} 정산"
    ws.append(["번호", "고객", "회사", "제휴 코드", "제휴사", "입금일", "공급가", "상태", "30% 환불", "수수료율(%)", "수수료(공급가 기준)"])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    totals = {}
    for cid, c in sorted(cases.items()):
        if not str(c.get("paid_at", "")).startswith(month) and not str(c.get("refunded_at", "")).startswith(month):
            continue
        info = codes.get(c.get("code", ""), {})
        fee = commission(c)
        ws.append([cid, c["name"], c.get("company", ""), c.get("code", ""), info.get("partner", ""), c.get("paid_at", ""),
                   c.get("amount", 0), c["status"], c.get("refund_amount", 0) if c["status"] == "환불완료" else 0,
                   info.get("rate") if info.get("rate") is not None else "미정", fee if fee is not None else "미정"])
        t = totals.setdefault(c.get("code") or "(코드 없음)", [0, 0])
        t[0] += c.get("amount", 0)
        t[1] += fee or 0
    ws.append([])
    ws.append(["코드별 합계", "", "", "", "", "", "공급가 합계", "", "", "", "수수료 합계"])
    for code, (amt, fee) in totals.items():
        ws.append(["", "", "", code, codes.get(code, {}).get("partner", ""), "", amt, "", "", "", fee])
    for col, w in zip("ABCDEFGHIJK", (12, 10, 16, 12, 14, 12, 12, 10, 10, 11, 12)):
        ws.column_dimensions[col].width = w
    out = Path.home() / "Downloads" / f"제휴정산_{month}.xlsx"
    out.parent.mkdir(exist_ok=True)
    wb.save(out)
    return out


def _day(a, i):
    return a[i] if len(a) > i else today().isoformat()


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else ""
    cid = find(a[1]) if len(a) > 1 and cmd in ("show", "set", "paid", "start", "resolve", "refund") else None
    if cmd in ("show", "set", "paid", "start", "resolve", "refund") and not cid:
        sys.exit("그 고객을 찾지 못했어요 (번호나 이름을 확인해 주세요). 목록: python3 cases.py list")
    if cmd == "list":
        print(listing(a[1] if len(a) > 1 else ""))
    elif cmd == "show":
        print(describe(cid))
    elif cmd == "new" and len(a) >= 2:
        new_id = new(a[1], a[2] if len(a) > 2 else "", a[3] if len(a) > 3 else "")
        print(describe(new_id))
    elif cmd == "set" and len(a) >= 4 and a[2] in FIELDS:
        if a[2] == "status" and a[3] not in STATUSES:
            sys.exit("상태는 " + ", ".join(STATUSES) + " 중 하나예요.")
        update(cid, f"{a[2]} → {' '.join(a[3:])}", **{a[2]: " ".join(a[3:])})
        print(describe(cid))
    elif cmd == "paid" and len(a) >= 3:
        got = int(a[2].replace(",", "").replace("원", ""))
        c = load()["cases"][cid]
        supply = c.get("amount") or round(got / (1 + VAT_RATE))  # 공급가를 안 정했으면 입금액에서 거꾸로
        update(cid, f"입금 확인 {got:,}원", amount=supply, paid=got, paid_at=_day(a, 3), status="입금완료")
        if got != supply + vat(supply):
            print(f"⚠️ 받을 금액은 {supply + vat(supply):,}원(공급가 {supply:,} + 부가세 {vat(supply):,})인데 {got:,}원이 들어왔어요.")
        print(describe(cid) + "\n→ 필요한 자료를 다 받으면 'start' 로 착수 처리하세요 (그날부터 6개월 보장).")
    elif cmd == "start":
        c = load()["cases"][cid]
        if not c.get("paid_at"):
            sys.exit("아직 입금 확인 전이에요. 먼저 paid 로 입금을 기록해 주세요.")
        update(cid, "착수", started=_day(a, 2), status="착수")
        print(describe(cid))
    elif cmd == "resolve":
        update(cid, "해결 (계정 정상화)", resolved=_day(a, 2), status="해결")
        print(describe(cid))
    elif cmd == "refund":
        c = load()["cases"][cid]
        if len(a) > 2:  # 고객 귀책 → 환불 제외
            update(cid, "환불 제외: " + " ".join(a[2:]), no_refund_reason=" ".join(a[2:]), status="종료")
        elif c.get("status") == "환불대상":
            update(cid, "30% 환불 지급", status="환불완료", refunded_at=today().isoformat())
        else:
            if not c.get("started") or deadline(c) > today():
                sys.exit("아직 6개월 보장 기간 전이에요 (착수 후 6개월이 지나야 환불 대상이에요).")
            paid = c.get("paid") or total(c)
            update(cid, "6개월 미해결 → 30% 환불 대상 (수정세금계산서·현금영수증 취소 필요)", status="환불대상",
                   refund_amount=round(paid * REFUND_RATE))
        print(describe(cid))
    elif cmd == "due":
        rows = due()
        print("\n".join(f"{cid} {c['name']} — " + (f"{left}일 남음" if left >= 0 else f"{-left}일 지남 (30% 환불 검토)")
                        for left, cid, c in rows) or "보장 기간이 곧 끝나는 미해결 고객이 없어요.")
    elif cmd == "rate" and len(a) >= 3:
        data = affiliates()
        data["codes"][a[1].upper()] = {"rate": float(a[2].rstrip("%")), "partner": " ".join(a[3:]) or
                                       data["codes"].get(a[1].upper(), {}).get("partner", "")}
        _save(AFFILIATE, data)
        print(f"{a[1].upper()} 수수료율 {a[2].rstrip('%')}% 로 저장했어요.")
    elif cmd == "report":
        print(f"정산표를 만들었어요: {report(a[1] if len(a) > 1 else None)}")
    else:
        print(__doc__)
