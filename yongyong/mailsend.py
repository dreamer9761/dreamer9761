#!/usr/bin/env python3
"""상담 접수 메일 계정으로 고객에게 메일 보내기 (대표님이 '보내줘' 라고 했을 때만 쓰인다).
비밀번호는 접수 Gmail 연결 때 키체인에 넣은 앱 비밀번호를 그대로 쓴다 (yongyong-gmail).
data/intake_mail.json 에 "reply_to": "help@smartrobokorea.com" 이 있으면 고객 답장이 그 주소로 가게 한다.
  python3 mailsend.py test                   보내기 연결 확인 (메일은 보내지 않음)"""
import json
import smtplib
import subprocess
import sys
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONF = HERE / "data" / "intake_mail.json"
SERVICE = "yongyong-gmail"
FROM_NAME = "스마트로보코리아"


def account():
    try:
        conf = json.loads(CONF.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        sys.exit("상담 접수 메일이 연결돼 있지 않아요 (python3 mailsync.py setup 주소).")
    out = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-a", conf["id"], "-w"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit("키체인에 접수 메일 앱 비밀번호가 없어요 (python3 mailsync.py setup 주소).")
    return conf["id"], out.stdout.strip(), conf.get("reply_to", "")


def connect():
    user, pw, _ = account()
    smtp = smtplib.SMTP("smtp.gmail.com", 587, timeout=30)
    smtp.starttls()
    smtp.login(user, pw)
    return smtp


def send(to, subject, body):
    """보내고 Message-ID 를 돌려준다."""
    user, _, reply_to = account()
    msg = EmailMessage()
    msg["From"] = formataddr((FROM_NAME, user))
    msg["To"] = to
    msg["Subject"] = subject
    if reply_to:
        msg["Reply-To"] = reply_to
    msg["Message-ID"] = make_msgid(domain=user.split("@")[1])
    msg.set_content(body)
    with connect() as smtp:
        smtp.send_message(msg)
    return msg["Message-ID"]


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        connect().quit()
        print("✅ 보내기 연결 확인 (메일은 보내지 않았어요)")
    else:
        print(__doc__)
