#!/usr/bin/env python3
"""Real Pixel Settings demo; deterministic accessibility selections, never a claimed LLM run."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import importlib.util
import json
import pathlib
import re
import shlex
import subprocess
import time
import uuid

ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'artifacts/pixel-settings-journey'
PRIVATE='/data/user/0/com.causalityflinger.agent/files/settings-journey'
spec=importlib.util.spec_from_file_location('pixel_installer',ROOT/'scripts/flash-android16-gsi.py')
installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)

class Phone:
    def __init__(self):
        self.host=installer.USBHost();OUT.mkdir(parents=True,exist_ok=True)
    def adb(self,*args,**kwargs):return self.host.adb(*args,**kwargs)[0]
    def read(self,path):return self.adb('shell','cat',path,check=False)
    def put(self,path,value):
        uid=json.loads((OUT/'controller.json').read_text())['uid']
        temporary=path+'.tmp'
        script='umask 077; cat > '+shlex.quote(temporary)+'; chown '+str(uid)+':'+str(uid)+' '+shlex.quote(temporary)+'; mv '+shlex.quote(temporary)+' '+shlex.quote(path)
        remote=shlex.join(['timeout','25',installer.TOOLS+'/adb','-s',self.host.serial,'shell',script])
        subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=10',self.host.alias,remote],
                       input=json.dumps(value).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=40,check=True)
    def command(self,kind,**fields):
        identifier=uuid.uuid4().hex;self.put(PRIVATE+'/command.json',dict(id=identifier,type=kind,**fields))
        deadline=time.monotonic()+40
        while time.monotonic()<deadline:
            try:reply=json.loads(self.read(PRIVATE+'/reply.json'))
            except ValueError:reply={}
            if reply.get('id')==identifier:
                if reply['status'] not in ('ok','finished'):raise RuntimeError(reply)
                return reply.get('result',reply)
            time.sleep(.08)
        raise TimeoutError('Demo response timeout')
    def observe(self):
        observation=self.command('observe');(OUT/'latest.json').write_text(json.dumps(observation,ensure_ascii=False,indent=2)+'\n')
        return observation
    def start(self):
        for key,value in [('ro.product.vendor.device','husky'),('ro.build.id','BP4A.251205.006')]:
            if self.host.prop(key)!=value:raise RuntimeError('Unexpected physical phone: '+key)
        self.adb('root');self.adb('wait-for-device',timeout=30)
        apk=ROOT/'system_app/build/sdk/CausalityAgentTests.apk'
        remote='/home/minjaekim/CausalityFlinger-device/CausalityAgentTests-journey.apk'
        self.host.upload(apk,remote);result=self.adb('install','-r','-t',remote,timeout=120)
        if 'Success' not in result:raise RuntimeError(result)
        configured=self.adb('shell','settings','get','secure','enabled_accessibility_services').strip()
        services=[] if configured in ('','null') else configured.split(':')
        component='com.causalityflinger.bridge/.BridgeAccessibilityService'
        others=[s for s in services if not (s.startswith('com.causalityflinger.bridge/') and s.endswith('BridgeAccessibilityService'))]
        if others:self.adb('shell','settings','put','secure','enabled_accessibility_services',':'.join(others))
        else:self.adb('shell','settings','delete','secure','enabled_accessibility_services')
        time.sleep(.3)
        self.adb('shell','settings','put','secure','enabled_accessibility_services',':'.join(others+[component]))
        self.adb('shell','settings','put','secure','accessibility_enabled','1')
        self.adb('shell','input','keyevent','KEYCODE_WAKEUP');self.adb('shell','wm','dismiss-keyguard')
        self.adb('shell','am','force-stop','com.causalityflinger.agent')
        self.adb('shell','am','start','-S','-W','-a','android.settings.SETTINGS')
        packages=self.adb('shell','pm','list','packages','-U','com.causalityflinger.agent')
        uid=int(re.search(r'^package:com\.causalityflinger\.agent uid:(\d+)$',packages,re.M).group(1))
        snapshot={}
        for namespace,key in [('system','font_scale'),('system','screen_off_timeout'),('secure','ui_night_mode'),('secure','display_density_forced'),('secure','sysui_qs_tiles'),('secure','qs_auto_tiles'),('global','animator_duration_scale')]:
            snapshot[namespace+'/'+key]=self.adb('shell','settings','get',namespace,key).strip()
        snapshot['wm_density']=self.adb('shell','wm','density').strip()
        snapshot['effective_night_mode']=self.adb('shell','cmd','uimode','night').strip()
        (OUT/'initial-settings.json').write_text(json.dumps(snapshot,indent=2)+'\n')
        self.adb('shell','rm','-f',PRIVATE+'/command.json',PRIVATE+'/reply.json')
        remote=shlex.join(['timeout','310',installer.TOOLS+'/adb','-s',self.host.serial,'shell','am','instrument','-w',
                          'com.causalityflinger.agent.tests/com.causalityflinger.agent.SettingsJourneyDemo'])
        with (OUT/'instrumentation.log').open('wb') as log:
            process=subprocess.Popen(['ssh','-o','BatchMode=yes',self.host.alias,remote],stdin=subprocess.DEVNULL,
                                     stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        (OUT/'controller.json').write_text(json.dumps(dict(uid=uid,pid=process.pid,started=time.time()))+'\n')
        deadline=time.monotonic()+25
        while time.monotonic()<deadline:
            try:reply=json.loads(self.read(PRIVATE+'/reply.json'))
            except ValueError:reply={}
            if reply.get('status')=='ready':
                (OUT/'ready.json').write_text(json.dumps(reply,indent=2)+'\n');return self.observe()
            time.sleep(.15)
        raise TimeoutError('Controller did not become ready')

def actionable(observation,label):
    nodes={e['id']:e for e in observation['elements']}
    matches=[e for e in nodes.values() if label.casefold() in (e.get('text','').strip().casefold(),e.get('description','').strip().casefold())]
    for node in matches:
        for _ in range(12):
            if node['enabled'] and node['visible'] and node['clickable'] and 'CLICK' in node['actions']:return node
            if node.get('parent') not in nodes:break
            node=nodes[node['parent']]
    raise RuntimeError('No current clickable element labelled '+label)

def summary(observation):
    return [dict(id=e['id'],parent=e['parent'],text=e['text'],description=e['description'],resource=e['resource'],
                 enabled=e['enabled'],clickable=e['clickable'],checked=e['checked'],actions=e['actions'])
            for e in observation['elements'] if e['text'] or e['description'] or e['clickable']]

def read_settings(phone):
    result={}
    for namespace,key in [('system','font_scale'),('system','screen_off_timeout'),('secure','ui_night_mode'),('secure','display_density_forced'),('secure','sysui_qs_tiles'),('secure','qs_auto_tiles'),('global','animator_duration_scale')]:
        result[namespace+'/'+key]=phone.adb('shell','settings','get',namespace,key).strip()
    result['wm_density']=phone.adb('shell','wm','density').strip()
    result['effective_night_mode']=phone.adb('shell','cmd','uimode','night').strip()
    return result

def run_demo(phone):
    phone.start();initial=json.loads((OUT/'initial-settings.json').read_text());steps=[];recorder=None
    token=uuid.uuid4().hex;remote='/data/local/tmp/settings-journey-'+token+'.mp4';pidfile=remote+'.pid'
    record_origin=0;failure=None
    original_timeout=int(initial['system/screen_off_timeout'])
    labels={15000:'15 seconds',30000:'30 seconds',60000:'1 minute',120000:'2 minutes',300000:'5 minutes',600000:'10 minutes',1800000:'30 minutes'}
    if original_timeout not in labels:raise RuntimeError('Demo timeout cannot be restored through an available UI choice')
    original_font=float(initial['system/font_scale'])
    if abs(original_font-1)>0.001:raise RuntimeError('This font preview scenario expects the observed default font scale')
    def perform(kind,label,target=None,switch=False,**fields):
        for attempt in range(4):
            before=phone.observe();payload=dict(fields,label=label)
            if kind=='click':
                for poll in range(18):
                    try:
                        if switch:
                            nodes=[e for e in before['elements'] if e['description']==target and e['class'].endswith('Switch') and e['clickable'] and e['enabled']]
                            if len(nodes)!=1:raise RuntimeError('Switch not uniquely visible: '+target)
                            node=nodes[0]
                        else:node=actionable(before,target)
                        break
                    except RuntimeError:
                        # Toasts can temporarily become the active accessibility window.
                        if poll==17:raise
                        time.sleep(.3);before=phone.observe()
                payload.update(element_id=node['id'],observation_id=before['observation_id'])
            reply=phone.command(kind,**payload)
            if reply['state']=='COMPLETED':break
            if reply['injected_events'] or reply.get('error') not in ('STALE_ELEMENT','STALE_OBSERVATION'):raise RuntimeError(reply)
            time.sleep(.3)
        else:raise RuntimeError('Target kept changing')
        time.sleep(.65)
        try:after=phone.observe()
        except RuntimeError as error:
            config_control=kind=='click' and target in ('Dark theme','Increase font size','Decrease font size','Increase display size','Decrease display size')
            if not config_control or 'CANCELLED' not in str(error):raise
            phone.command('reopen');after=phone.observe()
            reply['session_renewed_after_configuration_change']=True
        record=dict(reply,before_observation_id=before['observation_id'],after_observation_id=after['observation_id'],
                    screen_file='screen-'+after['observation_id']+'.png',video_start_s=max(0,(reply['started_elapsed_ms']-record_origin)/1000))
        steps.append(record);(OUT/'progress.json').write_text(json.dumps(dict(steps=steps),ensure_ascii=False,indent=2)+'\n')
        print(str(len(steps))+': '+label,flush=True)
        return after
    def assert_switch(observation,checked):
        values=[e['checked'] for e in observation['elements'] if e['description']=='Dark theme' and e['class'].endswith('Switch')]
        if values!=[checked]:raise RuntimeError('Dark theme state did not match: '+str(values))
    def verify_font(expected):
        actual=float(phone.adb('shell','settings','get','system','font_scale').strip())
        if abs(actual-expected)>.001:raise RuntimeError('Font size was not restored')
    try:
        record_origin=float(phone.adb('shell','cat','/proc/uptime').split()[0])*1000
        recording='echo $$ > '+shlex.quote(pidfile)+'; exec screenrecord --size 720x1600 --bit-rate 6000000 --time-limit 180 '+shlex.quote(remote)
        command=shlex.join(['timeout','190',installer.TOOLS+'/adb','-s',phone.host.serial,'shell',recording])
        with (OUT/'screenrecord.log').open('wb') as log:
            recorder=subprocess.Popen(['ssh','-o','BatchMode=yes',phone.host.alias,command],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
        time.sleep(1)
        perform('click','디스플레이 설정 열기','Display')
        before=phone.observe();dark=[e['checked'] for e in before['elements'] if e['description']=='Dark theme' and e['class'].endswith('Switch')]
        if len(dark)!=1:raise RuntimeError('Initial dark theme switch unavailable')
        original_dark=dark[0]
        assert_switch(perform('click','다크 모드로 전환','Dark theme',switch=True),not original_dark)
        perform('click','글자·화면 크기 설정 열기','Display size & text')
        perform('click','글자 크기 키우기 · 1단계','Increase font size')
        perform('click','글자 크기 키우기 · 2단계','Increase font size')
        if float(phone.adb('shell','settings','get','system','font_scale'))<=original_font:raise RuntimeError('Font size did not increase')
        observation=phone.observe();pager=next(e for e in observation['elements'] if e['resource']=='com.android.settings:id/preview_pager')
        center=(pager['top']+pager['bottom'])/2/observation['height']
        perform('swipe','미리보기를 옆으로 스와이프',x=.83,y=center,x2=.18,y2=center)
        perform('click','글자 크기 줄이기 · 1단계','Decrease font size')
        perform('click','글자 크기를 원래대로 복원','Decrease font size');verify_font(original_font)
        perform('click','화면의 요소 크기 키우기','Increase display size')
        perform('click','화면 크기를 원래대로 복원','Decrease display size')
        perform('back','디스플레이 설정으로 돌아가기')
        perform('click','화면 꺼짐 시간 설정 열기','Screen timeout')
        perform('click','화면 꺼짐 시간을 2분으로 변경','2 minutes')
        if phone.adb('shell','settings','get','system','screen_off_timeout').strip()!='120000':raise RuntimeError('Screen timeout did not change')
        perform('back','변경된 화면 꺼짐 시간 확인')
        perform('click','화면 꺼짐 시간 설정 다시 열기','Screen timeout')
        perform('click','원래 화면 꺼짐 시간으로 복원',labels[original_timeout])
        perform('back','복원된 설정 확인')
        perform('swipe','디스플레이의 아래쪽 옵션 살펴보기',x=.55,y=.77,x2=.55,y2=.31)
        perform('back','설정 첫 화면으로 돌아가기')
        perform('swipe','아래로 스크롤해 시스템 메뉴 찾기',x=.55,y=.78,x2=.55,y2=.33)
        perform('click','시스템 설정 열기','System')
        perform('click','언어·지역 설정 살펴보기','Language & region')
        perform('back','시스템 설정으로 돌아가기')
        perform('back','설정 첫 화면으로 돌아가기')
        perform('swipe','위로 스크롤해 디스플레이 메뉴 찾기',x=.55,y=.32,x2=.55,y2=.82)
        perform('click','디스플레이 설정 다시 열기','Display')
        assert_switch(perform('click','화면 테마를 원래대로 복원','Dark theme',switch=True),original_dark)
        perform('back','모든 변경을 복원하고 마무리')
        time.sleep(1.5)
    except BaseException as error:
        failure=error
    finally:
        try:phone.command('finish')
        except Exception:pass
        if recorder is not None:
            pid=phone.read(pidfile).strip()
            if pid.isdecimal():
                cmdline=phone.read('/proc/'+pid+'/cmdline')
                if 'screenrecord' in cmdline and token in cmdline:phone.adb('shell','kill','-2',pid,check=False)
            try:recorder.wait(timeout=15)
            except subprocess.TimeoutExpired:recorder.terminate();recorder.wait(timeout=5)
            pc='/home/minjaekim/CausalityFlinger-device/settings-journey-'+token
            phone.host.remote(['mkdir','-p',pc]);phone.adb('pull',remote,pc+'/raw.mp4',timeout=90)
            phone.adb('pull',PRIVATE,pc+'/evidence',timeout=90)
            subprocess.run(['rsync','-a','--protect-args','-e','ssh -o BatchMode=yes -o ConnectTimeout=10',phone.host.alias+':'+pc+'/',str(OUT)+'/'],check=True)
            phone.adb('shell','rm','-f',remote,pidfile)
        # Restore both effective values and initially absent preference entries.
        mode=initial.get('effective_night_mode','Night mode: no').split(':')[-1].strip()
        phone.adb('shell','cmd','uimode','night',mode)
        if initial['secure/display_density_forced'] in ('null',''):
            phone.adb('shell','wm','density','reset')
        else:phone.adb('shell','wm','density',initial['secure/display_density_forced'])
        for namespace,key in [('system','font_scale'),('system','screen_off_timeout'),('secure','ui_night_mode')]:
            original=initial[namespace+'/'+key]
            if original=='null':phone.adb('shell','settings','delete',namespace,key)
            else:phone.adb('shell','settings','put',namespace,key,original)
        # SystemUI's pipeline owns this list; direct provider writes can be reverted.
        # Keep OS auto-add history, just as removing a tile in the editor would.
        tiles=initial['secure/sysui_qs_tiles']
        phone.adb('shell','cmd','statusbar','set-tiles',tiles if tiles!='null' else 'default')
        time.sleep(.3)
        after=read_settings(phone);(OUT/'final-settings.json').write_text(json.dumps(after,indent=2)+'\n')
        restored=all(after[k]==initial[k] for k in ['system/font_scale','system/screen_off_timeout','secure/ui_night_mode','secure/sysui_qs_tiles','wm_density','effective_night_mode'])
        if not restored and failure is None:failure=RuntimeError('Settings restoration audit failed')
        report=dict(status='passed' if failure is None else 'failed',device=phone.host.serial,device_type='physical Pixel 8 Pro',
                    target_package='com.android.settings',target_app_modified=False,cloud_model_used=False,
                    controller='Agent UID developer instrumentation; deterministic semantic selectors',
                    observation_source='AutomationBridge AccessibilityService',steps=steps,successful_actions=len(steps),
                    settings_restored=restored,initial_settings=initial,final_settings=after,record_origin_elapsed_ms=record_origin,
                    error=None if failure is None else str(failure))
        (OUT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    if failure is not None:raise failure
    print('PASS: '+str(len(steps))+' verified multi-screen actions; original settings restored.',flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('operation',choices=['start','observe','click','back','swipe','finish','run']);parser.add_argument('label',nargs='?');args=parser.parse_args();phone=Phone()
    if args.operation=='run':run_demo(phone);raise SystemExit(0)
    if args.operation=='start':result=phone.start()
    elif args.operation=='observe':result=phone.observe()
    elif args.operation=='click':
        before=phone.observe();node=actionable(before,args.label);print(json.dumps(phone.command('click',observation_id=before['observation_id'],element_id=node['id'],label=args.label)));time.sleep(.6);result=phone.observe()
    elif args.operation=='finish':result=phone.command('finish')
    else:print(json.dumps(phone.command(args.operation,label=args.operation)));time.sleep(.6);result=phone.observe()
    print(json.dumps(summary(result) if 'elements' in result else result,ensure_ascii=False,indent=2))
