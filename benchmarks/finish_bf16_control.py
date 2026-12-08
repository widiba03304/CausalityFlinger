"""Prioritize the remaining 4B BF16 single-screen AndroidControl tree cases."""

import argparse
import collections
import concurrent.futures
import contextlib
import fcntl
import itertools
import json
import os
import pathlib
import signal
import socket
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from gpu_policy import apply_gpu_policy

GPU = apply_gpu_policy()
PROTOCOL = os.environ.get('CAUSALITY_BF16_PRIORITY_PROTOCOL')
if PROTOCOL:
    sys.path.insert(0, str(pathlib.Path(PROTOCOL) / 'benchmarks'))
import run_qwen_bf16 as bf16
from control_a11y_data import LEVELS, OUT as A11Y, ROOT, STEPS, TREE_HEADER, key, pairs, read, save
from reference_control_metrics import score

SCRIPT = pathlib.Path(__file__).resolve()
PROJECT = SCRIPT.parents[1]
MODEL = bf16.MODELS['qwen3.5-4b-bf16']
NAME = MODEL['id']
OUT = bf16.OUT / 'absolute-priority'
SOCKETS = bf16.OUT.parent / 'cf-bp26'
TARGET = bf16.OUT / 'frames-1' / NAME / 'screenshot_a11y'
GPUS = tuple(range(8))
DISPATCH = OUT / 'dispatch.json'
bf16.configure()


def location(level, identity):
    episode, step = identity
    return TARGET / level / str(episode) / f'{step:03d}.json'


def current_counts():
    return {level: sum(1 for _ in (TARGET / level).glob('*/[0-9][0-9][0-9].json'))
            for level in LEVELS}


def update(stage, **detail):
    snapshot = {'stage': stage, 'pid': os.getpid(), 'epoch': time.time(),
                'physical_gpus': list(GPUS), 'runtime_ordinal_per_gpu': 0,
                'completed_steps': current_counts(), 'steps_per_level': STEPS, **detail}
    save(OUT / 'status.json', snapshot)
    print('BF16_PRIORITY', stage, snapshot['completed_steps'], detail, flush=True)


def configure_worker(gpu):
    if GPU['container'] or GPU['physical_devices'] != str(gpu):
        raise RuntimeError('Worker must be bound to its assigned physical GPU')
    bf16.history.OUT = OUT / f'gpu-{gpu}'
    bf16.history.SOCKETS = SOCKETS


def prepare_dispatch(plans):
    path = OUT / f'work-{time.time_ns()}.sqlite3'
    jobs = (job for batch in itertools.zip_longest(*plans.values()) for job in batch
            if job is not None and not location(job[0], job[1:]).exists())
    with contextlib.closing(sqlite3.connect(path)) as db, db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE jobs (position INTEGER PRIMARY KEY, level TEXT, episode INTEGER,'
                   ' step INTEGER, owner INTEGER NOT NULL DEFAULT 0, UNIQUE(level, episode, step))')
        db.execute('CREATE INDEX queue_order ON jobs(owner, position)')
        db.executemany('INSERT INTO jobs(level, episode, step) VALUES (?, ?, ?)', jobs)
        count = db.execute('SELECT count(*) FROM jobs').fetchone()[0]
    return {'database': str(path), 'jobs': count, 'strategy': 'first available GPU'}


def claim_jobs(db, capacity):
    with db:
        db.execute('BEGIN IMMEDIATE')
        statement = 'SELECT position,level,episode,step FROM jobs WHERE owner=0 ORDER BY position LIMIT ?'
        reserved = db.execute(statement, (capacity,)).fetchall()
        if not reserved:
            owners = db.execute('SELECT DISTINCT owner FROM jobs WHERE owner>0').fetchall()
            abandoned = [(pid,) for (pid,) in owners if not pathlib.Path(f'/proc/{pid}').exists()]
            if abandoned:
                db.executemany('UPDATE jobs SET owner=0 WHERE owner=?', abandoned)
                reserved = db.execute(statement, (capacity,)).fetchall()
        db.executemany('UPDATE jobs SET owner=? WHERE position=?',
                       ((os.getpid(), row[0]) for row in reserved))
    return reserved


def wait_for_dispatch():
    deadline = time.monotonic() + 180
    while not DISPATCH.is_file():
        if bf16.runner.STOP.is_set() or time.monotonic() >= deadline:
            raise RuntimeError('The dynamic evaluation queue did not become available')
        time.sleep(.5)
    return read(DISPATCH)


def worker(gpu):
    configure_worker(gpu)
    runner, history = bf16.runner, bf16.history
    runner.cache_control_images()
    features = {key(f): (f, label) for f, label in pairs()}
    with (A11Y / 'accessibility.jsonl').open() as stream:
        trees = {key(row): row['nodes'] for row in map(json.loads, stream)}
    dispatch = wait_for_dispatch()
    entry = [str(SCRIPT), 'serve']
    sock = SOCKETS / runner.model_socket(NAME, gpu).name

    def predict(job):
        level, *identity = job
        identity = tuple(identity)
        destination = location(level, identity)
        if destination.exists():
            return
        feature, label = features[identity]
        obs = {'width': feature['width'], 'height': feature['height'], 'elements': [],
               'accessibility_nodes': trees[identity]}
        reply = history.infer(NAME, obs, feature[level], sock, feature['screenshot'],
                              purpose='reference_control_a11y')
        if ('raw_response' not in reply or reply.get('thinking', {}).get('enabled') is not False
                or reply['image_input'].get('count') != 1 or reply.get('model_sha256') != MODEL['sha256']):
            raise RuntimeError('Invalid BF16 Thinking-off inference receipt')
        prompt = reply['prompt']['user']
        if not prompt.startswith(feature[level]):
            raise RuntimeError('Reference prompt drift')
        nodes = len(prompt.split(TREE_HEADER, 1)[1].splitlines()) if TREE_HEADER in prompt else 0
        save(destination, {'episode_id': identity[0], 'step': identity[1], 'reply': reply,
                           'tree_nodes': nodes, 'score': score(reply, label, obs['width'], obs['height'])})

    with runner.inference(MODEL, gpu, lane=gpu, host_cuda_fanout=True, with_history=True,
                          cuda_launch=bf16.launch_receipt(MODEL), adapter_entry=entry) as healthy:
        resources = contextlib.ExitStack()
        with resources:
            db = resources.enter_context(contextlib.closing(sqlite3.connect(dispatch['database'], timeout=30)))
            db.execute('PRAGMA synchronous=NORMAL')
            pool = resources.enter_context(concurrent.futures.ThreadPoolExecutor(max_workers=runner.CUDA_WORKERS))
            pending = {}
            while True:
                healthy()
                if capacity := runner.CUDA_WORKERS - len(pending):
                    for position, *job in claim_jobs(db, capacity):
                        pending[pool.submit(predict, job)] = position
                if not pending:
                    if db.execute('SELECT 1 FROM jobs WHERE owner>=0 LIMIT 1').fetchone() is None:
                        break
                    time.sleep(.5)
                    continue
                done, _ = concurrent.futures.wait(
                    pending, timeout=2, return_when=concurrent.futures.FIRST_COMPLETED)
                with db:
                    for future in done:
                        future.result()
                        db.execute('UPDATE jobs SET owner=-1 WHERE position=?', (pending.pop(future),))


def plan_jobs(features, gpus=GPUS):
    def remaining(level):
        for feature, _ in features:
            identity = key(feature)
            if not location(level, identity).is_file():
                yield [level, *identity]

    pending = {level: remaining(level) for level in LEVELS}
    plans = {gpu: [] for gpu in gpus}
    assignments = itertools.cycle(gpus)
    for jobs in itertools.zip_longest(pending['low'], pending['high']):
        for job in jobs:
            if job is not None:
                plans[next(assignments)].append(job)
    # Each plan owns disjoint step keys, so the existing atomic checkpoint writer is sufficient.
    for gpu, items in plans.items():
        save(OUT / f'gpu-{gpu}' / 'plan.json', items)
    return plans


def devices_busy(gpus):
    mapping = subprocess.check_output(
        ['nvidia-smi', '--query-gpu=index,uuid', '--format=csv,noheader'], text=True)
    ids = {uuid.strip(): int(index) for index, uuid in (line.split(',') for line in mapping.splitlines())}
    rows = subprocess.check_output(
        ['nvidia-smi', '--query-compute-apps=gpu_uuid,pid', '--format=csv,noheader'], text=True)
    return [(ids[uuid.strip()], int(pid)) for uuid, pid in (line.split(',') for line in rows.splitlines())
            if ids[uuid.strip()] in gpus]


def pause_active():
    state = read(bf16.OUT / 'queue.json')
    if state['stage'] == 'paused':
        return
    if state['stage'] != 'running':
        raise RuntimeError(f"Unexpected source queue state: {state['stage']}")
    pid = state['pid']
    args = pathlib.Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
    launchers = {str(bf16.SCRIPT).encode(), str(PROJECT / 'benchmarks/run_qwen_bf16.py').encode()}
    if len(args) < 3 or args[-3] not in launchers or args[-2:] != [b'queue', b'']:
        raise RuntimeError(f'Refusing to signal unrelated PID {pid}')
    os.kill(pid, signal.SIGTERM)


def rebalance_active():
    if GPU['container'] or GPU['physical_devices'] != ','.join(map(str, GPUS)):
        raise RuntimeError('Rebalancing requires the authorized host GPU scope')
    if DISPATCH.exists():
        raise RuntimeError('The dynamic queue is already in use')
    state = read(OUT / 'status.json')
    if state['stage'] != 'evaluating':
        raise RuntimeError('Only an active priority evaluation can be rebalanced')
    workers = {}
    for gpu, pid in state['worker_pids'].items():
        command = pathlib.Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
        if command[-5:] != [str(SCRIPT).encode(), b'worker', b'--gpu', gpu.encode(), b'']:
            raise RuntimeError(f'Refusing to signal unrelated worker {pid}')
        workers[int(gpu)] = pid
    plans = {gpu: read(OUT / f'gpu-{gpu}' / 'plan.json') for gpu in GPUS}
    dispatch = prepare_dispatch(plans)
    for pid in workers.values():
        os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 150
    while any(pathlib.Path(f'/proc/{pid}').exists() for pid in workers.values()):
        if time.monotonic() >= deadline:
            raise RuntimeError('A prior GPU worker has not released its pending tasks')
        time.sleep(.5)
    save(DISPATCH, dispatch)
    print('BF16_PRIORITY_DYNAMIC_DISPATCH', dispatch, flush=True)


def acquire(lock):
    deadline = time.monotonic() + 180
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise RuntimeError(f'Timed out waiting for {lock.name}')
            time.sleep(.5)


def launch(gpu):
    env = dict(os.environ, CAUSALITY_GPU_DEVICES=str(gpu), OPENBLAS_NUM_THREADS='1')
    return bf16.runner.spawn([sys.executable, '-u', str(SCRIPT), 'worker', '--gpu', str(gpu)],
                             OUT / f'gpu-{gpu}' / 'worker.log', env)


def run_workers(plans):
    active = {}
    attempts = collections.Counter()
    exhausted = set()

    def start(gpu):
        attempts[gpu] += 1
        active[gpu] = launch(gpu)

    for gpu, jobs in plans.items():
        if jobs:
            start(gpu)
    last_report = 0
    try:
        while active:
            for gpu, job in list(active.items()):
                code = job.poll()
                if code is None:
                    continue
                active.pop(gpu)
                if code:
                    if attempts[gpu] < 3:
                        start(gpu)
                    else:
                        exhausted.add(gpu)
                        print('BF16_PRIORITY_WORKER_EXHAUSTED', gpu, code, flush=True)
            if time.monotonic() - last_report > 30:
                update('evaluating', worker_pids={gpu:job.pid for gpu,job in active.items()})
                last_report = time.monotonic()
            time.sleep(1)
    finally:
        for job in active.values():
            job.terminate()
        for job in active.values():
            job.wait(timeout=45)
    return exhausted


def finish(features):
    expected = {key(feature) for feature, _ in features}
    for level in LEVELS:
        counts = collections.Counter()
        seen = set()
        for path in (TARGET / level).glob('*/[0-9][0-9][0-9].json'):
            row = read(path)
            identity = key(row)
            if identity in seen or identity != (int(path.parent.name), int(path.stem)):
                raise RuntimeError('Mismatched stored AndroidControl step')
            seen.add(identity)
            counts.update({k: int(v) for k, v in row['score'].items() if isinstance(v, bool)})
            counts['observed_thinking'] += int(bool(row['reply']['thinking']['observed_chars']))
            counts['tree_attached'] += int(row['tree_nodes'] > 0)
        if seen != expected:
            raise RuntimeError(f'Incomplete {level} results: {len(seen)}/{len(expected)}')
        save(TARGET / f'{level}-0.json', bf16.runner.make_summary(counts, len(seen)))
    save(TARGET.parent / 'state.json', {'stage': 'completed', 'physical_gpus': list(GPUS),
                                        'priority_run': str(OUT / 'status.json')})
    bf16.report()


def resume_matrix():
    env = dict(os.environ, CAUSALITY_GPU_DEVICES='6,7')
    env.pop('CAUSALITY_GPU_SCOPE', None)
    with (bf16.OUT / 'priority-resume.log').open('ab') as log:
        process = subprocess.Popen([sys.executable, '-u', str(bf16.SCRIPT), 'queue'], cwd=ROOT, env=env,
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True)
    return process.pid


def run_queue():
    if GPU['container'] or GPU['physical_devices'] != ','.join(map(str, GPUS)):
        raise RuntimeError('The priority evaluation requires explicit authorization for physical GPUs 0–7')
    OUT.mkdir(parents=True, exist_ok=True)
    SOCKETS.mkdir(exist_ok=True)
    with (OUT / 'queue.lock').open('a') as exclusive:
        fcntl.flock(exclusive, fcntl.LOCK_EX | fcntl.LOCK_NB)
        features, _, _ = bf16.inputs()
        if devices_busy(range(6)):
            raise RuntimeError('An unrelated GPU process is using a card assigned to the priority run')
        resume = False
        rendered = False
        try:
            update('pausing_matrix')
            pause_active()
            resume = True
            with contextlib.ExitStack() as stack:
                acquire(stack.enter_context((bf16.OUT / 'queue.lock').open('a')))
                acquire(stack.enter_context(bf16.LOCK_PATH.open('a')))
                # The existing engines release their ports during the checkpointed handoff.
                for gpu in GPUS:
                    with socket.socket() as probe:
                        if probe.connect_ex(('127.0.0.1',18750+gpu)) == 0:
                            raise RuntimeError(f'Inference port already in use for physical GPU {gpu}')
                bf16.prepare_weights()
                plans = plan_jobs(features)
                save(DISPATCH, prepare_dispatch(plans))
                update('starting', scheduled={gpu:len(jobs) for gpu,jobs in plans.items()})
                exhausted = run_workers(plans)
                # Retry only missing keys, including any keys owned by a failed worker.
                if current_counts() != {level:STEPS for level in LEVELS}:
                    available = tuple(gpu for gpu in GPUS if gpu not in exhausted)
                    if not available:
                        raise RuntimeError('No healthy GPU workers remain')
                    plans = plan_jobs(features, available)
                    save(DISPATCH, prepare_dispatch(plans))
                    run_workers(plans)
                finish(features)
                update('rendering')
                subprocess.run([sys.executable, str(SCRIPT.with_name('plot_bf16_control_absolute.py'))],
                               cwd=PROJECT, check=True)
                rendered = True
        except Exception as error:
            update('failed', error=str(error))
            raise
        finally:
            if resume:
                pid = resume_matrix()
                update('completed' if rendered else 'matrix_resumed_after_error', resumed_matrix_pid=pid)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('queue', 'worker', 'serve', 'rebalance'))
    parser.add_argument('--model', choices=(NAME,))
    parser.add_argument('--gpu', type=int, choices=GPUS)
    parser.add_argument('--lane', type=int, choices=GPUS)
    parser.add_argument('--port', type=int)
    parser.add_argument('--uuid')
    parser.add_argument('--context-history', action='store_true')
    parser.add_argument('--authorize-benchmark-host-cuda', action='store_true')
    args = parser.parse_args()
    if args.command == 'queue':
        def interrupted(*_):
            raise SystemExit(130)
        signal.signal(signal.SIGTERM, interrupted)
        run_queue()
    elif args.command == 'worker':
        signal.signal(signal.SIGTERM, lambda *_: bf16.runner.STOP.set())
        worker(args.gpu)
    elif args.command == 'rebalance':
        rebalance_active()
    else:
        configure_worker(args.gpu)
        if not (args.model and args.lane == args.gpu and args.uuid and args.port
                and args.context_history and args.authorize_benchmark_host_cuda):
            parser.error('Supply the authorized single-screen CUDA adapter settings')
        bf16.serve(MODEL, args.gpu, args.lane, args.port, args.uuid, host_cuda_fanout=True,
                   context_history=True, single_screen_baseline=True)


if __name__ == '__main__':
    main()
