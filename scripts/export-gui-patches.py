#!/usr/bin/env python3
"""Export just the GUI instrumentation, including new untracked helper files."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'aosp/android-15.0.0_r1'
DEST = ROOT / 'instrumentation/patches'
REPOS = {
    'frameworks/base': 'frameworks-base', 'frameworks/native': 'frameworks-native',
    'system/logging': 'system-logging', 'packages/apps/Launcher3': 'launcher3',
    'packages/apps/Settings': 'settings',
}
EXTRA = ['system/logging/liblog/include/log/CausalityGuiTrace.h',
         'system/logging/liblog/include_vndk/log/CausalityGuiTrace.h',
         'frameworks/base/core/java/android/util/CausalityGuiTrace.java',
         'packages/apps/Launcher3/src/com/android/launcher3/util/CausalityGuiTrace.java']


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(SOURCE / repo), *args], text=True)


def main():
    global SOURCE, DEST
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--destination', type=Path, default=DEST)
    parser.add_argument('--source-tag', default=None)
    parser.add_argument('--extra-path', action='append', default=[])
    parser.add_argument('--extra-repo', action='append', default=[], metavar='PATH:PATCH_NAME')
    args = parser.parse_args()
    repos = dict(REPOS)
    for value in args.extra_repo:
        repo, name = value.split(':', 1)
        if not repo or Path(repo).is_absolute() or not name or '/' in name or '..' in Path(repo).parts:
            parser.error('Extra repository requires a relative path and a simple patch name')
        repos[repo] = name
    SOURCE, DEST = args.source.resolve(), args.destination.resolve()
    paths = {p['path'] for p in json.loads((ROOT / 'instrumentation/probes.json').read_text())}
    paths.update(EXTRA)
    paths.update(args.extra_path)
    record = {'source_tag': args.source_tag or SOURCE.name, 'repos': {}}
    DEST.mkdir(parents=True, exist_ok=True)
    for repo, name in repos.items():
        subset = sorted(p[len(repo) + 1:] for p in paths if p.startswith(repo + '/'))
        existing = set(git(repo, 'ls-files', '--', *subset).splitlines())
        tracked = [p for p in subset if p in existing]
        patch = git(repo, 'diff', '--binary', 'HEAD', '--', *tracked) if tracked else ''
        for path in subset:
            if path in existing:
                continue
            text = (SOURCE / repo / path).read_text()
            patch += f'diff --git a/{path} b/{path}\nnew file mode 100644\n'
            patch += ''.join(difflib.unified_diff([], text.splitlines(keepends=True),
                                                fromfile='/dev/null', tofile='b/' + path))
        target = DEST / (name + '.patch')
        target.write_text(patch)
        # Reverse dry-run verifies that the exported patch exactly matches the working tree.
        subprocess.run(['git', '-C', str(SOURCE / repo), 'apply', '--check', '--reverse', str(target)],
                       check=True)
        if tracked:
            subprocess.run(['git', '-C', str(SOURCE / repo), 'diff', '--check', 'HEAD', '--', *tracked],
                           check=True)
        record['repos'][repo] = {
            'base_commit': git(repo, 'rev-parse', 'HEAD').strip(),
            'patch': target.name, 'patch_sha256': hashlib.sha256(patch.encode()).hexdigest(),
            'source_sha256': {p: hashlib.sha256((SOURCE / repo / p).read_bytes()).hexdigest()
                              for p in subset},
        }
    (DEST / 'manifest.json').write_text(json.dumps(record, indent=2) + '\n')
    print(f'Exported and reverse-checked {len(repos)} patches with {len(paths)} source files.')


if __name__ == '__main__':
    main()
