"""Fetch full-precision Qwen GGUFs from the same revisions as the quantized models."""

import concurrent.futures
import pathlib
import subprocess

from control_a11y_data import BASELINE, CONFIG, read, save, sha
from gpu_policy import apply_gpu_policy

apply_gpu_policy()

CACHE = BASELINE.parent / 'model-cache'
PINS = {
    '2b': (3775709216, 'dc11be2ca4519954a3e4b013ef59497b5522209987d67891851113eda89619f1'),
    '4b': (8424393632, '9e6e2841a75f503ccb330831832fd7861266e187e0dbf149a954219ccb8c197a'),
}


def models():
    by_id = {m['id']: m for m in CONFIG['models']}
    for size, (length, digest) in PINS.items():
        template_id = f'qwen3.5-{size}-q8_0'
        filename = f'Qwen3.5-{size.upper()}-BF16.gguf'
        yield {**by_id[template_id], 'template_id': template_id, 'id': f'qwen3.5-{size}-bf16',
               'filename': filename, 'cache_filename': filename, 'bytes': length, 'sha256': digest,
               'quantization': 'BF16'}


def fetch(model):
    target = CACHE / model['filename']
    receipt = CACHE / f"{model['id']}.verified.json"
    if target.is_file() and receipt.is_file() and target.stat().st_size == model['bytes'] \
            and read(receipt)['sha256'] == model['sha256']:
        return target

    def valid(path):
        return path.stat().st_size == model['bytes'] and sha(path) == model['sha256']

    if not target.exists():
        partial = target.with_suffix('.gguf.part')
        if not partial.exists() or partial.stat().st_size < model['bytes']:
            url = f"https://huggingface.co/{model['repository']}/resolve/{model['revision']}/{model['filename']}"
            subprocess.run(['curl', '--fail', '--location', '--silent', '--show-error',
                            '--retry', '5', '--retry-all-errors', '--connect-timeout', '30',
                            '--speed-limit', '1024', '--speed-time', '90', '--continue-at', '-',
                            '--output', str(partial), url], check=True)
        if not valid(partial):
            raise RuntimeError(f'Weight hash or size mismatch for {partial}')
        partial.rename(target)
    elif not valid(target):
        raise RuntimeError(f'Weight hash or size mismatch for {target}')
    save(receipt, {**model, 'path': str(target)})
    print('BF16_WEIGHT_VERIFIED', model['id'], target.stat().st_size, flush=True)
    return target


def prepare_weights():
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(PINS)) as pool:
        return list(pool.map(fetch, models()))


if __name__ == '__main__':
    prepare_weights()
