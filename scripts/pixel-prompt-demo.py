#!/usr/bin/env python3
"""Raw real-device recording: double-power prompt -> chosen live backend -> bounded Bridge clicks."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,importlib.util,json,pathlib,re,shlex,subprocess,time,uuid
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('installer',ROOT/'scripts/flash-android16-gsi.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--on-device',action='store_true');parser.add_argument('--litert',action='store_true');parser.add_argument('--optimized',action='store_true',help='Record the optimized LiteRT path in a separate artifact directory');parser.add_argument('--resident',action='store_true',help='Record the startup-preloaded resident LiteRT model separately');parser.add_argument('--goal');parser.add_argument('--opencl',action='store_true');parser.add_argument('--expected',default='2 minutes');parser.add_argument('--min-actions',type=int,default=3);parser.add_argument('--timeout-value',type=int,default=120000);parser.add_argument('--expected-battery-percent',type=int,choices=[0,1]);parser.add_argument('--output-dir',type=pathlib.Path);parser.add_argument('--video-name',help='Basename for the copy delivered to the USB host Downloads');parser.add_argument('--verify-setting',action='append',default=[],help='Independently check namespace:key=value and restore its original value')
parser.add_argument('--expected-title',help='Verify the Settings page title and model completion')
options=parser.parse_args()
if options.video_name and (pathlib.Path(options.video_name).name!=options.video_name or not options.video_name.endswith('.mp4')):parser.error('--video-name must be an .mp4 basename')
if options.resident:options.optimized=True
if options.optimized:options.litert=True
if options.litert:options.on_device=True
goal=options.goal or ('디스플레이 설정을 열고 화면 꺼짐 시간을 2분으로 바꿔줘.' if options.on_device else '설정에서 화면 꺼짐 시간을 2분으로 바꿔줘.')
if options.opencl and not options.on_device:parser.error('--opencl requires --on-device')
h=m.USBHost();out=ROOT/(options.output_dir or ('artifacts/litert-resident-model/prompt-demo' if options.resident else 'artifacts/litert-optimization/prompt-demo' if options.optimized else 'artifacts/litert-gemma4/prompt-demo' if options.litert else 'artifacts/opencl-llama/prompt-demo' if options.opencl else 'artifacts/local-llama/prompt-demo' if options.on_device else 'artifacts/pixel-prompt-demo'));out.mkdir(parents=True,exist_ok=True)
filename='Pixel8Pro-Gemma4-resident-demo.mp4' if options.resident else 'Pixel8Pro-Gemma4-optimized-demo.mp4' if options.optimized else 'Pixel8Pro-Gemma4-demo.mp4' if options.litert else 'Pixel8Pro-OpenCL-demo.mp4' if options.opencl else 'Pixel8Pro-on-device-demo.mp4' if options.on_device else 'Pixel8Pro-prompt-demo.mp4' 
if options.video_name:filename=options.video_name
def adb(*args,**kw):return h.adb(*args,**kw)[0]
if h.prop('ro.product.vendor.device')!='husky':raise RuntimeError('Physical Pixel required')
if options.on_device:
 import xml.etree.ElementTree as ET
 preferences=ET.fromstring(adb('shell','cat','/data/user/0/com.causalityflinger.agent/shared_prefs/agent_settings.xml'))
 if not any(node.attrib.get('name')=='backend' and node.text==('litert_lm' if options.litert else 'llama_cpp') for node in preferences):raise RuntimeError('Select the expected local backend before the demo')
setting_checks=[]
for spec in options.verify_setting:
 match=re.fullmatch(r'(system|secure|global):([A-Za-z0-9_]{1,128})=(.{1,128})',spec)
 if not match:parser.error('--verify-setting must be namespace:key=value')
 namespace,key,value=match.groups()
 if any(x['namespace']==namespace and x['key']==key for x in setting_checks):parser.error('Duplicate setting check')
 prior=adb('shell','settings','get',namespace,key).strip()
 if prior==value:raise RuntimeError('Verified setting goal already satisfied: '+key)
 setting_checks.append(dict(namespace=namespace,key=key,expected=value,original=prior))
original=adb('shell','settings','get','system','screen_off_timeout').strip()
if options.timeout_value>=0 and original==str(options.timeout_value):raise RuntimeError('Demo goal already satisfied')
original_battery=adb('shell','settings','get','system','status_bar_show_battery_percent').strip() if options.expected_battery_percent is not None else None
if original_battery is not None and (0 if original_battery=='null' else int(original_battery))==options.expected_battery_percent:raise RuntimeError('Battery percentage goal already satisfied')
services=adb('shell','settings','get','secure','enabled_accessibility_services').strip()
others=[] if services in ('','null') else [s for s in services.split(':') if not s.startswith('com.causalityflinger.bridge/')]
if others:adb('shell','settings','put','secure','enabled_accessibility_services',':'.join(others))
else:adb('shell','settings','delete','secure','enabled_accessibility_services')
time.sleep(.4)
adb('shell','settings','put','secure','enabled_accessibility_services',':'.join(others+['com.causalityflinger.bridge/.BridgeAccessibilityService']))
adb('shell','settings','put','secure','accessibility_enabled','1')
adb('shell','input','keyevent','KEYCODE_WAKEUP');adb('shell','wm','dismiss-keyguard')
adb('shell','am','force-stop','com.causalityflinger.agent');adb('shell','am','start','-S','-W','-a','android.settings.SETTINGS')
adb('shell','rm','-f','/data/user/0/com.causalityflinger.agent/files/power-prompt/result.json')
token=uuid.uuid4().hex;remote='/data/local/tmp/prompt-demo-'+token+'.mp4';pidfile=remote+'.pid'
script='echo $$ > '+shlex.quote(pidfile)+'; exec screenrecord --size 720x1600 --bit-rate 6000000 --time-limit 260 '+shlex.quote(remote)
command=shlex.join(['timeout','270',m.TOOLS+'/adb','-s',h.serial,'shell',script]);passed=False;receipt={};observed_battery=None
with (out/'screenrecord.log').open('wb') as log:
 recorder=subprocess.Popen(['ssh','-o','BatchMode=yes',h.alias,command],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
try:
 time.sleep(1.2)
 expected_ui=['-e','expected_title',options.expected_title] if options.expected_title is not None else ['-e','expected',options.expected]
 result=adb('shell',shlex.join(['am','instrument','-w','-e','proxy_port','0' if options.on_device else '18888','-e','goal',goal,*expected_ui,'-e','min_actions',str(options.min_actions),'-e','expected_timeout',str(options.timeout_value),'com.causalityflinger.agent.tests/com.causalityflinger.agent.PromptDemo']),timeout=280)
 (out/'instrumentation.log').write_text(result);print(result,flush=True)
 passed='status=passed' in result
 if passed:
  receipt=json.loads(adb('shell','cat','/data/user/0/com.causalityflinger.agent/files/power-prompt/result.json'))
  if options.on_device and receipt.get('backend')!=('litert_lm' if options.litert else 'llama_cpp'):
   passed=False;raise RuntimeError('Expected local-only execution')
  if options.litert:
   for step in receipt.get('steps',[]):
    usage=step.get('inference',{})
    if usage.get('configured_backend')!='GPU' or not usage.get('runtime',{}).get('gpu_device_open'):
     passed=False;raise RuntimeError('LiteRT GPU evidence missing')
  if options.opencl:
   for step in receipt.get('steps',[]):
    runtime=step.get('inference',{}).get('runtime',{})
    if runtime.get('gpu_matmul_calls_this_inference',0)<=0 or runtime.get('compute',{}).get('engine')!='OpenCL':
     passed=False;raise RuntimeError('GPU execution evidence missing')
 else:
  # Private preference contains execution metadata, never the credential vault.
  import xml.etree.ElementTree as ET
  preferences=ET.fromstring(adb('shell','cat','/data/user/0/com.causalityflinger.agent/shared_prefs/prompt_runtime.xml',check=False))
  values={node.attrib.get('name'):node.text for node in preferences};receipt=json.loads(values.get('last_result','{}'))
  if 'no_fresh_runtime_receipt=true' in result:receipt={'state':'UNKNOWN','reason':'no fresh runtime receipt; prior preference excluded'}
 observed_battery=None
 if options.expected_battery_percent is not None:
  observed_battery=adb('shell','settings','get','system','status_bar_show_battery_percent').strip()
  battery_verified=(0 if observed_battery=='null' else int(observed_battery))==options.expected_battery_percent
  receipt['test_expected_battery_percent']=options.expected_battery_percent;receipt['test_observed_battery_percent']=observed_battery;receipt['test_battery_percent_verified']=battery_verified
  if not battery_verified:passed=False;receipt['test_goal_verified']=False
 for item in setting_checks:
  item['observed']=adb('shell','settings','get',item['namespace'],item['key']).strip()
  item['verified']=item['observed']==item['expected']
  if not item['verified']:passed=False;receipt['test_goal_verified']=False
 if setting_checks:receipt['test_extra_settings_verified']=all(item.get('verified',False) for item in setting_checks)
 time.sleep(2)
finally:
 pid=adb('shell','cat',pidfile,check=False).strip()
 if pid.isdecimal():
  cmdline=adb('shell','cat','/proc/'+pid+'/cmdline',check=False)
  if 'screenrecord' in cmdline and token in cmdline:adb('shell','kill','-2',pid,check=False)
 try:recorder.wait(timeout=15)
 except subprocess.TimeoutExpired:recorder.terminate();recorder.wait(timeout=5)
 pc='/home/minjaekim/CausalityFlinger-device/prompt-demo-'+token+'.mp4'
 adb('pull',remote,pc,timeout=90)
 subprocess.run(['rsync','-a','--protect-args','-e','ssh -o BatchMode=yes',h.alias+':'+pc,str(out/'raw.mp4')],check=True)
 adb('shell','rm','-f',remote,pidfile)
 adb('shell','settings','put','system','screen_off_timeout',original)
 if original_battery is not None:
  if original_battery=='null':adb('shell','settings','delete','system','status_bar_show_battery_percent')
  else:adb('shell','settings','put','system','status_bar_show_battery_percent',original_battery)
 for item in setting_checks:
  if item['original']=='null':adb('shell','settings','delete',item['namespace'],item['key'])
  else:adb('shell','settings','put',item['namespace'],item['key'],item['original'])
  item['restored']=adb('shell','settings','get',item['namespace'],item['key']).strip()
 if passed:
  h.remote(['mkdir','-p','/home/minjaekim/Downloads']);h.remote(['cp',pc,'/home/minjaekim/Downloads/'+filename])
 report=dict(status='passed' if passed else 'failed',device=h.serial,model=receipt.get('model'),cloud_model_used=receipt.get('backend')=='openrouter',backend=receipt.get('backend'),
             goal=goal,receipt=receipt,original_timeout=original,
             restored_timeout=adb('shell','settings','get','system','screen_off_timeout').strip(),
             raw_video='raw.mp4',delivered_file='/home/minjaekim/Downloads/'+filename if passed else None)
 if original_battery is not None:report.update(original_battery_percent=original_battery,observed_battery_percent=observed_battery,restored_battery_percent=adb('shell','settings','get','system','status_bar_show_battery_percent').strip())
 if setting_checks:report['setting_checks']=setting_checks
 (out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print('PASS' if passed else 'FAILED',flush=True)
if not passed:raise SystemExit(1)
