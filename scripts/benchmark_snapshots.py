"""Preserve official app snapshots outside Android's unregistered-package cleanup path."""
try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import hashlib,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
ARCHIVE=ROOT/'benchmarks/runtime/app-snapshots.tar'
MANIFEST=ARCHIVE.with_suffix('.json')
ADB=['adb','-s','emulator-5554']
REMOTE='/data/data/android_world'

def packages(run_inside):
    code='import json; from android_world.env.setup_device import setup; print(json.dumps(sorted({a.package_name() for a in setup._APPS})))'
    return json.loads(run_inside(['python','-c',code],capture_output=True,text=True).stdout)

def existing(run_inside):
    result=run_inside(ADB+['shell','ls',REMOTE+'/snapshots'],capture_output=True,text=True,check=False)
    return set(result.stdout.split()) if result.returncode==0 else set()

def save_snapshots(run_inside):
    required=packages(run_inside);found=existing(run_inside)
    missing=set(required)-found
    if missing:raise RuntimeError('Cannot cache incomplete official app snapshots: '+str(sorted(missing)))
    temp=ARCHIVE.with_suffix('.part')
    with temp.open('wb') as stream:run_inside(ADB+['exec-out','tar','-C',REMOTE,'-cf','-','snapshots'],stdout=stream)
    temp.replace(ARCHIVE)
    with ARCHIVE.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else _digest(stream)
    report={'status':'saved','packages':required,'bytes':ARCHIVE.stat().st_size,'sha256':digest,'remote_path':REMOTE+'/snapshots'}
    MANIFEST.write_text(json.dumps(report,indent=2)+'\n')
    target=ROOT/'artifacts/gui-benchmarks/androidworld/snapshot-cache.json';target.write_text(json.dumps(report,indent=2)+'\n')
    print('Cached',len(required),'official app snapshots outside emulator userdata.')

def _digest(stream):
    digest=hashlib.sha256()
    for block in iter(lambda:stream.read(4*1024*1024),b''):digest.update(block)
    return digest.hexdigest()

def restore_snapshots(run_inside):
    if not ARCHIVE.exists() or not MANIFEST.exists():return
    info=json.loads(MANIFEST.read_text())
    run_inside(ADB+['root'],capture_output=True,text=True);run_inside(ADB+['wait-for-device'],capture_output=True,text=True)
    if set(info['packages'])<=existing(run_inside):return
    with ARCHIVE.open('rb') as stream:
        if _digest(stream)!=info['sha256']:raise RuntimeError('App snapshot cache checksum mismatch')
    run_inside(ADB+['shell','mkdir','-p',REMOTE])
    with ARCHIVE.open('rb') as stream:run_inside(ADB+['shell','tar','-C',REMOTE,'-xf','-'],stdin=stream)
    if not set(info['packages'])<=existing(run_inside):raise RuntimeError('Official app snapshot restore incomplete')
    print('Restored',len(info['packages']),'official app snapshots after emulator restart.')
