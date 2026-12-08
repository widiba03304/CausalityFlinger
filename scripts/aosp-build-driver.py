#!/usr/bin/env python3
"""Run a build with durable logs and stop before exhausting the workspace disk."""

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
import sys
import time

root = Path(__file__).resolve().parent.parent
source_path = Path(sys.argv[2]).resolve()
artifacts = root / 'artifacts'
artifacts.mkdir(exist_ok=True)
started = datetime.datetime.now(datetime.timezone.utc)
run_id = started.strftime('%Y%m%dT%H%M%SZ')
log_path = artifacts / f'aosp-build-{run_id}.log'
status_path = artifacts / 'aosp-build-status.json'
latest = artifacts / 'aosp-build-latest.log'
if latest.is_symlink() or latest.exists():
    latest.unlink()
latest.symlink_to(log_path.name)


def status(state, **extra):
    data = dict(state=state, started_at=started.isoformat(),
                updated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                elapsed_seconds=round((datetime.datetime.now(datetime.timezone.utc)-started).total_seconds()),
                log=str(log_path), arguments=sys.argv[1:],
                builder_image=os.environ.get('AOSP_BUILDER_IMAGE_ID'),
                jobs=os.environ.get('AOSP_JOBS', '16'),
                free_bytes=shutil.disk_usage(root).free, **extra)
    data['output_free_bytes'] = shutil.disk_usage(root / 'aosp-out').free
    data['source_free_bytes'] = shutil.disk_usage(source_path).free
    data['source_path'] = str(source_path)
    temporary = status_path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, indent=2)+'\n')
    temporary.replace(status_path)


with log_path.open('w', buffering=1) as log:
    process = subprocess.Popen(['bash', str(root/'scripts/build-aosp.sh'), *sys.argv[1:]],
                               cwd=root, stdout=log, stderr=subprocess.STDOUT,
                               start_new_session=True)
    status('running', pid=process.pid)
    try:
        while process.poll() is None:
            if min(shutil.disk_usage(root).free,
                   shutil.disk_usage(source_path).free,
                   shutil.disk_usage(root / 'aosp-out').free) < 50 * 1024**3:
                os.killpg(process.pid, signal.SIGINT)
                try:
                    process.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                status('stopped_low_disk_space', returncode=process.returncode)
                raise SystemExit(1)
            status('running', pid=process.pid)
            time.sleep(10)
    except BaseException:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait()
        raise
    status('complete' if process.returncode == 0 else 'failed', returncode=process.returncode)
    raise SystemExit(process.returncode)
