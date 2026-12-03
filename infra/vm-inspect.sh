#!/usr/bin/env bash
# vm-inspect.sh
# UMBB Portal (Université M'hamed Bougara Boumerdes) — Captures structured evidence
# for Part B (OS, resources, CPU benchmark), Part C (network configuration), and
# Part D (Docker containers, stats, port isolation) inside the Ubuntu 24.04 LTS Server VM.
#
# Usage:
#   ./infra/vm-inspect.sh
#   ./infra/vm-inspect.sh --label "Baseline (2 vCPU / 2 GB RAM)" --output /tmp/vm-baseline.md
#   ./infra/vm-inspect.sh --label "Scaled (4 vCPU / 3 GB RAM) + App Running" --no-bench

set -euo pipefail

LABEL="Ubuntu VM Inspection Snapshot"
OUTPUT_FILE=""
RUN_BENCH=true

usage() {
    cat <<'EOF'
Usage: ./infra/vm-inspect.sh [OPTIONS]

Generates a structured Markdown report capturing Part B, Part C, and Part D
infrastructure evidence from the Ubuntu Server VM.

Options:
  --label <text>     Heading label for this measurement stage (e.g. "Before Scaling")
  --output <file>    Also save the generated Markdown report to <file>
  --no-bench         Skip the Python 3 CPU micro-benchmark
  -h, --help         Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --label)
            if [[ $# -lt 2 ]]; then
                echo "Error: --label requires an argument." >&2
                exit 1
            fi
            LABEL="$2"
            shift 2
            ;;
        --output)
            if [[ $# -lt 2 ]]; then
                echo "Error: --output requires a file path." >&2
                exit 1
            fi
            OUTPUT_FILE="$2"
            shift 2
            ;;
        --no-bench)
            RUN_BENCH=false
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

generate_report() {
    local ts_utc ts_local host_name
    ts_utc="$(date -u '+%Y-%m-%d %H:%M:%S UTC')"
    ts_local="$(date '+%Y-%m-%d %H:%M:%S %Z')"
    host_name="$(hostname 2>/dev/null || echo 'unknown')"

    echo "# UMBB Ubuntu VM Inspection Report — ${LABEL}"
    echo ""
    echo "- **Timestamp (UTC):** ${ts_utc}"
    echo "- **Timestamp (Local):** ${ts_local}"
    echo "- **Hostname:** \`${host_name}\`"
    echo "- **Executed As:** \`$(id -un)\`"
    echo ""

    echo "## 1. Operating System & Kernel (Part B)"
    echo '```text'
    if [[ -r /etc/os-release ]]; then
        grep -E '^(PRETTY_NAME|NAME|VERSION|VERSION_ID|VERSION_CODENAME)=' /etc/os-release || true
    fi
    if command -v lsb_release >/dev/null 2>&1; then
        echo "--- lsb_release -a ---"
        lsb_release -a 2>/dev/null || true
    fi
    echo "--- uname -a ---"
    uname -a
    echo "--- architecture ---"
    uname -m
    echo "--- uptime ---"
    uptime
    echo '```'
    echo ""

    echo "## 2. Allocated Resources — CPU, Memory & Disk (Part B)"
    echo '```text'
    echo "--- vCPU count (nproc) ---"
    if command -v nproc >/dev/null 2>&1; then
        nproc
    else
        getconf _NPROCESSORS_ONLN 2>/dev/null || echo "unknown"
    fi

    if command -v lscpu >/dev/null 2>&1; then
        echo "--- lscpu (summary) ---"
        lscpu | grep -E '^(Architecture|CPU op-mode|Byte Order|CPU\(s\)|On-line CPU|Vendor ID|Model name|Thread\(s\) per core|Core\(s\) per socket|Socket\(s\))' || true
    fi

    echo "--- Memory (free -h) ---"
    if command -v free >/dev/null 2>&1; then
        free -h
    else
        echo "free command not available on this OS"
    fi

    echo "--- Disk Usage (df -h /) ---"
    df -h /
    echo '```'
    echo ""

    echo "## 3. Network Configuration (Part C)"
    echo '```text'
    if command -v ip >/dev/null 2>&1; then
        echo "--- IPv4 Summary (ip -4 -brief addr) ---"
        ip -4 -brief addr
        echo "--- Detailed IPv4 Interfaces (ip -4 addr) ---"
        ip -4 addr
        echo "--- Routing Table (ip route) ---"
        ip route
        echo "--- Default Gateway ---"
        ip route show default || echo "No default route detected"
    else
        echo "ip command not available (non-Linux or iproute2 missing)."
    fi

    if [[ -r /etc/resolv.conf ]]; then
        echo "--- DNS Resolvers (/etc/resolv.conf) ---"
        grep -E '^(nameserver|search|domain)' /etc/resolv.conf || true
    fi
    echo '```'
    echo ""

    echo "## 4. Python 3 CPU Micro-Benchmark (Course Lab 2 Style — Part B)"
    if [[ "${RUN_BENCH}" == "false" ]]; then
        echo "_Skipped (--no-bench specified)._"
        echo ""
    elif command -v python3 >/dev/null 2>&1; then
        echo '```text'
        python3 - <<'PY'
import concurrent.futures
import os
import statistics
import subprocess
import sys
import time

ITERATIONS = 5_000_000
WORKER_CODE = (
    "import time\n"
    f"start = time.perf_counter()\n"
    "x = 0\n"
    f"for _ in range({ITERATIONS}):\n"
    "    x = (x * 13 + 7) % 1000003\n"
    "print(x, f'{time.perf_counter() - start:.6f}')\n"
)


def lab2_kernel():
    start = time.perf_counter()
    x = 0
    for _ in range(ITERATIONS):
        x = (x * 13 + 7) % 1000003
    elapsed = time.perf_counter() - start
    return x, elapsed


def run_worker(_):
    out = subprocess.check_output([sys.executable, "-c", WORKER_CODE], text=True).strip()
    res_s, dt_s = out.split()
    return int(res_s), float(dt_s)


vcpus = os.cpu_count() or 1
print(f"Visible vCPUs (os.cpu_count): {vcpus}")
print(f"Workload: {ITERATIONS:,} iterations of x = (x * 13 + 7) % 1000003 (Lab 2 formula)")
print("")

# Single-threaded baseline (3 trials)
single_times = []
checksum = None
for trial in range(1, 4):
    res, dt = lab2_kernel()
    checksum = res
    single_times.append(dt)
    print(f"Single-core trial {trial}: Result={res}, Execution time={dt:.3f} s")
print(f"Single-core mean:    {statistics.mean(single_times):.3f} s (min={min(single_times):.3f} s, max={max(single_times):.3f} s)")
print("")

# Multi-core parallel throughput (4 concurrent Lab 2 processes capped to visible vCPUs)
tasks = 4
t0 = time.perf_counter()
with concurrent.futures.ThreadPoolExecutor(max_workers=vcpus) as pool:
    results = list(pool.map(run_worker, range(tasks)))
wall = time.perf_counter() - t0
all_ok = all(r[0] == checksum for r in results)
print(f"Parallel ({tasks} tasks across {vcpus} vCPU workers): Wall time={wall:.3f} s (checksum valid={all_ok})")
PY
        echo '```'
        echo ""
    else
        echo "_python3 is not installed; skipping CPU benchmark._"
        echo ""
    fi

    echo "## 5. Docker Containers, Network, Volume & Resource Usage (Part D)"
    if command -v docker >/dev/null 2>&1; then
        if docker info >/dev/null 2>&1; then
            echo '```text'
            echo "--- Docker Versions ---"
            docker --version
            docker compose version 2>/dev/null || echo "docker compose v2 plugin not found"
            echo ""
            echo "--- Running & Stopped Containers (docker ps -a) ---"
            docker ps -a --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"
            echo ""
            if [[ -n "$(docker ps -q)" ]]; then
                echo "--- Live Container Stats (docker stats --no-stream) ---"
                docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.NetIO}}\t{{.BlockIO}}"
            else
                echo "--- Live Container Stats ---"
                echo "No running containers."
            fi
            echo ""
            echo "--- Internal Bridge Network (umbb-internal-net) ---"
            if docker network inspect umbb-internal-net >/dev/null 2>&1; then
                docker network inspect umbb-internal-net --format 'Driver={{.Driver}} Subnet={{range .IPAM.Config}}{{.Subnet}} Gateway={{.Gateway}}{{end}}'
                docker network inspect umbb-internal-net --format '{{range $id, $c := .Containers}}Container={{$c.Name}} IP={{$c.IPv4Address}}{{"\n"}}{{end}}'
            else
                echo "Network 'umbb-internal-net' not created yet."
            fi
            echo ""
            echo "--- Persistent Volume (umbb_pgdata) ---"
            if docker volume inspect umbb_pgdata >/dev/null 2>&1; then
                docker volume inspect umbb_pgdata --format 'Name={{.Name}} Driver={{.Driver}} Mountpoint={{.Mountpoint}}'
            else
                echo "Volume 'umbb_pgdata' not created yet."
            fi
            echo '```'
        else
            echo "_Docker is installed, but the current user cannot access the Docker daemon. Run \`newgrp docker\` or ensure \`docker.service\` is active._"
        fi
    else
        echo "_Docker is not installed yet (expected during Part B / Part C before Docker deployment)._"
    fi
    echo ""

    echo "## 6. Host Listening TCP Ports & PostgreSQL Isolation Check (Part D)"
    echo '```text'
    if command -v ss >/dev/null 2>&1; then
        local ss_output
        ss_output="$(ss -tlnp 2>/dev/null || ss -tln)"
        echo "${ss_output}"
        echo ""
        if printf '%s\n' "${ss_output}" | grep -Eq '[:.]8000[[:space:]]'; then
            echo "[CHECK] Port 8000 (umbb-web):   LISTENING on VM host (expected when app is running)"
        else
            echo "[CHECK] Port 8000 (umbb-web):   NOT listening on VM host"
        fi

        if printf '%s\n' "${ss_output}" | grep -Eq '[:.]5432[[:space:]]'; then
            echo "[CHECK] Port 5432 (PostgreSQL): WARNING — bound on VM host! Ensure db has no published ports."
        else
            echo "[CHECK] Port 5432 (PostgreSQL): PASS — NOT bound on VM host (isolated inside umbb-internal-net)"
        fi
    else
        echo "ss command not available on this OS."
    fi
    echo '```'
}

if [[ -n "${OUTPUT_FILE}" ]]; then
    mkdir -p "$(dirname "${OUTPUT_FILE}")"
    generate_report | tee "${OUTPUT_FILE}"
    echo ""
    echo "Report saved to: ${OUTPUT_FILE}" >&2
else
    generate_report
fi
