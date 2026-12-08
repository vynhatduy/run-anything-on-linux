#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

GROUP="all"
DRY_RUN=0

usage() {
    cat <<'EOF'
Usage: setup_host.sh [--group <core|wine_bottles|proton_lutris|kvm_winapps|all>] [--dry-run]
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --group)
            if [[ $# -lt 2 ]]; then
                echo "Error: --group requires a value" >&2
                exit 2
            fi
            GROUP="$2"
            shift 2
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Error: Unknown option '$1'" >&2
            usage >&2
            exit 2
            ;;
    esac
done

CORE_PACKAGES=(cryptsetup util-linux nftables python3 python3-venv)
WINE_PACKAGES=(wine winetricks)
PROTON_PACKAGES=(lutris gamemode vulkan-tools)
KVM_PACKAGES=(qemu-kvm libvirt-daemon-system libvirt-clients virtinst freerdp2-x11)

PACKAGES=("${CORE_PACKAGES[@]}")
DOCTOR_ARGS=()

case "${GROUP}" in
    core)
        ;;
    wine_bottles)
        PACKAGES+=("${WINE_PACKAGES[@]}")
        DOCTOR_ARGS=(--group wine_bottles)
        ;;
    proton_lutris)
        PACKAGES+=("${PROTON_PACKAGES[@]}")
        DOCTOR_ARGS=(--group proton_lutris)
        ;;
    kvm_winapps)
        PACKAGES+=("${KVM_PACKAGES[@]}")
        DOCTOR_ARGS=(--group kvm_winapps)
        ;;
    all)
        PACKAGES+=("${WINE_PACKAGES[@]}" "${PROTON_PACKAGES[@]}" "${KVM_PACKAGES[@]}")
        ;;
    *)
        echo "Error: Invalid group '${GROUP}'. Expected core|wine_bottles|proton_lutris|kvm_winapps|all" >&2
        exit 2
        ;;
esac

if [[ "${DRY_RUN}" -eq 1 ]]; then
    echo "RAOL Host Setup Plan (dry-run)"
    echo "Group: ${GROUP}"
    echo "Repository: ${REPO_ROOT}"
    echo "apt-get update"
    echo "apt-get install -y ${PACKAGES[*]}"
    echo "${REPO_ROOT}/.venv/bin/raol doctor ${DOCTOR_ARGS[*]}"
    exit 0
fi

if [[ "$(id -u)" -ne 0 ]]; then
    echo "Error: This script must be run as root (id -u == 0). Use --dry-run to preview." >&2
    exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y "${PACKAGES[@]}"

if [[ ! -x "${REPO_ROOT}/.venv/bin/raol" ]]; then
    echo "Error: ${REPO_ROOT}/.venv/bin/raol not found or not executable" >&2
    exit 1
fi

"${REPO_ROOT}/.venv/bin/raol" doctor "${DOCTOR_ARGS[@]}"
