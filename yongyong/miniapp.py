#!/usr/bin/env python3
"""텔레그램 미니앱 '현황보기': 텔레그램 안에서 과제 현황·연관계정 맵을 팝업으로 연다 (용용이 로그인 없이).
- 용용이 본체(8765)와 따로 도는 작은 서버(18766). 이 두 페이지와 그 데이터만 내보낸다.
- 누가 열었는지는 텔레그램이 서명해 준 정보(initData)를 봇 토큰으로 확인한다.
  용용이에 등록한 사람이거나, 등록한 단체방(스마트로보코리아)의 구성원만 데이터를 받는다.
- 밖(휴대폰 텔레그램)에서 열 수 있게 Tailscale Funnel 로 이 서버만 https://<맥미니>.ts.net:8443 에 연다.
  python3 miniapp.py setup     주소 열기 + 텔레그램 메뉴 버튼 등록 + BotFather 설정 안내
  python3 miniapp.py url       미니앱 주소 보기"""
import hashlib
import hmac
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl

import pm
import telegram_bot

HERE = Path(__file__).resolve().parent
FACE_DIR = HERE / "face"
PORT = 18766  # 8766 은 맥미니의 다른 프로그램(예전 비서)이 쓰고 있어서 피함
PUBLIC_PORT = 8443
FILES = {"pm.html": "text/html", "assoc.html": "text/html", "tg.js": "text/javascript", "icon.png": "image/png"}
MAX_AGE = 24 * 3600
CONF = HERE / "data" / "miniapp.json"  # setup 을 한 번 하면 생김 → 용용이를 켤 때마다 주소를 다시 연다
_member_cache = {}  # uid → (허용 여부, 확인 시각)


def verify(init_data):
    """텔레그램이 서명한 initData 확인 → 사용자 정보(dict) 또는 None."""
    tok = telegram_bot.token()
    if not tok or not init_data:
        return None
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    got = pairs.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", tok.encode(), hashlib.sha256).digest()
    if not got or not hmac.compare_digest(hmac.new(secret, check.encode(), hashlib.sha256).hexdigest(), got):
        return None
    if time.time() - int(pairs.get("auth_date") or 0) > MAX_AGE:
        return None
    try:
        return json.loads(pairs.get("user") or "{}") or None
    except ValueError:
        return None


def allowed(uid):
    """용용이에 등록한 사람, 또는 등록한 단체방의 구성원."""
    uid = str(uid)
    c = telegram_bot.conf()
    if uid in c["allowed"]:
        return True
    hit = _member_cache.get(uid)
    if hit and time.time() - hit[1] < 600:
        return hit[0]
    ok = False
    for gid in c["groups"]:
        try:
            st = telegram_bot.api("getChatMember", timeout=10, chat_id=int(gid), user_id=int(uid))
            if st.get("status") in ("creator", "administrator", "member") or st.get("is_member"):
                ok = True
                break
        except Exception:
            continue
    _member_cache[uid] = (ok, time.time())
    return ok


ROUTES = {"/pm/data": lambda b: pm.page_data(), "/pm/case": lambda b: pm.page_case(b.get("id")),
          "/assoc/data": lambda b: pm.assoc_map()}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if not ctype.startswith("image/") else ""))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        name = self.path.split("?")[0].lstrip("/") or "pm.html"
        if name == "ping":  # 이 서버가 맞는지 확인용
            return self._send(200, b'{"miniapp": true}')
        if name not in FILES:
            return self._send(404, b"{}")
        self._send(200, (FACE_DIR / name).read_bytes(), FILES[name])

    def do_POST(self):
        route = ROUTES.get(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        if not route or length > 100_000:
            return self._send(404, b"{}")
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            body = {}
        user = verify(self.headers.get("X-Tg-Init", ""))
        if not user:
            return self._send(401, b'{"ok": false, "error": "telegram"}')
        if not allowed(user.get("id")):
            return self._send(403, b'{"ok": false, "error": "not allowed"}')
        try:
            result = route(body)
        except SystemExit as e:
            result = {"ok": False, "error": str(e)}
        except Exception as e:
            result = {"ok": False, "error": str(e)}
        self._send(200, json.dumps(result, ensure_ascii=False, default=str).encode())


def start():
    """용용이가 켜질 때 함께 (이미 떠 있으면 조용히 넘어감)."""
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        return False
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return True


def _ts():
    for ts in ("tailscale", "/Applications/Tailscale.app/Contents/MacOS/Tailscale"):
        try:
            subprocess.run([ts, "version"], capture_output=True, timeout=10)
            return ts
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def url():
    ts = _ts()
    if not ts:
        return ""
    try:
        out = subprocess.run([ts, "status", "--json"], capture_output=True, text=True, timeout=10).stdout
        name = json.loads(out)["Self"]["DNSName"].rstrip(".")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return ""
    return f"https://{name}:{PUBLIC_PORT}/pm.html" if name else ""


def alive():
    """이 포트에서 돌고 있는 게 용용이 미니앱 서버인지."""
    import urllib.request
    try:
        return b"miniapp" in urllib.request.urlopen(f"http://127.0.0.1:{PORT}/ping", timeout=3).read()
    except Exception:
        return False


def open_funnel():
    """이 서버(18766)만 인터넷에서 열기. 처음엔 Tailscale 관리 화면에서 Funnel 허용이 필요할 수 있다."""
    ts = _ts()
    if not ts:
        return False, "Tailscale 이 설치돼 있지 않아요."
    p = subprocess.run([ts, "funnel", "--bg", f"--https={PUBLIC_PORT}", f"http://127.0.0.1:{PORT}"],
                       capture_output=True, text=True, timeout=60)
    msg = (p.stdout + p.stderr).strip()
    return p.returncode == 0, msg


def set_menu_buttons(app_url):
    """개인 대화창 입력칸 왼쪽 메뉴 버튼을 '현황보기' 미니앱으로 (등록한 사람 모두)."""
    n = 0
    for uid in telegram_bot.conf()["allowed"]:
        try:
            telegram_bot.api("setChatMenuButton", timeout=10, chat_id=int(uid),
                             menu_button={"type": "web_app", "text": "현황보기", "web_app": {"url": app_url}})
            n += 1
        except Exception as e:
            print(f"  (메뉴 버튼 실패 {uid}: {e})")
    return n


def app_url():
    try:
        return json.loads(CONF.read_text())["url"]
    except (OSError, ValueError, KeyError):
        return ""


def group_link(param="pm"):
    """단체방에서 미니앱을 여는 링크 (BotFather 에서 Main Mini App 을 켜 둔 뒤에 동작)."""
    me = telegram_bot.bot_username()
    return f"https://t.me/{me}?startapp={param}" if me else ""


def setup():
    start()
    if not alive():
        print(f"❌ {PORT}번 자리를 다른 프로그램이 쓰고 있어요: lsof -iTCP:{PORT} -sTCP:LISTEN 결과를 보여 주세요.")
        return
    ok, msg = open_funnel()
    if not ok:
        print("❌ 인터넷 주소를 열지 못했어요:\n" + msg)
        print("\n위에 https://login.tailscale.com/... 주소가 있으면 크롬에서 열어 'Enable Funnel' 을 누른 뒤 다시 실행해 주세요.")
        return
    app_url = url()
    CONF.parent.mkdir(exist_ok=True)
    CONF.write_text(json.dumps({"url": app_url}) + "\n")
    print(f"✅ 미니앱 주소: {app_url}")
    print(f"✅ 개인 대화창 메뉴 버튼 '현황보기' 등록: {set_menu_buttons(app_url)}명")
    me = telegram_bot.bot_username()
    print(f"""
단체방(스마트로보코리아)에서도 팝업으로 열리게, 텔레그램에서 @BotFather 에게 딱 한 번:
  1) /mybots → @{me} 선택 → Bot Settings → Configure Mini App → Enable Mini App
  2) 주소를 물으면 이걸 붙여 넣기:  {app_url}
그다음 단체방에서 '비서야 현황보기' 라고 하면 버튼이 올라와요 (길게 눌러 '고정' 하면 방 위에 늘 떠 있어요).""")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["setup"]:
        setup()
    elif a == ["url"]:
        print(url() or "Tailscale 주소를 찾지 못했어요.")
    else:
        print(__doc__)
