"""Default to GPUs 6 and 7, with explicit opt-in for a full-host benchmark."""
import json
import os
import pathlib
import re
import sys

ALLOWED = frozenset({6, 7})
HOST_BENCHMARK_SCOPE = 'host-benchmark'
GPU_SCOPE = 'CAUSALITY_GPU_SCOPE'


def selected_devices(raw):
    allowed = range(8) if os.environ.get(GPU_SCOPE) == HOST_BENCHMARK_SCOPE else ALLOWED
    if not re.fullmatch(r'[0-7](,[0-7])*', raw):
        raise ValueError(f'Invalid CAUSALITY_GPU_DEVICES: {raw!r}')
    requested = [int(device) for device in raw.split(',')]
    if len(set(requested)) != len(requested) or not set(requested) <= set(allowed):
        raise ValueError(f'GPU selection {raw!r} is outside the allowed devices {sorted(allowed)}')
    return requested, allowed


def apply_gpu_policy():
    raw = os.environ.get('CAUSALITY_GPU_DEVICES', '6,7')
    try:
        requested, allowed = selected_devices(raw)
    except ValueError as error:
        raise RuntimeError(str(error)) from error
    nodes = sorted(int(p.name[6:]) for p in pathlib.Path('/dev').glob('nvidia[0-9]*') if p.name[6:].isdigit())
    inside = pathlib.Path('/.dockerenv').exists()
    if inside and nodes:
        if not set(nodes) <= set(allowed):
            raise RuntimeError('Container exposes forbidden physical GPUs: ' + str(nodes))
        active = [n for n in nodes if n in requested]
        if not active:
            raise RuntimeError('Requested physical GPU is not exposed in this container')
        cuda = ','.join(str(nodes.index(n)) for n in active)
        physical = ','.join(map(str, active))
    else:
        cuda = raw
        physical = raw
    os.environ.update(CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES=cuda,
                      NVIDIA_VISIBLE_DEVICES=physical, CAUSALITY_PHYSICAL_GPU_DEVICES=physical,
                      CAUSALITY_GPU_DEVICES=raw)
    return {'physical_devices': physical, 'cuda_visible_devices': cuda, 'container': inside}


def docker_gpu_args(devices='6,7'):
    selected_devices(devices)
    # Quoting is for Docker's --gpus CSV parser, not shell interpolation.
    args = ['--gpus', '"device=' + devices + '"', '-e', 'CAUSALITY_GPU_DEVICES=' + devices,
            '-e', 'NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics']
    if os.environ.get(GPU_SCOPE) == HOST_BENCHMARK_SCOPE:
        args.extend(['-e', f'{GPU_SCOPE}={HOST_BENCHMARK_SCOPE}'])
    return args


def require_gpu_container():
    state = apply_gpu_policy()
    if not state['container'] or not list(pathlib.Path('/dev').glob('nvidia[0-9]*')):
        raise RuntimeError('Vulkan inference must run in a project container with dedicated physical GPUs')
    return state


if __name__ == '__main__':
    result = apply_gpu_policy()
    if sys.argv[1:] == ['--shell']:
        for key in ('CUDA_DEVICE_ORDER', 'CUDA_VISIBLE_DEVICES', 'NVIDIA_VISIBLE_DEVICES', 'CAUSALITY_PHYSICAL_GPU_DEVICES', 'CAUSALITY_GPU_DEVICES'):
            print('export ' + key + '=' + os.environ[key])
    else:
        print(json.dumps(result))
