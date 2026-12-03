#!/usr/bin/env bash
# install-docker-ubuntu.sh
# UMBB Portal (Université M'hamed Bougara Boumerdes) — Installs Docker Engine
# and Docker Compose v2 cleanly on Ubuntu 24.04 LTS Server (ARM64 / x86_64).
#
# Usage:
#   ./infra/install-docker-ubuntu.sh
#   ./infra/install-docker-ubuntu.sh --official-repo   # Use Docker's upstream APT repo instead of Ubuntu's archive

set -euo pipefail

USE_OFFICIAL_REPO=false

usage() {
    cat <<'EOF'
Usage: ./infra/install-docker-ubuntu.sh [OPTIONS]

Installs Docker Engine and Docker Compose v2 on Ubuntu 24.04 LTS Server,
enables the docker systemd service, and adds the current user to the `docker` group.

Options:
  --official-repo   Install docker-ce + docker-compose-plugin from Docker's official APT repo
                    (default installs Ubuntu 24.04's signed docker.io + docker-compose-v2 packages)
  -h, --help        Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --official-repo)
            USE_OFFICIAL_REPO=true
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

if [[ "$(uname -s)" != "Linux" ]]; then
    echo "Error: This script is intended to run inside the Ubuntu Linux VM (detected: $(uname -s))." >&2
    exit 1
fi

if [[ -r /etc/os-release ]]; then
    # shellcheck disable=SC1091
    source /etc/os-release
    echo "==> Detected OS: ${PRETTY_NAME:-Unknown Linux} ($(uname -m))"
    if [[ "${ID:-}" != "ubuntu" ]]; then
        echo "Warning: Expected Ubuntu (detected ID='${ID:-unknown}'). Proceeding cautiously..." >&2
    fi
fi

if [[ "${EUID}" -eq 0 ]]; then
    SUDO=""
else
    if ! command -v sudo >/dev/null 2>&1; then
        echo "Error: 'sudo' is required when not running as root." >&2
        exit 1
    fi
    SUDO="sudo"
fi

TARGET_USER="${SUDO_USER:-${USER:-$(id -un)}}"

echo "==> Updating APT package index..."
${SUDO} apt-get update -y

if [[ "${USE_OFFICIAL_REPO}" == "true" ]]; then
    echo "==> Installing prerequisites for Docker official APT repository..."
    ${SUDO} apt-get install -y ca-certificates curl gnupg

    echo "==> Adding Docker official GPG key and APT repository..."
    ${SUDO} install -m 0755 -d /etc/apt/keyrings
    ${SUDO} curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    ${SUDO} chmod a+r /etc/apt/keyrings/docker.asc

    ARCH="$(dpkg --print-architecture)"
    CODENAME="${VERSION_CODENAME:-noble}"
    echo "deb [arch=${ARCH} signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${CODENAME} stable" \
        | ${SUDO} tee /etc/apt/sources.list.d/docker.list >/dev/null

    ${SUDO} apt-get update -y
    ${SUDO} apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
else
    echo "==> Installing Docker Engine (docker.io) and Docker Compose v2 (docker-compose-v2) from Ubuntu repository..."
    ${SUDO} apt-get install -y ca-certificates curl docker.io docker-compose-v2
fi

echo "==> Enabling and starting docker.service..."
${SUDO} systemctl enable --now docker

if [[ "${TARGET_USER}" != "root" ]]; then
    echo "==> Adding user '${TARGET_USER}' to the 'docker' group..."
    ${SUDO} usermod -aG docker "${TARGET_USER}"
fi

echo ""
echo "==> Verification:"
${SUDO} docker --version
${SUDO} docker compose version
echo "docker.service status: $(${SUDO} systemctl is-active docker)"

cat <<EOF

Docker installation complete.

IMPORTANT:
  Group membership changes for '${TARGET_USER}' take effect on your next login shell.
  Run one of the following before executing Docker commands without sudo:
    newgrp docker
  or disconnect and reconnect via SSH.

Quick verification:
  docker info --format 'Server Version: {{.ServerVersion}} | Architecture: {{.Architecture}} | CPUs: {{.NCPU}}'
EOF
