#!/usr/bin/env python3
"""Sync the pinned AOSP checkout, retaining at least 120 GiB free disk space."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import datetime
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

root = Path(__file__).resolve().parent.parent
source = root / 'aosp/android-15.0.0_r1'
artifacts = root / 'artifacts'
artifacts.mkdir(exist_ok=True)
minimum_free = 120 * 1024**3
status_file = artifacts / 'aosp-sync-status.json'


def status(state, **extra):
    data = dict(state=state, source=str(source), tag='android-15.0.0_r1',
                updated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                free_bytes=shutil.disk_usage(source).free, **extra)
    temporary = status_file.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    temporary.replace(status_file)


if not (source / '.repo/manifest.xml').exists():
    raise SystemExit('Initialize the android-15.0.0_r1 checkout with repo init first.')
if shutil.disk_usage(source).free < minimum_free:
    status('insufficient_disk_space')
    raise SystemExit('At least 120 GiB must remain free.')

with (artifacts / 'aosp-sync.log').open('a') as log:
    process = subprocess.Popen(
        [str(root / '.tools/repo'), 'sync', '-c', '--no-tags',
         '--no-clone-bundle', '-j8'],
        cwd=source, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    status('running', controller_pid=os.getpid(), sync_pid=process.pid)
    while process.poll() is None:
        if shutil.disk_usage(source).free < minimum_free:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            status('stopped_low_disk_space', returncode=process.returncode)
            raise SystemExit(1)
        status('running', controller_pid=os.getpid(), sync_pid=process.pid)
        time.sleep(15)
    status('complete' if process.returncode == 0 else 'failed',
           returncode=process.returncode)
    raise SystemExit(process.returncode)
