#!/usr/bin/env python3
"""스마트로보코리아 아카이브(NAS 의 소명서·문헌 폴더) 검색 색인. 파일은 읽기만 하고 고치거나 지우지 않는다.
워드(.docx)·PDF·한글(.hwp/.hwpx)·텍스트(.txt/.md)는 글자까지, 그 밖의 파일(사진 등)은 이름만 색인한다. 데이터: data/archive.db
  python3 archive.py add 폴더경로          아카이브 폴더 등록 (NAS 는 Finder 에서 먼저 연결: /Volumes/...)
  python3 archive.py folders               등록된 폴더 보기
  python3 archive.py build                 색인 만들기·업데이트 (새로 생기거나 바뀐 파일만)
  python3 archive.py search 검색어 [개수]   찾기 (예: "쿠팡 상표권 소명서", "저작권 판례")
  python3 archive.py show 번호              한 파일 내용 보기 (앞부분)
  python3 archive.py stats                 색인 현황"""
import json
import re
import sqlite3
import struct
import sys
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / "data" / "archive.db"
CONF = HERE / "data" / "archive.json"
TEXT_EXT = {".docx", ".pdf", ".hwp", ".hwpx", ".txt", ".md", ".eml"}
NAME_EXT = {".doc", ".xlsx", ".pptx", ".jpg", ".jpeg", ".png", ".heic", ".zip"}
MAX_CHARS = 60000


def db():
    DB.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, mtime REAL, id INTEGER)")
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS doc USING fts5(title, folder, kind, body, path UNINDEXED, tokenize='unicode61')")
    return con


def folders():
    try:
        return json.loads(CONF.read_text(encoding="utf-8")).get("folders", [])
    except (OSError, ValueError):
        return []


FOLDER_KINDS = [  # sellerdoctor 아카이브의 폴더 → 종류 (폴더 이름에 이 말이 들어 있으면)
    ("소명서_성공례", "소명서 성공례"), ("판례", "판례"), ("논문", "논문자료"), ("내용증명", "내용증명 템플릿"),
    ("KOFAIR", "공정거래조정원 사례"), ("AI제공템플릿", "AI 템플릿"), ("셀러상담", "셀러 상담내역"),
    ("메일보관", "메일"), ("크몽수집", "크몽 수집"),
]
SKIP_DIRS = {"#recycle", "@eaDir", "#snapshot", ".Trashes", ".DS_Store"}


def kind_of(path):
    """폴더·파일 이름으로 종류 (검색 결과에 보여 주기용)."""
    for part in Path(path).parts:
        for key, kind in FOLDER_KINDS:
            if key.lower() in part.lower():
                return kind
    s = Path(path).name
    for k, words in (("소명서", ("소명", "이의", "해명")), ("내용증명", ("내용증명",)), ("판례·결정", ("판례", "판결", "결정", "심결")),
                     ("법령·정책", ("법", "정책", "약관", "가이드", "규정")), ("공문·회신", ("회신", "답변", "공문", "안내"))):
        if any(w in s for w in words):
            return k
    return "자료"


# ── 글자 뽑기 ──
def text_docx(path):
    import docread
    return docread.read(str(path))


def text_pdf(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    out = []
    for page in PdfReader(str(path)).pages[:60]:
        out.append(page.extract_text() or "")
        if sum(map(len, out)) > MAX_CHARS:
            break
    return "\n".join(out)


def text_hwpx(path):
    out = []
    with zipfile.ZipFile(path) as z:
        for name in sorted(n for n in z.namelist() if re.match(r"Contents/section\d+\.xml", n)):
            xml = z.read(name).decode("utf-8", errors="replace")
            out += re.findall(r"<hp:t[^>]*>([^<]*)</hp:t>", xml)
    return "\n".join(out)


def text_hwp(path):
    """한글 5.0 (.hwp): BodyText 의 문단 글자(PARA_TEXT, 태그 67)만 꺼낸다."""
    import olefile
    out = []
    with olefile.OleFileIO(str(path)) as ole:
        header = ole.openstream("FileHeader").read()
        compressed = bool(header[36] & 1)
        sections = sorted((e for e in ole.listdir() if e[0] == "BodyText"), key=lambda e: int(e[1].replace("Section", "") or 0))
        for entry in sections:
            data = ole.openstream(entry).read()
            if compressed:
                data = zlib.decompress(data, -15)
            i = 0
            while i + 4 <= len(data):
                head = struct.unpack_from("<I", data, i)[0]
                tag, size = head & 0x3FF, (head >> 20) & 0xFFF
                i += 4
                if size == 0xFFF:
                    size = struct.unpack_from("<I", data, i)[0]
                    i += 4
                if tag == 67:
                    raw = data[i:i + size].decode("utf-16-le", errors="ignore")
                    out.append(re.sub(r"[\x00-\x1f]", "", raw))
                i += size
    return "\n".join(t for t in out if t.strip())


def extract(path):
    ext = path.suffix.lower()
    try:
        if ext == ".docx":
            return text_docx(path)
        if ext == ".pdf":
            return text_pdf(path)
        if ext == ".hwpx":
            return text_hwpx(path)
        if ext == ".hwp":
            return text_hwp(path)
        if ext == ".eml":
            import email
            from email import policy
            import mailindex
            msg = email.message_from_bytes(path.read_bytes(), policy=policy.default)
            body, files = mailindex.text_of(msg)
            return f"제목: {msg.get('Subject', '')}\n보낸 사람: {msg.get('From', '')}\n날짜: {msg.get('Date', '')}\n첨부: {files}\n\n{body}"
        if ext in (".txt", ".md"):
            return path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:  # 깨지거나 암호 걸린 파일은 이름만
        return f"(글자를 읽지 못함: {e})"
    return ""


def build():
    con = db()
    roots = [Path(f) for f in folders()]
    missing = [str(r) for r in roots if not r.is_dir()]
    files = [p for r in roots if r.is_dir() for p in r.rglob("*")
             if p.is_file() and not p.name.startswith((".", "~$")) and p.suffix.lower() in TEXT_EXT | NAME_EXT
             and not SKIP_DIRS & set(p.relative_to(r).parts)]  # 휴지통·시놀로지 미리보기 폴더 제외
    added = 0
    for n, p in enumerate(files, 1):
        mtime = p.stat().st_mtime
        old = con.execute("SELECT mtime, id FROM files WHERE path = ?", (str(p),)).fetchone()
        if old and old[0] == mtime:
            continue
        if old:
            con.execute("DELETE FROM doc WHERE rowid = ?", (old[1],))
        body = re.sub(r"[ \t]+", " ", extract(p) if p.suffix.lower() in TEXT_EXT else "")[:MAX_CHARS]
        cur = con.execute("INSERT INTO doc (title, folder, kind, body, path) VALUES (?, ?, ?, ?, ?)",
                          (p.stem, p.parent.name, kind_of(p), body, str(p)))
        con.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?)", (str(p), mtime, cur.lastrowid))
        added += 1
        if n % 50 == 0:
            con.commit()
            print("PROGRESS %d %d" % (n * 100 // len(files), added), flush=True)
    gone = [r[0] for r in con.execute("SELECT path FROM files") if not Path(r[0]).exists()
            and not any(r[0].startswith(m) for m in missing)]  # NAS 가 안 붙어 있을 때 지우지 않게
    for path in gone:
        rid = con.execute("SELECT id FROM files WHERE path = ?", (path,)).fetchone()[0]
        con.execute("DELETE FROM doc WHERE rowid = ?", (rid,))
        con.execute("DELETE FROM files WHERE path = ?", (path,))
    con.commit()
    total = con.execute("SELECT count(*) FROM files").fetchone()[0]
    note = f" (연결 안 된 폴더: {', '.join(missing)} — NAS 를 Finder 에서 연결해 주세요)" if missing else ""
    print(f"아카이브 색인 완료: 새로 읽은 파일 {added}개, 전체 {total}개{note}")


def search(q, n=10):
    con = db()
    words = [w for w in re.findall(r"[0-9A-Za-z가-힣]{2,}", q)]
    rows = []
    if words:
        try:
            rows = con.execute("SELECT rowid, title, kind, folder, path, snippet(doc, 3, '[', ']', '…', 14), bm25(doc) FROM doc "
                               "WHERE doc MATCH ? ORDER BY bm25(doc) LIMIT ?", (" OR ".join(f'"{w}"' for w in words), n)).fetchall()
        except sqlite3.OperationalError:
            rows = []
    if not rows and words:  # 한글 일부만 맞는 경우
        like = " OR ".join(["(title LIKE ? OR body LIKE ?)"] * len(words))
        args = [a for w in words for a in (f"%{w}%", f"%{w}%")]
        rows = con.execute(f"SELECT rowid, title, kind, folder, path, substr(body, 1, 120), 0 FROM doc WHERE {like} LIMIT ?",
                           (*args, n)).fetchall()
    return rows


LEARN_KINDS = ("소명서 성공례", "소명서", "AI 템플릿", "내용증명 템플릿", "공정거래조정원 사례", "판례")


def docs(kinds=LEARN_KINDS, min_chars=200):
    """학습(플레이북)에 쓸 자료: 글자가 있는 소명서·성공례·템플릿·판례 (rowid, 제목, 종류, 경로, 본문, 수정시각)."""
    con = db()
    marks = ",".join("?" * len(kinds))
    return con.execute(f"SELECT d.rowid, d.title, d.kind, d.path, d.body, f.mtime FROM doc d JOIN files f ON f.id = d.rowid "
                       f"WHERE d.kind IN ({marks}) AND length(d.body) >= ? ORDER BY d.kind, d.title", (*kinds, min_chars)).fetchall()


def show_rows(rows):
    for rid, title, kind, folder, path, snip, _ in rows:
        print(f"#{rid} [{kind}] {title}  ({folder})\n    {snip.replace(chr(10), ' ')}\n    {path}")
    if not rows:
        print("아카이브에서 찾은 자료가 없어요.")


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else ""
    if cmd == "add" and len(a) >= 2:
        folder = str(Path(" ".join(a[1:])).expanduser())
        if not Path(folder).is_dir():
            sys.exit(f"폴더가 없어요: {folder} (NAS 는 Finder → 이동 → 서버에 연결 로 먼저 연결해 주세요)")
        conf = {"folders": list(dict.fromkeys([*folders(), folder]))}
        CONF.parent.mkdir(exist_ok=True)
        CONF.write_text(json.dumps(conf, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"아카이브 폴더로 등록했어요: {folder}\n이어서 python3 archive.py build 로 색인을 만들어 주세요.")
    elif cmd == "folders":
        print("\n".join(f"{f}  {'(연결됨)' if Path(f).is_dir() else '(연결 안 됨)'}" for f in folders()) or "등록된 폴더가 없어요.")
    elif cmd == "build":
        build()
    elif cmd == "search" and len(a) >= 2:
        n = int(a[-1]) if a[-1].isdigit() and len(a) > 2 else 10
        show_rows(search(" ".join(x for x in a[1:] if not (x.isdigit() and x == a[-1] and len(a) > 2)), n))
    elif cmd == "show" and len(a) == 2:
        r = db().execute("SELECT title, kind, path, body FROM doc WHERE rowid = ?", (int(a[1].lstrip("#")),)).fetchone()
        print(f"[{r[1]}] {r[0]}\n{r[2]}\n\n{r[3][:8000]}" if r else "그 번호의 자료가 없어요.")
    elif cmd == "stats":
        con = db()
        total = con.execute("SELECT count(*) FROM files").fetchone()[0]
        kinds = con.execute("SELECT kind, count(*) FROM doc GROUP BY kind ORDER BY 2 DESC").fetchall()
        print(f"아카이브 자료 {total}개: " + ", ".join(f"{k} {n}" for k, n in kinds) + f"\n폴더: {', '.join(folders()) or '-'}")
    else:
        print(__doc__)
