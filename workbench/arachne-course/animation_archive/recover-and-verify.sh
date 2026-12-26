#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 4 || -z "${ARACHNE_RESOURCES:-}" ]]; then
  echo "Usage: ARACHNE_RESOURCES=... recover-and-verify.sh INPUT_ARCD REFERENCE_MP4 BAMS_ROOT NEW_OUTPUT_DIRECTORY" >&2
  exit 2
fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NODE="$ARACHNE_RESOURCES/runtime/node/bin/node"
"$NODE" "$HERE/recover.mjs" "$1" "$4"
python "$HERE/extract-archive.py" "$1" "$4"
"$NODE" "$HERE/matrix-recovery.mjs" "$4"
python "$HERE/prove-and-project.py" "$1" "$2" "$3" "$4"
"$NODE" "$HERE/native-video-track-test.mjs" "$4"
python "$HERE/negative-evidence.py" "$1" "$2" "$3" "$4"
