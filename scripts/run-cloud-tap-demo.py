#!/usr/bin/env python3
"""Run the explicit one-tap live vision demo under Agent UID; credentials use private stdin transfer."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,fcntl,hashlib,json,os,re,shlex,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ADB=['docker','exec','-i','causality-aosp-trace','adb','-s','emulator-5556']
OUT=ROOT/'artifacts/llm-tap-demo'
PRIVATE='/data/user/0/com.causalityflinger.agent'

def adb(*args,input=None,check=True):
    return subprocess.run([*ADB,*args],input=input,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=check,timeout=30).stdout

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--key-stdin',action='store_true',help='Read credential privately from stdin; never pass it as an argument')
    parser.add_argument('--model',default='openai/gpt-4.1-mini')
    parser.add_argument('--elements',action='store_true',help='Use Bridge AccessibilityService and two element-ID actions in unmodified Settings')
    args=parser.parse_args()
    global OUT
    if args.elements:OUT=ROOT/'artifacts/accessibility-agent'
    private_demo=PRIVATE+('/files/accessibility-demo' if args.elements else '/files/llm-demo')
    if not re.fullmatch(r'[A-Za-z0-9._:/-]{1,256}',args.model):raise SystemExit('Invalid model ID')
    OUT.mkdir(parents=True,exist_ok=True)
    lock=(ROOT/'aosp-runtime/.automation-bridge-test.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for name in ['CausalityAgent.apk','CausalityAgentTests.apk']:
        adb('install','--no-incremental','-r','/workspaces/CausalityFlinger/system_app/build/sdk/'+name)
    if args.elements:
        adb('install','--no-incremental','-r','/workspaces/CausalityFlinger/automation_bridge/build/sdk/CausalityAutomationBridge.apk')
        subprocess.run(['python3','scripts/enable-bridge-accessibility.py'],cwd=ROOT,check=True)
        adb('shell','am','start','-S','-W','-a','android.settings.SETTINGS')
    else:adb('install','--no-incremental','-r','/workspaces/CausalityFlinger/trace_probe/build/probe.apk')
    adb('root');adb('wait-for-device');adb('shell','input','keyevent','224');adb('shell','wm','dismiss-keyguard')
    packages=adb('shell','pm','list','packages','-U','com.causalityflinger.agent').decode()
    match=re.search(r'^package:com\.causalityflinger\.agent uid:(\d+)$',packages,re.M)
    if not match:raise SystemExit('Agent UID unavailable')
    uid=match[1];credential=PRIVATE+'/cache/llm-demo-key';go=PRIVATE+'/cache/llm-demo-go'
    adb('shell','rm','-f',go,private_demo+'/decision.json',private_demo+'/result.json')
    original_scale=adb('shell','settings','get','global','animator_duration_scale').decode().strip()
    recorder=None;runner=None;recording_token=str(time.time_ns());remote='/data/local/tmp/cloud-demo-'+recording_token+'.mp4';pidfile=remote+'.pid'
    try:
        if args.key_stdin:
            original_terminal=None
            if sys.stdin.isatty():
                import termios
                original_terminal=termios.tcgetattr(sys.stdin.fileno());private_terminal=list(original_terminal);private_terminal[3]&=~termios.ECHO
                termios.tcsetattr(sys.stdin.fileno(),termios.TCSANOW,private_terminal)
            try:
                print('Ready for private credential input.',flush=True)
                key=sys.stdin.readline().strip().encode('ascii')
            finally:
                if original_terminal is not None:termios.tcsetattr(sys.stdin.fileno(),termios.TCSANOW,original_terminal)
            if not 12<=len(key)<=512 or any(c<=32 or c>=127 for c in key):raise RuntimeError('Invalid credential')
            adb('shell','umask 077; cat > '+shlex.quote(credential),input=key)
            key=None
            adb('shell','chown',uid+':'+uid,credential)
        adb('shell','settings','put','global','animator_duration_scale','1')
        with (OUT/'instrumentation.log').open('wb') as log:
            runner=subprocess.Popen([*ADB,'shell','am','instrument','-w','-e','model',args.model,
                    'com.causalityflinger.agent.tests/com.causalityflinger.agent.'+('AccessibilityAgentDemo' if args.elements else 'CloudTapDemo')],stdout=log,stderr=subprocess.STDOUT)
            deadline=time.monotonic()+100
            while time.monotonic()<deadline:
                if runner.poll() is not None:raise RuntimeError('Demo stopped before model decision; see instrumentation.log')
                marker=adb('shell','if [ -f '+private_demo+'/decision.json ]; then echo ready; fi').strip()
                if marker==b'ready':break
                time.sleep(.4)
            else:raise RuntimeError('Timed out waiting for model decision')
            decision=json.loads(adb('shell','cat',private_demo+'/decision.json'))
            if args.elements:print('Live model selected CLICK_ELEMENT '+decision['element_id'],flush=True)
            else:print('Live model selected TAP at image (%s, %s).'%(decision['model_x'],decision['model_y']),flush=True)
            command='echo $$ > '+shlex.quote(pidfile)+'; exec screenrecord --size 672x1496 --bit-rate 3000000 --time-limit 30 '+shlex.quote(remote)
            recorder=subprocess.Popen([*ADB,'shell','sh','-c',shlex.quote(command)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            time.sleep(.6)
            if recorder.poll() is not None:raise RuntimeError('Recorder did not start')
            # The app only tests/unlinks this marker in its own cache directory.
            # Do not mutate it after publication: the reader may already delete it.
            adb('shell','touch',go)
            runner.wait(timeout=50)
        text=(OUT/'instrumentation.log').read_text()
        if 'status=passed' not in text or 'goal_verified=true' not in text:raise RuntimeError('Native demo failed; see instrumentation.log')
        report=json.loads(adb('shell','cat',private_demo+'/result.json'))
        if report['status']!='passed' or report['injected_events']!=(4 if args.elements else 2) or not report['goal_verified']:raise RuntimeError('Demo result invalid')
        adb('pull',private_demo,'/workspaces/CausalityFlinger/'+str(OUT.relative_to(ROOT))+'/')
        report['agent_apk_sha256']=hashlib.sha256((ROOT/'system_app/build/sdk/CausalityAgent.apk').read_bytes()).hexdigest()
        (OUT/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
        print('PASS: real Agent UID -> Bridge accessibility -> element-ID actions -> fresh UI verification.' if args.elements else 'PASS: real Agent UID -> Bridge TAP -> native dialog verified.',flush=True)
    finally:
        adb('shell','rm','-f',credential,go)
        if recorder is not None:
            time.sleep(.3)
            if recorder.poll() is None:
                pid=adb('shell','cat',pidfile,check=False).decode().strip()
                if pid.isdecimal():adb('shell','kill','-2',pid,check=False)
            recorder.wait(timeout=15)
            adb('pull',remote,'/workspaces/CausalityFlinger/'+str(OUT.relative_to(ROOT))+'/demo.mp4',check=False)
            adb('shell','rm','-f',remote,pidfile)
        if runner is not None and runner.poll() is None:
            adb('shell','am','force-stop','com.causalityflinger.agent');runner.wait(timeout=10)
        if original_scale=='null':adb('shell','settings','delete','global','animator_duration_scale')
        else:adb('shell','settings','put','global','animator_duration_scale',original_scale)

if __name__=='__main__':
    try:main()
    except Exception as error:
        # Exceptions from subprocess may contain command arguments, never credentials.
        print(type(error).__name__+': '+str(error),file=sys.stderr);sys.exit(1)
