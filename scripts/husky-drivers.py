#!/usr/bin/env python3
"""Download matching Google binaries; run their interactive license installer."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile

root = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('--download-only', action='store_true')
args = parser.parse_args()
source = args.source.resolve()
build = re.search(r'^BUILD_ID\s*[:?]?=\s*(\S+)',
                  (source / 'build/make/core/build_id.mk').read_text(), re.M).group(1)
profiles = json.loads((root / 'config/husky-builds.json').read_text())
if build not in profiles:
    raise SystemExit(f'No verified husky driver pair for {build}; do not mix build versions.')
profile = profiles[build]
dest = root / 'downloads/drivers' / build
dest.mkdir(parents=True, exist_ok=True)
archive = dest / profile['url'].rsplit('/', 1)[1]
if not archive.exists():
    partial = archive.with_suffix('.part')
    subprocess.run(['curl', '-fL', '--retry', '3', profile['url'], '-o', str(partial)], check=True)
    partial.replace(archive)
digest = hashlib.sha256()
with archive.open('rb') as stream:
    for chunk in iter(lambda: stream.read(8 * 1024**2), b''):
        digest.update(chunk)
if digest.hexdigest() != profile['sha256']:
    raise SystemExit(f'Checksum mismatch: {archive}; remove it and retry.')
print(f'Verified {build}: {archive}', flush=True)
if args.download_only:
    raise SystemExit(0)
with tarfile.open(archive) as tar:
    members = [m for m in tar.getmembers() if m.isfile()
               and (Path(m.name).name == 'extract-google_devices-husky.sh'
                    or (Path(m.name).name.startswith('extract-google_devices-husky-')
                        and m.name.endswith('.sh')))]
    if len(members) != 1:
        raise SystemExit('Unexpected driver archive layout')
    installer = dest / Path(members[0].name).name
    with tar.extractfile(members[0]) as src, installer.open('wb') as out:
        import shutil
        shutil.copyfileobj(src, out)
print('Review and accept the Google license in the following interactive installer.', flush=True)
subprocess.run(['bash', str(installer)], cwd=source, check=True)
vendor = source / 'vendor/google_devices/husky'
if not vendor.is_dir():
    raise SystemExit('Installer did not create vendor/google_devices/husky; license may not have been accepted.')
(vendor / '.causality-build.json').write_text(json.dumps(dict(build_id=build, **profile), indent=2) + '\n')
