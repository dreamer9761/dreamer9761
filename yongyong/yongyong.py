#!/usr/bin/env python3
"""용용이: "용용아" 하고 부르면 듣고, Claude Code 로 생각해서, 말로 대답하는 음성 비서."""
import base64
import collections
import json
import math
import os
import queue
import re
import unicodedata
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import face
import blogpost
import genie
import kmong
import leave
import telegram_bot
import cases
import archive
import mailsend
import pm
import miniapp
import youtube
import news
import mlx_whisper
import numpy as np
import sounddevice as sd
from scipy.signal import resample_poly

HERE = Path(__file__).resolve().parent
PERSONA = (HERE / "persona.md").read_text(encoding="utf-8")
DATA = HERE / "data"  # 고객 메모 등 (git 에 올라가지 않음)
CUSTOMERS = DATA / "customers.md"
MEMO = DATA / "memo.md"  # 대표님 선호 등 오래 기억할 것

KMONG_INSTRUCTIONS = f"""아래는 대표님 사파리에 떠 있는 크몽 화면의 글자야.

크몽 메시지 화면 읽는 법
- 왼쪽 대화 목록은 대화 하나가 이런 순서로 나와: [메모] → [주문자 닉네임] → [거래중 표시(있을 때)] → [마지막 메시지] → [시간].
- [메모]는 대표님이 직접 붙인 것으로 "A01093894 케어상사일레븐" 처럼 A로 시작하는 번호(우리 쪽 고객·계정 번호)와 회사명이 들어 있어.
  한 메모에 번호가 여러 개면 (예: "A01393691 데비쓰마켓A01554358") 그 주문자와 연결된 연관 계정들이야.
- 맨 위에 있을수록, 시간이 "방금 전"에 가까울수록 최근 대화야. 오른쪽에 대화창이 열려 있으면 그 대화 내용이 전부 보여.

할 일
1. 지금 상담 중인(또는 새로 메시지를 보낸) 주문자 닉네임과 메모(계정 번호, 회사명)를 찾아.
2. {CUSTOMERS} 파일에서 그 주문자나 같은 계정 번호의 예전 기록(연관 계정, 이전 주문, 진행 상황)을 찾아봐.
3. 문의를 아래 셋 중 하나로 분류해.
   - 신규 문의: 이 주문자(연관 계정 포함)의 결제 이력이 없음.
   - 기존 문의, 구매확정 전: 결제한 주문이 아직 진행 중이거나 구매확정이 안 됨 (목록에 "거래중" 표시가 있으면 보통 여기).
   - 기존 문의, 구매확정 완료: 결제 이력은 있지만 그 주문들이 모두 구매확정(완료)됨.
   화면과 고객 기록만으로 확실하지 않으면 기억 파일의 크몽 주문관리 주소를 `python3 {HERE / "kmong.py"} read 주소` 로 읽어
   그 닉네임의 주문 상태를 확인해 (주소를 모르면 `python3 {HERE / "kmong.py"} links` 로 찾아). 그래도 모르면 "확인 필요"라고 해.
3-1. 셀러닥터 허브에서 이 고객을 확인해 (`python3 {HERE / "hub.py"} search 닉네임 주소`, 계정 번호가 있으면 번호로도):
   - "메일 색인": 이 고객과 주고받은 이메일 (최근 요청, 보낸 자료, 회신 대기 여부)
   - "프로젝트 AI": 계정 정보 (플랫폼·계정 상태·진행 단계)와 결제 금액
   주소는 기억 파일의 "허브 메일 색인 주소", "허브 프로젝트 AI 주소"를 쓰고, 없으면 `python3 {HERE / "hub.py"} links` 로 찾아 기억 파일에 적어.
   허브에 로그인이 안 돼 있다고 나오면 그 사실만 짧게 말하고 넘어가.
3-2. 기존 문의(또는 신규인지 애매할 때)는 네이버 메일·메일 백업 색인에서 이 고객의 메일을 한꺼번에 찾아:
   `python3 {HERE / "mailindex.py"} customer 계정번호들 회사명 닉네임` (메모의 A번호는 하나씩 따로, 아는 이메일 주소도 같이).
   최근 3통은 내용이 길게 나오니 그걸로 지금 상태를 정리해: 마지막으로 주고받은 날짜, 우리가 보낸 것(소명서·자료·견적)과 받은 것,
   지금 누구 차례인지(고객 회신 대기 / 우리가 할 일), 계정 상태(정지·복구·진행 중). 더 자세히 봐야 하면 `show 번호`.
   신규로 보였는데 메일 기록이 있으면 기존 고객으로 다시 분류해. 메일이 없으면 "메일 기록 없음" 이라고만.
4. 화면에서 새로 알게 된 사실(닉네임, 계정 번호, 회사명, 분류, 요청 내용, 거래 상태, 금액, 마감일, 허브의 결제 금액·계정 현황)을
   그 파일에 닉네임별 항목으로 짧게 추가하거나 고쳐. 파일이 없으면 만들어.
5. 대표님께 말로 보고해. 반드시 분류를 먼저 말하고 그다음 내용을 읽어 줘. 문의가 여러 건이면 한 건씩 같은 형식으로:
   "신규 문의예요. ○○님(회사명)이 이렇게 물어보셨어요: (문의 내용)."
   "기존 문의, 구매확정 전이에요. ○○님이 ... "  /  "기존 문의, 구매확정된 고객이에요. ○○님이 ... "
   문의 내용은 짧으면 손님이 쓴 말 그대로, 길면 핵심만 풀어서 읽어.
   기존 고객이면 이어서 "메일로 보면" 하고 3-2 의 상태를 한두 문장으로 (예: "메일로 보면 10월 2일에 소명서 초안 보냈고 고객 회신 대기 중이에요"),
   그다음 허브에서 확인한 계정 정보·결제 금액(예: "쿠팡 계정 정지 상태, 결제 33만 원"),
   연관 계정·예전 거래, 대표님이 할 일을 한두 문장으로.
   계정 번호는 길게 다 읽지 말고 "연관 계정 두 개" 처럼 요약해.
화면은 읽기만 하고 크몽에 메시지를 보내거나 클릭하지 마."""

WHISPER_MODEL = os.environ.get("YONGYONG_WHISPER", "mlx-community/whisper-large-v3-turbo")
VOICE = os.environ.get("YONGYONG_VOICE", "Yuna")
MIC_NAME = os.environ.get("YONGYONG_MIC", "Studio Display")
WORKDIR = Path(os.environ.get("YONGYONG_WORKDIR", Path.home() / "projects")).expanduser()

# 음성으로는 "허용" 버튼을 누를 수 없으니, 용용이가 묻지 않고 써도 되는 도구를 미리 정해 둔다.
# 지우기·푸시·관리자 권한처럼 되돌리기 어려운 명령은 넣지 않았다. 필요하면 .env 에서 YONGYONG_ALLOWED_TOOLS 로 바꾸기.
ALLOWED_TOOLS = os.environ.get("YONGYONG_ALLOWED_TOOLS", ",".join([
    "WebSearch", "WebFetch", "Read", "Edit", "Write", "Glob", "Grep", "TodoWrite",
    *(f"Bash({c}:*)" for c in [
        "ls", "cat", "head", "tail", "wc", "pwd", "date", "cal", "mkdir", "cp", "mv", "touch", "find", "grep",
        "git status", "git diff", "git log", "git add", "git commit", "git checkout", "git branch", "git clone",
        "git pull", "node", "npm", "npx", "python", "python3", "uv", "pip", "curl",
        "textutil", "mdls", "mdfind", "file",  # 맥 기본 문서 변환·정보 보기·스포트라이트 내용 검색 (읽기용)
        sys.executable,  # 용용이 파이썬 (엑셀·워드 만들기용 openpyxl·python-docx 가 깔려 있음)
    ]),
]))
DISALLOWED_TOOLS = ",".join([
    "Bash(rm:*)", "Bash(sudo:*)", "Bash(git push:*)", "Bash(git reset:*)",
    # 음악은 지니로만 (애플 뮤직 앱이 대신 열리지 않도록)
    "Bash(open -a Music:*)", "Bash(open -a \"Music\":*)", "Bash(open music:*)", "Bash(open -b com.apple.Music:*)",
])
MIN_RMS = float(os.environ.get("YONGYONG_MIN_RMS", "0.01"))  # 낮출수록 작은 소리에도 반응
KMONG_POLL_SEC = int(os.environ.get("YONGYONG_KMONG_POLL", "600"))  # 새 문의 확인 주기(초), 0 이면 끔
FOLLOW_UP_SEC = 8  # 대답 후 이 시간 안에는 "용용아" 없이 바로 말해도 됨

SAMPLE_RATE = 16000  # Whisper 입력
BLOCK_SEC = 0.03
END_SILENCE_SEC = 0.8
MAX_UTTERANCE_SEC = 30
MIN_SPEECH_SEC = 0.4

# Whisper 가 "용용아"를 다르게 받아 적는 경우까지 포함
WAKE_RE = re.compile(r"(용\s?용|용\s?룡|영\s?용|용\s?영|룡\s?용)\s*(아|이|야)?[\s,.!?~]*")
RESET_RE = re.compile(r"새\s?대화|처음부터")
LOGIN_RE = re.compile(r"계정\s?연결|(클로드|클라우드|claude)\s*로그인", re.I)  # "크몽 로그인" 은 해당 없음
PANEL_TAG = re.compile(r"\[\[(날씨|뉴스|크몽|답변|블로그)(?::\s*([^\]]*?))?\s*\]\]")
DRAFT = DATA / "kmong_draft.md"  # 크몽 답변 초안 (용용이가 쓰고, 화면에서 고쳐서 크몽 입력창에 넣음)
KMONG_STATUS_RE = re.compile(r"매출|결제|발송|현황|주문|정산|브리핑|상담|답변|답장|초안")  # 이런 요청엔 열린 화면 요약을 붙이지 않음
REPORTS = {"크몽": ("크몽 현황", DATA / "kmong_report.md")}
BRIEFING_TIME = os.environ.get("YONGYONG_BRIEFING_TIME", "09:00")  # 매일 아침 브리핑 (비우면 끔)
BRIEFING_PROMPT = ("아침 브리핑을 해 줘. 순서: 기본 지역 날씨, 주요 뉴스, 크몽 현황(신규 결제·발송 안 한 주문·최근 문의·이번 주/이번 달 매출). "
                   "전체 1분 안에 들을 수 있게. 화면에는 크몽 현황 보고서를 띄워.")

SHOW_FACE = os.environ.get("YONGYONG_FACE", "1") != "0"

FACE = face.Face()
_local = threading.local()
SETTINGS = DATA / "settings.json"
# input: voice(음성) | text(글자로 입력), speak: 대답을 소리로도
MODE = {"input": "voice", "speak": True, "region": "",
        "music": "genie",  # music: 기본 음악 서비스 genie | youtube
        "blog": "mon 10:00", "tistory": "",  # blog: 매주 블로그 초안 쓰는 요일·시각 ("" 이면 끔)
        "evidence": "",  # evidence: 계정복구 증빙자료 폴더 (네이버 MYBOX 동기화 폴더 등)
        "evidence_extra": [],  # 색인을 만든 다른 폴더들 (예: 계정복구 캡처 모음)
        "mail_dirs": []}  # 이메일 백업 폴더들 (네이버 메일 내려받기, NAS 백업)
MUSIC = threading.Event()  # 지니 음악이 나오는 중 → 마이크 대신 텍스트로만 입력 받음


def input_mode():
    """실제로 쓰는 입력 방식. 음악이 나오는 동안은 노래 소리를 말로 착각하지 않도록 텍스트만."""
    return "text" if MUSIC.is_set() else MODE["input"]


def publish_mode():
    FACE.mode({**MODE, "input": input_mode(), "music": MUSIC.is_set()})


def set_music(on):
    if on == MUSIC.is_set():
        return
    MUSIC.set() if on else MUSIC.clear()
    log("🎵 음악 재생 중 → 텍스트로만 입력" if on else "🎵 음악 끝 → 원래 입력 방식(%s)" % ("음성" if MODE["input"] == "voice" else "텍스트"))
    publish_mode()


MUSIC_QUEUE = []  # 이어서 틀 곡 ("가수 곡제목"). 지니 '선택 듣기'가 안 될 때 한 곡씩 이어 틀기용


def play_next():
    """대기열의 다음 곡을 튼다. 틀었으면 True."""
    while MUSIC_QUEUE:
        song = MUSIC_QUEUE.pop(0)
        try:
            result = genie.play(song)
        except Exception as e:
            result = f"지니를 열지 못했어요: {e}"
        log(f"🎵 다음 곡 ({len(MUSIC_QUEUE)}곡 남음): {result.split(' 플레이어 창이 안 뜨')[0]}")
        if "재생을 시작" in result:
            return True
    return False


def music_watch():
    """곡이 끝나면(플레이어가 멈추거나 닫힘) 대기열의 다음 곡을 틀고, 다 끝나면 입력 방식을 되돌린다."""
    quiet = 0
    while True:
        time.sleep(8)
        if not MUSIC.is_set():
            quiet = 0
            continue
        try:
            playing = "playing" in (genie.player_state(), youtube.state())
        except Exception:  # 사파리를 못 읽으면 다음에 다시
            continue
        quiet = 0 if playing else quiet + 1
        if quiet >= 2:  # 16초 넘게 조용하면 곡이 끝난 것으로 봄
            quiet = 0
            if not play_next():
                set_music(False)


BUSY = threading.Lock()  # 용용이가 한 번에 한 가지만 말하도록
ENV_FILE = HERE / ".env"
audio_q: "queue.Queue[np.ndarray]" = queue.Queue()
muted = threading.Event()


def log(msg):
    print(time.strftime("[%H:%M:%S]"), msg, flush=True)


def pick_mic():
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and MIC_NAME.lower() in d["name"].lower():
            return i, d
    i = sd.default.device[0]
    return i, sd.query_devices(i)


def to_16k(x, rate):
    if rate == SAMPLE_RATE:
        return x
    g = math.gcd(SAMPLE_RATE, rate)  # 저역 통과 필터를 포함한 리샘플링 (단순 보간보다 인식률이 좋음)
    return resample_poly(x, SAMPLE_RATE // g, rate // g).astype(np.float32)


def utterances(rate):
    """마이크 소리를 말 한 덩어리씩 잘라서 돌려준다 (간단한 음량 기반 감지)."""
    block_sec = BLOCK_SEC
    pre_roll = collections.deque(maxlen=int(0.3 / block_sec))
    floor = MIN_RMS / 3
    speaking, voiced, silent = False, [], 0
    while True:
        block = audio_q.get()
        rms = float(np.sqrt(np.mean(block**2)))
        threshold = max(floor * 3, MIN_RMS)
        if not speaking:
            if rms > threshold:
                speaking, voiced, silent = True, [*pre_roll, block], 0
            else:
                floor = 0.95 * floor + 0.05 * rms
                pre_roll.append(block)
            continue
        voiced.append(block)
        silent = silent + 1 if rms < threshold else 0
        if silent * block_sec >= END_SILENCE_SEC or len(voiced) * block_sec >= MAX_UTTERANCE_SEC:
            speaking = False
            pre_roll.clear()
            if (len(voiced) - silent) * block_sec >= MIN_SPEECH_SEC:
                yield to_16k(np.concatenate(voiced), rate)


def transcribe(audio):
    result = mlx_whisper.transcribe(
        audio,
        path_or_hf_repo=WHISPER_MODEL,
        language="ko",
        initial_prompt="용용아,",
        condition_on_previous_text=False,
        temperature=0.0,  # 기본값은 실패 시 무작위성을 올려 다시 시도해서 엉뚱한 외국어가 나옴
    )
    # 잡음을 억지로 받아 적은 구간은 버림
    text = "".join(
        seg["text"] for seg in result.get("segments", [])
        if seg.get("no_speech_prob", 0) < 0.6 and seg.get("avg_logprob", 0) > -1.0
    ).strip()
    letters = [c for c in text if c.isalpha()]
    hangul = sum("가" <= c <= "힣" for c in letters)
    if letters and hangul / len(letters) < 0.5:
        return ""
    return text


def for_speech(text):
    text = re.sub(r"```.*?```", " 코드는 화면에 띄워 뒀어요. ", text, flags=re.S)
    text = re.sub(r"https?://\S+", " 링크 ", text)
    text = re.sub(r"[`*#>|_\[\]]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def speak(text, then="idle", chat=True):
    """말하면서 캐릭터 입을 소리 크기에 맞춰 움직인다. 끝나면 캐릭터를 `then` 상태로.
    대답 소리를 꺼 두었으면(텍스트 대화용) 화면 대화창에만 보여 준다."""
    print(f"\n🐉 용용이: {text}\n", flush=True)
    if then == "listening" and input_mode() == "text":
        then = "idle"
    if chat:
        FACE.chat("yongyong", text)
    tg = getattr(_local, "telegram", None)
    if tg:  # 텔레그램으로 물어봤으면 텔레그램으로 대답 ("잠시만요" 같은 짧은 말은 '입력 중…' 표시로)
        if chat:
            telegram_bot.send(tg, text, getattr(_local, "telegram_reply", None))
        else:
            telegram_bot.typing(tg)
    if getattr(_local, "voice_reply", False):  # 휴대폰에서 말로 물어봤으면 휴대폰에서 소리로 대답
        send_voice_to_phone(text)
    if not MODE["speak"] or getattr(_local, "quiet", False):  # 밖(휴대폰·사무실)에서 온 요청이면 집에서 소리 내지 않음
        FACE.show(then if then != "listening" else "idle")
        return
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "say.wav"
        subprocess.run(["say", "-v", VOICE, "-r", "200", "-o", str(wav), "--file-format=WAVE",
                        "--data-format=LEI16@22050", for_speech(text)], check=False)
        if not wav.exists():
            return
        FACE.show("speaking", text=text, env=face.envelope(wav), frame=face.FRAME_SEC)
        subprocess.run(["afplay", str(wav)], check=False)
    FACE.show(then, **({"seconds": FOLLOW_UP_SEC} if then == "listening" else {}))


@contextmanager
def deaf():
    """용용이가 말하거나 생각하는 동안에는 마이크를 무시 (자기 목소리에 반응하지 않도록)."""
    muted.set()
    try:
        yield
    finally:
        time.sleep(0.3)
        while not audio_q.empty():
            audio_q.get_nowait()
        muted.clear()


def evidence_dir():
    """증빙자료 폴더: 설정한 폴더, 없으면 네이버 MYBOX 동기화 폴더를 자동으로 찾는다."""
    cands = [MODE.get("evidence", "")] + [str(p) for p in (
        *Path.home().glob("MYBOX*"), *Path.home().glob("Library/CloudStorage/*MYBOX*"),
        *Path.home().glob("Documents/MYBOX*"), *Path.home().glob("네이버 MYBOX*"))]
    return next((c for c in cands if c and Path(c).is_dir()), "")


def evidence_dirs():
    """Claude 가 읽을 수 있는 증빙 폴더들 (기본 증빙 폴더 + 색인을 만든 폴더)."""
    dirs = [evidence_dir(), *MODE.get("evidence_extra", [])]
    return [d for d in dict.fromkeys(dirs) if d and Path(d).is_dir()]


EVIDENCE_RE = re.compile(r"증빙.{0,6}폴더.{0,30}(설정|지정|바꿔|선택|골라)")


def find_folder(name, only_roots=()):
    """지금 증빙 폴더·MYBOX (only_roots 를 주면 그 폴더들만) 안에서 이름에 name 이 들어간 하위 폴더를 찾는다 (3단계 깊이까지)."""
    # 맥은 파일 이름의 한글을 자모로 풀어서(NFD) 저장하므로, 비교할 때는 둘 다 붙인 글자(NFC)로 맞춘다
    norm = lambda t: unicodedata.normalize("NFC", re.sub(r"\s+", "", t))
    key = norm(name)
    if only_roots:
        roots = list(only_roots)
    else:
        roots = [r for r in [evidence_dir(), *map(str, Path.home().glob("Library/CloudStorage/*MYBOX*")),
                             *map(str, Path.home().glob("MYBOX*"))] if r]
        roots += [str(Path(r).parent) for r in roots]  # 지금 폴더의 옆 폴더도 찾도록
    for root in dict.fromkeys(roots):
        if key in norm(Path(root).name):
            return root
        for depth in ("*", "*/*", "*/*/*"):
            for d in Path(root).glob(depth):
                if d.is_dir() and key in norm(d.name):
                    return str(d)
    return ""


EVIDENCE_INDEX = DATA / "evidence_index.json"     # 고객 폴더별 요약 (정지 사유·플랫폼·결과)
EVIDENCE_INDEX_MD = DATA / "evidence_index.md"    # 같은 내용을 표로 (Claude 가 Grep 으로 사례 찾기)
INDEX_RE = re.compile(r"(증빙|폴더).{0,8}(색인|인덱스|목록|정리).{0,8}(만들|해|업데이트|갱신|시작)")
_indexing = threading.Lock()


DOC_EXT = {".png", ".jpg", ".jpeg", ".heic", ".webp", ".gif", ".pdf", ".docx", ".xlsx", ".pptx", ".doc"}


def build_evidence_index(target=""):
    """증빙 폴더(또는 이름으로 지정한 폴더) 안의 하위 폴더와 캡처·문서 파일을 8개씩 Claude 에게 보여 주고 요약 색인을 만든다.
    이미 한 항목은 건너뜀 (새로 생긴 것만 추가)."""
    root = find_folder(target) if target else evidence_dir()
    if not root:
        return speak(f"'{target}' 폴더를 찾지 못했어요." if target else "증빙 폴더가 아직 없어요. 먼저 증빙 폴더를 설정해 주세요.")
    if root not in evidence_dirs():
        MODE["evidence_extra"] = [*MODE.get("evidence_extra", []), root]
        mode_route({})
    if not _indexing.acquire(blocking=False):
        return speak("증빙 색인을 이미 만들고 있어요. 끝나면 알려 드릴게요.")
    try:
        index = _json_file(EVIDENCE_INDEX, {})
        key = lambda d: f"{Path(root).name}/{d.name}"  # noqa: E731  (색인 이름: 폴더/항목)
        todo = [d for d in sorted(Path(root).iterdir())
                if (d.is_dir() or d.suffix.lower() in DOC_EXT) and not d.name.startswith(".") and key(d) not in index]
        if not todo:
            return speak(f"{Path(root).name} 색인이 최신이에요. 모두 {len(index)}개 항목이 정리돼 있어요.")
        speak(f"{Path(root).name} 에서 새 항목 {len(todo)}개를 정리할게요. 시간이 좀 걸려서, 끝나면 알려 드릴게요.")
        for i in range(0, len(todo), 8):
            batch = todo[i:i + 8]
            log(f"🗂️ 증빙 색인 {i + 1}~{i + len(batch)} / {len(todo)}")
            FACE.progress("evidence", f"증빙 색인 {i}/{len(todo)}", i * 100 // len(todo))
            answer = Brain(workdir=DATA, remember=False).ask(
                "다음 증빙 항목들을 하나씩 열어 봐. 폴더면 파일 목록을 보고 핵심 파일만 최대 4개, 파일(주로 계정복구·제재 화면 캡처)이면 그 파일을 읽어. "
                f"사진·PDF 는 Read, 워드·엑셀은 python3 {HERE / 'docread.py'}. 그리고 JSON 배열 한 줄로만 대답해 (다른 말 금지):\n"
                '[{"folder": "항목 이름(폴더나 파일 이름) 그대로", "platform": "쿠팡/스마트스토어/11번가 등", "reason": "정지·제재 사유 (예: 개인정보보호 위반, 상품등록정책 위반, 지재권 신고)", '
                '"status": "복구됨/진행중/거절/불명", "dates": "중요 날짜들", "related": "연관 계정", "summary": "무엇을 했고 어떻게 됐는지 한두 문장"}]\n'
                "모르는 칸은 빈 문자열. 개인 연락처·사업자번호는 쓰지 마.\n" + "\n".join(f"- {d}" for d in batch), tools=True)
            try:
                rows = json.loads(answer[answer.index("["): answer.rindex("]") + 1])
            except ValueError:
                log(f"(색인 실패) {answer[:100]}")
                continue
            names = {d.name: key(d) for d in batch}
            for r in rows:
                if isinstance(r, dict) and r.get("folder"):
                    index[names.get(r["folder"], f"{Path(root).name}/{r['folder']}")] = {
                        k: str(r.get(k, "")) for k in ("platform", "reason", "status", "dates", "related", "summary")}
            EVIDENCE_INDEX.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
            lines = ["| 항목 (폴더/파일) | 플랫폼 | 사유 | 결과 | 날짜 | 연관 | 요약 |", "|---|---|---|---|---|---|---|"]
            lines += [f"| {k} | {v['platform']} | {v['reason']} | {v['status']} | {v['dates']} | {v['related']} | {v['summary']} |"
                      for k, v in sorted(index.items())]
            EVIDENCE_INDEX_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with BUSY, deaf():
            done = sum(1 for k in index if k.startswith(Path(root).name + "/"))
            speak(f"{Path(root).name} 색인을 다 만들었어요. {done}개 항목을 사유와 결과별로 찾을 수 있어요.")
    finally:
        FACE.progress("evidence")
        _indexing.release()


MAIL_DIR_RE = re.compile(r"메일.{0,8}(백업\s*)?폴더.{0,30}(추가|설정|지정|골라|선택|등록)")
MAIL_INDEX_RE = re.compile(r"(메일|이메일).{0,8}(색인|인덱스).{0,8}(만들|해|업데이트|갱신|시작)")
_mail_indexing = threading.Lock()


def add_mail_folder(command="", remote=False):
    """'메일 백업 폴더를 ○○로 추가해 줘' 면 문서·다운로드·바탕화면·NAS(/Volumes)에서 그 이름의 폴더를 찾고,
    아니면 폴더 고르기 창으로 이메일 백업 폴더(네이버 메일 내려받은 곳, NAS 의 백업 폴더)를 추가."""
    m = re.search(r"폴더(?:를|는|을|에|로)?\s*['\"「]?(.+?)['\"」]?\s*(?:으로|로|를|을)?\s*(?:추가|설정|지정|등록)", command)
    name = m.group(1).strip() if m else ""
    if name and name not in ("메일", "메일 백업", "백업", "이메일"):
        home = Path.home()
        speak(f"'{name}' 폴더를 찾아볼게요.", then="thinking", chat=False)
        found = find_folder(name, only_roots=[str(home / "Documents"), str(home / "Downloads"), str(home / "Desktop"),
                                              *(str(v) for v in Path("/Volumes").glob("*") if v.name != "Macintosh HD")])
        if not found:
            try:
                next((home / "Documents").iterdir(), None)
            except PermissionError:
                return speak("문서 폴더를 볼 권한이 없어요. 시스템 설정 → 개인정보 보호 및 보안 → 전체 디스크 접근 권한에서 "
                             "터미널을 켜 주시고, 용용이를 다시 켜 주세요.")
            return speak(f"'{name}' 폴더를 찾지 못했어요. 문서·다운로드·바탕화면·NAS 에 있는지 확인해 주세요.")
        MODE["mail_dirs"] = list(dict.fromkeys([*MODE.get("mail_dirs", []), found]))
        mode_route({})
        return speak(f"메일 백업 폴더로 {Path(found).name} 를 추가했어요. '메일 색인 만들어 줘' 라고 하시면 읽기 시작할게요.")
    if remote:
        return speak("폴더 고르기 창은 맥미니에서만 떠요. '메일 백업 폴더를 메일백업으로 추가해 줘' 처럼 폴더 이름을 말씀해 주세요.")
    out = subprocess.run(["osascript", "-e", 'POSIX path of (choose folder with prompt "이메일 백업(.eml/.mbox) 이 들어 있는 폴더를 골라 주세요 (NAS 는 Finder 에서 먼저 연결)")'],
                         capture_output=True, text=True, timeout=300)
    path = out.stdout.strip().rstrip("/")
    if out.returncode != 0 or not path:
        return speak("폴더 선택을 취소했어요.")
    MODE["mail_dirs"] = list(dict.fromkeys([*MODE.get("mail_dirs", []), path]))
    mode_route({})
    speak(f"메일 백업 폴더로 {Path(path).name} 를 추가했어요. '메일 색인 만들어 줘' 라고 하시면 읽기 시작할게요.")


NAVER_MAIL = DATA / "naver_mail.json"   # {"id": 네이버 아이디} (비밀번호는 키체인에만, naver_mail_setup.sh 로 설정)
NAVER_RE = re.compile(r"네이버\s*메일.{0,10}(연동|가져와|동기화|불러와|업데이트|새로\s*고침|확인|색인)")
NAVER_CONNECT_RE = re.compile(r"네이버.{0,8}(다시\s*연결|재연결|비밀번호|연결\s*칸|새로\s*연결)")
NAVER_SYNC_SEC = 1800
NAVER_PAUSED = DATA / "naver_mail_paused"  # 로그인이 거절되면 생김 → 자동 재시도 멈춤 (naver_mail_setup.sh 가 지움)
_naver_syncing = threading.Lock()


def sync_naver_mail(announce=True):
    """네이버 메일(IMAP, 읽기 전용)에서 새 메일을 가져와 메일 색인에 넣는다. 처음엔 전체, 다음부터는 새 메일만."""
    user = _json_file(NAVER_MAIL, {}).get("id", "")
    if not user:
        if announce:
            speak("네이버 메일이 아직 연결 안 됐어요. 맥미니 터미널에서 naver_mail_setup.sh 를 한 번 실행해 주세요.")
        return
    if not _naver_syncing.acquire(blocking=False):
        return speak("네이버 메일을 이미 가져오고 있어요.") if announce else None
    try:
        if announce:
            speak("네이버 메일을 가져올게요. 처음에는 메일이 많아서 시간이 걸려요. 끝나면 알려 드릴게요.")
        FACE.progress("naver", "네이버 메일 연결 중")
        p = subprocess.Popen([sys.executable, str(HERE / "mailsync.py"), "sync", user],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        lines = []
        for line in p.stdout:
            if line.startswith("PROGRESS "):
                pct, mails = map(int, line.split()[1:3])
                if announce or mails:  # 30분마다 자동으로 할 때는 새 메일이 있을 때만 말풍선
                    FACE.progress("naver", f"네이버 메일 가져오는 중 · {mails:,}통", pct)
            elif line.strip():
                lines.append(line.strip())
        p.wait()
        summary = (lines or ["네이버 메일을 가져오지 못했어요."])[-1]
        log(f"📬 {summary}")
        failed = p.returncode != 0
        if p.returncode == 2:  # 로그인 거절: 같은 비밀번호로 계속 시도하면 네이버가 ID 보호조치를 하므로 멈춘다
            NAVER_PAUSED.write_text(time.strftime("%Y-%m-%d %H:%M"))
            FACE.panel("naver")  # 대화창에 '네이버 메일 다시 연결' 칸을 띄움
            summary = "네이버 메일에 로그인이 안 돼서 자동 연동을 멈췄어요. 대화창에 뜬 칸에 새 애플리케이션 비밀번호를 넣어 주세요."
        elif not failed:
            NAVER_PAUSED.unlink(missing_ok=True)
        # 30분마다 자동으로 할 때 실패하면, 같은 말을 계속 반복하지 않도록 처음 한 번만 알려 준다
        if announce or (failed and not getattr(sync_naver_mail, "warned", False)):
            with BUSY, deaf():
                speak(summary)
        sync_naver_mail.warned = failed
    finally:
        FACE.progress("naver")
        _naver_syncing.release()


_naver_tries = []  # 대화창에서 비밀번호를 잘못 넣는 일이 반복되면 네이버가 막으므로 1시간에 3번까지만


def naver_connect_route(body):
    """대화창(휴대폰 포함)의 '네이버 메일 연결' 칸: 새 애플리케이션 비밀번호를 먼저 한 번 확인하고, 되면 키체인에 저장한다.
    용용이는 맥 화면에 로그인된 상태로 돌고 있어서 키체인이 열려 있다 (원격 SSH 와 달리 저장이 실패하지 않음)."""
    if body.get("check"):
        user = _json_file(NAVER_MAIL, {}).get("id", "")
        return {"ok": True, "id": user, "paused": NAVER_PAUSED.exists()}
    user = str(body.get("id", "")).strip().split("@")[0].lower()
    pw = re.sub(r"[\s-]", "", str(body.get("password", "")))
    if not re.fullmatch(r"[a-z0-9._-]{3,30}", user):
        return {"ok": False, "error": "네이버 아이디를 확인해 주세요 (@naver.com 앞부분)."}
    if not re.fullmatch(r"[A-Za-z0-9]{8,32}", pw):
        return {"ok": False, "error": "애플리케이션 비밀번호는 영어 대문자와 숫자 12자리예요. 네이버 비밀번호가 아니에요."}
    now = time.time()
    _naver_tries[:] = [t for t in _naver_tries if now - t < 3600]
    if len(_naver_tries) >= 3:
        return {"ok": False, "error": "1시간 안에 3번 실패해서 잠시 멈췄어요. 네이버가 ID 보호조치를 하지 않도록 조금 뒤에 다시 해 주세요."}
    test = subprocess.run([sys.executable, str(HERE / "mailsync.py"), "test", user], capture_output=True, text=True,
                          env={**os.environ, "YONGYONG_NAVER_TEST_PW": pw}, timeout=90)
    if test.returncode != 0:
        _naver_tries.append(now)
        return {"ok": False, "error": "네이버가 로그인을 거절했어요. 새로 만든 애플리케이션 비밀번호인지, 네이버 메일 환경설정에서 "
                                      "IMAP 이 '사용함'인지 확인해 주세요."}
    # 비밀번호를 명령줄에 드러내지 않도록 security 의 입력(stdin)으로 넘긴다
    save = subprocess.run(["security", "-i"], input=f"add-generic-password -U -s yongyong-naver-mail -a {user} -w {pw}\n",
                          capture_output=True, text=True, timeout=30)
    if save.returncode != 0 or "error" in (save.stdout + save.stderr).lower():
        return {"ok": False, "error": "맥 키체인에 저장하지 못했어요. 맥미니 화면이 잠겨 있지 않은지 확인해 주세요."}
    NAVER_MAIL.write_text(json.dumps({"id": user}), encoding="utf-8")
    NAVER_PAUSED.unlink(missing_ok=True)
    _naver_tries.clear()
    log("📬 네이버 메일 다시 연결됨 (대화창)")
    threading.Thread(target=sync_naver_mail, kwargs={"announce": False}, daemon=True).start()
    return {"ok": True, "message": "연결됐어요! 새 메일을 가져오기 시작했고, 앞으로 30분마다 자동으로 가져와요."}


def telegram_message(msg, user):
    """텔레그램 메시지 하나 처리: 글자는 그대로, 사진·파일은 첨부로 받아 용용이가 대답 (집에서는 소리 내지 않음)."""
    chat = msg["chat"]["id"]
    text = (msg.get("text") or msg.get("caption") or "").strip()
    ids = []
    media = msg.get("document") or (msg.get("photo") or [None])[-1]  # 사진은 가장 큰 크기
    if media:
        try:
            name, data = telegram_bot.download(media["file_id"])
            name = (msg.get("document") or {}).get("file_name") or name
            r = upload_route({"name": name, "data": base64.b64encode(data).decode()})
            ids = [r["id"]] if r.get("ok") else []
            if not r.get("ok"):
                telegram_bot.send(chat, r.get("error", "파일을 받지 못했어요."))
        except Exception as e:
            telegram_bot.send(chat, f"파일을 받지 못했어요: {e}")
    if msg.get("voice") or msg.get("audio"):
        telegram_bot.send(chat, "음성 메시지는 아직 못 들어요. 글자로 보내 주세요 🙏")
        return
    if not text and not ids:
        if user.get("group"):  # 단체방에서 '용용아' 만 불렀을 때
            telegram_bot.send(chat, "네! 무엇을 도와드릴까요? 🐉", user.get("reply_to"))
        return
    text = text or "첨부한 파일을 확인해 줘."
    if text.startswith("/start"):
        telegram_bot.send(chat, "이미 등록돼 있어요. 무엇이든 물어보세요!")
        return

    def run():
        _local.quiet, _local.voice_reply = True, False  # 집 스피커로 소리 내지 않음
        _local.telegram, _local.telegram_uid, _local.telegram_reply = chat, user["id"], user.get("reply_to")
        _local.telegram_group = bool(user.get("group"))
        if user.get("staff"):  # 예전에 '난 ○○야' 라고 한 직원이면 그 사람으로
            _WHO.update(name=user["staff"], at=time.time())
        telegram_bot.typing(chat)
        with BUSY, deaf():
            where = f"텔레그램 {user['group']} 방" if user.get("group") else "텔레그램"
            log(f"✈️ {where} {user['name']}: {text}" + (" 📎" if ids else ""))
            FACE.chat("me", f"[{where} {user['name']}] {text}")
            handle_command(text, attach_note(ids))
    threading.Thread(target=run, daemon=True).start()


# ── 제휴 상담 접수: 전용 Gmail 로 온 메일을 10분마다 읽어 고객 카드(cases.py)를 만들고, 첫 안내 초안을 써서 대표님께 알린다 ──
INTAKE_MAIL = DATA / "intake_mail.json"     # {"id": 상담 접수용 Gmail 주소} (python3 mailsync.py setup 주소@gmail.com 로 설정)
INTAKE_STATE = DATA / "intake_state.json"   # 마지막으로 처리한 메일 번호
INTAKE_PAUSED = DATA / "intake_paused"
INTAKE_SEC = 600
INTAKE_PROMPT = """아래는 제휴(오른쪽 날개 등) 상담 접수용 메일함에 새로 온 메일이야. 분석해서 JSON 한 줄로만 대답해 (다른 말 금지).
{{"kind": "신규상담|고객회신|입금알림|기타", "case": "이미 있는 고객이면 그 번호(아래 목록), 아니면 빈칸",
 "name": "고객 이름", "company": "상호", "email": "고객 이메일", "phone": "전화", "platform": "쿠팡·스마트스토어 등",
 "account": "판매자 ID 등", "issue": "정지·제재 내용 한 줄", "code": "프로모션 코드(대문자, 없으면 빈칸)",
 "amount": 입금알림이면 금액 숫자 아니면 0, "payer": "입금알림이면 입금자명", "summary": "대표님께 보고할 한두 문장"}}
- 은행·간편결제의 입금 알림 메일이면 입금알림, 진행 중 고객이 보낸 답장이면 고객회신, 광고·뉴스레터 등은 기타.
- 제목이 "[웹 상담]" 인 메일은 공식 상담 페이지에서 온 신규상담이야. 보낸 사람은 폼 전송 서비스이니, 고객 이메일·이름·상호·플랫폼·
  제재 형태·프로모션 코드는 본문 표의 값(email, 성함, 상호, 플랫폼, 제재 형태, 프로모션 코드)에서 꺼내. 폼 서비스의 가입 확인(Activate) 메일은 기타.
- 메일에 없는 내용은 지어내지 말고 빈칸.

=== 지금 고객 목록 ===
{cases}

=== 새 메일 ===
{mail}"""
DRAFT_PROMPT = """제휴 추천으로 들어온 신규 상담 고객에게 보낼 첫 안내 메일 초안을 써 줘 (대표님이 확인하고 직접 보낼 거야).
고객 정보: {info}
반드시 넣을 것: 접수 확인 인사, 필요 자료 안내(정지 안내 화면 캡처, 판매자 ID, 사업자등록증, 그동안 받은 플랫폼 메일),
진행 방식(전용 계약서 작성·날인 → 계좌이체 현금 결제 → 자료가 모두 오면 착수), 금액은 부가세 10% 별도이고
사업자는 세금계산서·개인은 현금영수증을 발행한다는 점,
보장 조건(착수일부터 6개월 안에 계정이 정상화되지 않으면 결제액의 30% 환불, 단 자료 미제출·연락두절·임의 진행 등 고객 사유는 제외),
계정 복구 여부는 플랫폼이 최종 판단한다는 점. 복구를 장담하지 말 것. 금액은 정해지지 않았으면 '상담 후 안내'.
자주 쓰는 문구가 있으면 말투를 참고해: {templates}
우리 소명 플레이북(과거 성공 사례에서 정리한 것)에서 이 유형에 해당하는 부분이야. 필요 자료 안내와 진행 설명을 이 유형에 맞게 구체적으로 써
(다른 고객의 이름·상호·계정은 절대 쓰지 말고, 결과를 장담하지 마): {playbook}
메일 제목 한 줄, 빈 줄, 본문 순서로만 써."""


def _intake_new_mails(first_run_days=3):
    """상담 접수 메일함에 새로 들어온 메일 (처음 켤 때는 최근 3일 것만).
    Gmail 직접 연결이면 gmail:INBOX, '네이버로 자동 전달' 방식이면 네이버 메일 중 받는 사람이 접수 주소인 것."""
    import sqlite3
    con = sqlite3.connect(DATA / "mail.db")
    conf = _json_file(INTAKE_MAIL, {})
    if conf.get("via") == "naver":
        addr = conf.get("id", "").lower()
        local, _, domain = addr.partition("@")
        nodot = local.replace(".", "") + "@" + domain  # Gmail 은 주소의 점을 무시함
        where, args = "path LIKE 'naver:%' AND (lower(recipients) LIKE ? OR lower(replace(recipients, '.', '')) LIKE ?)", \
            ["%" + addr + "%", "%" + nodot.replace(".", "") + "%"]
    else:
        where, args = "path LIKE 'gmail:INBOX/%'", []
    state = _json_file(INTAKE_STATE, {})
    last = state.get("rowid")
    if last is None:
        since = time.strftime("%Y-%m-%d", time.localtime(time.time() - first_run_days * 86400))
        rows = con.execute(f"SELECT rowid, date, sender, recipients, subject, body FROM mail WHERE {where} "
                           "AND date >= ? ORDER BY rowid", (*args, since)).fetchall()
    else:
        rows = con.execute(f"SELECT rowid, date, sender, recipients, subject, body FROM mail WHERE {where} "
                           "AND rowid > ? ORDER BY rowid", (*args, last)).fetchall()
    top = con.execute("SELECT max(rowid) FROM mail").fetchone()[0] or 0
    return rows, top


def archive_refs(query, n=5):
    """NAS 아카이브에서 비슷한 소명서·문헌 찾기 (색인이 없으면 빈 글)."""
    try:
        rows = archive.search(query, n) if archive.folders() else []
    except Exception:
        return ""
    return "\n".join(f"· [{kind}] {title} (#{rid})" for rid, title, kind, folder, path, snip, _ in rows)


ARCHIVE_RE = re.compile(r"아카이브.{0,10}(색인|인덱스|업데이트|갱신|다시\s*읽|정리)")
ARCHIVE_ADD_RE = re.compile(r"아카이브.{0,20}(폴더|나스|NAS).{0,20}(등록|추가|연결|지정|설정)|(나스|NAS).{0,20}아카이브.{0,10}(등록|추가|연결)", re.I)


NAS_RE = re.compile(r"(나스|NAS|srknas).{0,25}(연결|접속|찾아|로그인|마운트)", re.I)


def _mounted():
    return [v for v in Path("/Volumes").glob("*") if v.name != "Macintosh HD" and v.is_dir()]


def _bonjour(args, seconds=4):
    """dns-sd 는 계속 실행되는 명령이라 몇 초만 듣고 끊는다."""
    try:
        p = subprocess.Popen(["dns-sd", *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except OSError:
        return ""
    time.sleep(seconds)
    p.terminate()
    try:
        return p.communicate(timeout=3)[0]
    except subprocess.TimeoutExpired:
        p.kill()
        return ""


def find_nas(name="srknas"):
    """같은 네트워크의 파일 공유(SMB) 기기 중 이름이 맞는 NAS 의 주소(예: SRKNAS.local) 를 찾는다."""
    out = _bonjour(["-B", "_smb._tcp", "local."])
    names = [line.split("_smb._tcp.", 1)[1].strip() for line in out.splitlines() if " Add " in line and "_smb._tcp." in line]
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    pick = next((n for n in names if key and key in re.sub(r"[^a-z0-9]", "", n.lower())), None)
    if not pick:
        return "", names
    res = _bonjour(["-L", pick, "_smb._tcp", "local."], seconds=3)
    m = re.search(r"can be reached at\s+(\S+?)\.?:(\d+)", res)
    return (m.group(1).rstrip(".") if m else f"{pick}.local"), names


def connect_nas(command=""):
    """NAS 를 찾아 맥의 로그인 창(아이디·비밀번호, 키체인 기억)을 띄우고, 연결되면 다음에도 자동으로 붙도록 로그인 항목에 넣는다."""
    m = re.search(r"([A-Za-z][A-Za-z0-9-]{2,})", command.replace("NAS", "").replace("nas ", ""))
    name = (m.group(1) if m else "") or MODE.get("nas") or "srknas"
    speak(f"{name} NAS 를 찾아볼게요.", then="thinking", chat=False)
    ip = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", command)
    host, seen = (ip.group(1), []) if ip else find_nas(name)
    if not host:
        others = ", ".join(seen[:5])
        return speak(f"같은 네트워크에서 {name} 를 찾지 못했어요." + (f" 보이는 기기: {others}." if others else "")
                     + " NAS 가 켜져 있고 맥미니와 같은 공유기에 연결돼 있는지 확인해 주세요. IP 주소를 알면 'NAS 192.168.0.10 연결해 줘' 처럼 말씀해 주세요.")
    MODE["nas"] = host
    mode_route({})
    before = {v.name for v in _mounted()}
    subprocess.run(["open", f"smb://{host}"], check=False)  # 맥의 연결 창: 아이디·비밀번호 → '키체인에 기억' 체크 → 공유 폴더 선택
    speak(f"{host} 를 찾았어요. 화면에 뜬 창에서 NAS 아이디와 비밀번호를 넣고, '키체인에 이 암호 기억'을 체크한 뒤 공유 폴더를 골라 주세요.")
    for _ in range(90):  # 최대 3분 기다림
        time.sleep(2)
        new = [v for v in _mounted() if v.name not in before]
        if new:
            for v in new:  # 맥을 다시 켜도 자동으로 연결
                subprocess.run(["osascript", "-e", f'tell application "System Events" to make login item at end with properties '
                                f'{{path:"{v}", hidden:true}}'], capture_output=True)
            speak(f"NAS 에 연결됐어요 ({', '.join(v.name for v in new)}). 맥을 다시 켜도 자동으로 연결돼요.")
            return True
    speak("아직 연결이 안 됐어요. 창이 안 보이면 Finder 를 눌러 확인해 주세요.")
    return False


def add_archive_folder(command="", remote=False):
    """'아카이브 폴더를 ○○로 등록해 줘' 면 NAS(/Volumes)·문서에서 그 이름의 폴더를 찾고, 아니면 폴더 고르기 창.
    등록하면 바로 색인을 만든다."""
    m = re.search(r"폴더(?:를|는|을|에|로)?\s*['\"「]?(.+?)['\"」]?\s*(?:으로|로|를|을)?\s*(?:추가|설정|지정|등록|연결)", command)
    name = m.group(1).strip() if m else ""
    path = ""
    if name and name not in ("아카이브", "나스", "NAS", "아카이브 폴더"):
        home = Path.home()
        path = find_folder(name, only_roots=[*(str(v) for v in Path("/Volumes").glob("*") if v.name != "Macintosh HD"),
                                             str(home / "Documents"), str(home / "Desktop")])
        if not path:
            return speak(f"'{name}' 폴더를 찾지 못했어요. NAS 가 Finder 에 연결돼 있는지 확인해 주세요 (Finder → 이동 → 서버에 연결).")
    elif remote:
        return speak("폴더 고르기 창은 맥미니에서만 떠요. '아카이브 폴더를 ○○로 등록해 줘' 처럼 폴더 이름을 말씀해 주세요.")
    else:
        if not _mounted() and not connect_nas(command):
            return
        out = subprocess.run(["osascript", "-e", 'POSIX path of (choose folder with prompt "NAS 에서 소명서·문헌 아카이브 폴더를 골라 주세요" '
                              'default location (POSIX file "/Volumes"))'], capture_output=True, text=True, timeout=300)
        path = out.stdout.strip().rstrip("/")
        if out.returncode != 0 or not path:
            return speak("폴더 선택을 취소했어요.")
    p = subprocess.run([sys.executable, str(HERE / "archive.py"), "add", path], capture_output=True, text=True)
    if p.returncode != 0:
        return speak((p.stderr or p.stdout).strip()[:200] or "등록하지 못했어요.")
    speak(f"아카이브 폴더로 {Path(path).name} 를 등록했어요. 이어서 색인을 만들게요.")
    threading.Thread(target=build_archive_index, daemon=True).start()
_archiving = threading.Lock()


def build_archive_index(announce=True):
    """NAS 아카이브 폴더를 읽어 색인을 만든다 (새로 생기거나 바뀐 파일만). 말풍선에 진행도."""
    if not archive.folders():
        return speak("아카이브 폴더가 아직 등록되지 않았어요. 터미널에서 python3 archive.py add 폴더경로 로 등록해 주세요.") if announce else None
    if not _archiving.acquire(blocking=False):
        return speak("아카이브 색인을 이미 만들고 있어요.") if announce else None
    try:
        if announce:
            speak("아카이브의 소명서와 문헌을 읽어서 색인을 만들게요. 파일이 많으면 시간이 걸려요.")
        FACE.progress("archive", "아카이브 색인 준비 중")
        p = subprocess.Popen([sys.executable, str(HERE / "archive.py"), "build"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        lines = []
        for line in p.stdout:
            if line.startswith("PROGRESS "):
                pct, n = map(int, line.split()[1:3])
                FACE.progress("archive", f"아카이브 색인 중 · {n:,}개 읽음", pct)
            elif line.strip():
                lines.append(line.strip())
        p.wait()
        summary = (lines or ["아카이브 색인을 만들지 못했어요."])[-1]
        log(f"📚 {summary}")
        if announce:
            with BUSY, deaf():
                speak(summary)
    finally:
        FACE.progress("archive")
        _archiving.release()


# ── 소명 플레이북: NAS 아카이브의 소명서·성공례·템플릿·판례를 하나씩 읽고 유형별로 정리 (새 문서만 추가로) ──
PLAYBOOK = DATA / "playbook.json"      # 문서별 요약 카드 (경로 → {mtime, card})
PLAYBOOK_MD = DATA / "playbook.md"     # 플랫폼·제재 유형별 정리 (초안 쓸 때 참고)
LEARN_RE = re.compile(r"(아카이브|소명서|성공\s*사례|성공례|플레이북).{0,12}(학습|공부|익혀|읽고\s*정리|다시\s*정리)")
_learning = threading.Lock()
CARD_PROMPT = """아래는 스마트로보코리아 아카이브의 문서들이야 (소명서·성공례·템플릿·판례). 문서마다 요약 카드를 만들어 JSON 배열 한 줄로만 대답해 (다른 말 금지).
[{{"id": 문서 번호, "platform": "쿠팡/스마트스토어/11번가 등 (없으면 공통)", "sanction": "상표권 신고/저작권 신고/개인정보 위반/판매자 정지/정산 보류 등",
  "outcome": "복구 성공/일부 성공/거절/진행중/템플릿/판례", "arguments": ["핵심 논리 2~5개"], "evidence": ["제출한 증빙 자료"],
  "timeline": "걸린 기간·단계 (있으면)", "phrases": ["다시 쓸 만한 문장 1~3개 (고객 이름·상호·계정·상품번호는 빼고)"], "lesson": "한 줄 교훈"}}]
문서에 없는 내용은 지어내지 말고 빈칸. 개인정보(이름·사업자번호·연락처·계정 ID)는 카드에 넣지 마.

{docs}"""
SYNTH_PROMPT = """아래는 '{group}' 유형 사건들의 요약 카드야. 이걸로 우리 회사의 소명 플레이북 한 섹션을 마크다운으로 써 줘.
형식:
## {group}
- 잘 통한 핵심 논리 (많이 쓰인 순)
- 꼭 받아야 할 증빙 자료
- 진행 단계와 걸린 기간 (1차 소명 → 내용증명 → 공정거래조정원 등)
- 자주 실패한 이유와 주의할 점
- 다시 쓸 만한 문장
- 참고 문서: #번호 목록
카드에 없는 내용은 지어내지 마. 개인정보는 쓰지 마.

{cards}"""


def build_playbook(announce=True):
    """아카이브 문서를 학습해 플레이북을 만든다. 이미 읽은 문서는 건너뛰고 새로 생기거나 바뀐 것만 읽는다."""
    if not _learning.acquire(blocking=False):
        return speak("아카이브 학습을 이미 하고 있어요.") if announce else None
    try:
        documents = archive.docs()
        if not documents:
            return speak("학습할 문서가 없어요. 먼저 '아카이브 색인 만들어 줘' 라고 해 주세요.") if announce else None
        state = _json_file(PLAYBOOK, {})
        todo = [d for d in documents if state.get(d[3], {}).get("mtime") != d[5]]
        if announce:
            speak(f"아카이브 문서 {len(documents)}개 중 새로 읽을 {len(todo)}개를 학습할게요. 시간이 꽤 걸려요." if todo
                  else "새로 학습할 문서는 없어요. 플레이북만 다시 정리할게요.")
        for k in range(0, len(todo), 4):
            batch = todo[k:k + 4]
            FACE.progress("learn", f"아카이브 학습 {k}/{len(todo)}", k * 100 // max(len(todo), 1))
            text = "\n\n".join(f"=== 문서 #{rid} [{kind}] {title} ===\n{body[:5000]}" for rid, title, kind, path, body, _ in batch)
            answer = Brain(workdir=DATA, remember=False).ask(CARD_PROMPT.format(docs=text), tools=False)
            try:
                cards = {int(c["id"]): c for c in json.loads(answer[answer.index("["): answer.rindex("]") + 1]) if "id" in c}
            except (ValueError, TypeError, KeyError):
                log(f"(학습 실패) {answer[:80]}")
                continue
            for rid, title, kind, path, body, mtime in batch:
                if rid in cards:
                    state[path] = {"mtime": mtime, "id": rid, "title": title, "kind": kind, "card": cards[rid]}
            PLAYBOOK.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        # 유형별로 묶어서 플레이북 정리
        groups = {}
        for v in state.values():
            c = v["card"]
            key = (c.get("sanction") or "기타").split("/")[0].strip() or "기타"
            groups.setdefault(key, []).append({"id": v["id"], "kind": v["kind"], **c})
        sections = []
        for n, (group, items) in enumerate(sorted(groups.items(), key=lambda g: -len(g[1]))):
            FACE.progress("learn", f"플레이북 정리 {n + 1}/{len(groups)}", 90)
            sections.append(Brain(workdir=DATA, remember=False).ask(
                SYNTH_PROMPT.format(group=group, cards=json.dumps(items, ensure_ascii=False)[:40000]), tools=False).strip())
        PLAYBOOK_MD.write_text(f"# 스마트로보코리아 소명 플레이북 ({time.strftime('%Y-%m-%d')} · 문서 {len(state)}개)\n\n"
                               + "\n\n".join(sections) + "\n", encoding="utf-8")
        log(f"📘 플레이북: 문서 {len(state)}개, 유형 {len(groups)}개")
        if announce:
            with BUSY, deaf():
                speak(f"학습을 마쳤어요. 문서 {len(state)}개를 {len(groups)}가지 유형으로 정리했어요. "
                      "이제 상담 답장과 소명서 초안에 반영돼요.")
    finally:
        FACE.progress("learn")
        _learning.release()


def playbook_for(query, limit=3000):
    """플레이북에서 이 사건(플랫폼·사유)과 맞는 섹션들."""
    if not PLAYBOOK_MD.exists():
        return ""
    words = [w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", query)]
    sections = re.split(r"(?m)^## ", PLAYBOOK_MD.read_text(encoding="utf-8"))[1:]
    scored = sorted(sections, key=lambda sec: -sum(sec.count(w) for w in words))
    out = ""
    for sec in scored[:3]:
        if sum(sec.count(w) for w in words) == 0 and out:
            break
        out += "## " + sec.strip() + "\n\n"
    return out[:limit]


# ── 고객에게 메일 보내기: 대표님이 '비서야 C2612-001 보내줘' 라고 했을 때만 (자동 발송 안 함) ──
SEND_RE = re.compile(r"(C\d{4}-\d{3})?.{0,20}(안내\s*)?(메일|초안|답장)?.{0,6}(보내\s*줘|보내줘|발송\s*해|발송해|전송해|보내)")
CASE_ID_RE = re.compile(r"C\d{4}-\d{3}")


def send_case_draft(command):
    m = CASE_ID_RE.search(command)
    cid = m.group(0) if m else None
    if not cid:
        names = [w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", command) if w not in ("비서야", "비서", "보내줘", "메일", "초안", "답장", "안내")]
        cid = next((cases.find(w) for w in names if cases.find(w)), None)
    if not cid or cid not in cases.load()["cases"]:
        return speak("어느 고객에게 보낼지 모르겠어요. 'C2612-001 보내줘' 처럼 고객 번호로 말씀해 주세요.")
    if getattr(_local, "telegram_group", False):
        return speak("고객 메일 발송은 단톡방이 아니라 개인 대화나 용용이 화면에서만 할 수 있어요.")
    c = cases.load()["cases"][cid]
    if not c.get("email") or not c.get("draft"):
        return speak(f"{cid} 는 {'이메일 주소' if not c.get('email') else '보낼 초안'}가 없어요.")
    subject, _, body = c["draft"].strip().partition("\n")
    subject = re.sub(r"^(제목\s*[:：]\s*)", "", subject).strip() or "스마트로보코리아 상담 안내"
    try:
        msgid = mailsend.send(c["email"], subject, body.strip())
    except SystemExit as e:
        return speak(str(e))
    except Exception as e:
        return speak(f"메일을 보내지 못했어요: {e}")
    cases.update(cid, f"안내 메일 발송 → {c['email']}", status="안내발송" if c["status"] == "접수" else c["status"],
                 sent_at=time.strftime("%Y-%m-%d %H:%M"), sent_msgid=msgid)
    speak(f"{cid} {c['name']}님({c['email']})께 '{subject}' 메일을 보냈어요.")


# ── 프로젝트 현황: 제휴 상담 고객 전체를 한눈에 ──
PROJECT_RE = re.compile(r"프로젝트.{0,6}(현황|상황|진행)|(제휴|상담\s*고객).{0,6}(현황|상황|목록)")


PM_SETUP_RE = re.compile(r"(PM|피엠)\s*(AI|에이아이)?.{0,12}(연결|가져와|통합|찾아)", re.I)
PM_STATUS_RE = re.compile(r"(PM|피엠)\s*(AI|에이아이)?.{0,8}(현황|과제|진행)|과제.{0,6}(진행\s*)?현황", re.I)


def connect_pm(command=""):
    """PM AI(srpm)의 진행현황 DB 를 찾아 연결. srpm 이 안 붙어 있으면 NAS 에서 연결 창을 띄운다."""
    root = Path("/Volumes/srpm")
    if not root.is_dir():
        host = MODE.get("nas") or "121.158.16.91"
        subprocess.run(["open", f"smb://{host}/srpm"], check=False)
        speak("NAS 의 srpm 폴더를 연결하고 있어요. 로그인 창이 뜨면 아이디와 비밀번호를 넣어 주세요.")
        for _ in range(60):
            time.sleep(2)
            if root.is_dir():
                break
        else:
            return speak("srpm 폴더가 아직 연결되지 않았어요. Finder 에서 연결한 뒤 다시 말씀해 주세요.")
    p = subprocess.run([sys.executable, str(HERE / "pm.py"), "setup", str(root)], capture_output=True, text=True, timeout=600)
    if "✅" not in p.stdout:
        log(p.stdout[-1500:] + p.stderr[-500:])
        return speak("srpm 에서 과제 진행현황 표를 찾지 못했어요. 터미널에서 python3 pm.py schema 결과를 보여 주시면 맞춰 드릴게요.")
    try:
        summary = pm.status()
    except SystemExit as e:
        summary = str(e)
    speak("PM AI 과제 데이터를 연결했어요. 앞으로 '프로젝트 현황'에 함께 나와요.\n" + summary)


PAGES_RE = re.compile(r"^/(pm|map|pages)(@\w+)?$|현황\s*보기|현황\s*(페이지|버튼|판\s*링크)|연관\s*계정\s*맵|과제\s*현황\s*(페이지|버튼)", re.I)


ASSOC_RE = re.compile(r"연관\s*계정.{0,8}(현황|목록|표|상태|알려|보여|있)|회원별.{0,6}(계정|연관)")


def ts_url():
    """밖에서 용용이 화면을 여는 주소 (Tailscale). 한 번 찾으면 기억."""
    if MODE.get("ts_url"):
        return MODE["ts_url"]
    for ts in ("tailscale", "/Applications/Tailscale.app/Contents/MacOS/Tailscale"):
        try:
            out = subprocess.run([ts, "status", "--json"], capture_output=True, text=True, timeout=10).stdout
            name = json.loads(out)["Self"]["DNSName"].rstrip(".")
            if name:
                MODE["ts_url"] = f"https://{name}"
                return MODE["ts_url"]
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            continue
    return ""


def send_pages(text="📊 현황보기 — 버튼을 누르면 텔레그램 안에서 열려요."):
    """텔레그램에 '과제 현황'·'연관계정 맵' 버튼. 미니앱이 설정돼 있으면 텔레그램 안 팝업(로그인 없음),
    아니면 Tailscale 주소(용용이 로그인)로."""
    chat = getattr(_local, "telegram", None)
    reply = getattr(_local, "telegram_reply", None)
    app = miniapp.app_url()
    if chat and app:
        if getattr(_local, "telegram_group", False):  # 단체방: BotFather 에 등록한 미니앱 링크
            return telegram_bot.send_buttons(chat, text, [("📊 과제 진행 현황", miniapp.group_link("pm")),
                                                          ("🕸️ 연관계정 맵", miniapp.group_link("map"))], reply)
        base = app.rsplit("/", 1)[0]
        return telegram_bot.send_buttons(chat, text, [("📊 과제 진행 현황", f"{base}/pm.html", "app"),
                                                      ("🕸️ 연관계정 맵", f"{base}/assoc.html", "app")], reply)
    url = ts_url()
    if not url:
        return speak("밖에서 여는 주소(Tailscale)를 찾지 못했어요. 맥미니에서 Tailscale 이 켜져 있는지 확인해 주세요.")
    if not chat:
        return speak(f"과제 현황: {url}/pm.html\n연관계정 맵: {url}/assoc.html")
    telegram_bot.send_buttons(chat, text + "\n(맥미니에서 python3 miniapp.py setup 을 한 번 하면 로그인 없이 텔레그램 안에서 열려요)",
                              [("📊 과제 진행 현황", f"{url}/pm.html"), ("🕸️ 연관계정 맵", f"{url}/assoc.html")], reply)


def _pm_route(fn):
    def route(body):
        try:
            return fn(body)
        except SystemExit as e:
            return {"ok": False, "error": str(e)}
    return route


def project_status():
    data = cases.load()["cases"]
    if not data:
        try:
            return "아직 제휴 상담 고객이 없어요." + ("\n\n" + pm.status() if pm.conf().get("db") else "")
        except (SystemExit, Exception) as e:
            return f"아직 제휴 상담 고객이 없어요. (PM AI 과제를 읽지 못했어요: {e})"
    by = {}
    for c in data.values():
        by[c["status"]] = by.get(c["status"], 0) + 1
    month = time.strftime("%Y-%m")
    paid = sum(c.get("paid") or cases.total(c) for c in data.values() if str(c.get("paid_at", "")).startswith(month))
    unsent = [f"{cid} {c['name']}" for cid, c in data.items() if c["status"] == "접수" and c.get("draft")]
    week = time.strftime("%Y-%m-%d", time.localtime(time.time() - 7 * 86400))
    new = [f"{cid} {c['name']}" for cid, c in data.items() if c.get("created", "") >= week]
    lines = ["📋 제휴 상담 프로젝트 현황",
             "상태별: " + ", ".join(f"{k} {v}" for k, v in sorted(by.items(), key=lambda x: cases.STATUSES.index(x[0]) if x[0] in cases.STATUSES else 99)),
             f"이번 달 입금: {paid:,}원 (부가세 포함)"]
    if new:
        lines.append("최근 7일 새 상담: " + ", ".join(new))
    if unsent:
        lines.append("✍️ 안내 메일 아직 안 보냄: " + ", ".join(unsent))
    due = cases.due()
    if due:
        lines.append("⏳ 6개월 보장 임박/경과: " + ", ".join(f"{cid} {c['name']}({left}일)" for left, cid, c in due))
    lines.append("\n진행 중 고객\n" + cases.listing("진행"))
    if pm.conf().get("db"):  # PM AI 과제도 함께
        try:
            lines.append("\n" + pm.status())
        except (SystemExit, Exception) as e:
            lines.append(f"\n(PM AI 과제를 읽지 못했어요: {e} — NAS srpm 연결을 확인해 주세요)")
    return "\n".join(lines)


def _intake_notify(text):
    log(text.split("\n")[0])
    FACE.chat("yongyong", text)
    telegram_bot.notify(text)


def handle_intake_mail(row):
    rowid, date, sender, rcpt, subject, body = row
    listing = "\n".join(f"{cid} {c['name']} {c.get('company', '')} {c.get('email', '')} ({c['status']})"
                        for cid, c in cases.load()["cases"].items()) or "(없음)"
    mail = f"날짜: {date}\n보낸 사람: {sender}\n받는 사람: {rcpt}\n제목: {subject}\n\n{(body or '')[:6000]}"
    answer = Brain(workdir=DATA, remember=False).ask(INTAKE_PROMPT.format(cases=listing, mail=mail), tools=False)
    try:
        info = json.loads(answer[answer.index("{"): answer.rindex("}") + 1])
    except ValueError:
        log(f"(상담 메일 분석 실패) {answer[:80]}")
        return
    kind, cid = info.get("kind", "기타"), info.get("case") or ""
    if cid not in cases.load()["cases"]:
        cid = ""
    if kind == "신규상담" and not cid:
        fields = {k: str(info.get(k) or "") for k in ("company", "phone", "platform", "account", "issue")}
        cid = cases.new(info.get("name") or sender.split("<")[0].strip() or "이름 미상",
                        info.get("email") or (re.findall(r"[\w.+-]+@[\w.-]+", sender) or [""])[0],
                        str(info.get("code") or ""), **fields)
        templates = TEMPLATES.read_text(encoding="utf-8")[:3000] if TEMPLATES.exists() else "(없음)"
        draft = Brain(workdir=DATA, remember=False).ask(DRAFT_PROMPT.format(
            info=json.dumps(info, ensure_ascii=False), templates=templates,
            playbook=playbook_for(f"{info.get('platform', '')} {info.get('issue', '')}") or "(아직 없음)"), tools=False).strip()
        cases.update(cid, "첫 안내 초안 작성", draft=draft)
        refs = archive_refs(f"{info.get('platform', '')} {info.get('issue', '')}")
        _intake_notify(f"📮 새 제휴 상담 접수 [{cid}]\n{info.get('summary', '')}\n제휴 코드: {info.get('code') or '없음'}\n"
                       + (f"\n📚 아카이브 참고 자료\n{refs}\n" if refs else "")
                       + f"\n✍️ 첫 안내 메일 초안\n\n{draft}\n\n"
                       f"👉 그대로 보내려면 '비서야 {cid} 보내줘', 고치려면 '비서야 {cid} 초안에서 ○○ 고쳐줘' (개인 대화에서)")
    elif kind == "입금알림":
        amount = int(re.sub(r"[^\d]", "", str(info.get("amount") or 0)) or 0)
        payer = str(info.get("payer") or "")
        waiting = [(k, c) for k, c in cases.load()["cases"].items()
                   if c["status"] in ("접수", "안내발송", "계약대기", "입금대기") and payer and payer[:3] in (c["name"] + c.get("company", ""))]
        if len(waiting) == 1:
            k, c = waiting[0]
            supply = c.get("amount") or round(amount / (1 + cases.VAT_RATE))
            cases.update(k, f"입금 확인 {amount:,}원 ({payer})", amount=supply, paid=amount,
                         paid_at=time.strftime("%Y-%m-%d"), status="입금완료")
            if amount != cases.total(c | {"amount": supply}):
                _intake_notify(f"⚠️ [{k}] 받을 금액은 {cases.total(c | {'amount': supply}):,}원(부가세 포함)인데 {amount:,}원이 들어왔어요.")
            _intake_notify(f"💰 입금 확인 [{k}] {c['name']} {amount:,}원\n세금계산서·현금영수증을 발행해 주세요. "
                           "필요 자료를 다 받으면 '비서야 " + c["name"] + " 착수' 라고 알려 주세요 (그날부터 6개월 보장).")
        else:
            _intake_notify(f"💰 입금 알림이 왔는데 어느 고객인지 모르겠어요: {payer} {amount:,}원\n'비서야 ○○ 입금 확인' 이라고 알려 주세요.")
    elif kind == "고객회신" and cid:
        cases.update(cid, "고객 회신: " + str(info.get("summary", ""))[:100])
        c = cases.load()["cases"][cid]
        _intake_notify(f"✉️ [{cid}] {c['name']}님 회신\n{info.get('summary', '')}")
    else:
        log(f"(상담 메일함: {kind}) {subject[:40]}")


def intake_watch():
    """상담 접수 Gmail 을 10분마다 확인해서 새 메일을 처리한다. 로그인이 거절되면 멈춘다 (계정 보호조치 방지)."""
    while True:
        time.sleep(INTAKE_SEC)
        conf = _json_file(INTAKE_MAIL, {})
        user = conf.get("id", "")
        if not user or INTAKE_PAUSED.exists():
            continue
        try:
            if conf.get("via") == "naver":  # Gmail → 네이버 자동 전달: 네이버 메일을 새로 가져온 뒤 그중 접수 메일만 처리
                if NAVER_MAIL.exists() and not NAVER_PAUSED.exists():
                    sync_naver_mail(announce=False)
                p = subprocess.CompletedProcess([], 0)
            else:
                p = subprocess.run([sys.executable, str(HERE / "mailsync.py"), "sync", user], capture_output=True, text=True, timeout=1800)
            if p.returncode == 2:
                INTAKE_PAUSED.write_text(time.strftime("%Y-%m-%d %H:%M"))
                _intake_notify("⚠️ 상담 접수 Gmail 에 로그인이 안 돼서 확인을 멈췄어요. 새 앱 비밀번호로 "
                               f"'python3 mailsync.py setup {user}' 를 실행하고 data/intake_paused 를 지워 주세요.")
                continue
            rows, top = _intake_new_mails()
            for row in rows:
                try:
                    handle_intake_mail(row)
                except Exception as e:
                    log(f"(상담 메일 처리 오류) {e}")
                INTAKE_STATE.write_text(json.dumps({"rowid": row[0]}))
            if not rows:
                INTAKE_STATE.write_text(json.dumps({"rowid": max(top, _json_file(INTAKE_STATE, {}).get("rowid") or 0)}))
        except Exception as e:
            log(f"(상담 메일 확인 실패) {e}")


def guarantee_check():
    """매일 아침: 6개월 보장이 30일 안 남았거나 지난 미해결 고객을 알린다."""
    rows = cases.due()
    if rows:
        _intake_notify("⏳ 6개월 보장 확인\n" + "\n".join(
            f"[{cid}] {c['name']} — " + (f"{left}일 남음" if left >= 0 else f"{-left}일 지남 → 30% 환불 검토")
            for left, cid, c in rows))


def naver_mail_watch():
    """30분마다 네이버 메일의 새 메일을 조용히 색인에 넣는다 (연결해 둔 경우만)."""
    while True:
        time.sleep(NAVER_SYNC_SEC)
        if NAVER_MAIL.exists() and not NAVER_PAUSED.exists():
            try:
                sync_naver_mail(announce=False)
            except Exception as e:
                log(f"(네이버 메일 연동 실패) {e}")


def build_mail_index(announce=True):
    """등록한 메일 백업 폴더들을 읽어 검색 색인(data/mail.db)을 만든다. 새로 생기거나 바뀐 파일만."""
    dirs = [d for d in MODE.get("mail_dirs", []) if Path(d).is_dir()]
    missing = [d for d in MODE.get("mail_dirs", []) if not Path(d).is_dir()]
    if not dirs:
        if announce:
            speak("읽을 메일 백업 폴더가 없어요. '메일 백업 폴더 추가해 줘' 라고 하시거나, NAS 가 연결돼 있는지 확인해 주세요.")
        return
    if not _mail_indexing.acquire(blocking=False):
        return speak("메일 색인을 이미 만들고 있어요.") if announce else None
    try:
        if announce:
            speak("메일 백업을 읽어서 색인을 만들게요. 메일이 많으면 시간이 걸려요. 끝나면 알려 드릴게요.")
        FACE.progress("mail", "메일 색인 준비 중")
        p = subprocess.Popen([sys.executable, str(HERE / "mailindex.py"), "build", *dirs],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        lines = []
        for line in p.stdout:
            if line.startswith("PROGRESS "):
                pct, mails = map(int, line.split()[1:3])
                FACE.progress("mail", f"메일 색인 중 · {mails:,}통 읽음", pct)
            elif line.strip():
                lines.append(line.strip())
        p.wait()
        FACE.progress("mail")
        summary = (lines or ["색인을 만들지 못했어요."])[-1]
        log(f"📨 {summary}" + (f" (연결 안 된 폴더: {', '.join(missing)})" if missing else ""))
        if announce:
            with BUSY, deaf():
                speak(summary.replace("색인 완료:", "메일 색인을 다 만들었어요.") +
                      (" 연결이 안 된 폴더가 있어요. NAS 가 연결됐는지 확인해 주세요." if missing else ""))
    finally:
        FACE.progress("mail")
        _mail_indexing.release()


def pick_evidence_folder(command=""):
    """'증빙 폴더를 ○○로 설정해 줘' 면 그 이름의 하위 폴더를 찾고, 아니면 폴더 고르기 창을 띄운다."""
    m = re.search(r"폴더(?:를|는|을)?\s*['\"「]?(.+?)['\"」]?\s*(?:으로|로)\s*(?:설정|지정|바꿔)", command)
    if m and m.group(1).strip() not in ("증빙", "증빙자료"):
        found = find_folder(m.group(1).strip())
        if not found:
            return speak(f"'{m.group(1).strip()}' 폴더를 찾지 못했어요. MYBOX 동기화가 끝났는지 확인해 주세요.")
        MODE["evidence"] = found
        mode_route({})
        return speak(f"증빙자료 폴더를 {Path(found).name} 로 정했어요.")
    out = subprocess.run(["osascript", "-e", 'POSIX path of (choose folder with prompt "계정복구 증빙자료가 있는 폴더를 골라 주세요 (예: MYBOX 안의 폴더)")'],
                         capture_output=True, text=True, timeout=300)
    path = out.stdout.strip().rstrip("/")
    if out.returncode != 0 or not path:
        return speak("폴더 선택을 취소했어요.")
    MODE["evidence"] = path
    mode_route({})
    speak(f"증빙자료 폴더를 {Path(path).name} 로 정했어요. 상담할 때 이 폴더 자료를 참고할게요.")


def system_prompt():
    memo = MEMO.read_text(encoding="utf-8").strip() if MEMO.exists() else "(아직 없음)"
    ev = evidence_dir()
    persona = (PERSONA.replace("{EVIDENCE}", ev or "(아직 없음 — 대표님께 '증빙 폴더 설정해 줘' 라고 해 달라고 안내)")
               .replace("{WEATHER}", str(HERE / "weather.py")).replace("{NEWS}", str(HERE / "news.py"))
               .replace("{KMONG}", str(HERE / "kmong.py")).replace("{KMONG_REPORT}", str(REPORTS["크몽"][1])).replace("{SALES}", str(DATA / "sales.md")).replace("{GENIE}", str(HERE / "genie.py")).replace("{HUB}", str(HERE / "hub.py")).replace("{DOCREAD}", str(HERE / "docread.py")).replace("{EVIDENCE_INDEX}", str(EVIDENCE_INDEX_MD)).replace("{MAILINDEX}", str(HERE / "mailindex.py")).replace("{PY}", sys.executable).replace("{LEAVE}", str(HERE / "leave.py")).replace("{CASES}", str(HERE / "cases.py")).replace("{CONTRACT}", str(HERE / "contract.py")).replace("{ARCHIVE}", str(HERE / "archive.py")).replace("{PLAYBOOK}", str(PLAYBOOK_MD)).replace("{PM}", str(HERE / "pm.py"))
               .replace("{DRAFT}", str(DRAFT)).replace("{BLOG_DIR}", str(BLOG_DIR)).replace("{TEMPLATES}", str(DATA / "kmong_templates.md"))
               .replace("{TODAY}", time.strftime("%Y-%m-%d (%a)")))
    return f"{persona}\n\n기억 (파일: {MEMO})\n{memo}\n"


class Brain:
    """Claude Code(`claude -p`)를 두뇌로 사용. Claude Pro 로그인 그대로 사용한다."""

    def __init__(self, workdir=WORKDIR, remember=True):
        self.workdir = workdir
        self.remember = remember
        self.session_id = None

    def ask(self, text, tools=True):
        cmd = [
            "claude", "-p", text,
            "--output-format", "json",
            "--append-system-prompt", system_prompt(),
            "--permission-mode", "acceptEdits",
            "--add-dir", str(DATA),
            *[a for d in evidence_dirs() for a in ("--add-dir", d)],
        ]
        if tools:
            cmd += ["--allowedTools", ALLOWED_TOOLS, "--disallowedTools", DISALLOWED_TOOLS]
        else:  # 생각만 하고 아무 도구도 쓰지 않음
            cmd += ["--disallowedTools", "Bash,WebSearch,WebFetch,Read,Edit,Write,Glob,Grep,Task,TodoWrite"]
        if self.remember and self.session_id:
            cmd += ["--resume", self.session_id]
        try:
            p = subprocess.run(cmd, cwd=self.workdir, capture_output=True, text=True, timeout=1800)
            data = json.loads(p.stdout)
        except subprocess.TimeoutExpired:
            return "작업이 너무 오래 걸려서 멈췄어요."
        except json.JSONDecodeError:
            log(f"claude 오류: {p.stderr.strip() or p.stdout.strip()}")
            return "죄송해요, 처리하다가 문제가 생겼어요. 터미널을 확인해 주세요."
        self.session_id = data.get("session_id", self.session_id)
        for d in data.get("permission_denials") or []:
            log(f"(권한 막힘) {d.get('tool_name')} {json.dumps(d.get('tool_input', {}), ensure_ascii=False)[:120]}")
        result = data.get("result") or "처리했어요."
        if needs_login(result):
            FACE.show("login")
            return "Claude 로그인이 필요해요. 화면의 로그인 버튼을 눌러 주세요."
        return result


BRAIN = Brain()  # 대화를 이어 가는 두뇌 (음성·텍스트 공용)


def needs_login(output):
    return "Not logged in" in output or "Please run /login" in output or "Invalid API key" in output


def check_login():
    """Claude Code 가 로그인돼 있는지 아주 짧은 질문으로 확인."""
    try:
        p = subprocess.run(["claude", "-p", "ok", "--max-turns", "1"], cwd=DATA,
                           capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return True  # 확인 자체가 안 되면 일단 진행하고, 실제 질문 때 다시 판단
    return not needs_login(p.stdout + p.stderr)


def login_start(_body):
    """터미널 창을 열어 `claude setup-token` 실행 → 브라우저에서 승인하면 토큰이 나온다."""
    claude = shutil.which("claude") or str(Path.home() / ".local/bin/claude")
    subprocess.run(["osascript",
                    "-e", 'tell application "Terminal" to activate',
                    "-e", f'tell application "Terminal" to do script "\\"{claude}\\" setup-token"'],
                   check=False, capture_output=True)
    return {"ok": True}


def login_token(body):
    """로그인 화면에 붙여넣은 토큰을 저장하고 바로 적용."""
    token = re.sub(r"\s+", "", str(body.get("token", "")))
    if not token.startswith("sk-ant-"):
        return {"ok": False, "error": "sk-ant- 로 시작하는 토큰을 붙여넣어 주세요."}
    old = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
    os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = token
    if not check_login():
        if old is None:
            os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN")
        else:
            os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = old
        return {"ok": False, "error": "이 토큰으로 로그인되지 않았어요. 다시 시도해 주세요."}
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    lines = [ln for ln in lines if not ln.startswith("export CLAUDE_CODE_OAUTH_TOKEN=")]
    lines.append(f'export CLAUDE_CODE_OAUTH_TOKEN="{token}"')
    ENV_FILE.write_text("\n".join(lines) + "\n")
    ENV_FILE.chmod(0o600)

    def greet():
        with BUSY, deaf():
            speak("로그인됐어요! 이제 용용아 하고 불러 주세요.")
    threading.Thread(target=greet, daemon=True).start()
    return {"ok": True}


def report_route(body):
    title, path = REPORTS.get(str(body.get("name", "")), (None, None))
    if not path or not path.exists():
        return {"ok": False, "error": "아직 보고서가 없어요."}
    updated = time.strftime("%m월 %d일 %H:%M 작성", time.localtime(path.stat().st_mtime))
    return {"ok": True, "title": f"🧾 {title}", "updated": updated, "text": path.read_text(encoding="utf-8")}


def show_panels(answer):
    """대답 속 [[날씨:강릉]] [[뉴스:경제]] [[크몽]] 표시대로 화면 패널을 띄우고, 소리로 읽을 글만 돌려준다."""
    tags = PANEL_TAG.findall(answer)
    if tags:
        kind, arg = tags[-1]
        if kind == "날씨" and arg:
            FACE.panel("weather", place=arg)
            if MODE.get("region") != arg:
                MODE["region"] = arg
                mode_route({})
        elif kind == "뉴스":
            FACE.panel("news", topic=arg)
        elif kind == "크몽":
            FACE.panel("report", name="크몽")
        elif kind == "답변":
            FACE.panel("draft")
        elif kind == "블로그":
            FACE.panel("blog")
        tg = getattr(_local, "telegram", None)
        if tg:  # 텔레그램에는 화면 패널이 없으니 그 내용을 글·파일로 보낸다
            telegram_panel(tg, kind)
    return PANEL_TAG.sub("", answer).strip()


def _plain(md):
    """텔레그램용: 마크다운 표시를 읽기 쉬운 글로."""
    md = re.sub(r"^#{1,6}\s*(.+)$", r"■ \1", md, flags=re.M)
    return re.sub(r"\*\*(.+?)\*\*", r"\1", md).strip()


def telegram_panel(chat, kind):
    reply_to = getattr(_local, "telegram_reply", None)
    if kind == "크몽":
        path = REPORTS["크몽"][1]
        if path.exists():
            when = time.strftime("%m월 %d일 %H:%M 기준", time.localtime(path.stat().st_mtime))
            telegram_bot.send(chat, f"📊 크몽 현황판 ({when})\n\n" + _plain(path.read_text(encoding="utf-8")), reply_to)
        else:
            telegram_bot.send(chat, "크몽 현황판 파일이 아직 없어요. 잠시 뒤 다시 물어봐 주세요.", reply_to)
    elif kind == "답변" and DRAFT.exists():
        info, _, reply = DRAFT.read_text(encoding="utf-8").partition("## 답변 초안")
        telegram_bot.send(chat, "✍️ 답변 초안 (크몽에 붙여 넣기 전에 확인해 주세요)\n\n" + _plain(reply or info), reply_to)
    elif kind == "블로그":
        files = sorted(BLOG_DIR.glob("*.md")) if BLOG_DIR.exists() else []
        if files:
            telegram_bot.send_file(chat, files[-1], "📝 이번 주 블로그 초안")


def briefing():
    log("아침 브리핑 시작")
    answer = Brain().ask(BRIEFING_PROMPT)
    with BUSY, deaf():
        speak("좋은 아침이에요, 대표님. " + show_panels(answer))


IDLE_MIN = int(os.environ.get("YONGYONG_IDLE_MIN", "10"))  # 맥을 이만큼 안 쓰면 대기 화면 (0 이면 끔)


def system_idle_seconds():
    """맥 전체에서 마지막으로 키보드·마우스를 쓴 뒤 지난 시간(초). 다른 앱에서 일하는 것도 포함."""
    out = subprocess.run(["ioreg", "-c", "IOHIDSystem", "-d", "4"], capture_output=True, text=True).stdout
    m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', out)
    return int(m.group(1)) / 1e9 if m else 0.0


def idle_watch():
    """대기 화면은 맥을 정말 아무도 안 쓸 때만. 용용이가 일하는 중이거나 키보드·마우스를 쓰면 바로 닫음."""
    shown = False
    while True:
        time.sleep(15)
        try:
            idle = system_idle_seconds()
        except OSError:
            continue
        working = BUSY.locked() or _refreshing.locked()
        if not shown and idle >= IDLE_MIN * 60 and not working:
            FACE.panel("dash", on=True)
            shown = True
        elif shown and (idle < 20 or BUSY.locked()):
            FACE.panel("dash", on=False)
            shown = False


BLOG_DIR = DATA / "blog"
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
BLOG_PROMPT = "이번 주 블로그 글 초안을 써 줘. 화면에 띄울 수 있게 대답 끝에 [[블로그]] 를 붙여."


def blog_week():
    """매주 정해진 요일·시각에 블로그 초안을 만들고 알려 준다 (올리기는 대표님이 직접)."""
    log("📝 이번 주 블로그 초안 쓰는 중")
    answer = Brain(remember=False).ask(BLOG_PROMPT)
    with BUSY, deaf():
        speak(show_panels(answer))
        speak("네이버 글쓰기 화면에 미리 채워 둘게요.", then="thinking")
        msg = blog_fill("naver")  # 발행 직전까지 준비해 두고, 발행은 대표님이 확인 후
        log(f"📝 {msg}")
        speak(msg)


def blog_route(_body):
    files = sorted(BLOG_DIR.glob("*.md")) if BLOG_DIR.exists() else []
    if not files:
        return {"ok": False, "tistory": MODE.get("tistory", "")}
    text = files[-1].read_text(encoding="utf-8")
    out = {"ok": True, "tistory": MODE.get("tistory", ""),
           "updated": files[-1].stem + " 초안 · 확인하고 직접 올려 주세요"}
    for key, name in (("naver", "네이버"), ("tistory", "티스토리")):
        m = re.search(r"^##\s*" + name + r"\s*\n(.*?)(?=^##\s|\Z)", text, re.S | re.M)  # '## 이미지' 앞에서 끝남
        part = m.group(1) if m else ""
        title = re.search(r"^제목\s*[:：]\s*(.+)$", part, re.M)
        tags = re.search(r"^태그\s*[:：]\s*(.+)$", part, re.M)
        body = part.split("\n---", 1)[1] if "\n---" in part else part
        out[key] = {"title": title.group(1).strip() if title else "", "tags": tags.group(1).strip() if tags else "",
                    "body": body.strip()}
    m = re.search(r"^##\s*이미지\s*\n(.*?)(?=^##\s|\Z)", text, re.S | re.M)
    out["images"] = [{"kind": k.strip(), "parts": [x.strip() for x in v.split("|") if x.strip()]}
                     for k, v in re.findall(r"^\s*-\s*([^:：\n]+)[:：]\s*(.+)$", m.group(1) if m else "", re.M)]
    return out


def blog_fill(site):
    """최근 초안으로 글쓰기 화면을 열어 채운다 (발행은 대표님이 직접)."""
    try:
        title, body, tags = blogpost.latest(site)
        return blogpost.fill(site, title, body, tags, MODE.get("tistory", ""))
    except (kmong.SafariError, subprocess.TimeoutExpired) as e:
        return str(e)


def blog_fill_route(body):
    site = "tistory" if body.get("site") == "tistory" else "naver"
    msg = blog_fill(site)
    log(f"📝 {msg}")
    return {"ok": "넣었어요" in msg, "message": msg}


BLOG_POST_RE = re.compile(r"블로그.{0,10}(올려|채워|붙여|발행|업로드)|(네이버|티스토리).{0,8}(올려|채워)")


def handle_blog_post(command):
    if not BLOG_POST_RE.search(command):
        return False
    sites = ["tistory"] if "티스토리" in command else ["naver"] if "네이버" in command else ["naver", "tistory"]
    if "tistory" in sites and not MODE.get("tistory"):
        sites = [x for x in sites if x != "tistory"] or sites
    speak("블로그 글쓰기 화면을 열어서 초안을 채울게요.", then="thinking")
    for site in sites:
        msg = blog_fill(site)
        log(f"📝 {msg}")
        speak(msg)
    return True


def schedule_loop():
    """정해진 시각에 아침 브리핑, 주간 블로그 초안."""
    done = set()
    while True:
        time.sleep(15)
        now, today = time.strftime("%H:%M"), time.strftime("%Y-%m-%d")
        blog_day, _, blog_at = (MODE.get("blog") or "").partition(" ")
        jobs = [("briefing", BRIEFING_TIME, briefing),
                ("blog", blog_at if WEEKDAYS[time.localtime().tm_wday] == blog_day else "", blog_week),
                ("mailindex", "03:10" if MODE.get("mail_dirs") else "", lambda: build_mail_index(announce=False)),
                ("guarantee", "09:05", guarantee_check),
                ("archive", "03:30" if archive.folders() else "", lambda: build_archive_index(announce=False)),
                ("playbook", "04:30" if archive.folders() else "", lambda: build_playbook(announce=False))]
        for name, at, job in jobs:
            if at and now == at and (name, today) not in done:
                done.add((name, today))
                threading.Thread(target=job, daemon=True).start()


def load_mode():
    try:
        MODE.update({k: v for k, v in json.loads(SETTINGS.read_text()).items() if k in MODE})
    except (OSError, ValueError):
        pass


def mode_route(body):
    """화면에서 [음성 / 텍스트] 와 [대답 소리] 를 바꿀 때. 빈 요청이면 지금 설정만 돌려준다."""
    if body.get("input") in ("voice", "text"):
        MODE["input"] = body["input"]
        log("입력 방식: " + ("음성" if MODE["input"] == "voice" else "텍스트"))
    if "speak" in body:
        MODE["speak"] = bool(body["speak"])
    if "tistory" in body:
        MODE["tistory"] = re.sub(r"[^a-z0-9-]", "", str(body["tistory"]).lower())[:40]
    SETTINGS.write_text(json.dumps(MODE))
    publish_mode()
    return {"ok": True, **MODE, "input": input_mode(), "music": MUSIC.is_set()}


TRANSCRIBE_LOCK = threading.Lock()  # 맥 마이크와 휴대폰 음성을 동시에 받아 적지 않도록


def send_voice_to_phone(text):
    """대답을 음성 파일로 만들어 휴대폰 화면에 보낸다 (휴대폰이 재생)."""
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "say.wav"
        subprocess.run(["say", "-v", VOICE, "-r", "200", "-o", str(wav), "--file-format=WAVE",
                        "--data-format=LEI16@16000", for_speech(text)], check=False)
        if wav.exists():
            FACE.panel("audio", wav=base64.b64encode(wav.read_bytes()).decode())


def voice_route(body):
    """휴대폰에서 누르고 말한 소리(16kHz 16비트 PCM, base64)를 받아 적고 처리한다."""
    try:
        pcm = np.frombuffer(base64.b64decode(str(body.get("pcm", ""))), dtype=np.int16)
    except ValueError:
        return {"ok": False, "error": "소리를 받지 못했어요."}
    if len(pcm) < SAMPLE_RATE * 0.3:
        return {"ok": False, "error": "너무 짧아요. 버튼을 누른 채로 말해 주세요."}
    audio = (pcm.astype(np.float32) / 32768.0)[: SAMPLE_RATE * 60]
    with TRANSCRIBE_LOCK:
        text = transcribe(audio)
    text = WAKE_RE.sub("", text, count=1).strip() if WAKE_RE.match(text) else text
    if not text:
        return {"ok": False, "error": "잘 못 알아들었어요. 다시 말해 주세요."}
    quiet, reply = bool(body.get("_remote")), bool(body.get("reply", True))

    def run():
        _local.quiet, _local.voice_reply = quiet, reply
        with BUSY, deaf():
            log(f"📱🎤 {text}")
            FACE.chat("me", text)
            handle_command(text)
    threading.Thread(target=run, daemon=True).start()
    return {"ok": True, "text": text}


UPLOADS = DATA / "uploads"  # 대화창에 첨부한 파일 (사진, PDF, 문서)
UPLOAD_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".txt", ".md", ".csv", ".json", ".xlsx", ".xls",
              ".docx", ".pptx", ".hwp", ".zip"}


def upload_route(body):
    """첨부 파일 저장. 이름은 날짜를 붙이고 안전한 글자만 남긴다."""
    name = Path(str(body.get("name", "file"))).name
    ext = Path(name).suffix.lower()
    if ext not in UPLOAD_EXT:
        return {"ok": False, "error": f"{ext or '이 형식'} 파일은 아직 못 열어요. 사진·PDF·문서·엑셀을 올려 주세요."}
    try:
        data = base64.b64decode(str(body.get("data", "")), validate=True)
    except ValueError:
        return {"ok": False, "error": "파일을 받지 못했어요."}
    UPLOADS.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^0-9A-Za-z가-힣._-]+", "_", Path(name).stem)[:60] or "file"
    path = UPLOADS / f"{time.strftime('%Y%m%d-%H%M%S')}_{stem}{ext}"
    path.write_bytes(data)
    log(f"📎 첨부 저장: {path.name} ({len(data) // 1024}KB)")
    return {"ok": True, "id": path.name}


def attach_note(ids):
    """질문에 붙일 첨부 파일 안내 (업로드 폴더 안의 파일만)."""
    paths = [UPLOADS / Path(str(i)).name for i in ids or []]
    paths = [p for p in paths if p.is_file()]
    if not paths:
        return ""
    return ("\n\n[첨부 파일] 대표님이 아래 파일을 첨부했어. 먼저 Read 도구로 열어서 내용을 확인한 뒤 대답해 "
            f"(사진은 보이는 내용, PDF·문서는 핵심 내용을 확인. 워드·엑셀·파워포인트는 python3 {HERE / 'docread.py'} 파일 로 읽어):\n"
            + "\n".join(f"- {p}" for p in paths))


def ask_route(body):
    """화면 대화창에 글자로 입력한 질문 (첨부 파일 포함 가능)."""
    files = body.get("files") or []
    text = str(body.get("text", "")).strip() or ("첨부한 파일을 확인해 줘." if files else "")
    if not text:
        return {"ok": False, "error": "내용을 입력해 주세요."}
    note = attach_note(files)

    quiet = bool(body.get("_remote"))

    def run():
        _local.quiet, _local.voice_reply = quiet, False
        with BUSY, deaf():
            log(("📱 " if quiet else "⌨️ ") + text + (" 📎" if note else ""))
            handle_command(text, note)
    threading.Thread(target=run, daemon=True).start()
    return {"ok": True}


# 음악은 Claude 에게 맡기지 않고 여기서 바로 지니로 튼다 (다른 앱이 열리지 않도록)
MUSIC_STOP_RE = re.compile(r"(음악|노래|지니|플레이어)\S*\s*(좀\s*)?(꺼|멈춰|정지|그만|중지)")
MUSIC_PLAY_RE = re.compile(r"틀어|들려|(노래|음악|곡|지니).{0,10}(재생|켜|플레이|듣고\s*싶|들을래|찾아)"
                           r"|(재생|플레이).{0,6}(노래|음악|곡)|듣고\s*싶(어|다)|들을래")
YT = r"(?:유\s?튜\s?브|유\s?투\s?브|유튭|you\s?tube)"  # 음성인식이 "유투브", "YouTube" 로도 받아 적음
YT_RE = re.compile(YT, re.I)
GENIE_RE = re.compile(r"지니|genie", re.I)
MUSIC_SOURCE_RE = re.compile(r"(기본|앞으로|이제부터).{0,12}(" + YT + r"|지니)|(" + YT + r"|지니).{0,6}(기본으로|로\s*(바꿔|할게|해\s*줘))", re.I)
MUSIC_NEXT_RE = re.compile(r"다음\s*곡|넘겨|스킵|skip", re.I)
NOT_MUSIC_RE = re.compile(r"뉴스|날씨|브리핑|크몽|매출|요약|문의|보고|일정|메일")  # "뉴스 들려줘" 는 음악이 아님
VOLUME_RE = re.compile(r"(소리|볼륨|음량)\D{0,6}(\d{1,3})\s*(으로|로|%|퍼센트)")


def handle_music(command):
    """음악 요청이면 처리하고 True. 아니면 False."""
    m = VOLUME_RE.search(command)
    if m:
        speak(genie.volume(m.group(2)))
        return True
    m = MUSIC_SOURCE_RE.search(command)
    if m:
        MODE["music"] = "youtube" if YT_RE.search(m.group(0)) else "genie"
        mode_route({})
        speak("앞으로 음악은 " + ("유튜브" if MODE["music"] == "youtube" else "지니") + "로 틀게요.")
        return True
    if MUSIC_STOP_RE.search(command):
        MUSIC_QUEUE.clear()
        results = [genie.stop(), youtube.stop()]
        speak(next((r for r in results if "껐어요" in r), results[0]))
        set_music(False)
        return True
    if MUSIC.is_set() and MUSIC_NEXT_RE.search(command):
        if MUSIC_QUEUE:
            speak("다음 곡 틀게요.") if play_next() else speak("다음 곡을 틀지 못했어요.")
        else:
            speak("지니 플레이어 창에서 다음 곡 버튼을 눌러 주세요. 지금은 지니 재생목록으로 이어서 나오고 있어요.")
        return True
    if not MUSIC_PLAY_RE.search(command) or NOT_MUSIC_RE.search(command):
        return False
    source = "youtube" if YT_RE.search(command) else "genie" if GENIE_RE.search(command) else MODE.get("music", "genie")
    log(f"🎵 음악 서비스: {'유튜브' if source == 'youtube' else '지니'}")
    n = int(m.group(1)) if (m := re.search(r"(\d{1,2})\s*(곡|개)", command)) else 10
    n = max(1, min(n, 30))
    if source == "youtube":
        return play_youtube(command, n)
    speak("지니에서 찾아볼게요.", then="thinking", chat=False)
    plan = Brain(workdir=DATA, remember=False).ask(
        f"다음 음악 요청을 지니뮤직에서 {n}곡 이어서 틀 계획으로 바꿔 줘. JSON 한 줄만 쓰고 다른 말은 쓰지 마.\n"
        '- 가수나 장르 하나만 말했으면(예: "아이유 노래", "걸그룹 노래"): {"search": "검색어"}  (검색 결과 위에서부터 틀어)\n'
        f'- 특정 곡을 말했거나 분위기만 말했으면: {{"songs": ["가수 곡제목", ...]}}  ({n}곡, 말한 곡이 있으면 첫 곡으로, 나머지는 어울리는 실제 곡)\n'
        "요청: " + command, tools=False)
    try:
        plan = json.loads(plan[plan.index("{"): plan.rindex("}") + 1])
    except ValueError:
        plan = {"songs": [plan.strip().splitlines()[0][:60]]}
    MUSIC_QUEUE.clear()
    try:
        if plan.get("search"):
            log(f"🎵 지니 검색 후 {n}곡 연속: {plan['search']}")
            ok, titles, msg = genie.play_top(plan["search"], n)
            if not ok and not msg:  # '선택 듣기'를 못 하면 찾은 곡들을 한 곡씩 이어 틀기
                MUSIC_QUEUE.extend(titles or [plan["search"]])
                ok = play_next()
                msg = f"지니에서 {len(titles) or 1}곡을 한 곡씩 이어서 틀어요." if ok else "지니에서 재생하지 못했어요."
        else:
            songs = [x for x in plan.get("songs", []) if isinstance(x, str)][:n] or [command]
            log(f"🎵 지니 {len(songs)}곡 연속: {', '.join(songs)}")
            MUSIC_QUEUE.extend(songs)
            ok = play_next()
            msg = f"지니에서 {len(songs)}곡을 이어서 틀어요. 첫 곡은 {songs[0]}." if ok else "지니에서 재생하지 못했어요."
    except (kmong.SafariError, subprocess.TimeoutExpired, ValueError) as e:
        ok, msg = False, f"지니를 열지 못했어요: {e}"
    log(f"🎵 {msg}")
    if ok:
        set_music(True)
        msg += " 음악이 나오는 동안은 화면 아래 칸에 글자로 말씀해 주세요. 다음 곡은 '다음 곡'이라고 입력하세요."
    speak(msg)
    return True


def play_youtube(command, n):
    speak("유튜브에서 찾아볼게요.", then="thinking", chat=False)
    plan = Brain(workdir=DATA, remember=False).ask(
        "다음 음악 요청을 유튜브 검색어로 바꿔 줘. JSON 한 줄만 쓰고 다른 말은 쓰지 마. "
        '형식: {"query": "검색어", "views": true 또는 false}. 조회수·인기·많이 본 것을 원하면 views 는 true. '
        "검색어에는 '유튜브', '틀어 줘' 같은 말은 빼고 가수·곡·장르만.\n요청: " + command, tools=False)
    try:
        plan = json.loads(plan[plan.index("{"): plan.rindex("}") + 1])
    except ValueError:
        plan = {"query": re.sub(YT + r"(에서|로)?|틀어\s*줘|들려\s*줘", "", command, flags=re.I).strip(), "views": "조회수" in command}
    log(f"🎵 유튜브 {'조회수 순 ' if plan.get('views') else ''}{n}곡: {plan.get('query')}")
    MUSIC_QUEUE.clear()
    try:
        genie.stop()
        ok, titles, msg = youtube.play(str(plan.get("query") or command), n, bool(plan.get("views")))
    except (kmong.SafariError, subprocess.TimeoutExpired, ValueError) as e:
        ok, msg = False, f"유튜브를 열지 못했어요: {e}"
    log(f"🎵 {msg}")
    if ok:
        set_music(True)
        msg += " 음악이 나오는 동안은 화면 아래 칸에 글자로 말씀해 주세요."
    speak(msg)
    return True


TEMPLATE_EDIT_RE = re.compile(r"자주\s*쓰는\s*문구.{0,10}(추가|편집|수정|관리|열어|보여)")
TEMPLATE_RE = re.compile(r"자주\s*쓰는\s*문구.{0,10}(가져|읽어|불러|업데이트|새로|저장)")


def fetch_templates():
    speak("크몽 자주 쓰는 문구를 하나씩 열어서 읽어 올게요. 끝날 때까지 크몽 화면은 건드리지 말아 주세요.", then="thinking")
    try:
        text = kmong.read_templates(DATA / "kmong_templates.md")
    except kmong.SafariError as e:
        speak(str(e))
        return
    n = text.count("\n### ")
    if n:
        log(f"자주 쓰는 문구 {n}개 저장 → {DATA / 'kmong_templates.md'}")
        speak(f"자주 쓰는 문구 {n}개를 저장했어요. 이제 상담 초안에 참고할게요.")
    else:
        speak(text)


MODE_RE = re.compile(r"(텍스트|글자|채팅|음성|목소리)\s*(모드|로\s*(할게|하자|바꿔|대화))")


def offer_file(path):
    """만든 파일을 대화창 다운로드 버튼으로, 텔레그램에서 물어봤으면 텔레그램 파일로도 보낸다."""
    FACE.offer_file(path)
    tg = getattr(_local, "telegram", None)
    if tg:
        telegram_bot.send_file(tg, path, "용용이가 만든 파일이에요")


DOWNLOADS = Path.home() / "Downloads"
OFFER_EXT = {".xlsx", ".csv", ".docx", ".pdf", ".md", ".txt", ".pptx", ".hwp", ".zip", ".png", ".jpg"}


def ask_and_offer_files(prompt):
    """Claude 에게 묻고 대답한 뒤, 그동안 다운로드 폴더에 새로 만든 파일이 있으면 대화창에 다운로드 버튼으로 띄운다."""
    start = time.time() - 2
    speak(show_panels(BRAIN.ask(prompt)), then="listening")
    try:
        new = [f for f in DOWNLOADS.iterdir()
               if f.is_file() and f.suffix.lower() in OFFER_EXT and not f.name.startswith(".") and f.stat().st_mtime >= start]
    except OSError:
        return
    for f in sorted(new, key=lambda f: f.stat().st_mtime)[:5]:
        offer_file(f)


# ── 직원 연차: "난 김하진이야, 내 연차 몇 개야?", "오늘 연차 1개 썼어", "반차 썼어" (계산은 leave.py 가 정확히) ──
LEAVE_RE = re.compile(r"연차|반차|월차|휴가.{0,8}(썼|쓸|쓰|몇|남|냈|신청|기록|취소|사용)")
LEAVE_ALL_RE = re.compile(r"(직원|전체|모두|다들|우리).{0,8}(연차|휴가)|(연차|휴가).{0,6}(현황|전체|목록)")
LEAVE_CANCEL_RE = re.compile(r"(연차|반차|휴가).{0,10}(취소|잘못|빼|지워)")
_WHO = {"name": "", "at": 0.0}  # 마지막으로 "난 ○○야" 라고 한 직원 (30분 동안 기억)
_KO_NUM = {"한": 1, "하루": 1, "두": 2, "이틀": 2, "세": 3, "사흘": 3, "네": 4, "나흘": 4, "다섯": 5}


def _leave_days(command):
    """'연차 2개 썼어' → 2, '오후 연차 쓴대'·'반차' → 0.5, 숫자가 없으면 1. 쓴다는 말이 아니면(질문 등) None."""
    use = re.search(r"썼|쓴|쓸|써|쓰겠|쓰려|쓰고|사용|냈|낼|신청|다녀|쉬|휴무|반영|기록|넣어", command)
    question = re.search(r"몇|남은|남았|얼마|현황|알려|\?", command)
    if not use and not (re.search(r"반차|(오전|오후)\s*(연차|휴가)", command) and not question):
        return None
    if use and question and not re.search(r"반영|기록|넣어|썼|쓴대|쓴다|쓸게|써요", command):
        return None  # '연차 몇 개 쓸 수 있어?' 같은 질문
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:개|일)", command)
    if m:
        return float(m.group(1))
    if re.search(r"반차|(오전|오후)\s*(에\s*)?(연차|휴가|반차|쉬)", command):
        return 0.5
    m = re.search(r"(" + "|".join(sorted(_KO_NUM, key=len, reverse=True)) + r")\s*(?:개|일|번)", command) \
        or re.search(r"(이틀|사흘|나흘)", command)
    return float(_KO_NUM[m.group(1)]) if m else 1.0


def _leave_date(command):
    import datetime as _dt
    today = _dt.date.today()
    if "어제" in command:
        return today - _dt.timedelta(days=1)
    if "내일" in command:
        return today + _dt.timedelta(days=1)
    m = re.search(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", command)
    if m:
        try:
            return _dt.date(today.year, int(m.group(1)), int(m.group(2)))
        except ValueError:
            pass
    return today


def handle_leave(command):
    """연차 질문이면 대답하고 True. 직원 이름은 이번 말 → 30분 안에 말한 이름 순서로 찾는다."""
    staff = leave.names()
    named = next((n for n in staff if n in command or n[1:] in command and len(n) == 3 and re.search(n[1:] + r"(이|씨|님|야|예요|입니다)", command)), "")
    if not named:  # 한 글자 오타 ('임헤빈' → 임혜빈): 성은 같고 나머지 두 글자 중 하나만 다를 때
        for n in staff:
            for w in re.findall(r"[가-힣]{%d}" % len(n), command):
                if len(n) == 3 and w[0] == n[0] and sum(a != b for a, b in zip(w, n)) == 1:
                    named = n
                    break
            if named:
                break
    intro = re.search(r"(난|나는|저는|전|저|제가|내가).{0,12}?(이야|야|이에요|예요|입니다|이고|인데|이요|에요)", command)
    if named and intro:
        _WHO.update(name=named, at=time.time())
        if getattr(_local, "telegram_uid", None):
            telegram_bot.remember_staff(_local.telegram_uid, named)
    if not LEAVE_RE.search(command):
        if named and intro:  # "난 김하진이야" 만 말했을 때
            speak(f"네, {named} {leave.load()['employees'][named]['title']}님. 연차가 궁금하시면 '내 연차 몇 개야' 라고 물어보세요.")
            return True
        return False
    if LEAVE_ALL_RE.search(command) and not named:
        speak("\n\n".join(leave.describe(n) for n in staff))
        return True
    who = named or (_WHO["name"] if time.time() - _WHO["at"] < 1800 else "")
    if not who:
        speak("누구의 연차인지 알려 주세요. 예: '난 김하진이야, 내 연차 몇 개야?' (등록된 직원: " + ", ".join(staff) + ")")
        return True
    if LEAVE_CANCEL_RE.search(command):
        last = leave.cancel(who)
        speak((f"{who}님의 {last['date']} 연차 {leave.fmt(last['days'])}개 기록을 취소했어요.\n" if last else "취소할 기록이 없어요.\n")
              + leave.describe(who))
        return True
    days = _leave_days(command)
    if days:
        when = _leave_date(command)
        leave.use(who, days, when, command[:60])
        log(f"🗓️ 연차 기록: {who} {when} {leave.fmt(days)}개")
        speak(f"{who}님 {when.month}월 {when.day}일 연차 {leave.fmt(days)}개 사용으로 기록했어요.\n" + leave.describe(who))
        return True
    speak(leave.describe(who))
    return True


FILE_OFFER_RE = re.compile(r"(파일|엑셀|워드|pdf|문서).{0,15}(대화창|채팅|다운로드\s*버튼|받게|띄워)", re.I)


def offer_existing_file(command):
    """'이번주 할일 파일 대화창에 띄워줘' → 다운로드 폴더에서 이름이 맞는 파일(없으면 가장 최근 파일)을 버튼으로 띄운다."""
    norm = lambda t: unicodedata.normalize("NFC", re.sub(r"[\s_\-]+", "", t)).lower()  # noqa: E731
    stop = ("파일", "엑셀", "워드", "pdf", "문서", "대화창", "채팅", "다운로드", "버튼", "받게", "받을", "띄워", "올려", "보내", "해줘", "해 줘", "만든", "방금", "그")
    words = [norm(w) for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", command) if not norm(w).startswith(stop)]
    kinds = {k: v for k, v in (("엑셀", (".xlsx", ".csv")), ("워드", (".docx",)), ("pdf", (".pdf",))) if k in command.lower()}
    try:
        files = sorted((f for f in DOWNLOADS.iterdir() if f.is_file() and f.suffix.lower() in OFFER_EXT and not f.name.startswith(".")),
                       key=lambda f: f.stat().st_mtime, reverse=True)
    except OSError:
        return speak("다운로드 폴더를 볼 수 없어요.")
    if kinds:
        files = [f for f in files if f.suffix.lower() in sum(kinds.values(), ())] or files
    picked = [f for f in files if words and all(w in norm(f.stem) for w in words)][:3] or files[:1]
    if not picked:
        return speak("다운로드 폴더에 보낼 파일이 없어요.")
    for f in picked:
        offer_file(f)
    how = ("엑셀, 워드, PDF 중에 골라서 받으세요." if picked[0].suffix.lower() in (".xlsx", ".csv", ".docx", ".md", ".txt")
           else "버튼을 누르면 받아져요.")
    speak(f"{picked[0].name} 를 대화창에 올렸어요. {how}")


def handle_command(command, attachments=""):
    """음성이든 텍스트든 들어온 요청 하나를 처리한다 (BUSY 를 잡은 상태에서 호출). attachments: 첨부 파일 안내문.
    도중에 오류가 나도 대답 없이 조용히 끝나지 않도록 오류를 터미널에 남기고 말해 준다."""
    try:
        return _handle_command(command, attachments)
    except Exception as e:
        import traceback
        log("⚠️ 명령 처리 중 오류:\n" + traceback.format_exc())
        speak(f"앗, 처리하다가 오류가 났어요. ({type(e).__name__}: {str(e)[:80]})", then="listening")


def _handle_command(command, attachments=""):
    if attachments:  # 첨부가 있으면 단축 명령(음악 등) 대신 바로 Claude 가 파일을 보고 대답
        speak("네, 첨부한 파일을 확인할게요.", then="thinking", chat=False)
        ask_and_offer_files(command + attachments)
        return
    if LOGIN_RE.search(command):
        speak("화면에 Claude 계정 연결 창을 띄웠어요. 로그인 시작 버튼을 눌러 주세요.", then="login")
        return
    if RESET_RE.search(command) and len(command) < 15:
        BRAIN.session_id = None
        speak("새 대화를 시작할게요.", then="listening")
        return
    m = MODE_RE.search(command)
    if m and len(command) < 20:
        mode_route({"input": "voice" if m.group(1) in ("음성", "목소리") else "text"})
        speak("음성 모드로 바꿨어요. 용용아 하고 불러 주세요." if MODE["input"] == "voice"
              else "텍스트 모드로 바꿨어요. 화면 아래 칸에 입력해 주세요.")
        return

    if re.search(r"메일.{0,6}(발송\s*)?알림", command):
        FACE.panel("notices")
        speak("메일 발송 알림을 화면에 띄웠어요.")
        return
    if handle_leave(command):
        return
    if FILE_OFFER_RE.search(command):
        return offer_existing_file(command)
    if NAVER_CONNECT_RE.search(command):
        FACE.panel("naver")
        return speak("네이버 메일 연결 칸을 띄웠어요. 새로 만든 애플리케이션 비밀번호를 붙여 넣어 주세요.")
    if NAVER_RE.search(command):
        threading.Thread(target=sync_naver_mail, daemon=True).start()
        return
    if NAS_RE.search(command) and not ARCHIVE_ADD_RE.search(command):
        if getattr(_local, "quiet", False):
            return speak("NAS 로그인 창은 맥미니 화면에서만 떠요. 맥미니 앞에서 말씀해 주세요.")
        threading.Thread(target=connect_nas, args=(command,), daemon=True).start()
        return
    if LEARN_RE.search(command):
        threading.Thread(target=build_playbook, daemon=True).start()
        return
    if PM_SETUP_RE.search(command):
        threading.Thread(target=connect_pm, args=(command,), daemon=True).start()
        return
    if ASSOC_RE.search(command) and not PAGES_RE.search(command.strip()):
        m = re.search(r"([^\s,]+?)\s*(?:님|회원)?\s*(?:의|이|가)?\s*연관", command)
        who = m.group(1) if m and m.group(1) not in ("회원별", "회원", "전체", "비서야", "용용아") else ""
        try:
            speak(pm.assoc_text(who))
        except SystemExit as e:
            return speak(f"{e} 맥미니 앞에서 'PM AI 연결해 줘' 라고 해 주세요.")
        return send_pages("지도로 보려면 버튼을 눌러 보세요.") if getattr(_local, "telegram", None) else None
    if PAGES_RE.search(command.strip()):
        return send_pages()
    if PM_STATUS_RE.search(command) and not PROJECT_RE.search(command):
        try:
            speak(pm.status())
        except SystemExit as e:
            return speak(f"{e} 맥미니 앞에서 'PM AI 연결해 줘' 라고 해 주세요.")
        return send_pages("자세한 목록은 버튼을 눌러 보세요.") if getattr(_local, "telegram", None) else None
    if PROJECT_RE.search(command):
        speak(project_status())
        return send_pages("자세한 목록은 버튼을 눌러 보세요.") if getattr(_local, "telegram", None) and pm.conf().get("db") else None
    if "크몽" not in command and (CASE_ID_RE.search(command) and SEND_RE.search(command)
                                 or re.search(r"안내\s*메일.{0,8}(보내|발송)", command)):
        return send_case_draft(command)
    if ARCHIVE_ADD_RE.search(command):
        return add_archive_folder(command, remote=getattr(_local, "quiet", False))
    if ARCHIVE_RE.search(command):
        threading.Thread(target=build_archive_index, daemon=True).start()
        return
    if MAIL_INDEX_RE.search(command):
        threading.Thread(target=build_mail_index, daemon=True).start()
        return
    if MAIL_DIR_RE.search(command):
        return add_mail_folder(command, remote=getattr(_local, "quiet", False))
    if INDEX_RE.search(command):
        m = re.search(r"['\"「]?([^'\"」\s]+)['\"」]?\s*폴더", command)  # "계정복구캡처 폴더 색인 만들어 줘"
        target = m.group(1) if m and m.group(1) not in ("증빙", "증빙자료", "이", "그") else ""
        threading.Thread(target=build_evidence_index, args=(target,), daemon=True).start()
        return
    if EVIDENCE_RE.search(command):
        if getattr(_local, "quiet", False):
            return speak("증빙 폴더는 맥미니 앞에서 설정해 주세요.")
        return pick_evidence_folder(command)
    if TEMPLATE_EDIT_RE.search(command):
        FACE.panel("templates")
        speak("화면에 자주 쓰는 문구 칸을 띄웠어요. 문구를 붙여넣고 저장해 주세요.")
        return
    if handle_blog_post(command):
        return
    if TEMPLATE_RE.search(command):
        fetch_templates()
        return
    if handle_music(command):
        return
    speak("네, 잠시만요.", then="thinking", chat=False)
    if "크몽" in command and not KMONG_STATUS_RE.search(command):  # 상담창 질문일 때만 지금 화면을 붙임
        try:
            page = kmong.snapshot()
            if page:
                command = f"{command}\n\n{kmong_prompt(page)}"
        except kmong.SafariError as e:
            speak(str(e))
            return
    ask_and_offer_files(command)


def default_region():
    """대기 화면 날씨 지역: 마지막으로 물어본 지역, 없으면 기억 파일의 '기본 지역'."""
    if MODE.get("region"):
        return MODE["region"]
    memo = MEMO.read_text(encoding="utf-8") if MEMO.exists() else ""
    m = re.search(r"기본\s*지역\S*\s*[:：]?\s*([가-힣]{2,})", memo)
    return m.group(1) if m else ""


_refreshing = threading.Lock()


def refresh_kmong_report():
    """대기 화면용: 보고서가 오래됐으면 조용히(말하지 않고) 새로 만든다."""
    if not _refreshing.acquire(blocking=False):
        return
    try:
        log("대기 화면용 크몽 현황 새로 만드는 중")
        Brain(remember=False).ask("크몽 현황 보고서를 새로 만들어 줘. 파일만 정리하고 대답은 '완료' 한 단어로.")
    finally:
        _refreshing.release()


# ── 대기 화면 숫자: 일별·주간 결제액, 일별 계정복구 수 (크몽 확인할 때 10분마다, 바뀐 게 있을 때만 Claude 가 집계) ──
DASH_STATS = DATA / "dash_stats.json"
_stats_seen = {"fp": None, "mails": None, "at": 0.0}


def _week_days():
    import datetime
    today = datetime.date.today()
    monday = today - datetime.timedelta(days=today.weekday())
    return today, [monday + datetime.timedelta(days=i) for i in range(7)]


def update_dash_stats(page):
    """크몽 메시지 화면(과 주문관리)·이번 주 메일을 읽어 결제 주문과 계정복구를 모아 둔다. 같은 주문·계정은 한 번만 센다."""
    fp = kmong.fingerprint(page) if page else None
    try:
        import sqlite3
        mails = sqlite3.connect(DATA / "mail.db").execute("SELECT count(*) FROM mail").fetchone()[0]
    except Exception:
        mails = None
    stale = time.time() - _stats_seen["at"] > 3600  # 바뀐 게 없어도 1시간에 한 번은 다시 확인
    if not stale and fp == _stats_seen["fp"] and mails == _stats_seen["mails"]:
        return
    today, week = _week_days()
    answer = Brain(workdir=DATA, remember=False).ask(
        f"대기 화면 숫자를 위해 이번 주({week[0]}~{today}) 결제와 계정복구를 모아 줘. 화면은 읽기만 하고 아무것도 누르거나 보내지 마.\n"
        f"1) 결제: 아래 크몽 메시지 화면과, 기억 파일의 '크몽 주문관리 주소'(없으면 `python3 {HERE / 'kmong.py'} links` 로 찾아 적어)를 "
        f"`python3 {HERE / 'kmong.py'} read 주소` 로 읽어서 이번 주에 결제된 주문을 하나씩 찾아. 취소·환불된 건 빼.\n"
        f"2) 계정복구: `python3 {HERE / 'mailindex.py'} since {week[0]}` 로 이번 주 메일을 보고, 쿠팡·스마트스토어 등 플랫폼에서 온 "
        "이용제한 해제·계정 정상화·복구 완료 메일과 고객이 '복구됐어요/풀렸어요' 라고 한 메일, 그리고 크몽 메시지에서 고객이 복구됐다고 알린 것을 찾아. "
        "자세히 봐야 하면 `show 번호`. 정지 안내·소명 요청처럼 아직 복구 안 된 건 빼.\n"
        'JSON 한 줄로만 대답해 (다른 말 금지): {"orders": [{"date": "YYYY-MM-DD", "nickname": "주문자", "amount": 원단위숫자, "id": "주문번호(있으면)"}], '
        '"recovered": [{"date": "YYYY-MM-DD", "account": "A계정번호 또는 회사명", "platform": "쿠팡 등", "source": "메일 또는 크몽"}]}. '
        "확실하지 않은 건 넣지 마. 없으면 빈 배열.\n\n=== 크몽 메시지 화면 ===\n" + (page or "(못 읽음)")[:15000])
    try:
        got = json.loads(answer[answer.index("{"): answer.rindex("}") + 1])
    except ValueError:
        log(f"(대기 화면 숫자 집계 실패) {answer[:80]}")
        return
    stats = _json_file(DASH_STATS, {"orders": {}, "recovered": {}})
    for o in got.get("orders") or []:
        try:
            amount = int(re.sub(r"[^\d]", "", str(o.get("amount", ""))) or 0)
        except ValueError:
            continue
        if amount and re.fullmatch(r"\d{4}-\d\d-\d\d", str(o.get("date", ""))):
            key = str(o.get("id") or "") or f"{o.get('nickname')}|{o['date']}|{amount}"
            stats["orders"].setdefault(key, {"date": o["date"], "nickname": str(o.get("nickname", "")), "amount": amount})
    for r in got.get("recovered") or []:
        acct = re.sub(r"\s+", "", str(r.get("account", "")))
        if acct and re.fullmatch(r"\d{4}-\d\d-\d\d", str(r.get("date", ""))):
            key = f"{acct}|{r.get('platform', '')}"  # 메일과 크몽에 둘 다 나와도 한 번만 (처음 본 날짜로)
            stats["recovered"].setdefault(key, {"date": r["date"], "account": str(r.get("account", "")),
                                                "platform": str(r.get("platform", "")), "source": str(r.get("source", ""))})
    cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - 60 * 86400))  # 60일 지난 건 정리
    for kind in ("orders", "recovered"):
        stats[kind] = {k: v for k, v in stats[kind].items() if v["date"] >= cutoff}
    stats["updated"] = time.strftime("%H:%M")
    DASH_STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    _stats_seen.update(fp=fp, mails=mails, at=time.time())
    FACE.panel("dash-stats")  # 대기 화면이 떠 있으면 바로 새로 고침
    log(f"📊 대기 화면 숫자 업데이트: 주문 {len(got.get('orders') or [])}건, 복구 {len(got.get('recovered') or [])}건 확인")


def dash_stats():
    stats = _json_file(DASH_STATS, {"orders": {}, "recovered": {}})
    today, week = _week_days()
    days = []
    for d in week:
        day = d.isoformat()
        rec = [r for r in stats.get("recovered", {}).values() if r["date"] == day]
        days.append({"date": day, "future": d > today,
                     "pay": sum(o["amount"] for o in stats.get("orders", {}).values() if o["date"] == day),
                     "recovered": len(rec), "accounts": [f"{r['account']} {r['platform']}".strip() for r in rec]})
    t = next(x for x in days if x["date"] == today.isoformat())
    return {"days": days, "today_pay": t["pay"], "week_pay": sum(x["pay"] for x in days),
            "today_recovered": t["recovered"], "week_recovered": sum(x["recovered"] for x in days),
            "updated": stats.get("updated", "")}


def dashboard_route(_body):
    path = REPORTS["크몽"][1]
    report = path.read_text(encoding="utf-8") if path.exists() else ""
    age = time.time() - path.stat().st_mtime if path.exists() else None
    if (age is None or age > 2 * 3600) and 9 <= time.localtime().tm_hour < 21:
        threading.Thread(target=refresh_kmong_report, daemon=True).start()
    updated = time.strftime("%H:%M 기준", time.localtime(path.stat().st_mtime)) if path.exists() else ""
    return {"ok": True, "region": default_region(), "report": report, "updated": updated, "stats": dash_stats()}


# 캐릭터 창(사파리)을 화면 가득 키우거나 원래 크기로
_WINDOW_SCRIPT = r"""
on run argv
  set wantFull to (item 1 of argv) is "full"
  set addr to "127.0.0.1:" & (item 2 of argv)
  tell application "Finder" to set sb to bounds of window of desktop
  tell application "Safari"
    repeat with w in windows
      repeat with t in tabs of w
        if URL of t contains addr then
          set old to bounds of w
          if wantFull then
            set current tab of w to t
            set bounds of w to {0, 25, item 3 of sb, item 4 of sb}
            set index of w to 1
          else if (count of argv) > 2 then
            set bounds of w to {(item 3 of argv) as integer, (item 4 of argv) as integer, (item 5 of argv) as integer, (item 6 of argv) as integer}
          end if
          return ((item 1 of old) as text) & " " & (item 2 of old) & " " & (item 3 of old) & " " & (item 4 of old)
        end if
      end repeat
    end repeat
  end tell
  return ""
end run
"""
_saved_bounds = []


def window_route(body):
    full = bool(body.get("full"))
    if full and _saved_bounds:
        return {"ok": True}
    args = ["full" if full else "restore", face.PORT, *(_saved_bounds if not full else [])]
    try:
        out = kmong._osa(_WINDOW_SCRIPT, *args)
    except Exception as e:  # 창 크기 조절은 못 해도 화면은 그대로 보임
        return {"ok": False, "error": str(e)}
    if full and out:
        _saved_bounds[:] = out.split()
    elif not full:
        _saved_bounds.clear()
    return {"ok": True}


TEMPLATES = DATA / "kmong_templates.md"


def templates_route(_body):
    return {"ok": True, "text": TEMPLATES.read_text(encoding="utf-8") if TEMPLATES.exists() else ""}


def templates_save_route(body):
    text = str(body.get("text", "")).strip()
    if not text:
        return {"ok": False, "error": "내용이 비어 있어요."}
    TEMPLATES.write_text(text + "\n", encoding="utf-8")
    return {"ok": True, "count": len(re.findall(r"^###\s", text, re.M))}


def draft_route(_body):
    if not DRAFT.exists():
        return {"ok": False, "error": "아직 답변 초안이 없어요."}
    text = DRAFT.read_text(encoding="utf-8")
    info, _, reply = text.partition("## 답변 초안")
    return {"ok": True, "info": info.strip(), "reply": reply.strip(),
            "updated": time.strftime("%H:%M 작성", time.localtime(DRAFT.stat().st_mtime))}


def draft_insert_route(body):
    """화면에서 고친 초안을 크몽 대화 입력창에 넣는다. 보내기 버튼은 대표님이 크몽에서 직접 누른다."""
    text = str(body.get("text", "")).strip()
    if not text:
        return {"ok": False, "error": "넣을 내용이 없어요."}
    try:
        ok = kmong.insert_draft(text)
    except kmong.SafariError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": ok, "error": "" if ok else "크몽 대화 입력창을 찾지 못했어요. 상담할 대화를 열어 주세요."}


def news_route(body):
    label, items = news.fetch_news(str(body.get("topic", "")), limit=15)
    return {"ok": True, "label": label, "items": items}


def kmong_prompt(page, new_lines=None):
    prompt = KMONG_INSTRUCTIONS
    if new_lines is not None:
        prompt += ("\n\n이번에 화면에서 새로 생긴 줄은 아래와 같아. 주문자가 보낸 새 메시지나 새 주문이 아니면"
                   " (광고, 내가 보낸 메시지, 화면 이동 등) 파일만 정리하고 정확히 '없음' 이라고만 대답해.\n"
                   + new_lines)
    return prompt + "\n\n=== 크몽 화면 ===\n" + page


# ── 이메일 발송 알림: 허브 메일 색인에서 우리가 고객에게 보낸 메일을 찾아, 크몽 대화창에 남길 알림을 준비 ──
MAIL_POLL_SEC = int(os.environ.get("YONGYONG_MAIL_POLL", "1800"))  # 30분마다 (0 이면 끔)
MAIL_SEEN = DATA / "mail_seen.json"
NOTICES = DATA / "mail_notices.json"
NOTICE_TEMPLATE = DATA / "mail_notice.txt"
DEFAULT_NOTICE = ("안녕하세요 {닉네임}님, 스마트로보코리아입니다.\n요청하신 {제목} 관련 내용을 이메일로 보내드렸습니다. "
                  "메일함(스팸함 포함)을 확인해 주시고 궁금한 점은 편하게 말씀해 주세요. 감사합니다!")
MAIL_PROMPT = ("셀러닥터 허브의 '메일 색인'(주소는 기억 파일의 '허브 메일 색인 주소', 없으면 hub.py links 로 찾아 적어)을 읽고, "
               "우리가 크몽 고객에게 '보낸' 메일 중 최근 3일 이내 것만 골라 JSON 배열 한 줄로만 대답해. 다른 말은 쓰지 마. "
               '형식: [{"nickname": "크몽 닉네임", "subject": "메일 제목", "sent": "YYYY-MM-DD HH:MM"}]. '
               "크몽 닉네임을 모르면 고객 기록 파일에서 이메일·회사명으로 찾아 보고, 그래도 모르면 그 메일은 빼. 없으면 [].")


def _json_file(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def mail_watch():
    """30분마다(오전 9시~오후 9시) 보낸 메일을 확인해서, 새로 보낸 메일이 있으면 크몽 알림 초안을 만들고 알려 준다."""
    while True:
        time.sleep(MAIL_POLL_SEC)
        if not 9 <= time.localtime().tm_hour < 21:
            continue
        answer = Brain(workdir=DATA, remember=False).ask(MAIL_PROMPT)
        try:
            mails = json.loads(answer[answer.index("["): answer.rindex("]") + 1])
        except ValueError:
            log(f"(메일 확인 실패) {answer[:80]}")
            continue
        first_run = not MAIL_SEEN.exists()
        seen = set(_json_file(MAIL_SEEN, []))
        pending = _json_file(NOTICES, [])
        template = NOTICE_TEMPLATE.read_text(encoding="utf-8") if NOTICE_TEMPLATE.exists() else DEFAULT_NOTICE
        new = []
        for m in mails:
            key = f"{m.get('nickname')}|{m.get('subject')}|{m.get('sent')}"
            if not m.get("nickname") or key in seen:
                continue
            seen.add(key)
            if not first_run:  # 처음 한 번은 기존 메일을 '본 것'으로만 표시
                text = template.replace("{닉네임}", m["nickname"]).replace("{제목}", m.get("subject", "자료"))
                new.append({"nickname": m["nickname"], "subject": m.get("subject", ""), "sent": m.get("sent", ""), "text": text})
        MAIL_SEEN.write_text(json.dumps(sorted(seen), ensure_ascii=False), encoding="utf-8")
        if new:
            NOTICES.write_text(json.dumps(pending + new, ensure_ascii=False), encoding="utf-8")
            names = ", ".join(n["nickname"] for n in new)
            log(f"📧 새로 보낸 메일 {len(new)}건: {names}")
            with BUSY, deaf():
                FACE.panel("notices")
                speak(f"{names}님께 메일을 보내셨네요. 크몽 대화창에 남길 메일 발송 알림을 화면에 준비했어요. 확인하고 넣어 주세요.")


def notices_route(_body):
    return {"ok": True, "items": _json_file(NOTICES, [])}


def notices_act_route(body):
    """알림 하나를 크몽 대화창에 넣거나(insert) 지우기(dismiss). 보내기는 대표님이 크몽에서 직접."""
    items = _json_file(NOTICES, [])
    i = int(body.get("index", -1))
    if not 0 <= i < len(items):
        return {"ok": False, "error": "이미 처리된 알림이에요."}
    item = items[i]
    if body.get("action") == "insert":
        text = str(body.get("text") or item["text"])
        try:
            if not kmong.open_chat(item["nickname"]):
                return {"ok": False, "error": f"크몽 메시지 목록에서 {item['nickname']}님 대화를 찾지 못했어요. 사파리에 크몽 메시지 화면을 열어 주세요."}
            if not kmong.insert_draft(text):
                return {"ok": False, "error": "크몽 입력창을 찾지 못했어요."}
        except kmong.SafariError as e:
            return {"ok": False, "error": str(e)}
    items.pop(i)
    NOTICES.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "items": items}


def kmong_inbox():
    """크몽 메시지 목록 글자. 사파리에 크몽 탭이 열려 있으면 그걸, 없으면 기억해 둔 메시지 주소를 잠깐 열어 읽는다."""
    page = kmong.snapshot()
    if page and re.search(r"inbox|message|메시지", page[:300], re.I):
        return page
    memo = MEMO.read_text(encoding="utf-8") if MEMO.exists() else ""
    m = re.search(r"크몽 메시지\s*주소\S*\s*[:：]?\s*(https?://\S+)", memo)
    if m:
        return "[탭] " + "\n".join(kmong.open_and_read(m.group(1)))
    return page  # 메시지 주소를 아직 모르면 열려 있는 크몽 탭이라도


def kmong_watch():
    """KMONG_POLL_SEC(기본 10분)마다 크몽 메시지를 확인해서, 새 문의가 있으면 분류하고 허브에서 고객 정보를 찾아 읽어 준다."""
    brain = Brain(workdir=DATA, remember=False)
    last = None
    first = True
    while True:
        if not first:
            time.sleep(KMONG_POLL_SEC)
        first = False
        try:
            page = kmong_inbox()
        except Exception as e:  # 사파리가 닫혀 있거나 권한이 없을 때는 조용히 다시 시도
            log(f"(크몽 읽기 실패) {e}")
            continue
        if page and 8 <= time.localtime().tm_hour < 24:
            try:
                update_dash_stats(page)
            except Exception as e:
                log(f"(대기 화면 숫자 집계 실패) {e}")
        if not page:
            if not re.search(r"크몽 메시지\s*주소", MEMO.read_text(encoding="utf-8") if MEMO.exists() else ""):
                log("크몽 메시지 주소를 찾는 중")
                brain.ask("크몽 메시지(채팅) 목록 페이지 주소를 `python3 " + str(HERE / "kmong.py") + " links` 로 찾아서 "
                          "기억 파일에 '크몽 메시지 주소: URL' 한 줄로 적어 줘. 대답은 '완료' 한 단어로.")
            continue
        if last is None or kmong.fingerprint(page) == kmong.fingerprint(last):
            last = page
            continue
        new_lines = kmong.changes(last, page)
        last = page
        if not new_lines:
            continue
        log("크몽 새 메시지 감지 → 확인 중")
        report = brain.ask(kmong_prompt(page, new_lines)).strip()  # 캐릭터 상태는 건드리지 않음
        if report and report.strip(" .'\"") != "없음":
            with BUSY, deaf():
                speak("크몽 알림이에요. " + report)


def kmong_once():
    """음성 없이 지금 크몽 화면을 한 번 요약 (테스트용: ./run.sh --kmong)."""
    DATA.mkdir(exist_ok=True)
    try:
        page = kmong.snapshot()
    except kmong.SafariError as e:
        print(e)
        return
    if not page:
        print("사파리에 크몽(kmong.com) 탭이 보이지 않아요.")
        return
    print(f"크몽 화면 {len(page)}자 읽음. 요약 중...")
    speak(Brain(workdir=DATA, remember=False).ask(kmong_prompt(page)))


def main():
    WORKDIR.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(exist_ok=True)
    load_mode()
    dev, info = pick_mic()
    rate = int(info["default_samplerate"])
    log(f"마이크: {info['name']} ({rate}Hz) / 음성인식: {WHISPER_MODEL} / 작업 폴더: {WORKDIR}")
    if SHOW_FACE:
        FACE.converter = lambda path, fmt: __import__("convert").convert(path, fmt)
        FACE.routes["/naver/connect"] = naver_connect_route
        FACE.routes["/login/start"] = login_start
        FACE.routes["/login/token"] = login_token
        FACE.routes["/news"] = news_route
        FACE.routes["/report"] = report_route
        FACE.routes["/mode"] = mode_route
        FACE.routes["/ask"] = ask_route
        FACE.routes["/voice"] = voice_route
        FACE.routes["/upload"] = upload_route
        FACE.routes["/notices"] = notices_route
        FACE.routes["/notices/act"] = notices_act_route
        FACE.routes["/dashboard"] = dashboard_route
        FACE.routes["/window"] = window_route
        FACE.routes["/draft"] = draft_route
        FACE.routes["/draft/insert"] = draft_insert_route
        FACE.routes["/templates"] = templates_route
        FACE.routes["/templates/save"] = templates_save_route
        FACE.routes["/blog"] = blog_route
        FACE.routes["/blog/fill"] = blog_fill_route
        FACE.routes["/pm/data"] = _pm_route(lambda b: pm.page_data())
        FACE.routes["/pm/case"] = _pm_route(lambda b: pm.page_case(b.get("id")))
        FACE.routes["/assoc/data"] = _pm_route(lambda b: pm.assoc_map())
        try:
            FACE.start()
        except OSError:  # 이미 다른 창에서 용용이가 켜져 있음 → 캐릭터 창만 다시 열고 끝냄
            print("용용이가 이미 켜져 있어요. 캐릭터 창을 다시 열게요.")
            subprocess.run(["open", f"http://127.0.0.1:{face.PORT}/"], check=False)
            return
    FACE.show("thinking")
    log("음성인식 모델 준비 중... (처음 한 번은 다운로드 때문에 몇 분 걸려요)")
    transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32))

    log("Claude 로그인 확인 중...")
    logged_in = check_login()
    log("Claude 로그인 " + ("확인됨" if logged_in else "필요"))
    if not logged_in:
        log("Claude 로그인이 필요해요 → 캐릭터 창의 [로그인] 버튼을 눌러 주세요.")
    if KMONG_POLL_SEC > 0:
        threading.Thread(target=kmong_watch, daemon=True).start()
    if MAIL_POLL_SEC > 0:
        threading.Thread(target=mail_watch, daemon=True).start()
        log(f"크몽 새 문의 확인: {KMONG_POLL_SEC // 60}분마다")
    threading.Thread(target=schedule_loop, daemon=True).start()
    threading.Thread(target=naver_mail_watch, daemon=True).start()
    threading.Thread(target=intake_watch, daemon=True).start()
    if telegram_bot.token():
        threading.Thread(target=telegram_bot.poll, args=(telegram_message, log), daemon=True).start()
        log("텔레그램: 대답 켜짐 (등록한 사람만)")
        if miniapp.start():
            log("텔레그램 현황보기(미니앱): " + (miniapp.app_url() or "아직 설정 전 — python3 miniapp.py setup"))
        elif not miniapp.alive():
            log(f"⚠️ 텔레그램 현황보기: {miniapp.PORT}번 자리를 다른 프로그램이 쓰고 있어서 켜지 못했어요.")
        try:  # 텔레그램 입력칸 옆 메뉴(/)에 페이지 버튼 명령 등록
            telegram_bot.api("setMyCommands", timeout=10, commands=[
                {"command": "pm", "description": "과제 진행 현황 · 연관계정 맵 페이지 열기"},
                {"command": "map", "description": "연관계정 맵 페이지 열기"}])
        except Exception:
            pass
    threading.Thread(target=music_watch, daemon=True).start()
    if IDLE_MIN > 0:
        threading.Thread(target=idle_watch, daemon=True).start()
    log(f"아침 브리핑: {BRIEFING_TIME or '꺼짐'} / 블로그 초안: {MODE.get('blog') or '꺼짐'}")

    def on_audio(indata, frames, t, status):
        if not muted.is_set() and input_mode() == "voice":
            audio_q.put(indata[:, 0].copy())

    with sd.InputStream(device=dev, channels=1, samplerate=rate, dtype="float32",
                        blocksize=int(rate * BLOCK_SEC), callback=on_audio):
        with deaf():
            time.sleep(2 if SHOW_FACE else 0)  # 캐릭터 창이 뜰 시간
            publish_mode()
            if logged_in and MODE["input"] == "text":
                speak("용용이 준비됐어요. 화면 아래 칸에 입력해 주세요.")
            elif logged_in:
                speak("용용이 준비됐어요. 용용아 하고 불러 주세요.")
            else:
                speak("Claude 계정 연결이 필요해요. 화면의 로그인 버튼을 눌러 주세요.", then="login")
        awake_until = 0.0
        for audio in utterances(rate):
            with BUSY, deaf():
                with TRANSCRIBE_LOCK:
                    text = transcribe(audio)
                if not text:
                    continue
                m = WAKE_RE.search(text)
                if m:
                    command = text[m.end():].strip()
                elif time.time() < awake_until:
                    command = text
                else:
                    log(f"(무시) {text}")
                    continue

                log(f"🎤 {text}")
                if not command:
                    speak("네.", then="listening", chat=False)
                else:
                    FACE.chat("me", command)
                    handle_command(command)
                awake_until = time.time() + FOLLOW_UP_SEC


if __name__ == "__main__":
    try:
        kmong_once() if "--kmong" in sys.argv else main()
    except KeyboardInterrupt:
        print("\n용용이를 종료합니다.")
        sys.exit(0)
