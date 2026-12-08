#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
DEST=${1:-$ROOT/artifacts/pixel-8-pro-flutter.png}
mkdir -p "$(dirname "$DEST")"
adb -s emulator-5554 exec-out screencap -p > "$DEST.tmp"
python3 - "$DEST.tmp" <<'PY'
import struct, sys
with open(sys.argv[1], 'rb') as f:
    assert f.read(8) == b'\x89PNG\r\n\x1a\n', 'Invalid PNG'
    f.read(8)
    width, height = struct.unpack('>II', f.read(8))
    assert (width, height) == (1344, 2992), (width, height)
    print(f'PNG verified: {width} x {height}')
PY
mv "$DEST.tmp" "$DEST"
echo "Screenshot: $DEST"
