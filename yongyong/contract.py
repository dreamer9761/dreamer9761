#!/usr/bin/env python3
"""스마트로보코리아 전용 '계정 정상화 컨설팅 용역 계약서' 만들기 (고객별 워드·PDF → 다운로드 폴더).
※ 초안 양식이에요. 처음 쓰기 전에 변호사·노무사 등 전문가 검토를 받으세요.
  python3 contract.py 고객번호_또는_이름          cases.json 의 고객 정보로 계약서 작성
  python3 contract.py company 항목 값             우리 회사 정보 (항목: name ceo biz_no address phone email bank)
  python3 contract.py company                     지금 저장된 회사 정보 보기"""
import datetime as dt
import json
import sys
from pathlib import Path

import cases

HERE = Path(__file__).resolve().parent
COMPANY = HERE / "data" / "company.json"
DEFAULT_COMPANY = {"name": "스마트로보코리아", "ceo": "", "biz_no": "", "address": "", "phone": "", "email": "", "bank": ""}
BLANK = "＿＿＿＿＿＿＿＿"


def company():
    try:
        return DEFAULT_COMPANY | json.loads(COMPANY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(DEFAULT_COMPANY)


def clauses(c, co, amount, refund):
    """계약 조항 (제목, 내용 목록)."""
    return [
        ("제1조 (목적)", [f"이 계약은 {co['name']}(이하 \"을\")이 {c['name']}(이하 \"갑\")에게 제공하는 온라인 판매 계정의 "
                        "정지·제재 대응 컨설팅 용역(이하 \"용역\")의 내용과 조건을 정하는 것을 목적으로 한다."]),
        ("제2조 (용역의 내용)", ["① 을은 갑의 계정 정지·제재 원인을 분석하고, 소명서·내용증명 등 대응 문서의 초안 작성과 플랫폼 대응 방법을 안내한다.",
                             "② 계정의 복구 여부는 최종적으로 해당 플랫폼이 판단하며, 을은 이를 보장하지 않는다. 다만 제6조에 따라 일부 금액을 환불한다.",
                             "③ 문서의 최종 제출과 플랫폼 계정 조작은 갑이 직접 한다."]),
        ("제3조 (대상 계정)", [f"플랫폼: {c.get('platform') or BLANK}    계정(판매자 ID 등): {c.get('account') or BLANK}",
                           f"정지·제재 내용: {c.get('issue') or BLANK}"]),
        ("제4조 (용역 대금과 지급)", [f"① 용역 대금은 금 {amount}으로 한다.",
                                f"② 갑은 계약 체결 후 을이 지정한 계좌({co.get('bank') or BLANK})로 현금(계좌이체) 지급한다.",
                                "③ 을은 대금 수령 후 세금계산서(갑이 사업자인 경우) 또는 현금영수증(개인인 경우)을 발행한다."]),
        ("제5조 (착수일과 갑의 협조)", ["① 착수일은 대금 입금과 을이 요청한 필요 자료의 제출이 모두 끝난 날로 한다.",
                                  "② 갑은 사실과 다름없는 자료를 제공하고, 을의 자료 요청·문의에 성실히 답한다.",
                                  "③ 갑은 이 용역 진행 중 을과 협의 없이 같은 건을 다른 업체에 맡기거나 임의로 소명하지 않는다."]),
        ("제6조 (6개월 미해결 시 일부 환불)", [
            f"① 착수일로부터 6개월이 지나도록 대상 계정이 정상화되지 않은 경우, 을은 갑이 지급한 대금(부가가치세 포함)의 30%(금 {refund}원)를 "
            "환불하고, 이에 맞춰 수정세금계산서 또는 현금영수증 취소를 처리한다.",
            "② 다음의 경우에는 제1항의 환불을 하지 않는다.",
            "   1. 갑이 을의 자료 요청에 14일 이상 응하지 않거나 연락이 되지 않은 경우",
            "   2. 갑이 사실과 다른 자료를 제공한 경우",
            "   3. 갑이 을과 협의 없이 다른 업체에 맡기거나 임의로 소명·조치한 경우",
            "   4. 진행 중 갑의 새로운 정책 위반으로 추가 제재를 받은 경우",
            "   5. 갑이 중도에 진행 중단을 요청한 경우",
            "③ 환불은 6개월이 된 날부터 30일 안에 갑이 이메일 등 서면으로 신청해야 하며, 을은 확인 후 14일 안에 지급한다.",
            "④ 이 조의 환불은 계정 복구 결과에 대한 것으로, 이미 전달된 문서 등 용역 결과물의 대가와는 별개이다."]),
        ("제7조 (계약 해지)", ["① 착수 전에는 갑이 해지를 요청하면 을은 받은 대금 전액을 돌려준다.",
                           "② 착수 후 갑의 사정으로 해지하는 경우, 을은 이미 수행한 업무의 대가를 공제한 금액을 돌려준다.",
                           "③ 상대방이 이 계약을 위반하고 상당한 기간을 정한 시정 요구에도 고치지 않으면 계약을 해지할 수 있다."]),
        ("제8조 (비밀유지와 개인정보)", ["① 양 당사자는 이 계약으로 알게 된 상대방의 정보를 이 용역 외의 목적으로 쓰거나 제3자에게 알리지 않는다.",
                                   "② 을은 갑의 개인정보를 이 용역 수행에 필요한 범위에서만 처리하며, 관련 법령에 따라 보호한다."]),
        ("제9조 (책임의 한도)", ["을의 고의 또는 중대한 과실이 없는 한, 이 계약과 관련한 을의 손해배상 책임은 갑이 지급한 용역 대금을 한도로 한다."]),
        ("제10조 (분쟁 해결)", ["이 계약에 관한 분쟁은 서로 협의하여 해결하고, 협의가 되지 않으면 을의 본점 소재지 관할 법원을 관할 법원으로 한다."]),
    ]


def make(key):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Pt

    cid = cases.find(key)
    if not cid:
        sys.exit("그 고객을 찾지 못했어요. 목록: python3 cases.py list")
    c = cases.load()["cases"][cid]
    co = company()
    amount = (f"{cases.total(c):,}원(공급가액 {c['amount']:,}원, 부가가치세 {cases.vat(c['amount']):,}원)"
              if c.get("amount") else f"{BLANK}원(공급가액 {BLANK}원, 부가가치세 10% 별도)")
    refund = f"{round(cases.total(c) * cases.REFUND_RATE):,}" if c.get("amount") else BLANK

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Apple SD Gothic Neo", Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Apple SD Gothic Neo")
    t = doc.add_heading("계정 정상화 컨설팅 용역 계약서", level=1)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(f"계약번호: {cid}" + (f"    제휴 코드: {c['code']}" if c.get("code") else ""))
    for title, body in clauses(c, co, amount, refund):
        doc.add_heading(title, level=3)
        for line in body:
            doc.add_paragraph(line)
    doc.add_paragraph("이 계약을 증명하기 위해 계약서 2부를 작성하여 갑과 을이 서명(날인)하고 각 1부씩 보관한다.")
    doc.add_paragraph(f"{dt.date.today():%Y년 %m월 %d일}").alignment = WD_ALIGN_PARAGRAPH.CENTER
    tbl = doc.add_table(rows=6, cols=3)
    tbl.style = "Table Grid"
    rows = [("", "갑 (고객)", "을 (회사)"),
            ("상호", c.get("company") or BLANK, co["name"]),
            ("사업자번호", c.get("biz_no") or BLANK, co.get("biz_no") or BLANK),
            ("대표자(성명)", c["name"], co.get("ceo") or BLANK),
            ("연락처", f"{c.get('phone') or BLANK} / {c.get('email') or ''}", f"{co.get('phone') or BLANK} / {co.get('email') or ''}"),
            ("서명(인)", "                         (인)", "                         (인)")]
    for r, vals in zip(tbl.rows, rows):
        for cell, v in zip(r.cells, vals):
            cell.text = v
    if co.get("address"):
        doc.add_paragraph(f"을 주소: {co['address']}")

    out_dir = Path.home() / "Downloads"
    out_dir.mkdir(exist_ok=True)
    safe = "".join(ch for ch in (c.get("company") or c["name"]) if ch.isalnum() or ch in "-_")
    out = out_dir / f"계약서_{safe}_{dt.date.today():%Y%m%d}.docx"
    doc.save(out)
    cases.update(cid, f"계약서 작성 {out.name}", status="계약대기" if c["status"] in ("접수", "안내발송") else c["status"],
                 contract=str(out))
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["company"]:
        co = company()
        if len(a) >= 3 and a[1] in DEFAULT_COMPANY:
            co[a[1]] = " ".join(a[2:])
            COMPANY.parent.mkdir(exist_ok=True)
            COMPANY.write_text(json.dumps(co, ensure_ascii=False, indent=1), encoding="utf-8")
        for k, v in co.items():
            print(f"{k}: {v or '(비어 있음)'}")
    elif a:
        out = make(" ".join(a))
        print(f"계약서를 만들었어요: {out}\n(대화창 버튼으로 워드·PDF 로 받을 수 있어요. 빈칸(＿)은 채워서 보내 주세요)")
    else:
        print(__doc__)
