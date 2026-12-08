#!/usr/bin/env python3
"""Snapshot compiled outputs and compare them after an incremental build."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import json
from pathlib import Path

root = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('action', choices=['snapshot', 'compare'])
args = parser.parse_args()
out = root / 'aosp-out/sdk_phone64_x86_64'
before = root / 'artifacts/aosp-cache-before.json'
report = root / 'artifacts/aosp-cache-verification.json'


def stamp(path):
    stat = path.stat()
    return dict(size=stat.st_size, mtime_ns=stat.st_mtime_ns, inode=stat.st_ino)


if args.action == 'snapshot':
    categories = {'native_object': set(), 'javac_jar': set()}
    for line in (out / '.ninja_log').read_text().splitlines():
        fields = line.split('\t')
        if len(fields) != 5:
            continue
        name = fields[3]
        if name.endswith('.o'):
            categories['native_object'].add(name)
        elif name.endswith('.jar') and '/javac/' in name:
            categories['javac_jar'].add(name)
    samples = []
    for category, names in categories.items():
        names = sorted(names)
        limit = 500 if category == 'native_object' else 100
        indices = sorted({int(i * len(names) / min(limit, len(names)))
                          for i in range(min(limit, len(names)))})
        for i in indices:
            path = Path(names[i].replace('/workspaces/CausalityFlinger', str(root), 1))
            if path.is_file():
                samples.append(dict(path=str(path), category=category, before=stamp(path)))
    if not samples:
        raise SystemExit('No compiled outputs found; finish the first build first.')
    data = dict(config=json.loads((out/'.causality-config.json').read_text()),
                first_build=json.loads((root/'artifacts/aosp-build-status.json').read_text()),
                candidate_counts={k: len(v) for k, v in categories.items()}, samples=samples)
    before.write_text(json.dumps(data, indent=2)+'\n')
    print(f'Saved {len(samples)} compiled output samples to {before}')
else:
    data = json.loads(before.read_text())
    assert data['config'] == json.loads((out/'.causality-config.json').read_text()), 'Build configuration changed'
    summary = {}
    changed = []
    for sample in data['samples']:
        counts = summary.setdefault(sample['category'], dict(total=0, unchanged=0))
        counts['total'] += 1
        path = Path(sample['path'])
        if path.exists() and stamp(path) == sample['before']:
            counts['unchanged'] += 1
        else:
            changed.append(str(path))
    result = dict(first_build=data['first_build'],
                  rebuild=json.loads((root/'artifacts/aosp-build-status.json').read_text()),
                  summary=summary, changed_samples=changed)
    report.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(summary, indent=2))
    print(f'Report: {report}')
