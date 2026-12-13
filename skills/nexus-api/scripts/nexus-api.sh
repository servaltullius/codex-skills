#!/usr/bin/env bash
set -eu

# Windows에서만 자격 증명을 읽는다. WSL에는 키 파일이나 상시 환경 변수가 필요 없다.
if ! command -v pwsh.exe >/dev/null || ! command -v wslpath >/dev/null; then
    echo 'Windows PowerShell 7(pwsh.exe)과 WSL 상호 운용을 확인하세요.' >&2
    exit 127
fi
here="$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")"
script="$(wslpath -w "$here/nexus-api.ps1")"
runner=(pwsh.exe -NoLogo -NoProfile -NonInteractive -File "$script")

case "${1:-}" in
    set)
        echo '키 등록은 Windows 터미널에서 nexus-api.ps1 set으로 진행하세요.' >&2
        exit 5
        ;;
    run)
        if [[ ${2:-} != -- || -z ${3:-} || -z ${WSL_DISTRO_NAME:-} ]]; then
            echo 'WSL에서 nexus-api.sh run -- <실행 파일> [인자...] 형식으로 사용하세요.' >&2
            exit 64
        fi
        shift 2
        exec "${runner[@]}" run -- wsl.exe --distribution "$WSL_DISTRO_NAME" --cd "$PWD" --exec "$@"
        ;;
    *) exec "${runner[@]}" "$@" ;;
esac
