-- 연관정지 현황 DB 표 구조 (PM AI 연관계정 표 중 엔진이 읽는 칸만)
-- 실제 운영 DB 는 NAS srpm 폴더의 PM AI DB 이고, 이 파일은 구조 설명·새 DB 만들기용이다.

-- 크몽 회원(닉네임) 본인 판매 계정
CREATE TABLE IF NOT EXISTS accounts (
  account_id  TEXT,   -- 판매 계정번호(acode)
  member_nick TEXT,   -- 크몽 회원 닉네임
  company     TEXT,   -- 상호
  ceo         TEXT,   -- 대표자
  reason      TEXT    -- 메모
);

-- 회원에게 연결된 연관 계정
CREATE TABLE IF NOT EXISTS assoc_links (
  acode       TEXT,   -- 연관 계정번호
  member_nick TEXT,   -- 어느 회원과 연결됐는지
  company     TEXT,
  ceo         TEXT,
  reason      TEXT,   -- 연관 사유 (같은 대표자·같은 주소 등)
  is_assoc    TEXT,   -- Y/N, 1/0
  source      TEXT    -- 어디서 알았는지 (메일·플랫폼 통지 등)
);

-- 계정별 정지 유형·정상화 여부
CREATE TABLE IF NOT EXISTS account_meta (
  acode              TEXT,
  suspension_type    TEXT,  -- 예: 연관정지, 영구정지
  suspension_reasons TEXT,
  resolved           TEXT,  -- Y/N
  resolved_date      TEXT   -- YYYY-MM-DD
);

-- 플랫폼 메일로 확인한 정지·해제 상태 (해제/정상/복구/완료 가 들어가고 rel_date 가 있으면 정상화로 봄)
CREATE TABLE IF NOT EXISTS account_mail_status (
  acode      TEXT,
  status     TEXT,
  susp_date  TEXT,
  rel_date   TEXT,
  days_label TEXT   -- 예: 정지 12일째
);

-- 회원 정보 (선택)
CREATE TABLE IF NOT EXISTS members (
  nickname       TEXT,
  customer_type  TEXT,
  service        TEXT,
  progress_stage TEXT
);
