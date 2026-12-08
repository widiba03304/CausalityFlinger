"""Resume the remaining four-screen Qwen BF16 steps across physical GPUs 6 and 7."""

import argparse
import concurrent.futures
import contextlib
import fcntl
import os
import pathlib
import queue
import signal
import sys

SCRIPT = pathlib.Path(__file__).resolve()
PROJECT = SCRIPT.parents[1]
sys.path.insert(0, str(PROJECT / 'scripts'))
from gpu_policy import apply_gpu_policy

GPU = apply_gpu_policy()
PROTOCOL = (PROJECT / 'artifacts/qwen-bf16-20261206/absolute-priority/protocol').resolve()
sys.path.insert(0, str(PROTOCOL / 'benchmarks'))
import run_qwen_bf16 as bf16
from control_a11y_data import read, save
from finish_bf16_control import acquire, pause_active, resume_matrix

DEVICES = (6, 7)
FRAMES = 4
NAME = 'qwen3.5-4b-bf16'
MODEL = bf16.MODELS[NAME]
RUN = bf16.OUT / 'redistributed-control'
RUNNER = bf16.runner
HISTORY = bf16.history


def update(stage, **details):
    state = {'stage': stage, 'pid': os.getpid(), 'physical_gpus': list(DEVICES),
             'runtime_ordinal_per_gpu': 0, 'scheduler': str(SCRIPT), **details}
    save(bf16.OUT / 'queue.json', state)
    print('BF16_REDISTRIBUTED', state, flush=True)


def evaluate(data, devices):
    concurrency = RUNNER.CUDA_WORKERS
    sockets = queue.Queue()
    checks = []
    with contextlib.ExitStack() as engines:
        for lane, gpu in enumerate(devices):
            HISTORY.OUT = RUN / f'gpu-{gpu}'
            try:
                checks.append(engines.enter_context(RUNNER.inference(
                    MODEL, gpu, lane=lane, with_history=True, cuda_launch=bf16.launch_receipt(MODEL),
                    adapter_entry=[str(SCRIPT), 'serve'])))
            finally:
                HISTORY.OUT = bf16.OUT
        for _ in range(concurrency):
            for lane, _gpu in enumerate(devices):
                sockets.put(HISTORY.SOCKETS / RUNNER.model_socket(NAME, lane).name)

        def check():
            for health in checks:
                health()

        infer = HISTORY.infer

        def routed_infer(model, observation, goal, _socket, screenshot, **kwargs):
            backend = sockets.get()
            try:
                check()
                return infer(model, observation, goal, backend, screenshot, **kwargs)
            finally:
                sockets.put(backend)

        def baseline(mode, level):
            return HISTORY.condition(1) / NAME / mode / level

        # Keep a single checkpoint writer and route requests to whichever engine has a free slot.
        HISTORY.infer = routed_infer
        RUNNER.CUDA_WORKERS = concurrency * len(devices)
        try:
            update('running', active_gpus=list(devices), max_in_flight=RUNNER.CUDA_WORKERS)
            features, windows, trees = data
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                work = executor.submit(RUNNER.control_lane, NAME, 0, 1, check,
                                       features, trees, FRAMES, windows, paired_baseline=baseline)
                while not work.done():
                    bf16.report()
                    concurrent.futures.wait((work,), timeout=30)
                work.result()
        finally:
            HISTORY.infer = infer
            RUNNER.CUDA_WORKERS = concurrency


def run():
    if GPU['container'] or GPU['physical_devices'] != '6,7':
        raise RuntimeError('Redistribution requires physical host GPUs 6 and 7')
    data = bf16.inputs()
    for model in bf16.MODELS:
        for frames in bf16.CAPS:
            if (model, frames) == (NAME, FRAMES):
                continue
            if read(HISTORY.condition(frames) / model / 'state.json')['stage'] != 'completed':
                raise RuntimeError(f'Incomplete prerequisite {model}, {frames} screens')
    folder = HISTORY.condition(FRAMES) / NAME
    if read(folder / 'androidworld/summary.json')['status'] != 'completed':
        raise RuntimeError('AndroidWorld must finish before redistributing AndroidControl')

    RUN.mkdir(exist_ok=True)
    with contextlib.ExitStack() as locks:
        fcntl.flock(locks.enter_context((RUN / 'queue.lock').open('a')), fcntl.LOCK_EX | fcntl.LOCK_NB)
        original = read(bf16.OUT / 'queue.json')
        if original['stage'] == 'completed':
            return
        if original.get('scheduler') != str(SCRIPT):
            pause_active()
        acquire(locks.enter_context((bf16.OUT / 'queue.lock').open('a')))
        acquire(locks.enter_context(bf16.LOCK_PATH.open('a')))
        RUNNER.cache_control_images()
        for attempt in range(1, 4):
            if RUNNER.STOP.is_set():
                break
            state = {'stage': 'running', 'physical_gpus': list(DEVICES), 'attempt': attempt}
            save(folder / 'state.json', state)
            update('starting', attempt=attempt)
            try:
                evaluate(data, DEVICES)
            except Exception as error:
                print('BF16_REDISTRIBUTED_RETRY', attempt, repr(error), flush=True)
                if RUNNER.STOP.wait(5):
                    break
            else:
                save(folder / 'state.json', {**state, 'stage': 'completed'})
                bf16.report()
                update('completed')
                return
        save(folder / 'state.json', {'stage': 'paused', 'physical_gpus': list(DEVICES)})
        bf16.report()
        if RUNNER.STOP.is_set():
            update('paused')
            return
        update('resuming_original_matrix')
    print('BF16_ORIGINAL_MATRIX_RESUMED', resume_matrix(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('queue', 'serve'))
    parser.add_argument('--model', choices=(NAME,))
    parser.add_argument('--gpu', type=int, choices=DEVICES)
    parser.add_argument('--lane', type=int, choices=(0, 1))
    parser.add_argument('--port', type=int)
    parser.add_argument('--uuid')
    parser.add_argument('--context-history', action='store_true')
    args = parser.parse_args()
    if args.command == 'queue':
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: RUNNER.STOP.set())
        run()
        return
    if (not args.context_history or not args.model or not args.port or not args.uuid
            or args.gpu is None or args.lane != DEVICES.index(args.gpu)
            or GPU['physical_devices'] != str(args.gpu) or GPU['container']):
        parser.error('Supply the physical GPU and the bound four-screen CUDA adapter settings')
    HISTORY.OUT = RUN / f'gpu-{args.gpu}'
    bf16.serve(MODEL, args.gpu, args.lane, args.port, args.uuid, context_history=True)


if __name__ == '__main__':
    main()
