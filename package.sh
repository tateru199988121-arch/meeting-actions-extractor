#!/usr/bin/env bash
# 產生交付包 dist/actions-<NAME>.zip（白名單打包），並可選擇從零驗證。
# 用法：NAME=你的名字 ./package.sh [--verify]
set -euo pipefail
cd "$(dirname "$0")"

NAME="${NAME:-tateru}"
PKG="actions-${NAME}"
DIST="dist"
STAGE="${DIST}/${PKG}"
ZIP="${DIST}/${PKG}.zip"

INCLUDE=(README.md requirements.txt pytest.ini .env.example meetings.jsonl actions tests mock sample-output)
OPTIONAL=(Dockerfile .dockerignore docs)

rm -rf "${STAGE}" "${ZIP}"
mkdir -p "${STAGE}"
for f in "${INCLUDE[@]}"; do
  [ -e "$f" ] || { echo "FAIL: 缺少必附檔案 $f" >&2; exit 1; }
  cp -R "$f" "${STAGE}/"
done
for f in "${OPTIONAL[@]}"; do
  [ -e "$f" ] && cp -R "$f" "${STAGE}/"
done
mkdir -p "${STAGE}/logs"
git log --reverse --format="%h %ad %s" --date=format:"%m-%d %H:%M" > "${STAGE}/logs/git-log.txt" 2>/dev/null || true
cp logs/test-*.txt logs/real-api-01.txt logs/real-result.jsonl logs/real-extract-stdout.json logs/serve-demo.txt logs/real-usage.jsonl logs/real-report.json "${STAGE}/logs/" 2>/dev/null || true

# 清掉快取與建置產物
find "${STAGE}" \( -name '__pycache__' -o -name '.pytest_cache' -o -name '.actions-cache' \) -prune -exec rm -rf {} +
find "${STAGE}" \( -name '*.pyc' -o -name '.DS_Store' \) -delete

(cd "${DIST}" && zip -qr "${PKG}.zip" "${PKG}")

# 檢查：不得含金鑰、.env、venv、準備期文件
fail=0
LIST="$(unzip -Z1 "${ZIP}")"
for bad in '/.env$' '/.venv/' 'node_modules/' '__pycache__/' 'CLAUDE.md' 'todo.md' 'handoff/' 'actions-exam.md'; do
  if echo "${LIST}" | grep -Eq "${bad}"; then echo "FAIL: zip 內含 ${bad}" >&2; fail=1; fi
done
if grep -rEq '(sk-ant-[A-Za-z0-9_-]{10,}|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{20,})' "${STAGE}"; then
  echo "FAIL: 疑似含 API 金鑰" >&2; fail=1
fi
TOP="$(echo "${LIST}" | cut -d/ -f1 | sort -u)"
[ "${TOP}" = "${PKG}" ] || { echo "FAIL: 頂層資料夾不只一個：${TOP}" >&2; fail=1; }
SIZE=$(wc -c < "${ZIP}" | tr -d ' ')
[ "${SIZE}" -lt 10485760 ] || { echo "FAIL: zip 超過 10 MB（${SIZE} bytes）" >&2; fail=1; }
[ "${fail}" -eq 0 ] || exit 1

if [ "${1:-}" = "--verify" ]; then
  TMP="$(mktemp -d)"
  unzip -q "${ZIP}" -d "${TMP}"
  (
    cd "${TMP}/${PKG}"
    python3 -m venv .venv
    .venv/bin/pip install -q -r requirements.txt
    env -u LLM_API_KEY -u LLM_MODEL .venv/bin/python -m pytest -q
  )
  rm -rf "${TMP}"
  echo "VERIFY PASS：乾淨環境安裝並跑完測試" >&2
fi

echo "PASS: $(cd "${DIST}" && pwd)/${PKG}.zip (${SIZE} bytes)"
