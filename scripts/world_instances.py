"""Independent CPU-rendered AndroidWorld containers with private emulator state."""
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import json,os,pathlib,subprocess
ROOT=pathlib.Path(__file__).resolve().parents[1]
def slots():return json.loads((ROOT/'config/androidworld-parallel.json').read_text())['instances']
def instance(value=None):
    raw=os.environ.get('CAUSALITY_WORLD_SLOT','0') if value is None else str(value)
    if raw not in {str(s['id']) for s in slots()}:raise ValueError('Unknown AndroidWorld instance')
    return next(s for s in slots() if str(s['id'])==raw)
def inspect(slot):
    data=json.loads(subprocess.check_output(['docker','inspect',slot['container']],text=True))[0]
    if data['Config'].get('Labels',{}).get('causalityflinger.role')!='gui-benchmarks':raise RuntimeError('Unrelated container')
    if slot['id'] and data['Config'].get('Labels',{}).get('causalityflinger.world_slot')!=str(slot['id']):raise RuntimeError('Wrong instance label')
    if data['HostConfig'].get('DeviceRequests') or any('nvidia' in d['PathInContainer'] for d in data['HostConfig'].get('Devices',[])):raise RuntimeError('Emulators must not expose NVIDIA GPUs')
    environment=dict(v.split('=',1) for v in data['Config']['Env'] if '=' in v)
    if environment.get('ANDROID_AVD_HOME')!=slot['avd_home']:raise RuntimeError('Wrong AVD directory')
    return data
