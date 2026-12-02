#!/usr/bin/env python3
"""PM AI(윈도우 sellerai, NAS srpm 폴더)의 과제 진행현황을 읽기 전용으로 가져와 용용이와 통합한다.
PM AI 파일은 절대 고치지 않는다. 읽을 때는 data/pm_cache 로 복사본을 만들어 읽는다 (PM AI 가 쓰는 중에도 안전).
  python3 pm.py setup [폴더]      srpm 에서 진행현황 데이터베이스를 찾아 연결 (기본 /Volumes/srpm)
  python3 pm.py schema            찾은 데이터베이스들의 표·칸 목록 (내용 없이)
  python3 pm.py status            과제 현황 요약 (상태별, 최근 변경, 마감 지남)
  python3 pm.py list [상태]       과제 목록
  python3 pm.py show 번호         과제 하나 자세히 (+ 연결된 메일 첨부 수)
  python3 pm.py search 검색어     과제·메일 첨부 글자에서 찾기"""
import datetime as dt
import json
import re
import shutil
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONF = HERE / "data" / "pm.json"
CACHE = HERE / "data" / "pm_cache"
DEFAULT_ROOT = "/Volumes/srpm"
SKIP_DB = {"access.db"}  # 접속 권한 DB 는 과제가 아님
ROLES = {  # 칸 이름에 이런 말이 들어 있으면 그 역할로 본다 (영어·한글)
    "id": ("case_id", "id", "no", "번호"),
    "title": ("title", "subject", "name", "case_name", "project", "과제", "제목", "건명"),
    "customer": ("customer", "client", "company", "seller", "account", "nickname", "고객", "회사", "업체", "상호", "셀러"),
    "status": ("status", "state", "상태"),
    "stage": ("stage", "step", "phase", "progress", "단계", "진행"),
    "platform": ("platform", "channel", "market", "플랫폼"),
    "due": ("due", "deadline", "until", "expire", "마감", "기한"),
    "updated": ("updated", "modified", "last", "changed", "수정", "변경"),
    "created": ("created", "opened", "received", "start", "접수", "생성"),
    "owner": ("owner", "assignee", "manager", "담당"),
    "note": ("memo", "note", "summary", "next", "todo", "메모", "요약", "다음"),
}
DONE_WORDS = ("완료", "종료", "해결", "복구", "done", "closed", "resolved", "complete")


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
    con = sqlite3.connect(dst, timeout=5)  # 복사본(우리 것)이라 열어도 원본에는 영향 없음 — WAL 내용까지 반영됨
    con.execute("PRAGMA query_only = ON")
    return con


def tables(con):
    out = []
    for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{name}")')]
        n = con.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
        out.append((name, cols, n))
    return out


def guess(cols):
    """칸 이름으로 역할 맞추기."""
    found = {}
    for role, words in ROLES.items():
        for col in cols:
            low = col.lower()
            if col in found.values():
                continue
            if role == "id" and low not in ("id", "case_id", "no", "번호"):
                continue
            if any(w in low for w in words):
                found[role] = col
                break
    return found


PM_AI_MAP = {"id": "id", "title": "report_type", "customer": "company_name", "status": "status", "stage": "ai_stage",
             "group": "ai_stage_group", "due": "next_action_date", "updated": "updated_at", "created": "received_at",
             "note": "ai_next_action", "waiting": "ai_waiting_on", "summary": "ai_summary", "round": "ai_round_no",
             "seller": "seller_id", "next": "next_action"}


def score(name, cols, n):
    if name == "cases" and {"ai_stage", "company_name", "next_action_date"} <= set(cols):
        return 100 + (1 if n else -50), {k: v for k, v in PM_AI_MAP.items() if v in cols}
    g = guess(cols)
    s = sum(w for role, w in (("status", 3), ("stage", 3), ("title", 2), ("customer", 2), ("due", 1), ("updated", 1)) if role in g)
    if re.search(r"case|project|task|job|과제|사건|건", name, re.I):
        s += 3
    if re.search(r"mail|attach|log|audit|state|fetch", name, re.I):
        s -= 3
    return s + (1 if n else -5), g


def setup(root=DEFAULT_ROOT):
    if not Path(root).is_dir():
        sys.exit(f"{root} 폴더가 없어요. NAS 의 srpm 을 먼저 연결해 주세요 (Finder → 서버에 연결 → smb://NAS주소/srpm).")
    best = None
    report = []
    dbs = find_dbs(root)
    live = [d for d in dbs if "backup" not in d.name.lower()]
    backups = [d for d in dbs if "backup" in d.name.lower()]
    for db in live + backups[:1]:  # 운영 DB 들과 가장 최근 백업 하나만 살펴봄
        try:
            con = snapshot(db)
            for name, cols, n in tables(con):
                s, g = score(name, cols, n)
                report.append(f"{db.name} · {name} ({n}행) 점수 {s}")
                if not best or s > best[0]:
                    best = (s, str(db), name, g, n)
        except sqlite3.DatabaseError as e:
            report.append(f"{db.name}: 읽지 못함 ({e})")
    att = next((str(p) for p in dbs if p.name == "attachment_text.db"), "")
    c = conf()
    c.update(root=str(root), attachments=att)
    if best and best[0] >= 3:
        c.update(db=best[1], table=best[2], map=best[3], rows=best[4], backup_only="backup" in Path(best[1]).name.lower())
    save(c)
    return c, report


def _rows(where="", args=(), order=None, limit=None):
    c = conf()
    if not c.get("db"):
        sys.exit("PM AI 데이터베이스가 아직 연결되지 않았어요 (python3 pm.py setup).")
    con = snapshot(c["db"])
    con.row_factory = sqlite3.Row
    m = c["map"]
    order = order or (m.get("updated") or m.get("created") or m.get("id") or "rowid")
    sql = f'SELECT rowid AS _rowid, * FROM "{c["table"]}" {where} ORDER BY "{order}" DESC' if order != "rowid" else \
        f'SELECT rowid AS _rowid, * FROM "{c["table"]}" {where} ORDER BY rowid DESC'
    if limit:
        sql += f" LIMIT {int(limit)}"
    return [dict(r) for r in con.execute(sql, args)], m


def label(r, m):
    pid = r.get(m.get("id")) if m.get("id") else r["_rowid"]
    parts = [f"#{pid}", str(r.get(m["title"]) or "") if m.get("title") else "",
             f"({r.get(m['customer'])})" if m.get("customer") and r.get(m["customer"]) else ""]
    st = " · ".join(str(r.get(m[k])) for k in ("status", "stage") if m.get(k) and r.get(m[k]))
    return " ".join(p for p in parts if p) + (f" — {st}" if st else "")


def is_done(r, m):
    text = " ".join(str(r.get(m[k]) or "") for k in ("status", "stage", "group") if m.get(k)).lower()
    return any(w in text for w in DONE_WORDS)


def overdue(r, m):
    if not m.get("due") or not r.get(m["due"]) or is_done(r, m):
        return False
    try:
        return dt.date.fromisoformat(str(r[m["due"]])[:10]) < dt.date.today()
    except ValueError:
        return False


def _date(v):
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


def status_pm(rows, m):
    today = dt.date.today()
    active = [r for r in rows if not is_done(r, m)]
    group = {}
    for r in active:
        k = str(r.get(m["group"]) or r.get(m.get("stage")) or "단계 없음")
        group[k] = group.get(k, 0) + 1
    waiting = {}
    for r in active:
        k = str(r.get(m.get("waiting", "")) or "-")
        waiting[k] = waiting.get(k, 0) + 1
    late = [r for r in active if _date(r.get(m.get("due"))) and _date(r[m["due"]]) < today]
    soon = [r for r in active if _date(r.get(m.get("due"))) and today <= _date(r[m["due"]]) <= today + dt.timedelta(days=7)]
    note = lambda r: f" → {r.get(m['note'])}" if m.get("note") and r.get(m["note"]) else ""  # noqa: E731
    due = lambda r: f" ({r.get(m['due'])})" if m.get("due") and r.get(m["due"]) else ""  # noqa: E731
    src = "  ※ 10월 백업 기준 — PM AI 운영 DB 를 읽지 못했어요" if conf().get("backup_only") else ""
    lines = [f"🗂️ PM AI 과제 {len(rows)}건 · 진행 중 {len(active)}건{src}",
             "단계별: " + ", ".join(f"{k} {v}" for k, v in sorted(group.items(), key=lambda x: -x[1])[:8]),
             "누구 차례: " + ", ".join(f"{k} {v}" for k, v in sorted(waiting.items(), key=lambda x: -x[1])[:5])]
    if late:
        lines.append(f"⚠️ 다음 할 일 날짜 지남 {len(late)}건:\n" + "\n".join("· " + label(r, m) + note(r) + due(r) for r in late[:8]))
    if soon:
        lines.append(f"📅 이번 주 할 일 {len(soon)}건:\n" + "\n".join("· " + label(r, m) + note(r) + due(r) for r in soon[:8]))
    return "\n".join(lines)


def status():
    rows, m = _rows()
    if m.get("group"):
        return status_pm(rows, m)
    by = {}
    for r in rows:
        key = str(r.get(m["status"]) or r.get(m.get("stage", "")) or "상태 없음") if m.get("status") or m.get("stage") else "전체"
        by[key] = by.get(key, 0) + 1
    active = [r for r in rows if not is_done(r, m)]
    late = [r for r in active if overdue(r, m)]
    lines = [f"🗂️ PM AI 과제 {len(rows)}건 (진행 중 {len(active)}건)",
             "상태별: " + ", ".join(f"{k} {v}" for k, v in sorted(by.items(), key=lambda x: -x[1]))]
    if late:
        lines.append("⚠️ 마감 지남: " + "; ".join(label(r, m) for r in late[:8]))
    lines.append("최근 진행 중 과제:\n" + "\n".join("· " + label(r, m) for r in active[:10]))
    return "\n".join(lines)


def listing(state=""):
    rows, m = _rows()
    if state:
        rows = [r for r in rows if state in " ".join(str(r.get(m[k]) or "") for k in ("status", "stage") if m.get(k))]
    return "\n".join(label(r, m) for r in rows[:60]) or "해당 과제가 없어요."


def show(key):
    rows, m = _rows()
    r = next((x for x in rows if str(x.get(m.get("id"), x["_rowid"])) == str(key).lstrip("#")), None)
    if not r:
        return "그 번호의 과제가 없어요."
    out = [label(r, m)] + [f"{k}: {v}" for k, v in r.items() if k != "_rowid" and v not in (None, "") and len(str(v)) < 300]
    cid = r.get(m.get("id"), r["_rowid"])
    try:
        con = snapshot(conf()["db"])
        tl = con.execute("SELECT entry_date, stage, content, result FROM timeline_entries WHERE case_id = ? "
                         "ORDER BY entry_date DESC, seq DESC LIMIT 5", (cid,)).fetchall()
        if tl:
            out.append("최근 진행 기록:\n" + "\n".join(f"· {d} [{st}] {str(c)[:80]} {('→ ' + str(res)) if res else ''}" for d, st, c, res in tl))
        n = con.execute("SELECT count(*) FROM emails WHERE case_id = ?", (cid,)).fetchone()[0]
        out.append(f"연결된 메일: {n}통")
    except sqlite3.Error:
        pass
    att = conf().get("attachments")
    if att and Path(att).exists():
        n = snapshot(att).execute("SELECT count(*) FROM attachment_text WHERE case_id = ?", (cid,)).fetchone()[0]
        out.append(f"연결된 메일 첨부: {n}개")
    return "\n".join(out)


def search(q):
    rows, m = _rows()
    words = [w.lower() for w in re.findall(r"[0-9A-Za-z가-힣]{2,}", q)]
    hits = [label(r, m) for r in rows if all(w in " ".join(str(v) for v in r.values()).lower() for w in words)][:20]
    out = ["[과제]"] + (hits or ["없음"])
    att = conf().get("attachments")
    if att and Path(att).exists() and words:
        con = snapshot(att)
        cond = " AND ".join(["(text LIKE ? OR filename LIKE ?)"] * len(words))
        args = [a for w in words for a in (f"%{w}%", f"%{w}%")]
        rows2 = con.execute(f"SELECT case_id, filename, substr(text, 1, 100) FROM attachment_text WHERE {cond} LIMIT 10", args).fetchall()
        out += ["[메일 첨부]"] + [f"과제 #{cid} · {fn} · {t.replace(chr(10), ' ')}" for cid, fn, t in rows2] if rows2 else ["[메일 첨부] 없음"]
    return "\n".join(out)


# ── 텔레그램 버튼으로 여는 페이지용 데이터 (전화·이메일·주소는 넣지 않음) ──
def page_data():
    rows, m = _rows()
    g = lambda r, k: r.get(m[k]) if m.get(k) else None  # noqa: E731
    out = []
    for r in rows:
        done = is_done(r, m)
        if done and len(out) > 400:
            continue
        out.append({"id": g(r, "id") or r["_rowid"], "company": g(r, "customer") or "", "type": g(r, "title") or "",
                    "status": g(r, "status") or "", "stage": g(r, "stage") or "", "group": g(r, "group") or "",
                    "waiting": g(r, "waiting") or "", "next": g(r, "note") or g(r, "next") or "",
                    "due": str(g(r, "due") or "")[:10], "updated": str(g(r, "updated") or "")[:16], "done": done,
                    "round": g(r, "round") or ""})
    return {"ok": True, "generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "backup_only": bool(conf().get("backup_only")),
            "today": dt.date.today().isoformat(), "cases": out}


def page_case(cid):
    rows, m = _rows()
    r = next((x for x in rows if str(x.get(m.get("id"), x["_rowid"])) == str(cid)), None)
    if not r:
        return {"ok": False}
    skip = {"_rowid", "raw_json"}
    fields = {k: v for k, v in r.items() if k not in skip and v not in (None, "") and len(str(v)) < 2000}
    timeline, mails = [], 0
    try:
        con = snapshot(conf()["db"])
        timeline = [{"date": d, "stage": st, "content": c, "result": res} for d, st, c, res in con.execute(
            "SELECT entry_date, stage, content, result FROM timeline_entries WHERE case_id = ? ORDER BY entry_date DESC, seq DESC LIMIT 60", (cid,))]
        mails = con.execute("SELECT count(*) FROM emails WHERE case_id = ?", (cid,)).fetchone()[0]
    except sqlite3.Error:
        pass
    return {"ok": True, "fields": fields, "timeline": timeline, "mails": mails}


def assoc_map():
    """연관계정 맵: 크몽 회원(닉네임)마다 연결된 판매 계정들 + 계정 상태(정지 유형·정상화 여부). 같은 대표자로 이어진 회원도 표시."""
    c = conf()
    if not c.get("db"):
        sys.exit("PM AI 데이터베이스가 아직 연결되지 않았어요 (python3 pm.py setup).")
    con = snapshot(c["db"])
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "assoc_links" not in names:
        return {"ok": False, "error": "연관계정 표(assoc_links)가 없어요."}
    meta = {}
    if "account_meta" in names:
        for acode, stype, reasons, resolved, rdate in con.execute(
                "SELECT acode, suspension_type, suspension_reasons, resolved, resolved_date FROM account_meta"):
            meta[acode] = {"stype": stype or "", "reasons": reasons or "", "resolved": bool(resolved) and str(resolved) not in ("0", "N", "false"),
                           "rdate": rdate or ""}
    clusters, ceo_to = {}, {}
    for acode, nick, company, ceo, reason, is_assoc, source in con.execute(
            "SELECT acode, member_nick, company, ceo, reason, is_assoc, source FROM assoc_links"):
        key = nick or f"(닉네임 없음) {company or acode}"
        acc = {"acode": acode or "", "company": company or "", "ceo": ceo or "", "reason": reason or "",
               "assoc": bool(is_assoc) and str(is_assoc) not in ("0", "N", "false"), "source": source or "", **meta.get(acode, {})}
        clusters.setdefault(key, []).append(acc)
        if ceo:
            ceo_to.setdefault(ceo, set()).add(key)
    shared = [{"ceo": ceo, "nicks": sorted(n)} for ceo, n in ceo_to.items() if len(n) > 1]  # 같은 대표자가 여러 회원에 걸친 경우
    out = [{"nick": k, "accounts": v} for k, v in sorted(clusters.items(), key=lambda kv: -len(kv[1]))]
    return {"ok": True, "generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "clusters": out, "shared_ceo": shared}


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else ""
    if cmd == "setup":
        c, report = setup(a[1] if len(a) > 1 else conf().get("root", DEFAULT_ROOT))
        print("\n".join(report))
        if c.get("db"):
            print(f"\n✅ 연결: {Path(c['db']).name} · {c['table']} ({c['rows']}건)\n칸 역할: {json.dumps(c['map'], ensure_ascii=False)}")
        else:
            print("\n❌ 과제 진행현황으로 보이는 표를 찾지 못했어요. 위 목록을 보여 주세요.")
    elif cmd == "schema":
        dbs = find_dbs(conf().get("root", DEFAULT_ROOT))
        backups = [d for d in dbs if "backup" in d.name.lower()]
        for db in [d for d in dbs if "backup" not in d.name.lower()] + backups[:1]:
            try:
                for name, cols, n in tables(snapshot(db)):
                    print(f"{db.name} · {name} ({n}행): {', '.join(cols)}")
            except (sqlite3.Error, OSError) as e:
                print(f"{db.name}: 읽지 못함 ({e})")
        if len(backups) > 1:
            print(f"(백업 {len(backups) - 1}개 더 있음 — 생략)")
    elif cmd == "status":
        print(status())
    elif cmd == "list":
        print(listing(a[1] if len(a) > 1 else ""))
    elif cmd == "show" and len(a) == 2:
        print(show(a[1]))
    elif cmd == "search" and len(a) >= 2:
        print(search(" ".join(a[1:])))
    elif cmd == "map" and len(a) == 3:  # 칸 역할 고치기: python3 pm.py map status 진행상태
        c = conf()
        c.setdefault("map", {})[a[1]] = a[2]
        save(c)
        print(f"{a[1]} → {a[2]}")
    else:
        print(__doc__)
