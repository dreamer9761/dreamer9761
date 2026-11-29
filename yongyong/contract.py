#!/usr/bin/env python3
"""스마트로보코리아 전용 '온라인 판매 계정 정상화 컨설팅 용역 계약서' (고객별 워드 → 다운로드 폴더, 대화창에서 PDF 로도 받기).
구성: 본문(제1조~제17조) + 서명란, 별지1 주요 조건 확인서(고객이 항목마다 체크·서명), 별지2 개인정보 수집·이용 동의서, 별지3 제출 자료 목록.
※ 초안 양식이에요. 처음 쓰기 전에 변호사 검토를 받으세요.
  python3 contract.py 고객번호_또는_이름          cases.json 의 고객 정보로 계약서 작성
  python3 contract.py blank                       빈 양식 (검토용)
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
BOX = "☐"


def company():
    try:
        return DEFAULT_COMPANY | json.loads(COMPANY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(DEFAULT_COMPANY)


def terms(c, co):
    """계약서에 들어갈 값 (모르면 빈칸)."""
    amt = c.get("amount") or 0
    total = cases.total(c) if amt else 0
    return {
        "갑": c.get("company") or c.get("name") or BLANK, "을": co["name"],
        "platform": c.get("platform") or BLANK, "account": c.get("account") or BLANK, "issue": c.get("issue") or BLANK,
        "amount": (f"{total:,}원(공급가액 {amt:,}원, 부가가치세 {cases.vat(amt):,}원)" if amt
                   else f"{BLANK}원(공급가액 {BLANK}원, 부가가치세 10% 별도)"),
        "refund": f"{round(total * cases.REFUND_RATE):,}원" if amt else f"{BLANK}원",
        "bank": co.get("bank") or BLANK,
    }


def clauses(t):
    """(조 제목, [문단]) 목록."""
    return [
        ("제1조 (목적)", [f"이 계약은 {t['을']}(이하 \"을\")이 {t['갑']}(이하 \"갑\")에게 제공하는 온라인 판매 계정의 정지·제재 대응 "
                        "컨설팅 용역(이하 \"용역\")에 관하여 갑과 을의 권리와 의무를 정하는 것을 목적으로 한다."]),
        ("제2조 (정의)", ["① \"대상 계정\"이란 제4조에 적은 갑의 온라인 판매 계정을 말한다.",
                       "② \"정상화\"란 대상 계정에 대한 판매 정지·이용 제한 등 제재가 해제되어 갑이 다시 판매할 수 있게 된 상태를 말한다.",
                       "③ \"착수일\"이란 용역 대금의 입금과 별지3의 필요 자료 제출이 모두 끝난 날을 말한다.",
                       "④ \"산출물\"이란 을이 이 계약에 따라 갑에게 전달하는 분석 내용, 소명서·내용증명 등의 문서 초안과 대응 안내를 말한다."]),
        ("제3조 (용역의 범위)", ["① 을은 다음 업무를 수행한다.",
                             "   1. 대상 계정의 정지·제재 원인과 관련 정책의 분석",
                             "   2. 소명서, 이의 신청서, 내용증명 등 대응 문서 초안의 작성 및 수정",
                             "   3. 플랫폼 문의·제출 방법과 절차의 안내, 플랫폼 회신에 대한 후속 대응 안내",
                             "② 대응 문서의 최종 확인과 제출, 플랫폼 계정의 조작은 갑이 직접 한다.",
                             "③ 을은 변호사가 아니며, 법률 자문·소송 대리·행정 심판 대리 등 법률사무는 이 용역에 포함되지 않는다. "
                             "갑이 원하는 경우 을은 전문가 상담이 필요하다는 점을 안내할 수 있다.",
                             "④ 이 계약에 적지 않은 업무(다른 계정, 다른 제재 건, 상품 등록 대행 등)는 별도로 협의한다."]),
        ("제4조 (대상 계정)", [f"플랫폼: {t['platform']}    계정(판매자 ID 등): {t['account']}",
                           f"정지·제재 내용: {t['issue']}"]),
        ("제5조 (용역 기간)", ["용역 기간은 착수일부터 6개월로 한다. 기간 안에 정상화되면 그때 용역이 끝난 것으로 보며, "
                           "기간이 끝난 뒤의 추가 대응은 양 당사자가 협의하여 정한다."]),
        ("제6조 (용역 대금과 지급)", [f"① 용역 대금은 금 {t['amount']}으로 한다.",
                                f"② 갑은 계약 체결일부터 3일 안에 을의 계좌({t['bank']})로 현금(계좌이체) 지급한다. "
                                "이 기간 안에 입금하지 않으면 을은 이 계약을 해제할 수 있다.",
                                "③ 을은 대금을 받은 뒤 세금계산서(갑이 사업자인 경우) 또는 현금영수증(개인인 경우)을 발행한다.",
                                "④ 용역 대금에는 제3조의 업무에 드는 비용이 포함되며, 내용증명 우편 요금 등 실제 드는 비용은 갑이 부담한다."]),
        ("제7조 (갑의 협조와 진술)", ["① 갑은 을이 요청하는 자료를 사실대로, 지체 없이 제공한다.",
                                "② 갑은 을의 요청이나 문의에 7일 안에 답하도록 노력하며, 연락처가 바뀌면 바로 을에게 알린다.",
                                "③ 갑은 용역 기간 동안 을과 협의 없이 같은 건을 다른 업체에 맡기거나, 임의로 소명·이의 신청 등을 하지 않는다.",
                                "④ 갑은 제공하는 자료와 정보가 사실이며, 이 용역을 법령이나 플랫폼 정책을 회피하려는 목적으로 이용하지 않음을 진술한다."]),
        ("제8조 (결과의 미보장)", ["대상 계정의 정상화 여부와 시기는 해당 플랫폼이 최종 판단하며, 을은 이를 보장하지 않는다. "
                              "다만 정상화되지 않은 경우 제9조에 따라 대금의 일부를 환불한다."]),
        ("제9조 (6개월 미정상화 시 일부 환불)", [
            f"① 착수일부터 6개월이 지나도록 대상 계정이 정상화되지 않은 경우, 을은 갑이 지급한 대금(부가가치세 포함)의 30%(금 {t['refund']})를 환불한다.",
            "② 다음 중 하나에 해당하면 제1항의 환불을 하지 않는다.",
            "   1. 갑이 을의 자료 요청이나 문의에 14일 이상 응하지 않은 경우",
            "   2. 갑이 사실과 다른 자료나 정보를 제공한 경우",
            "   3. 갑이 제7조제3항을 위반하여 다른 업체에 맡기거나 임의로 소명·조치한 경우",
            "   4. 용역 기간 중 갑의 새로운 정책 위반으로 대상 계정이 추가 제재를 받은 경우",
            "   5. 갑의 요청으로 용역을 중단하거나 계약을 해지한 경우",
            "③ 갑은 6개월이 된 날부터 30일 안에 이메일 등 서면으로 환불을 신청해야 하며, 을은 확인 후 14일 안에 갑의 계좌로 지급한다.",
            "④ 환불하는 경우 을은 이에 맞춰 수정세금계산서를 발행하거나 현금영수증을 취소·재발행한다.",
            "⑤ 이 조의 환불은 정상화 결과에 대한 것이며, 이미 전달된 산출물의 대가와는 별개이다."]),
        ("제10조 (계약의 해지와 환불)", [
            "① 갑은 다음 기준에 따라 계약을 해지하고 대금을 돌려받을 수 있다.",
            "   1. 착수 전: 받은 대금 전액",
            "   2. 착수 후 첫 대응 문서 초안을 받기 전: 받은 대금의 50%",
            "   3. 첫 대응 문서 초안을 받은 뒤: 환불하지 않음 (제9조의 환불도 적용되지 않음)",
            "② 갑 또는 을이 이 계약을 위반하고, 상대방이 14일 이상의 기간을 정하여 시정을 요구했는데도 고치지 않으면 상대방은 계약을 해지할 수 있다. "
            "을의 위반으로 해지되는 경우 을은 받은 대금 중 수행하지 않은 부분을 돌려준다.",
            "③ 갑의 연락두절이 30일 이상 계속되면 을은 서면 통지 후 계약을 해지할 수 있으며, 이 경우 대금은 돌려주지 않는다."]),
        ("제11조 (비밀유지)", ["갑과 을은 이 계약으로 알게 된 상대방의 영업상·개인적 정보를 이 용역 외의 목적으로 쓰거나 제3자에게 알리지 않는다. "
                           "이 의무는 계약이 끝난 뒤에도 3년 동안 유지된다. 다만 법령에 따라 공개해야 하는 경우는 예외로 한다."]),
        ("제12조 (개인정보 보호)", ["을은 별지2의 동의에 따라 갑의 개인정보를 이 용역에 필요한 범위에서만 처리하고, "
                               "「개인정보 보호법」 등 관련 법령에 따라 안전하게 관리한다."]),
        ("제13조 (산출물의 이용)", ["① 갑은 산출물을 대상 계정의 정상화 목적으로만 사용하며, 을의 동의 없이 제3자에게 판매·배포하지 않는다.",
                               "② 을은 갑이 별지1에서 동의한 경우에만 갑을 알아볼 수 없도록 가공한 사례로 산출물을 활용할 수 있다."]),
        ("제14조 (책임의 한도)", ["을의 고의 또는 중대한 과실이 없는 한, 이 계약과 관련한 을의 손해배상 책임은 갑이 실제로 지급한 용역 대금을 한도로 한다. "
                              "을은 플랫폼의 판단, 갑의 매출 손실 등 간접 손해에 대하여는 책임지지 않는다."]),
        ("제15조 (통지)", ["이 계약에 관한 통지는 계약서에 적은 이메일 또는 휴대전화 문자로 할 수 있으며, 보낸 날의 다음 날에 도달한 것으로 본다."]),
        ("제16조 (권리·의무의 양도 금지)", ["갑과 을은 상대방의 서면 동의 없이 이 계약상 권리와 의무를 제3자에게 넘기지 못한다."]),
        ("제17조 (분쟁 해결과 기타)", ["① 이 계약에 관한 분쟁은 먼저 서로 협의하여 해결하고, 협의가 되지 않으면 을의 본점 소재지 관할 법원을 관할 법원으로 한다.",
                                 "② 이 계약에 없는 사항은 관련 법령과 일반 상관례에 따른다.",
                                 "③ 이 계약은 양 당사자의 서명(날인)으로 효력이 생기며, 별지1~3은 이 계약의 일부로 본다."]),
    ]


CHECKS = [
    "을은 변호사가 아니며, 이 용역은 법률 자문·소송 대리가 아닌 컨설팅임을 이해했습니다. (제3조)",
    "계정의 정상화 여부는 플랫폼이 판단하며, 을이 정상화를 보장하지 않는다는 점을 이해했습니다. (제8조)",
    "용역 대금은 부가가치세 10% 별도이며, 계좌이체로 지급하고 세금계산서 또는 현금영수증을 받습니다. (제6조)",
    "착수일부터 6개월 안에 정상화되지 않으면 지급액의 30%를 환불받되, 제9조제2항의 사유(연락두절, 임의 진행 등)에 해당하면 환불되지 않는다는 점을 이해했습니다.",
    "환불은 6개월이 된 날부터 30일 안에 서면으로 신청해야 합니다. (제9조제3항)",
    "중도 해지 시 환불 기준(착수 전 전액 / 첫 문서 전 50% / 첫 문서 후 환불 없음)을 이해했습니다. (제10조)",
    "용역 기간 동안 다른 업체에 같은 건을 맡기거나 임의로 소명하지 않겠습니다. (제7조제3항)",
    "제공하는 자료와 정보는 사실이며, 법령이나 플랫폼 정책을 회피할 목적으로 이용하지 않겠습니다. (제7조제4항)",
]
CHECK_OPTIONAL = "[선택] 저를 알아볼 수 없도록 가공한 사례로 활용하는 것에 동의합니다. (제13조제2항)   ☐ 동의   ☐ 동의하지 않음"

PRIVACY = [
    ("수집 항목", "성명, 상호, 사업자등록번호, 연락처(전화·이메일), 판매 계정 정보(판매자 ID 등), 정지·제재 관련 자료, 입금 정보"),
    ("수집·이용 목적", "계정 정상화 컨설팅 용역의 수행, 계약 이행과 대금 정산, 세금계산서·현금영수증 발행, 고객 상담"),
    ("보유·이용 기간", "계약 종료 후 3년 (단, 세금 관련 서류는 관련 법령이 정한 기간 동안 보관). 기간이 끝나면 지체 없이 파기"),
    ("동의 거부 권리", "동의를 거부할 수 있습니다. 다만 위 정보는 용역 수행에 꼭 필요하므로, 거부하면 계약을 체결할 수 없습니다."),
]

MATERIALS = ["플랫폼의 정지·제재 안내 화면 캡처 또는 안내 메일",
             "판매자 ID, 정지된 상품 번호(해당하는 경우)",
             "사업자등록증 사본",
             "그동안 플랫폼과 주고받은 메일·문의 내역",
             "정지 사유와 관련된 증빙(상표권·저작권 증빙, 거래 자료, 상품 원본 이미지 등 해당하는 것)",
             "그 밖에 을이 요청하는 자료: " + BLANK]


def make(key=None):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.oxml.ns import qn
    from docx.shared import Pt

    if key:
        cid = cases.find(key)
        if not cid:
            sys.exit("그 고객을 찾지 못했어요. 목록: python3 cases.py list")
        c = cases.load()["cases"][cid]
    else:
        cid, c = "", {}
    co = company()
    t = terms(c, co)

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Apple SD Gothic Neo", Pt(10)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Apple SD Gothic Neo")
    center = WD_ALIGN_PARAGRAPH.CENTER

    def heading(text, level=1):
        h = doc.add_heading(text, level=level)
        if level == 1:
            h.alignment = center
        return h

    def page_break():
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def table(rows, widths=None):
        tb = doc.add_table(rows=len(rows), cols=len(rows[0]))
        tb.style = "Table Grid"
        for r, vals in zip(tb.rows, rows):
            for cell, v in zip(r.cells, vals):
                cell.text = v
        return tb

    # ── 본문 ──
    heading("온라인 판매 계정 정상화 컨설팅 용역 계약서")
    doc.add_paragraph(f"계약번호: {cid or BLANK}" + (f"    추천(제휴) 코드: {c['code']}" if c.get("code") else "")).alignment = center
    p = doc.add_paragraph("※ 계약서와 별지1~3을 모두 읽어 보시고, 궁금한 점은 서명 전에 을에게 물어보세요. "
                          "별지1의 각 항목에 직접 체크(✓)하시고, 서명란과 각 별지에 서명 또는 날인해 주세요. "
                          "날인하는 경우 장과 장 사이에 간인해 주세요.")
    p.runs[0].italic = True
    for title, body in clauses(t):
        heading(title, level=3)
        for line in body:
            doc.add_paragraph(line)
    heading("특약 사항", level=3)
    doc.add_paragraph("(특약이 있으면 적고, 없으면 \"없음\")  " + BLANK * 3)
    doc.add_paragraph("이 계약을 증명하기 위하여 계약서 2부를 작성하여 갑과 을이 서명(날인)하고 각 1부씩 보관한다.")
    doc.add_paragraph("계약일:        년        월        일").alignment = center
    table([("", "갑 (고객)", "을 (회사)"),
           ("상호", c.get("company") or BLANK, co["name"]),
           ("사업자등록번호", c.get("biz_no") or BLANK, co.get("biz_no") or BLANK),
           ("대표자(성명)", c.get("name") or BLANK, co.get("ceo") or BLANK),
           ("주소", BLANK, co.get("address") or BLANK),
           ("전화 / 이메일", f"{c.get('phone') or BLANK} / {c.get('email') or BLANK}", f"{co.get('phone') or BLANK} / {co.get('email') or BLANK}"),
           ("서명 또는 날인", "\n\n                              (인)", "\n\n                              (인)")])

    # ── 별지1: 주요 조건 확인서 ──
    page_break()
    heading("[별지1] 주요 조건 확인서")
    doc.add_paragraph("갑은 계약서를 직접 읽고 아래 내용을 확인하였으며, 각 항목 앞의 ☐에 체크(✓)합니다.")
    for i, line in enumerate(CHECKS, 1):
        doc.add_paragraph(f"{BOX}  {i}. {line}")
    doc.add_paragraph(CHECK_OPTIONAL)
    doc.add_paragraph("위 내용을 충분히 설명 듣고 이해하였으며, 스스로 판단하여 이 계약을 체결합니다.")
    doc.add_paragraph("확인일:        년        월        일").alignment = center
    doc.add_paragraph("갑 (고객):  " + (c.get("name") or BLANK) + "                         서명 또는 (인)").alignment = center

    # ── 별지2: 개인정보 수집·이용 동의서 ──
    page_break()
    heading("[별지2] 개인정보 수집·이용 동의서")
    doc.add_paragraph(f"{co['name']}은(는) 「개인정보 보호법」 제15조에 따라 아래와 같이 개인정보를 수집·이용하고자 합니다.")
    table([("구분", "내용")] + PRIVACY)
    doc.add_paragraph("")
    doc.add_paragraph("위와 같이 개인정보를 수집·이용하는 것에 동의합니까?      ☐ 동의합니다      ☐ 동의하지 않습니다")
    doc.add_paragraph("동의일:        년        월        일").alignment = center
    doc.add_paragraph("정보주체(갑):  " + (c.get("name") or BLANK) + "                         서명 또는 (인)").alignment = center

    # ── 별지3: 제출 자료 목록 ──
    page_break()
    heading("[별지3] 제출 자료 목록")
    doc.add_paragraph("아래 자료를 모두 받은 날(입금 후)이 착수일이 되며, 그날부터 6개월 보장 기간이 시작됩니다.")
    table([("번호", "자료", "제출일")] + [(str(i), m, "") for i, m in enumerate(MATERIALS, 1)])
    doc.add_paragraph("")
    doc.add_paragraph("착수일(을이 기재):        년        월        일").alignment = center

    out_dir = Path.home() / "Downloads"
    out_dir.mkdir(exist_ok=True)
    who = c.get("company") or c.get("name") or "빈양식"
    safe = "".join(ch for ch in who if ch.isalnum() or ch in "-_")
    out = out_dir / f"계약서_{safe}_{dt.date.today():%Y%m%d}.docx"
    doc.save(out)
    if cid:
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
    elif a[:1] == ["blank"]:
        print(f"빈 계약서 양식을 만들었어요: {make()}")
    elif a:
        out = make(" ".join(a))
        print(f"계약서를 만들었어요: {out}\n(대화창 버튼으로 워드·PDF 로 받을 수 있어요. 빈칸(＿)은 채워서 보내 주세요)")
    else:
        print(__doc__)
