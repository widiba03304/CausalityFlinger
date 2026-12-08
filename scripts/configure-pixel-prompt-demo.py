#!/usr/bin/env python3
"""Development-only: USB TLS tunnel and private emulator-vault credential transfer to Pixel."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import importlib.util,pathlib,subprocess,shlex,re,json,time
root=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('flash',root/'scripts/flash-android16-gsi.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);h=m.USBHost()
out=root/'artifacts/pixel-prompt-demo';out.mkdir(exist_ok=True)
proxy=out/'connect-proxy.py'
proxy.write_text('''import socketserver,socket,selectors
class Handler(socketserver.BaseRequestHandler):
 def handle(self):
  peer=None
  try:
   self.request.settimeout(20);header=b''
   while b'\\r\\n\\r\\n' not in header:
    chunk=self.request.recv(1)
    if not chunk or len(header)>8192:return
    header+=chunk
   if header.split(b'\\r\\n',1)[0]!=b'CONNECT openrouter.ai:443 HTTP/1.1':return
   peer=socket.create_connection(('openrouter.ai',443),20)
   self.request.sendall(b'HTTP/1.1 200 Connection Established\\r\\n\\r\\n')
   with selectors.DefaultSelector() as selection:
    selection.register(self.request,selectors.EVENT_READ,peer);selection.register(peer,selectors.EVENT_READ,self.request)
    while True:
     ready=selection.select(90)
     if not ready:return
     for key,_ in ready:
      data=key.fileobj.recv(65536)
      if not data:return
      key.data.sendall(data)
  except (OSError,ValueError):pass
  finally:
   if peer:peer.close()
class Server(socketserver.ThreadingTCPServer):
 allow_reuse_address=True
 daemon_threads=True
with Server(('127.0.0.1',18888),Handler) as server:server.serve_forever()
''')
h.upload(proxy,'/home/minjaekim/CausalityFlinger-device/prompt-connect-proxy.py')
# Start a single owned loopback-only TLS tunnel; no request body logging.
launcher="""import pathlib,subprocess,socket,time
base=pathlib.Path('/home/minjaekim/CausalityFlinger-device');pidfile=base/'prompt-connect-proxy.pid'
if pidfile.exists():
 pid=pidfile.read_text().strip();cmd=pathlib.Path('/proc')/pid/'cmdline'
 if cmd.exists() and b'prompt-connect-proxy.py' in cmd.read_bytes():
  print('Owned demo tunnel already running');raise SystemExit(0)
with socket.socket() as probe:probe.bind(('127.0.0.1',18888))
with (base/'prompt-connect-proxy.log').open('wb') as log:
 child=subprocess.Popen(['python3',str(base/'prompt-connect-proxy.py')],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
pidfile.write_text(str(child.pid));time.sleep(.2)
if child.poll() is not None:raise RuntimeError('Demo tunnel failed to start')
print('Owned loopback demo tunnel started')
"""
print(h.remote(['python3','-c',launcher])[0])
print(h.adb('reverse','tcp:18888','tcp:18888')[0])
for name in ['CausalityAgent','CausalityAgentTests']:
 remote='/home/minjaekim/CausalityFlinger-device/'+name+'-prompt.apk';h.upload(root/'system_app/build/sdk'/f'{name}.apk',remote);print(name,h.adb('install','-r','-t',remote,timeout=120)[0])
print(subprocess.run(['docker','exec','causality-aosp-trace','adb','-s','emulator-5556','install','-r','-t','/workspaces/CausalityFlinger/system_app/build/sdk/CausalityAgentTests.apk'],capture_output=True,text=True,check=True).stdout)
cmd=['docker','exec','causality-aosp-trace','adb','-s','emulator-5556','shell','am','instrument','-w','-e','mode','export_emulator','com.causalityflinger.agent.tests/com.causalityflinger.agent.DemoCredentialConfig']
r=subprocess.run(cmd,capture_output=True,text=True,check=True);print(r.stdout)
if 'status=passed' not in r.stdout:raise RuntimeError('Credential export failed')
private='/data/user/0/com.causalityflinger.agent/cache/demo-credential-transfer'
secret=None
try:
 secret=subprocess.run(['docker','exec','causality-aosp-trace','adb','-s','emulator-5556','exec-out','cat',private],capture_output=True,check=True).stdout
 if not 30<len(secret)<512:raise RuntimeError('Credential transfer length invalid')
 uid=int(re.search(r'^package:com\.causalityflinger\.agent uid:(\d+)$',h.adb('shell','pm','list','packages','-U','com.causalityflinger.agent')[0],re.M).group(1))
 script='umask 077; cat > '+shlex.quote(private)+'; chown '+str(uid)+':'+str(uid)+' '+shlex.quote(private)
 remote=shlex.join(['timeout','25',m.TOOLS+'/adb','-s',h.serial,'shell',script])
 subprocess.run(['ssh','-o','BatchMode=yes',h.alias,remote],input=secret,capture_output=True,timeout=40,check=True)
finally:
 secret=None
 subprocess.run(['docker','exec','causality-aosp-trace','adb','-s','emulator-5556','shell','rm','-f',private],capture_output=True)
print(h.adb('shell','am','instrument','-w','-e','mode','import_phone','-e','proxy_port','18888','com.causalityflinger.agent.tests/com.causalityflinger.agent.DemoCredentialConfig',timeout=90)[0])
print(h.adb('shell','am','instrument','-w','-e','class','com.causalityflinger.agent.InferenceTests','com.causalityflinger.agent.tests/android.test.InstrumentationTestRunner',timeout=90)[0])
