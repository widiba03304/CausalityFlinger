#!/usr/bin/env python3
"""Fetch locked official Android runtime artifacts, preserving the download cache."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import hashlib, json, pathlib, shutil, urllib.request, zipfile
ROOT = pathlib.Path(__file__).resolve().parents[1]

def main():
    lock = json.loads((ROOT / 'config/litert-lm.json').read_text())
    cache = ROOT / 'system_app/deps/litertlm'
    stage = ROOT / 'system_app/build/litertlm'
    cache.mkdir(parents=True, exist_ok=True)
    stage.mkdir(parents=True, exist_ok=True)
    for item in lock['dependencies'] + lock.get('build_tools', []):
        target = cache / item['file']
        if not target.exists():
            part = target.with_suffix(target.suffix + '.part')
            urllib.request.urlretrieve(item['url'], part)
            part.replace(target)
        if hashlib.sha256(target.read_bytes()).hexdigest() != item['sha256']:
            raise RuntimeError('Dependency hash mismatch: ' + target.name)
        if target.suffix == '.aar':
            with zipfile.ZipFile(target) as archive:
                for name in ['classes.jar', 'LICENSE', 'THIRD_PARTY_NOTICE.txt',
                             'jni/arm64-v8a/liblitertlm_jni.so', 'jni/x86_64/liblitertlm_jni.so']:
                    destination = stage / name
                    data = archive.read(name)
                    if not destination.exists() or destination.read_bytes() != data:
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_bytes(data)
        elif item not in lock.get('build_tools', []):
            destination = stage / target.name
            if not destination.exists() or destination.read_bytes() != target.read_bytes():
                shutil.copy2(target, destination)
    print('LiteRT-LM ' + lock['runtime_version'] + ': locked artifacts verified.')

if __name__ == '__main__':
    main()
