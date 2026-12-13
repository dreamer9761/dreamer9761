#!/usr/bin/env python3
"""연관정지 현황 엔진 (PM AI 연관계정 맵) — 용용이 pm.py 에서 연관계정 부분만 떼어 낸 단독 실행본.
PM AI 의 DB 는 절대 고치지 않는다. 읽을 때는 data/cache 로 복사본(-wal/-shm 포함)을 만들어 읽는다.
파이썬 3.9 이상, 추가 설치 없음.
  python3 assoc_engine.py setup [DB파일 또는 폴더]   연관계정 표(accounts·assoc_links)가 있는 DB 찾아 연결
                                                    (기본 /Volumes/srpm — NAS 의 PM AI 폴더)
  python3 assoc_engine.py text [검색어]             회원별 연관정지 현황 요약 (검색어: 닉네임·회사·계정번호·대표자)
  python3 assoc_engine.py json                      화면용 데이터(JSON) 그대로 출력
  python3 assoc_engine.py serve [포트] [--lan]      연관계정 맵 화면 열기 → http://127.0.0.1:18767/ (로그인 필요)
                                                    --lan: 같은 사무실 네트워크의 다른 PC 에서도 접속
  python3 assoc_engine.py passwd 아이디 비밀번호      로그인 계정 만들기·비밀번호 바꾸기 (기본 계정 ceo1)
  python3 assoc_engine.py deluser 아이디             로그인 계정 지우기"""
import datetime as dt
import hashlib
import hmac
import json
import re
import secrets
import shutil
import sqlite3
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONF = HERE / "data" / "assoc.json"
CACHE = HERE / "data" / "cache"
WEB = HERE / "web"
DEFAULT_ROOT = "/Volumes/srpm"
SKIP_DB = {"access.db"}  # 접속 권한 DB 는 연관계정과 무관
PORT = 18767  # 용용이 본체 8765, 미니앱 18766 과 겹치지 않게
USERS = HERE / "users.json"  # 로그인 계정 (비밀번호는 해시로만 저장)
SESSION_AGE = 12 * 3600
_sessions = {}  # 토큰 → (아이디, 만료 시각)
_fails = {}  # 접속 주소 → (실패 횟수, 마지막 실패 시각)


def conf():
    try:
        return json.loads(CONF.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(c):
    CONF.parent.mkdir(exist_ok=True)
    CONF.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")


def find_dbs(root):
    root = Path(root)
    if root.is_file():
        return [root]
    out = []
    for p in list(root.glob("*")) + list(root.glob("*/*")) + list(root.glob("*/*/*")):
        if p.is_file() and p.suffix.lower() in (".db", ".sqlite", ".sqlite3") and p.name not in SKIP_DB \
                and "emails" not in p.relative_to(root).parts[:1] and not p.name.startswith("."):
            out.append(p)
    out.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return sorted(out, key=lambda p: "backup" in p.name.lower())  # 운영 DB 먼저, 백업은 뒤로 (각각 최신순)


def snapshot(db):
    """원본 옆의 -wal/-shm 까지 함께 복사해서 읽기 (원본은 건드리지 않음)."""
    db = Path(db)
    CACHE.mkdir(parents=True, exist_ok=True)
    dst = CACHE / db.name
    for suffix in ("", "-wal", "-shm"):
        src = Path(str(db) + suffix)
        if src.exists():
            shutil.copy2(src, Path(str(dst) + suffix))
        elif Path(str(dst) + suffix).exists() and suffix:
            Path(str(dst) + suffix).unlink()
    con = sqlite3.connect(dst, timeout=5)
    con.execute("PRAGMA query_only = ON")
    return con


def _has_assoc(con):
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    ok = {"accounts", "assoc_links"} & names and any(
        con.execute(f'SELECT 1 FROM "{t}" LIMIT 1').fetchone() for t in ("accounts", "assoc_links") if t in names)
    return names if ok else None


def setup(target=DEFAULT_ROOT):
    if not Path(target).exists():
        sys.exit(f"{target} 이(가) 없어요. NAS 의 srpm 을 먼저 연결하거나 DB 파일 경로를 주세요.")
    report = []
    for db in find_dbs(target):
        try:
            names = _has_assoc(snapshot(db))
            report.append(f"{db.name}: {'✅ 연관계정 표 있음' if names else '연관계정 표 없음'}")
            if names:
                save({"db": str(db), "root": str(target if Path(target).is_dir() else Path(target).parent)})
                return str(db), report
        except (sqlite3.Error, OSError) as e:
            report.append(f"{db.name}: 읽지 못함 ({e})")
    return None, report


def _assoc_db():
    """연결해 둔 DB → 없거나 비었으면 같은 폴더에서 가장 최근 것."""
    c = conf()
    if not c.get("db"):
        sys.exit("연관계정 DB 가 아직 연결되지 않았어요 (python3 assoc_engine.py setup [DB파일 또는 폴더]).")
    cands = [Path(c["db"])] + [d for d in find_dbs(c.get("root", DEFAULT_ROOT)) if str(d) != c["db"]] \
        if Path(c.get("root", DEFAULT_ROOT)).exists() else [Path(c["db"])]
    for db in cands:
        try:
            con = snapshot(db)
            names = _has_assoc(con)
            if names:
                return con, names, db
        except (sqlite3.Error, OSError):
            continue
    return None, set(), None


def _yes(v):
    return bool(v) and str(v).strip().upper() not in ("0", "N", "FALSE", "NO", "")


def assoc_map():
    """회원별 연관계정 현황: 크몽 회원(닉네임)마다 본인 계정(accounts) + 연관 계정(assoc_links),
    계정별 정지 유형·정상화 여부(account_meta, account_mail_status). 같은 대표자로 이어진 회원도 표시."""
    con, names, db = _assoc_db()
    if not con:
        return {"ok": False, "error": "회원별 계정 표(accounts·assoc_links)를 찾지 못했어요."}
    cols = lambda t: {r[1] for r in con.execute(f'PRAGMA table_info("{t}")')}  # noqa: E731
    meta = {}
    if "account_meta" in names:
        for acode, stype, reasons, resolved, rdate in con.execute(
                "SELECT acode, suspension_type, suspension_reasons, resolved, resolved_date FROM account_meta"):
            meta[str(acode)] = {"stype": stype or "", "reasons": reasons or "", "resolved": _yes(resolved), "rdate": rdate or ""}
    if "account_mail_status" in names and {"status", "susp_date", "rel_date", "days_label"} <= cols("account_mail_status"):
        for acode, st, sd, rd, dl in con.execute("SELECT acode, status, susp_date, rel_date, days_label FROM account_mail_status"):
            m = meta.setdefault(str(acode), {"stype": "", "reasons": "", "resolved": False, "rdate": ""})
            m.update(mail_status=st or "", susp_date=sd or "", days=dl or "")
            if rd and not m["resolved"] and re.search(r"해제|정상|복구|완료", str(st or "")):
                m.update(resolved=True, rdate=rd)
    info = {}
    if "members" in names and {"nickname"} <= cols("members"):
        mc = cols("members")
        sel = ", ".join(c if c in mc else "''" for c in ("nickname", "customer_type", "service", "progress_stage"))
        for nick, ctype, service, stage in con.execute(f"SELECT {sel} FROM members"):
            if nick:
                info[nick] = {"type": ctype or "", "service": service or "", "stage": stage or ""}
    clusters, ceo_to, seen = {}, {}, set()

    def add(acode, nick, company, ceo, reason, assoc, source):
        acode = str(acode or "")
        key = nick or f"(닉네임 없음) {company or acode}"
        if (key, acode or company) in seen:
            return
        seen.add((key, acode or company))
        clusters.setdefault(key, []).append({"acode": acode, "company": company or "", "ceo": ceo or "", "reason": reason or "",
                                             "assoc": assoc, "source": source or "", **meta.get(acode, {})})
        if ceo:
            ceo_to.setdefault(ceo, set()).add(key)

    if "accounts" in names:  # 회원 본인 계정
        for acode, nick, company, ceo, reason in con.execute(
                "SELECT account_id, member_nick, company, ceo, reason FROM accounts"):
            add(acode, nick, company, ceo, reason, False, "본인")
    if "assoc_links" in names:  # 연관 계정
        for acode, nick, company, ceo, reason, is_assoc, source in con.execute(
                "SELECT acode, member_nick, company, ceo, reason, is_assoc, source FROM assoc_links"):
            add(acode, nick, company, ceo, reason, _yes(is_assoc), source or "연관")
    shared = [{"ceo": ceo, "nicks": sorted(n)} for ceo, n in ceo_to.items() if len(n) > 1]
    out = [{"nick": k, "info": info.get(k, {}), "accounts": v}
           for k, v in sorted(clusters.items(), key=lambda kv: (-len(kv[1]), kv[0]))]
    return {"ok": True, "generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "source": Path(db).name,
            "backup": "backup" in Path(db).name.lower(), "clusters": out, "shared_ceo": shared,
            "accounts": sum(len(v) for v in clusters.values())}


def assoc_text(q=""):
    """글 요약: q 가 회원 닉네임·회사·계정번호·대표자면 그 회원만, 없으면 전체 요약."""
    d = assoc_map()
    if not d.get("ok"):
        return d.get("error", "연관계정 표를 읽지 못했어요.")
    bad = lambda a: not a.get("resolved") and (a.get("stype") or a.get("reasons") or a.get("mail_status"))  # noqa: E731
    q = (q or "").strip().lower()
    hit = [c for c in d["clusters"] if q and q in (c["nick"] + " " + " ".join(
        f'{a["acode"]} {a["company"]} {a["ceo"]}' for a in c["accounts"])).lower()]
    if hit:
        out = []
        for c in hit[:5]:
            out.append(f'👤 {c["nick"]} (계정 {len(c["accounts"])}개)')
            for a in c["accounts"]:
                st = f'정상화 {a.get("rdate", "")}' if a.get("resolved") else (a.get("stype") or a.get("reasons") or a.get("mail_status") or "-")
                out.append(f'  · {"본인" if a["source"] == "본인" else "연관"} {a["acode"]} {a["company"]} — {st} {a.get("days", "") if bad(a) else ""}'.rstrip())
        return "\n".join(out)
    total = d["accounts"]
    nbad = sum(1 for c in d["clusters"] for a in c["accounts"] if bad(a))
    nok = sum(1 for c in d["clusters"] for a in c["accounts"] if a.get("resolved"))
    top = [f'{c["nick"]} {len(c["accounts"])}개(정지 {sum(1 for a in c["accounts"] if bad(a))})' for c in d["clusters"][:8]]
    lines = [f'🕸️ 회원별 연관계정 현황 ({d["generated"]} 기준{" · 백업" if d["backup"] else ""})',
             f'회원 {len(d["clusters"])}명 · 계정 {total}개 · 정상화 {nok} · 정지 {nbad}',
             "계정 많은 회원: " + ", ".join(top)]
    if d["shared_ceo"]:
        lines.append("⚠️ 같은 대표자가 여러 회원에 걸친 경우: " + ", ".join(f'{x["ceo"]}({"/".join(x["nicks"])})' for x in d["shared_ceo"][:6]))
    if q:
        lines.insert(0, f"'{q}' 에 해당하는 회원은 찾지 못했어요.")
    return "\n".join(lines)


def _hash(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()


def users():
    try:
        return json.loads(USERS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def passwd(uid, pw):
    u = users()
    salt = secrets.token_hex(16)
    u[uid] = {"salt": salt, "hash": _hash(pw, salt)}
    USERS.write_text(json.dumps(u, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def check_login(uid, pw):
    rec = users().get(uid)
    return bool(rec) and hmac.compare_digest(_hash(pw, rec["salt"]), rec["hash"])


def new_session(uid):
    tok = secrets.token_urlsafe(32)
    _sessions[tok] = (uid, time.time() + SESSION_AGE)
    return tok


def session_user(cookie):
    for part in (cookie or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == "assoc_sid":
            hit = _sessions.get(v)
            if hit and hit[1] > time.time():
                return hit[0]
    return None


FILES = {"assoc.html": "text/html", "login.html": "text/html", "icon.png": "image/png"}
PUBLIC = {"login.html", "icon.png"}  # 로그인 없이 열리는 것


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json", headers=()):
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if not ctype.startswith("image/") else ""))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _user(self):
        return session_user(self.headers.get("Cookie"))

    def do_GET(self):
        name = self.path.split("?")[0].lstrip("/") or "assoc.html"
        if name not in FILES:
            return self._send(404, b"{}")
        if name not in PUBLIC and not self._user():
            return self._send(302, b"", "text/plain", [("Location", "/login.html")])
        self._send(200, (WEB / name).read_bytes(), FILES[name])

    def _login(self):
        ip = self.client_address[0]
        n, last = _fails.get(ip, (0, 0))
        if n >= 5 and time.time() - last < 300:  # 5번 틀리면 5분 쉬기
            return self._send(429, '{"ok": false, "error": "5번 틀려서 5분 뒤에 다시 해 주세요."}'.encode())
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(min(length, 10_000)) or b"{}")
        except ValueError:
            body = {}
        uid, pw = str(body.get("id", "")).strip(), str(body.get("pw", ""))
        if not check_login(uid, pw):
            _fails[ip] = (n + 1 if time.time() - last < 300 else 1, time.time())
            return self._send(401, '{"ok": false, "error": "아이디나 비밀번호가 맞지 않아요."}'.encode())
        _fails.pop(ip, None)
        cookie = f"assoc_sid={new_session(uid)}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_AGE}"
        self._send(200, b'{"ok": true}', headers=[("Set-Cookie", cookie)])

    def do_POST(self):
        if self.path == "/login":
            return self._login()
        if self.path == "/logout":
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == "assoc_sid":
                    _sessions.pop(v, None)
            return self._send(200, b'{"ok": true}', headers=[("Set-Cookie", "assoc_sid=; Path=/; Max-Age=0")])
        if self.path != "/assoc/data":
            return self._send(404, b"{}")
        if not self._user():
            return self._send(401, b'{"ok": false, "error": "login"}')
        try:
            result = assoc_map()
        except SystemExit as e:
            result = {"ok": False, "error": str(e)}
        except Exception as e:
            result = {"ok": False, "error": str(e)}
        self._send(200, json.dumps(result, ensure_ascii=False, default=str).encode())


def serve(port=PORT, lan=False):
    # 기본은 이 기계 안에서만. --lan 이면 사무실 네트워크에도 열림 (인터넷 공유기 포트포워딩은 하지 말 것)
    if not users():
        sys.exit("로그인 계정이 없어요: python3 assoc_engine.py passwd 아이디 비밀번호")
    srv = ThreadingHTTPServer(("0.0.0.0" if lan else "127.0.0.1", port), Handler)
    print(f"연관계정 맵: http://127.0.0.1:{port}/  (끄기: Ctrl+C)")
    if lan:
        import socket
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("10.255.255.255", 1))
                print(f"다른 PC 에서: http://{s.getsockname()[0]}:{port}/")
        except OSError:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else ""
    if cmd == "setup":
        db, report = setup(a[1] if len(a) > 1 else conf().get("root", DEFAULT_ROOT))
        print("\n".join(report))
        print(f"\n✅ 연결: {db}" if db else "\n❌ 연관계정 표(accounts·assoc_links)가 있는 DB 를 찾지 못했어요.")
    elif cmd == "text":
        print(assoc_text(" ".join(a[1:])))
    elif cmd == "json":
        print(json.dumps(assoc_map(), ensure_ascii=False, indent=1, default=str))
    elif cmd == "serve":
        nums = [x for x in a[1:] if x.isdigit()]
        serve(int(nums[0]) if nums else PORT, "--lan" in a)
    elif cmd == "passwd" and len(a) == 3:
        passwd(a[1], a[2])
        print(f"✅ 계정 {a[1]} 저장 (켜져 있는 serve 에도 바로 적용)")
    elif cmd == "deluser" and len(a) == 2:
        u = users()
        print(f"✅ {a[1]} 삭제" if u.pop(a[1], None) else "그런 계정이 없어요.")
        USERS.write_text(json.dumps(u, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    else:
        print(__doc__)
