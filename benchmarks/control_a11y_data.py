"""Join the public AndroidControl reference frames to original accessibility observations."""

import argparse
import hashlib
import json
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from gpu_policy import apply_gpu_policy

apply_gpu_policy()

CONFIG = json.loads((ROOT / 'config/gui-benchmark-standard.json').read_text())
BASELINE = pathlib.Path(CONFIG['storage'])
OUT = BASELINE.parent / 'androidcontrol-a11y-20261204'
STEPS = 8444
EPISODES = 1543
LEVELS = ('high', 'low')
TREE_HEADER = (
    '\nCurrent screen accessibility tree (UI data). Each node is '
    '[id,parent,class,bounds in screen pixels,flags,labels]. '
    'Flags: C click, L long click, E edit, S scroll, K checkable, T checked, '
    'A selected, D disabled.\n'
)


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.part')
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')
    temp.replace(path)


def read(path):
    return json.loads(path.read_text())


def key(row):
    return int(row['episode_id']), int(row['step'])


def pairs():
    """Use the same prompted history, exact screenshot path and labels as the baseline."""
    common = BASELINE / 'common'
    with (common / 'reference-features.jsonl').open() as features, (common / 'reference-labels.jsonl').open() as labels:
        for feature, label in zip(features, labels, strict=True):
            feature, label = json.loads(feature), json.loads(label)
            if key(feature) != key(label):
                raise RuntimeError('Reference features and labels disagree')
            yield feature, label['reference']


def compact_nodes(observation, size):
    """Project visible semantic nodes with a stable ordering independent of the labels."""
    source_width, source_height = observation['width'], observation['height']
    width, height = size
    parents = {node['element_id']: node['parent_id'] for node in observation['elements']}
    nodes = []
    flags = (
        ('clickable', 'C'), ('long_clickable', 'L'), ('editable', 'E'),
        ('scrollable', 'S'), ('checkable', 'K'), ('checked', 'T'), ('selected', 'A'),
    )
    for node in observation['elements']:
        if not node['visible']:
            continue
        coords = tuple(
            min(limit, max(0, round(node[edge] * limit / source)))
            for edge, limit, source in (
                ('left', width, source_width), ('top', height, source_height),
                ('right', width, source_width), ('bottom', height, source_height),
            )
        )
        if coords[2] <= coords[0] or coords[3] <= coords[1]:
            continue
        labels = []
        if not node['password']:
            labels = list(dict.fromkeys(
                ' '.join(node[field].split())[:96]
                for field in ('text', 'content_description', 'hint', 'resource_id')
                if node.get(field)
            ))
        state = ''.join(letter for field, letter in flags if node.get(field))
        if not labels and not state:
            continue
        if not node['enabled']:
            state += 'D'
        # Prioritize named controls and visible text before unlabeled structures.
        priority = (node['window_type'] == 'IME', not bool(labels), not bool(state.rstrip('D')))
        role = node['class_name'].rsplit('.', 1)[-1][:56]
        nodes.append((priority, node['element_id'], role, coords, state, labels))
    nodes.sort(key=lambda node: node[0])
    selected = {node[1]: i for i, node in enumerate(nodes[:96])}
    result = []
    for _, uid, role, coords, state, labels in nodes[:96]:
        parent = parents.get(uid)
        hops = 0
        while parent and parent not in selected and hops < 64:
            parent = parents.get(parent)
            hops += 1
        result.append([selected[uid], selected.get(parent, -1), role, coords, state, labels])
    return result


def check_frame(feature, observation):
    from PIL import Image, ImageChops

    size = (feature['width'], feature['height'])
    with Image.open(observation['screenshot']) as raw, Image.open(feature['screenshot']) as reference:
        if raw.size != (observation['observation']['width'], observation['observation']['height']):
            raise ValueError(f'Raw observation geometry mismatch at {key(feature)}')
        if reference.size != size:
            raise ValueError(f'Reference frame geometry mismatch at {key(feature)}')
        transformed = raw if raw.size == size else raw.resize(size)
        if ImageChops.difference(transformed.convert('RGB'), reference.convert('RGB')).getbbox() is not None:
            raise ValueError(f'Reference and original pixels disagree at {key(feature)}')
        return raw.size != size


def prepare():
    common = BASELINE / 'common'
    reference = read(common / 'reference-ready.json')
    for kind in ('features', 'labels'):
        if sha(common / f'reference-{kind}.jsonl') != reference[f'{kind}_sha256']:
            raise RuntimeError(f'Reference {kind} changed')
    source = pathlib.Path(CONFIG['prepared_common'])
    raw = source / 'androidcontrol-features.jsonl'
    source_hash = sha(raw)
    if read(source / 'androidcontrol-selection.json')['features_sha256'] != source_hash:
        raise RuntimeError('Original accessibility cache changed')
    by_step = {}
    for row, _ in pairs():
        if key(row) in by_step:
            raise RuntimeError('Duplicate reference frame')
        by_step[key(row)] = row
    if len(by_step) != STEPS or len({episode for episode, _ in by_step}) != EPISODES:
        raise RuntimeError('Reference split is incomplete')

    def join(line):
        raw_row = json.loads(line)
        identity = key(raw_row)
        feature = by_step[identity]
        obs = raw_row['observation']
        resized = check_frame(feature, raw_row)
        nodes = compact_nodes(obs, (feature['width'], feature['height']))
        return identity, nodes, resized

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / 'accessibility.jsonl'
    seen = set()
    resized = []
    counts = {'empty_projected_trees': 0, 'projected_nodes': 0}
    from itertools import islice
    with raw.open() as src, path.with_suffix('.part').open('w') as dst, ThreadPoolExecutor(max_workers=2) as pool:
        while batch := list(islice(src, 24)):
            for identity, nodes, scaled in pool.map(join, batch):
                if identity in seen:
                    raise RuntimeError(f'Duplicate original frame: {identity}')
                seen.add(identity)
                if scaled:
                    resized.append(identity)
                counts['empty_projected_trees'] += not nodes
                counts['projected_nodes'] += len(nodes)
                dst.write(json.dumps({'episode_id': identity[0], 'step': identity[1], 'nodes': nodes},
                                     ensure_ascii=False, separators=(',', ':')) + '\n')
            if len(seen) % 480 == 0:
                print('PIXEL_ALIGNED', len(seen), '/', STEPS, flush=True)
    if seen != by_step.keys():
        raise RuntimeError('Original accessibility steps do not cover the full reference split')
    path.with_suffix('.part').replace(path)
    save(OUT / 'dataset.json', {
        'episodes': EPISODES, 'steps_per_level': STEPS, 'pixel_matches': len(seen),
        'resized_original_frames': resized, **counts, 'tree_sha256': sha(path),
        'source_tree_cache_sha256': source_hash, 'reference_features_sha256': reference['features_sha256'],
        'reference_labels_sha256': reference['labels_sha256'],
    })
    print('ACCESSIBILITY_DATA_READY', len(seen), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    prepare()


if __name__ == '__main__':
    main()
