#!/usr/bin/env python3
"""스마트로보코리아 전용 '온라인 판매 계정 정상화 컨설팅 용역 계약서' (고객별 워드 → 다운로드 폴더, 대화창에서 PDF 로도 받기).
구성: 본문(제1조~제17조) + 서명란, 별지1 주요 조건 확인서(고객이 항목마다 체크·서명), 별지2 개인정보 수집·이용 동의서, 별지3 첨부 서류·제출 자료.
모든 쪽에 로고(머리글)·CONFIDENTIAL·워터마크·계약번호·쪽 번호. 워드와 함께 같은 모양의 PDF 도 만든다 (전자서명 서비스에 올리기 좋음).
※ 초안 양식이에요. 처음 쓰기 전에 변호사 검토를 받으세요.
  python3 contract.py 고객번호_또는_이름          cases.json 의 고객 정보로 계약서 작성
  python3 contract.py blank                       빈 양식 (검토용)
  python3 contract.py logo 로고파일.png            회사 로고 넣기 (머리글에 들어감)
  python3 contract.py company 항목 값             우리 회사 정보 (항목: name ceo biz_no address phone email bank)
  python3 contract.py company                     지금 저장된 회사 정보 보기"""
import datetime as dt
import json
import sys
from pathlib import Path

import cases

HERE = Path(__file__).resolve().parent
COMPANY = HERE / "data" / "company.json"
CUSTOM_LOGO = HERE / "data" / "logo.png"  # 다른 로고로 바꿀 때 (python3 contract.py logo 파일경로)
LOGO = CUSTOM_LOGO if CUSTOM_LOGO.exists() else HERE / "assets" / "logo.png"  # 기본: 스마트로보코리아 로고
DOC_FONT = "돋움"  # 계약서 글꼴 (워드). PDF 는 맥에 돋움이 있으면 돋움, 없으면 비슷한 고딕(나눔고딕·애플고딕)
WATERMARK = "SMART ROBO KOREA"
DEFAULT_COMPANY = {"name": "스마트로보코리아", "ceo": "", "biz_no": "", "address": "", "phone": "", "email": "", "bank": ""}
BLANK = "＿＿＿＿＿＿＿＿"
BOX = "□"  # 한글 글꼴에 다 있는 네모 (☐ 는 없는 글꼴이 많음)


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
                             "② 이 용역은 컨설팅 업무이며, 대응 문서의 최종 확인과 제출, 플랫폼 계정의 조작은 갑이 직접 한다.",
                             "③ 이 계약에 적지 않은 업무(다른 계정, 다른 제재 건, 상품 등록 대행 등)는 별도로 협의한다."]),
        ("제4조 (대상 계정)", [f"플랫폼: {t['platform']}    계정(판매자 ID 등): {t['account']}",
                           f"정지·제재 내용: {t['issue']}"]),
        ("제5조 (용역 기간)", ["용역 기간은 착수일부터 6개월로 한다. 기간 안에 정상화되면 그때 용역이 끝난 것으로 보며, "
                           "기간이 끝난 뒤의 추가 대응은 양 당사자가 협의하여 정한다."]),
        ("제6조 (용역 대금과 지급)", [f"① 용역 대금은 금 {t['amount']}으로 한다.",
                                f"② 갑은 용역 대금을 을의 계좌({t['bank']})로 현금(계좌이체) 선지급하며, 을은 입금을 확인한 후 업무에 착수한다.",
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
            "   2. 착수 후 을이 첫 소명서를 갑에게 보내기 전: 받은 대금 전액",
            "   3. 첫 소명서를 보낸 뒤: 환불하지 않음 (제9조의 환불도 적용되지 않음)",
            "② 갑 또는 을이 이 계약을 위반하고, 상대방이 14일 이상의 기간을 정하여 시정을 요구했는데도 고치지 않으면 상대방은 계약을 해지할 수 있다. "
            "을의 위반으로 해지되는 경우 을은 받은 대금 중 수행하지 않은 부분을 돌려준다.",
            "③ 갑의 연락두절이 30일 이상 계속되면 을은 서면 통지 후 계약을 해지할 수 있으며, 이 경우 대금은 돌려주지 않는다."]),
        ("제11조 (비밀유지)", ["갑과 을은 이 계약으로 알게 된 상대방의 영업상·개인적 정보를 이 용역 외의 목적으로 쓰거나 제3자에게 알리지 않는다. "
                           "이 의무는 계약이 끝난 뒤에도 3년 동안 유지된다. 다만 법령에 따라 공개해야 하는 경우는 예외로 한다."]),
        ("제12조 (개인정보 보호)", ["을은 별지2의 동의에 따라 갑의 개인정보를 이 용역에 필요한 범위에서만 처리하고, "
                               "「개인정보 보호법」 등 관련 법령에 따라 안전하게 관리한다."]),
        ("제13조 (산출물의 이용과 후기)", ["① 갑은 산출물을 대상 계정의 정상화 목적으로만 사용하며, 을의 동의 없이 제3자에게 판매·배포하지 않는다.",
                                    "② 을은 갑이 별지1에서 동의한 경우에만, 갑의 이름·사업자명·판매 계정 정보를 제외한 복구 내용을 "
                                    "을의 후기(블로그·강의·홍보 자료 등)로 활용할 수 있다."]),
        ("제14조 (책임의 한도)", ["을의 고의 또는 중대한 과실이 없는 한, 이 계약과 관련한 을의 손해배상 책임은 갑이 실제로 지급한 용역 대금을 한도로 한다. "
                              "을은 플랫폼의 판단, 갑의 매출 손실 등 간접 손해에 대하여는 책임지지 않는다."]),
        ("제15조 (통지)", ["이 계약에 관한 통지는 계약서에 적은 이메일 또는 휴대전화 문자로 할 수 있으며, 보낸 날의 다음 날에 도달한 것으로 본다."]),
        ("제16조 (권리·의무의 양도 금지)", ["갑과 을은 상대방의 서면 동의 없이 이 계약상 권리와 의무를 제3자에게 넘기지 못한다."]),
        ("제17조 (분쟁 해결과 기타)", ["① 이 계약에 관한 분쟁은 먼저 서로 협의하여 해결하고, 협의가 되지 않으면 을의 본점 소재지 관할 법원을 관할 법원으로 한다.",
                                 "② 이 계약에 없는 사항은 관련 법령과 일반 상관례에 따른다.",
                                 "③ 이 계약은 양 당사자의 서명(날인)으로 효력이 생기며, 별지1~3은 이 계약의 일부로 본다."]),
    ]


CHECKS = [
    "계정의 정상화 여부는 플랫폼이 판단하며, 을이 정상화를 보장하지 않는다는 점을 이해했습니다. (제8조)",
    "용역 대금은 부가가치세 10% 별도이며, 계좌이체로 먼저 지급하고(입금 확인 후 착수) 세금계산서 또는 현금영수증을 받습니다. (제6조)",
    "착수일부터 6개월 안에 정상화되지 않으면 지급액의 30%를 환불받되, 제9조제2항의 사유(연락두절, 임의 진행 등)에 해당하면 환불되지 않는다는 점을 이해했습니다.",
    "환불은 6개월이 된 날부터 30일 안에 서면으로 신청해야 합니다. (제9조제3항)",
    "중도 해지 시 환불 기준(첫 소명서를 받기 전까지는 전액 / 첫 소명서를 받은 뒤에는 환불 없음)을 이해했습니다. (제10조)",
    "용역 기간 동안 다른 업체에 같은 건을 맡기거나 임의로 소명하지 않겠습니다. (제7조제3항)",
    "제공하는 자료와 정보는 사실이며, 법령이나 플랫폼 정책을 회피할 목적으로 이용하지 않겠습니다. (제7조제4항)",
]
CHECK_OPTIONAL = ("[선택] 이름·사업자명·판매 계정 정보를 제외한 복구 내용을 스마트로보코리아의 후기(블로그·강의·홍보 자료 등)로 "
                  "활용하는 것에 동의합니다. 동의하지 않아도 계약에는 영향이 없습니다. (제13조제2항)   □ 동의   □ 동의하지 않음")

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


def content(c, co, cid):
    """계약서 내용을 블록 목록으로: ("title"|"center"|"note"|"h"|"p", 글) / ("table", 행들) / ("break",)."""
    t = terms(c, co)
    b = [("logo",), ("title", "온라인 판매 계정 정상화 컨설팅 용역 계약서"),
         ("center", f"계약번호: {cid or BLANK}" + (f"    추천(제휴) 코드: {c['code']}" if c.get("code") else "")),
         ("note", "※ 기본 사항은 을이 미리 채웠습니다. 계약서와 별지1~3을 읽어 보시고, 별지1의 각 항목에 체크(✓)한 뒤 "
                  "서명란과 각 별지에 서명해 주세요. 사업자등록증 사본을 함께 첨부해 주세요. 궁금한 점은 서명 전에 을에게 물어보세요.")]
    for title, body in clauses(t):
        b.append(("h", title))
        b += [("p", line) for line in body]
    b += [("h", "특약 사항"), ("p", "(특약이 있으면 적고, 없으면 \"없음\")  " + BLANK * 3),
          ("p", "이 계약을 증명하기 위하여 갑과 을이 서명(날인)하고, 전자서명으로 체결한 경우 전자 문서를 각자 보관한다."),
          ("center", f"계약일:  {dt.date.today():%Y년 %m월 %d일}" if cid else "계약일:        년        월        일"),
          ("table", [("", "갑 (고객)", "을 (회사)"),
                     ("상호", c.get("company") or BLANK, co["name"]),
                     ("사업자등록번호", c.get("biz_no") or BLANK, co.get("biz_no") or BLANK),
                     ("대표자(성명)", c.get("name") or BLANK, co.get("ceo") or BLANK),
                     ("주소", BLANK, co.get("address") or BLANK),
                     ("전화", c.get("phone") or BLANK, co.get("phone") or BLANK),
                     ("이메일", c.get("email") or BLANK, co.get("email") or BLANK),
                     ("서명", "\n\n(서명)", "\n\n(서명)")]),
          ("break",), ("title", "[별지1] 주요 조건 확인서"),
          ("p", "갑은 계약서를 직접 읽고 아래 내용을 확인하였으며, 각 항목 앞의 □에 체크(✓)합니다.")]
    b += [("p", f"{BOX}  {i}. {line}") for i, line in enumerate(CHECKS, 1)]
    b += [("p", CHECK_OPTIONAL), ("p", "위 내용을 충분히 설명 듣고 이해하였으며, 스스로 판단하여 이 계약을 체결합니다."),
          ("center", "확인일:        년        월        일"),
          ("center", "갑 (고객):  " + (c.get("name") or BLANK) + "                  (서명)"),
          ("break",), ("title", "[별지2] 개인정보 수집·이용 동의서"),
          ("p", f"{co['name']}은(는) 「개인정보 보호법」 제15조에 따라 아래와 같이 개인정보를 수집·이용하고자 합니다."),
          ("table", [("구분", "내용")] + PRIVACY),
          ("p", "위와 같이 개인정보를 수집·이용하는 것에 동의합니까?      □ 동의합니다      □ 동의하지 않습니다"),
          ("center", "동의일:        년        월        일"),
          ("center", "정보주체(갑):  " + (c.get("name") or BLANK) + "                  (서명)"),
          ("break",), ("title", "[별지3] 첨부 서류와 제출 자료"),
          ("p", "■ 계약할 때 첨부 (필수): 사업자등록증 사본 1부 (개인이면 신분 확인이 가능한 서류로 대신합니다)"),
          ("p", "■ 착수 전까지 제출: 아래 자료를 모두 받은 날(입금 후)이 착수일이 되며, 그날부터 6개월 보장 기간이 시작됩니다."),
          ("table", [("번호", "자료", "제출일")] + [(str(i), m, "") for i, m in enumerate(MATERIALS, 1)]),
          ("center", "착수일(을이 기재):        년        월        일")]
    return b


def _out_path(c):
    out_dir = Path.home() / "Downloads"
    out_dir.mkdir(exist_ok=True)
    who = c.get("company") or c.get("name") or "빈양식"
    safe = "".join(ch for ch in who if ch.isalnum() or ch in "-_")
    return out_dir / f"계약서_{safe}_{dt.date.today():%Y%m%d}.docx"


def render_docx(blocks, out, cid):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.oxml import parse_xml
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    st = doc.styles["Normal"]
    for name in ("Normal", "Heading 1", "Heading 3", "Title"):
        try:
            sty = doc.styles[name]
        except KeyError:
            continue
        sty.font.name = DOC_FONT
        rpr = sty.element.get_or_add_rPr()
        rpr.get_or_add_rFonts().set(qn("w:eastAsia"), DOC_FONT)
        rpr.get_or_add_rFonts().set(qn("w:ascii"), DOC_FONT)
        rpr.get_or_add_rFonts().set(qn("w:hAnsi"), DOC_FONT)
    st.font.size = Pt(10)
    center = WD_ALIGN_PARAGRAPH.CENTER
    # 머리글: 로고(또는 글자 로고) + CONFIDENTIAL, 그리고 모든 쪽 가운데 비스듬한 워터마크
    hp = doc.sections[0].header.paragraphs[0]
    if LOGO.exists():
        hp.add_run().add_picture(str(LOGO), height=Cm(1.1))
    else:
        r = hp.add_run("SMART ROBO KOREA  스마트로보코리아")
        r.bold, r.font.size, r.font.color.rgb = True, Pt(10), RGBColor(0x1F, 0x4F, 0xA8)
    r = hp.add_run("\t\tCONFIDENTIAL")
    r.bold, r.italic, r.font.size, r.font.color.rgb = True, True, Pt(13), RGBColor(0xC0, 0x1F, 0x2F)
    r.font.name = "Arial Black"
    wm = parse_xml(
        '<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office"><w:pict>'
        '<v:shapetype id="_x0000_t136" coordsize="21600,21600" o:spt="136" adj="10800" path="m@7,l@8,m@5,21600l@6,21600e">'
        '<v:path textpathok="t" o:connecttype="custom"/><v:textpath on="t" fitshape="t"/></v:shapetype>'
        '<v:shape id="SRKWaterMark" o:spid="_x0000_s1025" type="#_x0000_t136" style="position:absolute;margin-left:0;margin-top:0;'
        'width:480pt;height:80pt;rotation:315;z-index:-251654144;mso-position-horizontal:center;mso-position-horizontal-relative:margin;'
        'mso-position-vertical:center;mso-position-vertical-relative:margin" o:allowincell="f" fillcolor="#d9d9d9" stroked="f">'
        '<v:fill opacity=".35"/><v:textpath style="font-family:&quot;Arial&quot;;font-size:1pt" string="%s"/></v:shape></w:pict></w:r>' % WATERMARK)
    hp._p.append(wm)
    fp = doc.sections[0].footer.paragraphs[0]
    fp.text = f"스마트로보코리아 · 계약번호 {cid or '-'} · 무단 복제·배포 금지"
    fp.alignment = center
    fp.runs[0].font.size = Pt(8)

    for kind, *rest in blocks:
        if kind == "logo":
            if LOGO.exists():
                lp = doc.add_paragraph()
                lp.alignment = center
                lp.add_run().add_picture(str(LOGO), height=Cm(2.6))
        elif kind == "break":
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        elif kind == "title":
            doc.add_heading(rest[0], level=1).alignment = center
        elif kind == "h":
            doc.add_heading(rest[0], level=3)
        elif kind == "table":
            rows = rest[0]
            tb = doc.add_table(rows=len(rows), cols=len(rows[0]))
            tb.style = "Table Grid"
            for r, vals in zip(tb.rows, rows):
                for cell, v in zip(r.cells, vals):
                    cell.text = v
        else:
            para = doc.add_paragraph(rest[0])
            if kind == "center":
                para.alignment = center
            elif kind == "note":
                para.runs[0].italic = True
    doc.save(out)


def render_pdf(blocks, out, cid):
    """워터마크·로고·CONFIDENTIAL·쪽 번호가 모든 쪽에 들어간 PDF (대화창 'PDF 받기' 도 이 파일을 씀)."""
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    import convert

    font = _dotum_font() or convert._pdf_font()
    W, H = A4
    green, red = colors.HexColor("#1F4FA8"), colors.HexColor("#C01F2F")  # 제목은 로고 파란색
    base = ParagraphStyle("p", fontName=font, fontSize=9.5, leading=14, wordWrap="CJK", spaceAfter=3)
    styles = {"p": base, "note": ParagraphStyle("n", parent=base, textColor=colors.HexColor("#555555"), fontSize=9),
              "center": ParagraphStyle("c", parent=base, alignment=1, spaceBefore=6),
              "h": ParagraphStyle("h", parent=base, fontSize=10.5, textColor=green, spaceBefore=8, spaceAfter=3),
              "title": ParagraphStyle("t", parent=base, fontSize=16, leading=22, alignment=1, spaceAfter=6)}

    def page(canvas, doc_):
        canvas.saveState()
        canvas.setFillColor(colors.Color(0.6, 0.6, 0.6, alpha=0.18))  # 워터마크
        canvas.setFont(font, 54)
        canvas.translate(W / 2, H / 2)
        canvas.rotate(45)
        canvas.drawCentredString(0, 0, WATERMARK)
        canvas.restoreState()
        canvas.saveState()  # 머리글
        if LOGO.exists():
            canvas.drawImage(str(LOGO), 18 * mm, H - 19 * mm, height=12 * mm, width=24 * mm, preserveAspectRatio=True, mask="auto", anchor="sw")
        else:
            canvas.setFillColor(green)
            canvas.setFont(font, 10)
            canvas.drawString(18 * mm, H - 14 * mm, "SMART ROBO KOREA  스마트로보코리아")
        canvas.setFillColor(red)
        canvas.setFont("Helvetica-BoldOblique", 14)  # 두껍고 기울인 CONFIDENTIAL
        canvas.drawRightString(W - 18 * mm, H - 15 * mm, "CONFIDENTIAL")
        canvas.setStrokeColor(colors.HexColor("#BBBBBB"))
        canvas.line(18 * mm, H - 20 * mm, W - 18 * mm, H - 20 * mm)
        canvas.setFillColor(colors.HexColor("#777777"))  # 바닥글
        canvas.setFont(font, 8)
        canvas.drawCentredString(W / 2, 10 * mm, f"스마트로보코리아 · 계약번호 {cid or '-'} · {doc_.page}쪽 · 무단 복제·배포 금지")
        canvas.restoreState()

    story = []
    for kind, *rest in blocks:
        if kind == "logo":
            if LOGO.exists():
                from reportlab.platypus import Image as RLImage
                iw, ih = _img_size(LOGO)
                story += [RLImage(str(LOGO), width=26 * mm * iw / ih, height=26 * mm), Spacer(1, 3 * mm)]
        elif kind == "break":
            story.append(PageBreak())
        elif kind == "table":
            rows = [[Paragraph(escape(v).replace("\n", "<br/>"), base) for v in r] for r in rest[0]]
            n = len(rows[0])
            widths = [40 * mm] + [(W - 36 * mm - 40 * mm) / (n - 1)] * (n - 1) if n > 2 else [35 * mm, W - 36 * mm - 35 * mm]
            if n == 3 and rest[0][0][0] == "번호":
                widths = [14 * mm, W - 36 * mm - 14 * mm - 30 * mm, 30 * mm]
            tb = Table(rows, colWidths=widths)
            tb.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#999999")),
                                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF9")),
                                    ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story += [Spacer(1, 3 * mm), tb, Spacer(1, 3 * mm)]
        else:
            story.append(Paragraph(escape(rest[0]), styles.get(kind, base)))
    SimpleDocTemplate(str(out), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=26 * mm, bottomMargin=18 * mm,
                      title="계정 정상화 컨설팅 용역 계약서", author="스마트로보코리아").build(story, onFirstPage=page, onLaterPages=page)


def _img_size(path):
    from PIL import Image
    with Image.open(path) as im:
        return im.size


def _dotum_font():
    """돋움 글꼴을 PDF 에 넣기. 맥에는 기본으로 없어서, 설치돼 있으면 쓰고 없으면 비슷한 나눔고딕을 쓴다."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    home = Path.home()
    candidates = [(d / n, i) for d in (home / "Library/Fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts/Supplemental"))
                  for n, i in (("Dotum.ttf", 0), ("dotum.ttf", 0), ("Dotum.ttc", 0), ("gulim.ttc", 2), ("NanumGothic.ttf", 0),
                               ("NanumGothic.ttc", 0))]
    for path, idx in candidates:
        if path.exists():
            try:
                pdfmetrics.registerFont(TTFont("Dotum", str(path), subfontIndex=idx))  # gulim.ttc 의 3번째(2)가 돋움
                return "Dotum"
            except Exception:
                continue
    return None


def make(key=None):
    if key:
        cid = cases.find(key)
        if not cid:
            sys.exit("그 고객을 찾지 못했어요. 목록: python3 cases.py list")
        c = cases.load()["cases"][cid]
    else:
        cid, c = "", {}
    blocks = content(c, company(), cid)
    out = _out_path(c)
    render_docx(blocks, out, cid)
    render_pdf(blocks, out.with_suffix(".pdf"), cid)  # 워드보다 나중에 만들어서 'PDF 받기' 가 이 파일을 그대로 씀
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
    elif a[:1] == ["logo"] and len(a) == 2:
        import shutil
        src = Path(a[1]).expanduser()
        if src.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            sys.exit("로고는 PNG 또는 JPG 파일로 넣어 주세요.")
        CUSTOM_LOGO.parent.mkdir(exist_ok=True)
        if src.suffix.lower() == ".png":
            shutil.copy(src, CUSTOM_LOGO)
        else:
            from PIL import Image
            Image.open(src).save(CUSTOM_LOGO)
        print("로고를 넣었어요. 이제 계약서 머리글에 로고가 들어가요.")
    elif a[:1] == ["blank"]:
        print(f"빈 계약서 양식을 만들었어요: {make()}")
    elif a:
        out = make(" ".join(a))
        print(f"계약서를 만들었어요: {out}\n(대화창 버튼으로 워드·PDF 로 받을 수 있어요. 빈칸(＿)은 채워서 보내 주세요)")
    else:
        print(__doc__)
