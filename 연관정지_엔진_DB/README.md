# 연관정지 현황 엔진 + DB (PM AI 연관계정 맵)

용용이(`yongyong/pm.py`의 `assoc_map`, `face/assoc.html`)에서 **연관정지 현황** 부분만 떼어 낸 단독 실행본입니다.
파이썬 3.9 이상이면 되고 따로 설치할 것은 없습니다.

## 들어 있는 것
| 파일 | 내용 |
|---|---|
| `assoc_engine.py` | 엔진. DB를 읽어 회원별 본인·연관 계정과 정지·정상화 현황을 만듦 (원본 DB는 고치지 않고 복사본을 읽음) |
| `web/assoc.html` | 연관계정 맵 화면 (초록=정상화, 빨강=정지, 회색=정보 없음 / 실선=본인, 점선=연관) |
| `web/login.html` | 로그인 화면 |
| `users.json` | 로그인 계정 (압축본에만 들어 있음, 저장소에는 없음 — 없으면 `passwd` 로 만드세요. 비밀번호는 해시로만 저장) |
| `db/schema.sql` | DB 표 구조 (accounts, assoc_links, account_meta, account_mail_status, members) |
| `db/empty.db` | 위 구조의 빈 DB |
| `db/sample.db` | 테스트용 **가짜** 데이터 (예시회원1~3) |

> 실제 운영 데이터는 이 압축에 없습니다. NAS `srpm` 폴더의 PM AI DB에 있으니, 아래 `setup`으로 그 폴더를 연결하세요.

## 쓰는 법
```bash
# 1) DB 연결 — NAS srpm 폴더(기본 /Volumes/srpm), 또는 DB 파일 하나
python3 assoc_engine.py setup /Volumes/srpm
python3 assoc_engine.py setup db/sample.db      # 먼저 예시로 확인해 볼 때

# 2) 글로 보기
python3 assoc_engine.py text                     # 전체 요약
python3 assoc_engine.py text 홍길동              # 닉네임·회사·계정번호·대표자로 찾기

# 3) 화면으로 보기 (로그인 필요)
python3 assoc_engine.py serve                    # → http://127.0.0.1:18767/
python3 assoc_engine.py serve --lan              # 사무실 다른 PC 에서도 접속

# 로그인 계정 관리
python3 assoc_engine.py passwd ceo1 새비밀번호     # 비밀번호 바꾸기 (없는 아이디면 새로 만듦)
python3 assoc_engine.py deluser 아이디

# 화면 데이터(JSON)
python3 assoc_engine.py json
```

## 판단 기준
- **정상화**: `account_meta.resolved`가 Y/1이거나, `account_mail_status.status`에 해제·정상·복구·완료가 있고 `rel_date`가 있음
- **정지**: 정상화가 아니고 정지 유형·사유·메일 상태 중 하나라도 있음
- **같은 대표자 경고**: 한 대표자(`ceo`)가 여러 회원에 걸쳐 있으면 맨 위에 표시

## 주의
- 처음 받은 비밀번호는 짧으니 받은 뒤 `passwd`로 바꾸세요.
- 로그인 5번 틀리면 그 PC는 5분 동안 막힙니다. 로그인은 12시간 유지됩니다.
- 회원·대표자 정보가 들어 있으니 `serve`는 기본으로 이 컴퓨터 안에서만 열립니다. `--lan`은 사무실 안에서만 쓰고, 공유기 포트포워딩으로 인터넷에 열지 마세요 (https 가 아니라 비밀번호가 그대로 오갑니다).
- `data/` 폴더(연결 설정·DB 복사본)는 실행하면 생기며, 다른 사람에게 넘길 때 빼세요.
