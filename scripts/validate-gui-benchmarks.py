#!/usr/bin/env python3
"""Collect benchmark setup evidence; does not produce an agent benchmark score."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import datetime
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts/gui-benchmarks'


def read(path):
    return json.loads(path.read_text())


def inside(*args):
    return subprocess.check_output([sys.executable, str(ROOT / 'scripts/gui-benchmarks.py'), 'exec', '--', *args], cwd=ROOT, text=True).strip()


def export_check(name, level):
    path = OUT / 'androidcontrol' / name
    inputs = [json.loads(line) for line in path.read_text().splitlines()]
    labels = [json.loads(line) for line in path.with_suffix('.labels.jsonl').read_text().splitlines()]
    assert inputs and len(inputs) == len(labels)
    for row, label in zip(inputs, labels):
        assert 'expected_action' not in row
        assert row['instruction_level'] == level
        assert len(row['previous_actions']) == row['step']
        assert (row['episode_id'], row['step']) == (label['episode_id'], label['step'])
        assert (path.parent / row['screenshot_path']).is_file()
    return {'steps': len(inputs), 'labels_separate': True, 'screenshots_present': True, 'instruction_level': level}


def main():
    config = read(ROOT / 'config/gui-benchmarks.json')
    upstream = ROOT / 'benchmarks/vendor/android_world'
    commit = subprocess.check_output(['git', '-C', str(upstream), 'rev-parse', 'HEAD'], text=True).strip()
    assert commit == config['androidworld_commit']
    subprocess.run(['git', '-C', str(upstream), 'diff', '--quiet', 'HEAD', '--'], check=True)
    cache = pathlib.Path(config['dataset_cache'])
    manifest = ROOT / 'config/androidcontrol-objects.json'
    objects = [x for x in read(manifest)['items'] if '/android_control-' in x['name'] or x['name'].endswith(('/splits.json', '/test_subsplits.json'))]
    shards = [x for x in objects if '/android_control-' in x['name']]
    assert len(shards) == 20
    for item in objects:
        path = cache / pathlib.Path(item['name']).name
        assert path.stat().st_size == int(item['size']), path
        receipt = read(pathlib.Path(str(path) + '.verified.json'))
        assert receipt['generation'] == item['generation'] and receipt['md5Hash'] == item['md5Hash'], path
    assert not list(cache.glob('*.part')) and not list(cache.glob('*.aria2'))
    splits = read(cache / 'splits.json')
    for a, b in (('train', 'test'), ('train', 'validation'), ('validation', 'test')):
        assert not set(splits[a]).intersection(splits[b])
    world = read(OUT / 'androidworld/validation.json')
    restart = read(OUT / 'androidworld/restart-validation.json')
    before = read(OUT / 'androidworld/pre-restart-validation.json')
    assert world['status'] == restart['status'] == before['status'] == 'passed'
    assert all(world['installed_apps'].values())
    assert all(world['bootstrap_checks'][app]['status'] == 'passed' for app in ('contacts', 'open tracks'))
    samples = {split: read(OUT / f'androidcontrol/{split}-validation.json') for split in ('train', 'validation', 'test')}
    assert all(result['status'] == 'passed' for result in samples.values())
    assert inside('adb', '-s', 'emulator-5554', 'shell', 'getprop', 'ro.build.version.sdk') == '33'
    registry_count = int(inside('python', '-c', 'from android_world import registry; print(len(registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)))'))
    assert registry_count == 116
    subprocess.run([str(ROOT / 'benchmarks/.tools/bin/uv'), 'pip', 'check', '--python', str(ROOT / 'benchmarks/.venv/bin/python')], check=True)
    report = {
        'status': 'passed', 'validated_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'test_kind': 'benchmark environment/data setup, not agent accuracy',
        'androidworld': {'commit': config['androidworld_commit'], 'container': config['container'],
            'api': 33, 'system_image_revision': config['system_image_revision'], 'registry_tasks': registry_count,
            'installed_setup_apps': len(world['installed_apps']), 'official_evaluator_task': world['task'],
            'official_success_before': world['initial_success'], 'official_success_after': world['final_success'],
            'bootstrap_checks_passed': True, 'container_and_avd_restart_passed': True,
            'fingerprint': inside('adb', '-s', 'emulator-5554', 'shell', 'getprop', 'ro.build.fingerprint')},
        'androidcontrol': {'verified_shards': len(shards), 'shard_bytes': sum(int(x['size']) for x in shards),
            'md5_verified_on_download': True, 'pinned_receipts_sizes_generations_match': True,
            'split_episodes': {k: len(v) for k, v in splits.items()}, 'splits_disjoint': True,
            'parsing_samples': {k: {'episodes': v['episodes'], 'steps': v['steps']} for k, v in samples.items()},
            'exports': {'test_high': export_check('test-inputs.jsonl', 'high'), 'train_low': export_check('train-low-inputs.jsonl', 'low')}},
        'provenance_sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (manifest, ROOT / 'benchmarks/requirements.lock')},
        'free_bytes': {'project': shutil.disk_usage(ROOT).free, 'dataset_cache': shutil.disk_usage(cache).free},
        'physical_phone_changed': False, 'aosp_build_cache_removed': False,
        'cloud_model_used': False, 'gemma_adapter_connected': False, 'full_suite_score_produced': False,
    }
    (OUT / 'validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
