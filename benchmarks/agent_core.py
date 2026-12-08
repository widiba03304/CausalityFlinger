"""Call the Android app's pure Java policy from the benchmark."""

import atexit
import fcntl
import functools
import hashlib
import json
import pathlib
import subprocess
import tempfile
import threading

from gpu_policy import apply_gpu_policy

apply_gpu_policy()

ROOT = pathlib.Path(__file__).resolve().parents[1]
VERSION = 'androidworld-v1'
_lock = threading.Lock()
_worker = None
_stubs = {
    'android/annotation/SystemApi.java': 'package android.annotation; public @interface SystemApi { Client client(); enum Client { MODULE_LIBRARIES } }',
    'android/compat/annotation/UnsupportedAppUsage.java': 'package android.compat.annotation; public @interface UnsupportedAppUsage {}',
    **{f'libcore/util/{name}.java': f'package libcore.util; @java.lang.annotation.Target({{java.lang.annotation.ElementType.TYPE_USE, java.lang.annotation.ElementType.PARAMETER, java.lang.annotation.ElementType.FIELD}}) public @interface {name} {{}}' for name in ('NonNull', 'Nullable')},
}


def _classes():
    main = ROOT / 'benchmarks/java/com/causalityflinger/agent/core/AgentCoreMain.java'
    core = ROOT / 'system_app/src/com/causalityflinger/agent/core/AgentCore.java'
    json_lib = ROOT / 'aosp/android-15.0.0_r1/libcore/json/src/main/java/org/json'
    sources = [main, core, *sorted(json_lib.glob('*.java'))]
    digest = hashlib.sha256(b''.join(path.read_bytes() for path in sources) + json.dumps(_stubs).encode()).hexdigest()
    cache = pathlib.Path(tempfile.gettempdir()) / f'causality-agent-core-{digest[:20]}'
    cache.mkdir(exist_ok=True)
    with (cache / 'build.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ready = cache / 'ready'
        if not ready.exists():
            if not (json_lib / 'JSONObject.java').is_file():
                raise RuntimeError('AOSP JSON sources are required for the shared agent core')
            for name, content in _stubs.items():
                stub = cache / name
                stub.parent.mkdir(parents=True, exist_ok=True)
                stub.write_text(content, encoding='utf-8')
                sources.append(stub)
            subprocess.run(['javac', '-encoding', 'UTF-8', '-d', str(cache), *map(str, sources)], check=True)
            ready.touch()
    return cache


def _close():
    if _worker is not None and _worker.poll() is None:
        _worker.terminate()


atexit.register(_close)


def call(operation, **fields):
    global _worker
    with _lock:
        if _worker is None or _worker.poll() is not None:
            _worker = subprocess.Popen(['java', '-cp', str(_classes()),
                                        'com.causalityflinger.agent.core.AgentCoreMain'],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8')
        _worker.stdin.write(json.dumps({'operation': operation, **fields}, ensure_ascii=False) + '\n')
        _worker.stdin.flush()
        response = json.loads(_worker.stdout.readline())
    if 'error' in response:
        raise ValueError(response['error'])
    return response['result']


def compile_request(request, tokenize=None):
    feedback = {key: value for key, value in request.get('feedback', {}).items()
                if key not in ('agent_core', 'current_completion_rule', 'agent_profile')}
    core_request = {key: request[key] for key in ('goal', 'observation', 'apps', 'history', 'capabilities') if key in request}
    core_request['profile'] = request.get('profile', request.get('feedback', {}).get('agent_profile','androidworld'))
    core_request['feedback'] = feedback
    core_request['answer_terminal'] = request.get('answer_terminal', bool(request.get('feedback', {}).get('current_completion_rule')))
    if request.get('image'):
        core_request['image'] = {key: request['image'][key] for key in ('width', 'height', 'original_width', 'original_height')}
    for trim in range(256):
        compiled = call('compile', request=core_request, trim=trim)
        if tokenize is None or len(tokenize(compiled['system'] + '\n' + compiled['user'])) <= 3500:
            return compiled
    raise ValueError('Instruction exceeds the fixed prompt budget')


def decide(raw, compiled):
    return call('decide', raw=raw, compiled=compiled)


def screen_changed(before, after):
    return call('screen_changed', before=before, after=after)


@functools.lru_cache(maxsize=64)
def screen_label(age):
    return call('screen_label', age=age)


def sample_screen(image):
    width, height = image.size
    pixels = image.load()
    top, bottom = height * 8 // 100, height * 92 // 100
    samples = []
    for y in range(24):
        for x in range(24):
            r, g, b = pixels[(2*x + 1)*width // 48, top + (2*y + 1)*(bottom - top) // 48]
            samples.append((77*r + 150*g + 29*b) // 256)
    return samples
