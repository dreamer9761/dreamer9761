#!/usr/bin/env python3
"""메일 연동 (IMAP, 읽기 전용): 네이버 메일·상담 접수용 Gmail 의 새 메일을 가져와 data/mail.db 검색 색인에 넣는다.
메일을 지우거나, 읽음 표시하거나, 보내지 않는다. 비밀번호는 맥 키체인에만 있다.
아이디가 ...@gmail.com 이면 Gmail(받은편지함·보낸편지함만), 아니면 네이버.
  python3 mailsync.py test 아이디      로그인되는지 확인
  python3 mailsync.py sync 아이디      새 메일 가져오기 (처음엔 전체, 다음부터는 새 메일만)
  python3 mailsync.py setup 주소@gmail.com   상담 접수 메일 연결 (Gmail 또는 구글 워크스페이스 회사 주소, 처음 한 번)
  python3 mailsync.py replyto help@smartrobokorea.com   보내는 메일의 답장 주소
  python3 mailsync.py forward 주소@gmail.com 앱 비밀번호 없이: 그 주소 메일을 네이버로 자동 전달해 두고 네이버에서 골라 읽기"""
import base64
import email
import imaplib
import json
import os
import re
import subprocess
import sys
from email import policy
from pathlib import Path

import mailindex

HOST = "imap.naver.com"
SERVICE = "yongyong-naver-mail"
GMAIL = {"host": "imap.gmail.com", "service": "yongyong-gmail", "prefix": "gmail", "label": "Gmail"}
NAVER = {"host": HOST, "service": SERVICE, "prefix": "naver", "label": "네이버 메일"}


def profile(user):
    """@gmail.com 이거나, 상담 접수용으로 설정한 주소(구글 워크스페이스의 회사 도메인 주소 포함)면 Gmail 방식."""
    intake = Path(__file__).resolve().parent / "data" / "intake_mail.json"
    try:
        is_intake = json.loads(intake.read_text()).get("id", "").lower() == user.lower()
    except (OSError, ValueError):
        is_intake = False
    return GMAIL if user.lower().endswith("@gmail.com") or is_intake else NAVER
SKIP = re.compile(r"휴지통|스팸|Deleted|Trash|Junk|Spam|임시보관|Drafts", re.I)
BATCH = 40
MAX_BYTES = 3_000_000  # 한 통에서 앞부분 3MB 만 (큰 첨부는 잘라도 본문은 앞에 있음)


def password(user):
    if os.environ.get("YONGYONG_NAVER_TEST_PW"):  # 대화창에서 새 비밀번호를 저장하기 전에 먼저 확인할 때만
        return os.environ["YONGYONG_NAVER_TEST_PW"]
    out = subprocess.run(["security", "find-generic-password", "-s", profile(user)["service"], "-a", user, "-w"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit("키체인에 %s 비밀번호가 없어요. 먼저 연결 설정을 해 주세요." % profile(user)["label"])
    return out.stdout.strip()


def connect(user):
    pf = profile(user)
    con = imaplib.IMAP4_SSL(pf["host"], 993, timeout=60)
    try:
        con.login(user if pf is GMAIL else user.split("@")[0], password(user))
    except imaplib.IMAP4.error as e:
        print("(로그인 실패 이유: %s)" % e, flush=True)
        print("%s에 로그인이 안 돼서 자동 연동을 멈췄어요. 로그인 실패가 쌓이면 계정이 보호조치될 수 있으니, "
              "새 앱 비밀번호로 다시 연결해 주세요." % pf["label"])
        sys.exit(2)  # 2 = 로그인 거절: 용용이가 자동 재시도를 멈춤
    return con


def utf7_decode(name):
    """IMAP 메일함 이름(수정된 UTF-7, 예: &vPSwuNO4ycDVaA-) → 한글."""
    def dec(m):
        s = m.group(1)
        if not s:
            return "&"
        s = s.replace(",", "/")
        return base64.b64decode(s + "=" * (-len(s) % 4)).decode("utf-16-be", errors="replace")
    return re.sub(r"&([^-]*)-", dec, name)


def mailboxes(con, gmail=False):
    boxes = []
    for line in con.list()[1] or []:
        line = line.decode(errors="replace") if isinstance(line, bytes) else str(line)
        m = re.match(r'\((?P<flags>[^)]*)\) (?:"[^"]*"|NIL) (?P<name>.+)$', line)
        if not m or "\\Noselect" in m["flags"] or re.search(r"\\(Trash|Junk|Drafts)", m["flags"]):
            continue
        raw = m["name"].strip().strip('"')
        if gmail:  # Gmail 은 '전체보관함'이 모든 메일을 또 담고 있어서, 받은편지함·보낸편지함만
            if raw == "INBOX" or "\\Sent" in m["flags"]:
                boxes.append(raw)
        elif not SKIP.search(utf7_decode(raw)):
            boxes.append(raw)
    return boxes


def sync(user):
    pf = profile(user)
    gmail = pf is GMAIL
    key = (lambda raw: "gmail:" + raw) if gmail else (lambda raw: raw)  # 네이버는 예전 기록 그대로
    imap, con = connect(user), mailindex.db()
    con.execute("CREATE TABLE IF NOT EXISTS imap_sync (mailbox TEXT PRIMARY KEY, validity INTEGER, last_uid INTEGER)")
    seen_ids = {r[0] for r in con.execute("SELECT msgid FROM mail WHERE msgid != ''")}
    plan = []  # (메일함, 한글 이름, 가져올 UID 목록, uidvalidity)
    for raw in mailboxes(imap, gmail):
        name = utf7_decode(raw)
        typ, _ = imap.select('"%s"' % raw, readonly=True)  # 읽기 전용: 읽음 표시가 바뀌지 않음
        if typ != "OK":
            continue
        validity = int((imap.response("UIDVALIDITY")[1] or [b"0"])[0])
        row = con.execute("SELECT validity, last_uid FROM imap_sync WHERE mailbox = ?", (key(raw),)).fetchone()
        last = row[1] if row and row[0] == validity else 0
        if row and row[0] != validity:  # 메일함이 새로 만들어졌으면 처음부터 다시
            con.execute("DELETE FROM mail WHERE path LIKE ?", ("%s:%s/%%" % (pf["prefix"], name),))
        uids = [int(u) for u in (imap.uid("search", None, "UID %d:*" % (last + 1))[1][0] or b"").split()]
        uids = [u for u in uids if u > last]
        plan.append((raw, name, uids, validity))
    total = sum(len(p[2]) for p in plan) or 1
    done = added = 0
    print("PROGRESS 0 0", flush=True)
    for raw, name, uids, validity in plan:
        imap.select('"%s"' % raw, readonly=True)
        for i in range(0, len(uids), BATCH):
            batch = uids[i:i + BATCH]
            typ, data = imap.uid("fetch", ",".join(map(str, batch)), "(BODY.PEEK[]<0.%d>)" % MAX_BYTES)
            for item in data if typ == "OK" else []:
                if not isinstance(item, tuple):
                    continue
                m = re.search(rb"UID (\d+)", item[0])
                try:
                    msg = email.message_from_bytes(item[1], policy=policy.default)
                    r = mailindex.row_of(msg, "%s:%s/%s" % (pf["prefix"], name, m.group(1).decode() if m else "?"))
                except Exception as e:  # 깨진 메일은 건너뜀
                    print("(건너뜀) %s: %s" % (name, e))
                    continue
                if r[7] and r[7] in seen_ids:  # 내려받은 백업에 이미 있는 메일
                    continue
                seen_ids.add(r[7])
                con.execute("INSERT INTO mail VALUES (?,?,?,?,?,?,?,?)", r)
                added += 1
            done += len(batch)
            con.execute("INSERT OR REPLACE INTO imap_sync VALUES (?, ?, ?)", (key(raw), validity, batch[-1]))
            con.commit()
            print("PROGRESS %d %d" % (min(99, done * 100 // total), added), flush=True)
    con.commit()
    imap.logout()
    all_mail = con.execute("SELECT count(*) FROM mail").fetchone()[0]
    print("%s 연동 완료: 새 메일 %d통을 가져왔어요. 색인에 모두 %d통이 있어요." % (pf["label"], added, all_mail))


def setup_gmail(user):
    """Gmail 앱 비밀번호를 확인한 뒤 키체인에 저장 (비밀번호는 명령줄에 드러내지 않음)."""
    import getpass
    print("1) Gmail 계정에 2단계 인증을 켜고  2) https://myaccount.google.com/apppasswords 에서 앱 비밀번호(16자리) 만들기")
    pw = re.sub(r"\s", "", getpass.getpass("   앱 비밀번호 (화면에 안 보이는 게 정상): "))
    if not re.fullmatch(r"[a-zA-Z]{16}", pw):
        sys.exit("앱 비밀번호는 영어 16자리예요 (구글 계정 비밀번호가 아니에요).")
    os.environ["YONGYONG_NAVER_TEST_PW"] = pw
    connect(user).logout()
    del os.environ["YONGYONG_NAVER_TEST_PW"]
    out = subprocess.run(["security", "-i"], input="add-generic-password -U -s %s -a %s -w %s\n" % (GMAIL["service"], user, pw),
                         capture_output=True, text=True)
    if out.returncode != 0 or "error" in (out.stdout + out.stderr).lower():
        sys.exit("맥 키체인에 저장하지 못했어요.")
    Path(__file__).resolve().parent.joinpath("data").mkdir(exist_ok=True)
    Path(__file__).resolve().parent.joinpath("data", "intake_mail.json").write_text('{"id": "%s"}\n' % user)
    print("✅ 연결됐어요: %s  → 용용이를 다시 켜면 10분마다 새 상담 메일을 확인해요." % user)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "test":
        c = connect(a[1])
        print("로그인 성공! 메일함: " + ", ".join(utf7_decode(b) for b in mailboxes(c, profile(a[1]) is GMAIL)))
        c.logout()
    elif len(a) == 2 and a[0] == "sync":
        sync(a[1])
    elif len(a) == 2 and a[0] == "replyto" and "@" in a[1]:  # 고객이 답장하면 이 주소로 (예: help@smartrobokorea.com)
        intake = Path(__file__).resolve().parent / "data" / "intake_mail.json"
        conf = json.loads(intake.read_text()) if intake.exists() else {}
        if not conf.get("id"):
            sys.exit("먼저 python3 mailsync.py setup 접수주소 로 연결해 주세요.")
        conf["reply_to"] = a[1].lower()
        intake.write_text(json.dumps(conf) + "\n")
        print("✅ 용용이가 보내는 메일에 '답장은 %s 로' 를 넣을게요." % a[1].lower())
    elif len(a) == 2 and a[0] == "forward" and "@" in a[1]:  # 앱 비밀번호 없이: 그 주소로 온 메일을 네이버로 자동 전달해서 읽기
        intake = Path(__file__).resolve().parent / "data" / "intake_mail.json"
        intake.parent.mkdir(exist_ok=True)
        intake.write_text(json.dumps({"id": a[1].lower(), "via": "naver"}) + "\n")
        print("✅ %s 로 온 메일을 네이버 메일에서 찾아 상담 접수로 처리할게요.\n"
              "   Gmail 설정 → 전달 및 POP/IMAP → 전달 주소 추가 → 네이버 주소 → 네이버로 온 확인 코드 입력 → "
              "'받은 메일 사본을 … 에게 전달' 선택 → 저장" % a[1].lower())
    elif len(a) == 2 and a[0] == "setup" and "@" in a[1]:  # Gmail 또는 구글 워크스페이스 회사 주소
        intake = Path(__file__).resolve().parent / "data" / "intake_mail.json"
        intake.parent.mkdir(exist_ok=True)
        old_id = intake.read_text() if intake.exists() else None
        intake.write_text('{"id": "%s"}\n' % a[1].lower())  # 연결 확인 동안 Gmail 방식으로 접속하도록
        try:
            setup_gmail(a[1].lower())
        except SystemExit:
            if old_id is None:
                intake.unlink(missing_ok=True)
            else:
                intake.write_text(old_id)
            raise
    else:
        print(__doc__)
