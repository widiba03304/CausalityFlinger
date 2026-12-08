#!/usr/bin/env python3
"""Apply or verify the reviewed GUI trace patches on the pinned AOSP checkout."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'aosp/android-15.0.0_r1'
PATCHES = ROOT / 'instrumentation/patches'


def run(repo, *args):
    return subprocess.run(['git', '-C', str(SOURCE / repo), *args], capture_output=True, text=True)


def main():
    global SOURCE, PATCHES
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--patches', type=Path, default=PATCHES)
    parser.add_argument('--verify', action='store_true', help='Verify existing source hashes without edits')
    parser.add_argument('--check', action='store_true', help='Dry-run applying all patches without edits')
    args = parser.parse_args()
    SOURCE, PATCHES = args.source.resolve(), args.patches.resolve()
    manifest = json.loads((PATCHES / 'manifest.json').read_text())
    for repo, record in manifest['repos'].items():
        head = run(repo, 'rev-parse', 'HEAD')
        if head.returncode or head.stdout.strip() != record['base_commit']:
            raise SystemExit(f'Wrong source revision in {repo}; expected the pinned Android tag.')
        patch = PATCHES / record['patch']
        if hashlib.sha256(patch.read_bytes()).hexdigest() != record['patch_sha256']:
            raise SystemExit(f'Patch checksum mismatch: {patch}')
        if args.verify:
            for rel, digest in record['source_sha256'].items():
                path = SOURCE / repo / rel
                if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                    raise SystemExit(f'Instrumented source differs from the exported patches: {path}')
        else:
            check = run(repo, 'apply', '--check', str(patch))
            if check.returncode:
                reverse = run(repo, 'apply', '--reverse', '--check', str(patch))
                if reverse.returncode == 0:
                    raise SystemExit(f'Already instrumented: {repo}; source is unchanged.')
                raise SystemExit(f'Patch does not apply to {repo}; preserve local edits.\n{check.stderr}')
    if not args.verify and not args.check:
        for repo, record in manifest['repos'].items():
            result = run(repo, 'apply', str(PATCHES / record['patch']))
            if result.returncode:
                raise SystemExit(result.stderr)
    count = len(json.loads((ROOT / 'instrumentation/probes.json').read_text()))
    mode = 'Verified' if args.verify else ('Dry-run checked' if args.check else 'Applied')
    print(f'{mode} {count} trace boundaries in {len(manifest["repos"])} repositories.')


if __name__ == '__main__':
    main()
