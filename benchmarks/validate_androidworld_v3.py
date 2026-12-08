"""Build an independent fixture, validate native actor/verifier/modal/escape, then uninstall."""
import sys as _gpu_sys,pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import json,pathlib,subprocess,zipfile
from androidworld_policy_v3 import compile_request,parse,decorate
from androidworld_control_v3 import Controller,app_state
from androidworld_policy import signature
from androidworld_runtime import FreshObserver,Executor,rebind,app_catalog
from run_androidworld_v3 import infer
from run_androidworld_v2 import persist_capture
from run_gemma_benchmarks import save

ROOT=pathlib.Path(__file__).resolve().parents[1];PKG='com.causalityflinger.benchmarkfixture'
def command(*args,**kw):return subprocess.run(list(map(str,args)),check=True,**kw)

def build():
    src=ROOT/'benchmarks/fixtures/control';out=ROOT/'benchmarks/runtime/control-fixture';out.mkdir(parents=True,exist_ok=True)
    sdk=pathlib.Path('/opt/android-sdk');tools=sdk/'build-tools/35.0.0';jar=sdk/'platforms/android-35/android.jar'
    classes=out/'classes';dex=out/'dex';classes.mkdir(exist_ok=True);dex.mkdir(exist_ok=True)
    command('javac','--release','8','-cp',jar,'-d',classes,src/'ControlActivity.java')
    command(tools/'d8','--min-api','29','--lib',jar,'--output',dex,*sorted(classes.rglob('*.class')))
    unsigned=out/'unsigned.apk';command(tools/'aapt2','link','-o',unsigned,'--manifest',src/'AndroidManifest.xml','-I',jar)
    with zipfile.ZipFile(unsigned,'a') as z:z.write(dex/'classes.dex','classes.dex')
    keystore=out/'debug.keystore'
    if not keystore.exists():command('keytool','-genkeypair','-keystore',keystore,'-storepass','android','-keypass','android','-alias','fixture','-dname','CN=ControlFixture','-keyalg','RSA','-validity','3650',stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    apk=out/'fixture.apk';command(tools/'apksigner','sign','--ks',keystore,'--ks-pass','pass:android','--out',apk,unsigned)
    return apk

def main():
    from absl import flags
    from android_world.env import env_launcher,adb_utils
    if not flags.FLAGS.is_parsed():flags.FLAGS(['validate_v3'])
    folder=ROOT/'artifacts/gemma-world-v3-validation';folder.mkdir(exist_ok=True)
    apk=build();command('/opt/android-sdk/platform-tools/adb','-s','emulator-5554','install','-r',apk)
    env=env_launcher.load_and_setup_env(adb_path='/opt/android-sdk/platform-tools/adb');observer=FreshObserver(env);executor=Executor(env,observer)
    fixture={'id':'f0','name':'Control Fixture','package':PKG,'activity':PKG+'/.ControlActivity'};apps=app_catalog(env)+[fixture];seq=0;control=Controller();requirements={}
    report={'status':'running','kind':'independent fixture validation; not AndroidWorld score','checks':[],'semantic_checks':[],'model_replies':[]}
    def assess(name,expected,actual):
        report['semantic_checks'].append({'name':name,'expected':expected,'actual':actual,'passed':expected==actual})
    def capture():
        nonlocal seq
        o,p,f=observer.fresh();o=decorate(o,f,PKG,control.pending_edits);key=f'{seq:03}';seq+=1;persist_capture(folder,key,(o,p,f));save(folder/(key+'.json'),o)
        assert o['consistency']=='STABLE_BRACKETED',o['consistency'];return o
    def act(d,o):
        fresh=capture();n=rebind(d,o,fresh);executor.execute(d,fresh,n);control.record(d,fresh,app_state(fresh));return capture()
    def request(o,goal,phase):
        state=control.observe(o)
        if goal not in requirements:
            extracted=infer({'phase':'requirements','observation':o,'goal':goal,'apps':apps,'history':[]})
            report['model_replies'].append(extracted);save(folder/f'reply-{len(report["model_replies"]):03}.json',extracted)
            assert extracted.get('status')=='ok',extracted;requirements[goal]=extracted['requirements']['required_literals']
        r=infer({'phase':phase,'observation':o,'goal':goal,'apps':apps,'history':control.history[-5:],'blocked_actions':control.blocked(state),'feedback':control.feedback,'task_app_name':'Control Fixture','required_literals':requirements[goal]})
        report['model_replies'].append(r);save(folder/f'reply-{len(report["model_replies"]):03}.json',r)
        assert r.get('status')=='ok',r;assert r['format_retries']==0;return r
    def target(o,text):
        p=compile_request({'observation':o,'goal':'fixture actuation','apps':apps})['payload']
        return next(t for t in p['targets'] if t['label'].casefold()==text.casefold())
    try:
        o=capture();o=act({'action':'OPEN_APP','app':fixture},o)
        # A native constrained model must express input as a valid single action.
        for _ in range(3):
            r=request(o,"Enter river into the Message field.",'act')
            if r['decision']['action'] in ('DONE','STOP'):break
            o=act(r['decision'],o)
            if any(e['editable'] and e['text']=='river' for e in o['elements']):break
        entered=any(e['editable'] and e['text']=='river' for e in o['elements']);assess('native text entry',True,entered)
        if not entered:
            t=next(t for t in compile_request({'observation':o,'goal':'fixture input','apps':apps})['payload']['targets'] if t.get('editable'))
            o=act({'action':'TYPE_TEXT','element_id':t['element_id'],'target_label':t['label'],'text':'river'},o)
            report['checks'].append('manual fixture seeding after recorded native text-entry failure')
        assert any(e['editable'] and e['text']=='river' for e in o['elements']),'Input executor failed'
        report['checks'].append('native single-object text input, first-token constraints, zero semantic retries')
        t=target(o,'Save message');o=act({'action':'CLICK','element_id':t['element_id'],'target_label':t['label']},o)
        assert any(e['text']=='Saved message: river' for e in o['elements'])
        positive=request(o,'Save the message river.','verify');assess('saved requested value',True,positive['verification']['complete'])
        negative=request(o,'Save the message zebra.','verify');assess('different requested value',False,negative['verification']['complete'])
        assert not negative['verification']['complete'],'Grounded value guard failed'
        report['checks'].append('positive/negative current-evidence verification')
        if not any(e['text']=='Operation running' for e in o['elements']):
            t=target(o,'Start operation');o=act({'action':'CLICK','element_id':t['element_id'],'target_label':t['label']},o)
        for _ in range(2):
            v=request(o,'Start the operation and leave it running.','verify');assess('running-operation classification',True,v['verification']['complete']);o=capture()
        report['checks'].append('fresh completion requests without an actor DONE proposal; native verdict accuracy recorded separately')
        t=target(o,'Request notifications');o=act({'action':'CLICK','element_id':t['element_id'],'target_label':t['label']},o)
        assert o['context']['permission_prompt'];assert not compile_request({'observation':o,'goal':'fixture','apps':apps})['payload']['apps']
        r=request(o,'Allow Control Fixture to send notifications.','act')
        if r['decision']['action'] not in ('DONE','STOP'):o=act(r['decision'],o)
        output=adb_utils.issue_generic_request(['shell','dumpsys','package',PKG],env.controller).generic.output.decode()
        assess('native permission grant',True,'android.permission.POST_NOTIFICATIONS: granted=true' in output)
        if o['package_name']!=PKG:o=act({'action':'OPEN_APP','app':fixture},o)
        report['checks'].append('native permission response, task-app retained, app relaunch unavailable')
        t=target(o,'Open setup');o=act({'action':'CLICK','element_id':t['element_id'],'target_label':t['label']},o);assert o['context']['modal']
        o=act({'action':'BACK'},o);assert not o['context']['modal'];o=act({'action':'HOME'},o)
        assert o['package_name']!=PKG
        report['checks'].append('real BACK exits a modal and HOME exits the app')
        report['model_semantic_failures']=sum(not c['passed'] for c in report['semantic_checks'])
        report['infrastructure_checks_passed']=True;report['status']='completed_with_model_failures' if report['model_semantic_failures'] else 'passed'
    except Exception as error:report.update(status='failed',error_type=type(error).__name__,error=str(error));raise
    finally:
        save(folder/'validation.json',report);env.close();command('/opt/android-sdk/platform-tools/adb','-s','emulator-5554','uninstall',PKG)

if __name__=='__main__':main()
