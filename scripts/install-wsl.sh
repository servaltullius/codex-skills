#!/bin/bash
set -eu
here="$(cd -- "$(dirname -- "$0")" && pwd -P)"
exec python3 -B -X utf8 "$here/restore.py" "$@"
