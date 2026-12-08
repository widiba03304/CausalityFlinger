#!/usr/bin/env python3
"""Check the power double-press UI, optionally submitting one live request through the prompt."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,datetime,fcntl,hashlib,json,shlex,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'artifacts/power-prompt'
ADB=['docker','exec','causality-aosp-trace','adb','-s','emulator-5556']
def adb(*args,check=True):return subprocess.run([*ADB,*args],capture_output=True,check=check,timeout=35).stdout

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--live',action='store_true',help='One live inference using the existing encrypted key');args=parser.parse_args()
 OUT.mkdir(parents=True,exist_ok=True);lock=(ROOT/'aosp-runtime/.automation-bridge-test.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 adb('root');adb('wait-for-device');adb('shell','input','keyevent','224');adb('shell','wm','dismiss-keyguard')
 policy=adb('shell','settings','get','secure','emergency_gesture_enabled').decode().strip()
 assert adb('shell','cmd','overlay','lookup','com.android.systemui','com.android.systemui:string/config_cameraGesturePackage').decode().strip()=='com.causalityflinger.agent.powerentry'
 token=str(time.time_ns());remote='/data/local/tmp/power-prompt-'+token+'.mp4';pidfile=remote+'.pid';recorder=None
 previous=adb('shell','settings','get','global','animator_duration_scale').decode().strip()
 try:
  adb('shell','settings','put','global','animator_duration_scale','1')
  command='echo $$ > '+shlex.quote(pidfile)+'; exec screenrecord --size 672x1496 --bit-rate 3000000 --time-limit 90 '+shlex.quote(remote)
  recorder=subprocess.Popen([*ADB,'shell','sh','-c',shlex.quote(command)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);time.sleep(.5)
  if args.live:
   with (OUT/'live-instrumentation.log').open('wb') as log:
    result=subprocess.run([*ADB,'shell','am','instrument','-w','com.causalityflinger.agent.tests/com.causalityflinger.agent.PromptDemo'],stdout=log,stderr=subprocess.STDOUT,timeout=110)
   text=(OUT/'live-instrumentation.log').read_text();assert result.returncode==0 and 'status=passed' in text and 'goal_verified=true' in text,text
   adb('pull','/data/user/0/com.causalityflinger.agent/files/power-prompt','/workspaces/CausalityFlinger/artifacts/power-prompt/')
  else:
   adb('shell','am','start','-S','-W','-a','android.settings.SETTINGS');time.sleep(.4)
   original=next(line.strip() for line in adb('shell','dumpsys','activity','activities').decode().splitlines() if 'topResumedActivity=' in line)
   adb('shell','input','keyevent','26','26')
   deadline=time.monotonic()+10
   while time.monotonic()<deadline:
    windows=adb('shell','dumpsys','window').decode()
    if any('mCurrentFocus=' in line and 'CausalityAgentPromptModal' in line for line in windows.splitlines()):break
    time.sleep(.15)
   else:raise AssertionError('Prompt modal did not open after power double press')
   time.sleep(.3)
   current=next(line.strip() for line in adb('shell','dumpsys','activity','activities').decode().splitlines() if 'topResumedActivity=' in line)
   assert original==current, 'Prompt replaced the original task'
   deadline=time.monotonic()+10
   while time.monotonic()<deadline:
    screenshot=adb('exec-out','screencap','-p')
    raw=subprocess.check_output(['ffmpeg','-v','error','-i','pipe:0','-vf','scale=160:-1','-f','rawvideo','-pix_fmt','rgb24','pipe:1'],input=screenshot)
    dark=sum(raw[i]<75 and raw[i+1]<85 and raw[i+2]>raw[i]+5 for i in range(0,len(raw),3))
    if dark>1000:break
    time.sleep(.15)
   else:raise AssertionError('Prompt window focused but panel pixels not visible')
   (OUT/'prompt-raw.png').write_bytes(screenshot);time.sleep(.6)
 finally:
  if recorder is not None:
   pid=adb('shell','cat',pidfile,check=False).decode().strip()
   if recorder.poll() is None and pid.isdecimal():adb('shell','kill','-2',pid,check=False)
   recorder.wait(timeout=15);adb('pull',remote,'/workspaces/CausalityFlinger/artifacts/power-prompt/'+('demo.mp4' if args.live else 'open.mp4'));adb('shell','rm','-f',remote,pidfile)
  if previous=='null':adb('shell','settings','delete','global','animator_duration_scale')
  else:adb('shell','settings','put','global','animator_duration_scale',previous)
 assert policy==adb('shell','settings','get','secure','emergency_gesture_enabled').decode().strip()
 video=OUT/('demo.mp4' if args.live else 'open.mp4')
 report={'status':'passed','tested_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'device':'emulator-5556','live':args.live,'emergency_setting_unchanged':True,'apk_sha256':{name:hashlib.sha256((ROOT/'system_app/build/sdk'/name).read_bytes()).hexdigest() for name in ['CausalityAgent.apk','CausalityAgentTests.apk','CausalityAgentPowerShortcut.apk','CausalityAgentPowerEntry.apk']},'video_sha256':hashlib.sha256(video.read_bytes()).hexdigest()}
 if args.live:report['runtime_result']=json.loads((OUT/'power-prompt/result.json').read_text())
 report['presentation']='focusable application-overlay modal; original task preserved'
 report['build_apk_sha256']=report.pop('apk_sha256');report['installed_apk_sha256']={}
 for name,pkg in [('CausalityAgent.apk','com.causalityflinger.agent'),('CausalityAgentTests.apk','com.causalityflinger.agent.tests'),('CausalityAgentPowerShortcut.apk','com.causalityflinger.agent.power'),('CausalityAgentPowerEntry.apk','com.causalityflinger.agent.powerentry')]:
  path=adb('shell','pm','path',pkg).decode().strip().removeprefix('package:')
  report['installed_apk_sha256'][name]=adb('shell','sha256sum',path).decode().split()[0]
 (OUT/('live-validation.json' if args.live else 'open-validation.json')).write_text(json.dumps(report,indent=2)+'\n')
 print('PASS: real power double press opens prompt'+(' and live submitted request performs one revalidated element action.' if args.live else '.'))
if __name__=='__main__':main()
