#!/usr/bin/env bash
# 바탕화면에 NAS 바로가기 만들기
#   ./nas_link.sh                    → "NAS 연결" (더블클릭하면 공유 폴더 연결 창, 키체인에 기억해 두면 바로 연결)
#   ./nas_link.sh QuickConnectID     → 위에 더해 "NAS 관리 (QuickConnect)" 웹 링크 (밖에서도 브라우저로 접속)
#   NAS 주소를 바꾸려면: YONGYONG_NAS=192.168.0.10 ./nas_link.sh
cd "$(dirname "$0")"
DESK="$HOME/Desktop"
HOST="${YONGYONG_NAS:-}"
if [[ -z "$HOST" && -f data/settings.json ]]; then  # 용용이가 찾아 둔 NAS 주소 (예: SRKNAS.local)
  HOST=$(python3 -c 'import json;print(json.load(open("data/settings.json")).get("nas",""))' 2>/dev/null)
fi
HOST="${HOST:-SRKNAS.local}"

link() {  # $1 파일 이름, $2 주소, $3 확장자(inetloc|webloc)
  cat > "$DESK/$1.$3" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>URL</key><string>$2</string></dict></plist>
EOF
  echo "  ✅ 바탕화면에 '$1' 을 만들었어요 → $2"
}

link "NAS 연결" "smb://$HOST" inetloc
if [[ -n "${1:-}" ]]; then
  ID=$(echo "$1" | tr -cd 'A-Za-z0-9-')
  link "NAS 관리 (QuickConnect)" "https://quickconnect.to/$ID" webloc
fi
echo
echo "더블클릭하면 열려요. 처음 한 번은 NAS 아이디·비밀번호를 넣고 '키체인에 이 암호 기억' 을 체크하세요."
