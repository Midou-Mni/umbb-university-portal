#!/usr/bin/env bash
# verify-persistence.sh
# End-to-end Part D persistence & isolation verification script for the UMBB Portal
# (Université M'hamed Bougara Boumerdes) Docker deployment inside the Ubuntu Server VM.
#
# What this script proves:
#   1. PostgreSQL port 5432 is NOT exposed on the VM host.
#   2. Creating an announcement via the authenticated HTTP Basic Auth API writes to PostgreSQL.
#   3. Destroying and recreating the `db` container (`docker compose rm -sf db && docker compose up -d db`)
#      produces a brand-new container ID while reusing the named Docker volume `umbb_pgdata`.
#   4. After recreation, the announcement still exists both directly in PostgreSQL (`psql`)
#      and through the live web application API (`GET /api/announcements`).
#
# Usage:
#   ./infra/verify-persistence.sh
#   ./infra/verify-persistence.sh --cleanup
#   ./infra/verify-persistence.sh --url http://127.0.0.1:8000

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

APP_URL="${APP_URL:-http://127.0.0.1:8000}"
CLEANUP=false

usage() {
    cat <<'EOF'
Usage: ./infra/verify-persistence.sh [OPTIONS]

Runs the automated Part D PostgreSQL container-recreation persistence test.

Options:
  --url <base_url>   Base URL of the web application (default: http://127.0.0.1:8000)
  --cleanup          Delete the verification announcement after the test passes
  -h, --help         Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --url)
            if [[ $# -lt 2 ]]; then
                echo "Error: --url requires an argument." >&2
                exit 1
            fi
            APP_URL="${2%/}"
            shift 2
            ;;
        --cleanup)
            CLEANUP=true
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Error: Unknown option '$1'" >&2
            usage >&2
            exit 1
            ;;
    esac
done

# Safely load key=value pairs from .env if present without executing arbitrary shell commands
load_dotenv_defaults() {
    local env_file="$1"
    [[ -f "${env_file}" ]] || return 0
    while IFS= read -r line || [[ -n "${line}" ]]; do
        # Trim leading/trailing whitespace
        line="${line#"${line%%[![:space:]]*}"}"
        line="${line%"${line##*[![:space:]]}"}"
        [[ -z "${line}" || "${line}" == \#* ]] && continue
        if [[ "${line}" =~ ^([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then
            local key="${BASH_REMATCH[1]}"
            local val="${BASH_REMATCH[2]}"
            # Strip optional matching surrounding quotes
            if [[ "${val}" =~ ^\"(.*)\"$ ]] || [[ "${val}" =~ ^\'(.*)\'$ ]]; then
                val="${BASH_REMATCH[1]}"
            fi
            # Only set if not already overridden in the caller's environment
            if [[ -z "${!key+x}" ]]; then
                export "${key}=${val}"
            fi
        fi
    done < "${env_file}"
}

cd "${PROJECT_DIR}"
load_dotenv_defaults "${PROJECT_DIR}/.env"

POSTGRES_DB="${POSTGRES_DB:-umbb_portal}"
POSTGRES_USER="${POSTGRES_USER:-umbb_user}"
ADMIN_USERNAME="${ADMIN_USERNAME:-admin}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-umbb-admin-2026}"

for bin in docker curl python3; do
    if ! command -v "${bin}" >/dev/null 2>&1; then
        echo "Error: Required command '${bin}' is not installed." >&2
        exit 1
    fi
done

if [[ ! -f "${PROJECT_DIR}/docker-compose.yml" ]]; then
    echo "Error: docker-compose.yml not found in ${PROJECT_DIR}." >&2
    exit 1
fi

echo "======================================================================"
echo "  UMBB Portal — Part D Database Persistence & Isolation Verification"
echo "======================================================================"
echo "Project Directory : ${PROJECT_DIR}"
echo "Application URL   : ${APP_URL}"
echo "PostgreSQL DB/User: ${POSTGRES_DB} / ${POSTGRES_USER}"
echo ""

# --- Step 1: Preflight health & DB port isolation check ---
echo "[1/6] Checking application /health and PostgreSQL port isolation..."
HEALTH_PRE="$(curl -fsS "${APP_URL}/health")"
echo "      /health response: ${HEALTH_PRE}"

DB_PORT_MAP="$(docker compose port db 5432 2>/dev/null || true)"
if [[ -n "${DB_PORT_MAP}" ]]; then
    echo "FAIL: PostgreSQL port 5432 is published on the host (${DB_PORT_MAP})!" >&2
    exit 1
fi
echo "      DB port 5432 isolation: PASS (not published externally)"

# --- Step 2: Create a timestamped announcement via HTTP Basic Auth API ---
STAMP="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
TOKEN="PERSIST-${STAMP//[:-]/}"
TEST_TITLE="Persistence Verification ${STAMP}"
TEST_SUMMARY="Automated Part D test proving PostgreSQL volume survival across container recreation (${TOKEN})."
TEST_BODY="This announcement was created via POST /api/announcements using HTTP Basic Auth before destroying and recreating the umbb-db container. Verification marker: ${TOKEN}."

echo ""
echo "[2/6] Creating timestamped announcement via POST ${APP_URL}/api/announcements..."
PAYLOAD="$(python3 - "${TEST_TITLE}" "${TEST_SUMMARY}" "${TEST_BODY}" <<'PY'
import json
import sys

payload = {
    "title": sys.argv[1],
    "summary": sys.argv[2],
    "body": sys.argv[3],
    "category": "Administrative",
    "department_id": None,
    "author": "DevOps Persistence Verifier",
    "is_pinned": False,
}
print(json.dumps(payload))
PY
)"

CREATE_RESP="$(curl -fsS \
    -u "${ADMIN_USERNAME}:${ADMIN_PASSWORD}" \
    -H "Content-Type: application/json" \
    -X POST \
    -d "${PAYLOAD}" \
    "${APP_URL}/api/announcements")"

ANNOUNCEMENT_ID="$(python3 - "${CREATE_RESP}" <<'PY'
import json
import sys

data = json.loads(sys.argv[1])
ann_id = data.get("id")
if ann_id is None and isinstance(data.get("announcement"), dict):
    ann_id = data["announcement"].get("id")
if ann_id is None:
    raise SystemExit(f"Could not extract announcement id from response: {data}")
print(ann_id)
PY
)"

if [[ ! "${ANNOUNCEMENT_ID}" =~ ^[0-9]+$ ]]; then
    echo "FAIL: Extracted announcement id '${ANNOUNCEMENT_ID}' is not a valid integer." >&2
    exit 1
fi
echo "      Created announcement ID=${ANNOUNCEMENT_ID} | Title='${TEST_TITLE}'"

# --- Step 3: Verify row directly in PostgreSQL BEFORE recreation ---
echo ""
echo "[3/6] Verifying row directly in PostgreSQL BEFORE recreating umbb-db..."
PSQL_PRE="$(docker compose exec -T db psql \
    -U "${POSTGRES_USER}" \
    -d "${POSTGRES_DB}" \
    -v ON_ERROR_STOP=1 \
    -At -F '|' \
    -c "SELECT id, title, category, author FROM announcements WHERE id = ${ANNOUNCEMENT_ID};")"

if [[ -z "${PSQL_PRE}" ]]; then
    echo "FAIL: Row id=${ANNOUNCEMENT_ID} was not found in PostgreSQL before recreation!" >&2
    exit 1
fi
echo "      PostgreSQL pre-recreation row: ${PSQL_PRE}"

OLD_DB_CID="$(docker inspect -f '{{.Id}}' umbb-db)"
echo "      Current umbb-db Container ID : ${OLD_DB_CID:0:12}"

# --- Step 4: Destroy and recreate ONLY the PostgreSQL container ---
echo ""
echo "[4/6] Destroying and recreating PostgreSQL container (keeping volume umbb_pgdata)..."
echo "      Running: docker compose rm -sf db && docker compose up -d db"
docker compose rm -sf db
docker compose up -d db

NEW_DB_CID="$(docker inspect -f '{{.Id}}' umbb-db)"
echo "      New umbb-db Container ID     : ${NEW_DB_CID:0:12}"
if [[ "${OLD_DB_CID}" == "${NEW_DB_CID}" ]]; then
    echo "FAIL: umbb-db container ID did not change — container was not recreated!" >&2
    exit 1
fi

echo "      Waiting for recreated umbb-db container to become healthy..."
DB_READY=false
for _ in $(seq 1 30); do
    DB_STATUS="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' umbb-db 2>/dev/null || echo 'starting')"
    if [[ "${DB_STATUS}" == "healthy" ]]; then
        DB_READY=true
        break
    fi
    sleep 2
done

if [[ "${DB_READY}" != "true" ]]; then
    echo "FAIL: umbb-db did not become healthy within 60 seconds (last status: ${DB_STATUS})." >&2
    exit 1
fi
echo "      umbb-db health status: healthy"

# --- Step 5: Ensure web container is connected and healthy ---
echo ""
echo "[5/6] Verifying umbb-web connectivity to the recreated umbb-db container..."
WEB_READY=false
WEB_RECONNECTED_MODE="automatic"
for _ in $(seq 1 5); do
    if HEALTH_POST="$(curl -fsS "${APP_URL}/health" 2>/dev/null)"; then
        WEB_READY=true
        break
    fi
    sleep 2
done

if [[ "${WEB_READY}" != "true" ]]; then
    echo "      Restarting umbb-web to refresh connections after DB recreation..."
    WEB_RECONNECTED_MODE="after web restart"
    docker compose restart web
    for _ in $(seq 1 15); do
        if HEALTH_POST="$(curl -fsS "${APP_URL}/health" 2>/dev/null)"; then
            WEB_READY=true
            break
        fi
        sleep 2
    done
fi

if [[ "${WEB_READY}" != "true" ]]; then
    echo "FAIL: umbb-web /health did not return HTTP 200 after DB recreation." >&2
    exit 1
fi
echo "      /health response (${WEB_RECONNECTED_MODE}): ${HEALTH_POST}"

# --- Step 6: Re-query BOTH PostgreSQL and GET /api/announcements ---
echo ""
echo "[6/6] Re-querying PostgreSQL AND GET ${APP_URL}/api/announcements AFTER recreation..."
PSQL_POST="$(docker compose exec -T db psql \
    -U "${POSTGRES_USER}" \
    -d "${POSTGRES_DB}" \
    -v ON_ERROR_STOP=1 \
    -At -F '|' \
    -c "SELECT id, title, category, author FROM announcements WHERE id = ${ANNOUNCEMENT_ID};")"

if [[ "${PSQL_POST}" != "${PSQL_PRE}" ]]; then
    echo "FAIL: PostgreSQL row mismatch after recreation!" >&2
    echo "  Expected: ${PSQL_PRE}" >&2
    echo "  Actual  : ${PSQL_POST}" >&2
    exit 1
fi
echo "      PostgreSQL post-recreation row: ${PSQL_POST} (MATCH)"

LIST_RESP="$(curl -fsS "${APP_URL}/api/announcements")"
python3 - "${LIST_RESP}" "${ANNOUNCEMENT_ID}" "${TEST_TITLE}" <<'PY'
import json
import sys

data = json.loads(sys.argv[1])
target_id = int(sys.argv[2])
target_title = sys.argv[3]

if isinstance(data, list):
    items = data
elif isinstance(data, dict):
    items = data.get("announcements") or data.get("items") or []
else:
    items = []

matched = [item for item in items if isinstance(item, dict) and int(item.get("id", -1)) == target_id]
if not matched:
    raise SystemExit(f"FAIL: Announcement id={target_id} not found in GET /api/announcements after DB recreation!")
if matched[0].get("title") != target_title:
    raise SystemExit(f"FAIL: Title mismatch for id={target_id}: got {matched[0].get('title')!r}, expected {target_title!r}")
print(f"      API GET /api/announcements check: FOUND id={target_id}, title={matched[0]['title']!r} (MATCH)")
PY

if [[ "${CLEANUP}" == "true" ]]; then
    echo ""
    echo "[Cleanup] Removing verification announcement ID=${ANNOUNCEMENT_ID}..."
    curl -fsS \
        -u "${ADMIN_USERNAME}:${ADMIN_PASSWORD}" \
        -X DELETE \
        "${APP_URL}/api/announcements/${ANNOUNCEMENT_ID}" >/dev/null
    echo "      Deleted test announcement ID=${ANNOUNCEMENT_ID}."
fi

echo ""
echo "======================================================================"
echo "  PASS — POSTGRESQL DATA PERSISTENCE VERIFIED ACROSS RECREATION"
echo "======================================================================"
echo "  Volume Mounted     : umbb_pgdata -> /var/lib/postgresql/data"
echo "  Old DB Container   : ${OLD_DB_CID:0:12}"
echo "  New DB Container   : ${NEW_DB_CID:0:12}"
echo "  DB Port 5432 Host  : NOT EXPOSED (isolated on umbb-internal-net)"
echo "  Announcement ID    : ${ANNOUNCEMENT_ID}"
echo "  Announcement Title : ${TEST_TITLE}"
echo "  PostgreSQL Check   : PASS (row intact after container recreation)"
echo "  Web API Check      : PASS (served via GET /api/announcements)"
echo "  Web Reconnection   : ${WEB_RECONNECTED_MODE}"
echo "======================================================================"
