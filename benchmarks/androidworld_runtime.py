"""Fresh accessibility emission barriers, frame bracketing and checked actuation."""
import sys as _gpu_sys, pathlib as _gpu_path
_gpu_sys.path.insert(0, str(_gpu_path.Path(__file__).resolve().parents[1] / 'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import hashlib, json, pathlib, re, struct, subprocess, time
from androidworld_policy import observe, signature, fingerprint

ADB='/opt/android-sdk/platform-tools/adb'

def node_for(decision, observation):
    return next((e for e in observation['elements'] if e['element_id']==decision.get('element_id')), None)

def rebind(decision, before, after, allow_clock_updates=False):
    """Reject a changed screen/target; do not silently follow a moved target."""
    node = node_for(decision,before)
    if node is None:
        if decision.get('element_id'):raise ValueError('TARGET_MISSING')
        if before['package_name']!=after['package_name']:raise ValueError('FOREGROUND_CHANGED')
        return None
    candidates = [e for e in after['elements'] if e['visible'] and e['enabled'] and fingerprint(e,after)==fingerprint(node,before)
                  and all(abs(e[k]-node[k])<=4 for k in ('left','top','right','bottom'))]
    if not candidates and allow_clock_updates and decision.get('action') in ('CLICK','LONG_PRESS'):
        # A clock readout can change during inference without changing the control.
        # Require a unique resource in both trees and unchanged geometry/flags;
        # never apply this exception to named rows, editable fields or switches.
        def clock(e):
            return bool(e['resource_id'] and not e['editable'] and not e['checkable']
                and re.fullmatch(r'-?\d{1,3}(?::-?\d{1,2}){1,2}(?:\.\d+)?',e['text'])
                and e['content_description'] in ('',e['text']))
        identity=('package_name','window_type','class_name','resource_id')
        same=lambda e:all(e[k]==node[k] for k in identity)
        previous=[e for e in before['elements'] if same(e)]
        current=[e for e in after['elements'] if same(e)]
        if clock(node) and len(previous)==len(current)==1:
            candidate=current[0]
            if clock(candidate) and candidate['visible'] and candidate['enabled'] and all(candidate[k]==node[k] for k in ('clickable','long_clickable','checked','selected')) and all(abs(candidate[k]-node[k])<=4 for k in ('left','top','right','bottom')):
                candidates=[candidate]
    if len(candidates)!=1:raise ValueError('STALE_OR_AMBIGUOUS_TARGET')
    if before['package_name']!=after['package_name']:raise ValueError('FOREGROUND_CHANGED')
    return candidates[0]

def frame_delta(first,second,obs=None, *, include_system_bars=False):
    import numpy as np
    def reduced(im):
        # Status bar, pointer-location text and navigation bar are not app content.
        if not include_system_bars:
            im = im.crop((0,180,im.width,im.height-80))
        return np.asarray(im.resize((108,214)).convert('RGB'),dtype=np.int16)
    a,b=reduced(first),reduced(second);changed=np.abs(a-b).max(axis=2)>24
    if obs is None:return float(changed.mean())
    mask=np.zeros(changed.shape,dtype=bool);h,w=changed.shape
    for e in obs['elements']:
        if not e['visible'] or e['window_type']=='IME':continue
        area=(e['right']-e['left'])*(e['bottom']-e['top'])
        # A video, map or SurfaceView may animate while its controls are stable.
        # Bound checks to small UI anchors, never a full-screen click container.
        interactive=e['clickable'] or e['editable'] or e['checkable']
        static_text=e['text'] and not re.fullmatch(r'[\d\s:.,]+',e['text'])
        if not (interactive or static_text) or not 0<area<obs['width']*obs['height']*.15:continue
        l=max(0,min(w,int(e['left']/obs['width']*w)));r=max(0,min(w,int(e['right']/obs['width']*w)))
        t=max(0,min(h,int((e['top']-180)/(obs['height']-260)*h)));d=max(0,min(h,int((e['bottom']-180)/(obs['height']-260)*h)))
        mask[t:d,l:r]=True
    return float(changed[mask].mean()) if mask.any() else float(changed.mean())

class AccessibilityUnavailable(RuntimeError):
    """The accessibility service could not supply a current tree."""


class FreshObserver:
    def __init__(self,env, *, screenshot_fallback=False):
        self.env=env;self.last_action_end=0.;self.sequence=0
        self.screenshot_fallback = screenshot_fallback
        self.refresh_servicer()

    def refresh_servicer(self):
        wrapper=self.env.controller
        while wrapper is not None and '_servicer' not in vars(wrapper):
            wrapper=vars(wrapper).get('_env')
        if wrapper is None and not self.screenshot_fallback:
            raise RuntimeError('Pinned accessibility servicer not found')
        self.servicer = vars(wrapper)['_servicer'] if wrapper is not None else None

    def screenshot(self):
        from PIL import Image
        raw=subprocess.check_output([ADB,'-s','emulator-5554','exec-out','screencap'],timeout=10)
        width,height,fmt=struct.unpack('<III',raw[:12]);header=len(raw)-width*height*4
        if fmt!=1 or header not in (12,16) or width*height>20_000_000:raise ValueError('UNEXPECTED_SCREENSHOT_FORMAT')
        return Image.frombytes('RGBA',(width,height),raw[header:]).convert('RGB')

    def screenshot_observation(self, reason):
        pixels = self.screenshot()
        forest = {'windows': []}
        obs = observe(forest, pixels.width, pixels.height, f'{self.sequence:06d}')
        self.sequence += 1
        obs['consistency'] = 'SCREENSHOT_ONLY'
        obs['capture'] = {'source': 'fresh_screencap', 'accessibility_status': reason,
                          'frame_sha256': hashlib.sha256(pixels.tobytes()).hexdigest(),
                          'atomic_snapshot': False}
        return obs, pixels, forest

    def secondary_tree(self):
        """Read the current view through UIAutomator when the forwarder is offline."""
        from xml.etree import ElementTree
        from android_world.env import adb_utils

        xml = adb_utils.uiautomator_dump(self.env.controller, timeout_sec=5)
        root = ElementTree.fromstring(xml)
        nodes = []

        def visit(element):
            uid = len(nodes) + 1
            attrs = element.attrib
            bounds = re.fullmatch(r'\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]', attrs.get('bounds', ''))
            node = {'unique_id': uid, 'package_name': attrs.get('package', ''),
                    'class_name': attrs.get('class', ''), 'view_id_resource_name': attrs.get('resource-id', ''),
                    'text': attrs.get('text', ''), 'content_description': attrs.get('content-desc', ''),
                    'is_visible_to_user': bounds is not None, 'is_editable': attrs.get('class') == 'android.widget.EditText'}
            for key in ('enabled', 'clickable', 'long-clickable', 'checkable', 'checked', 'selected', 'scrollable', 'password'):
                node['is_' + key.replace('-', '_')] = attrs.get(key) == 'true'
            if bounds:
                node['bounds_in_screen'] = dict(zip(('left', 'top', 'right', 'bottom'), map(int, bounds.groups())))
            nodes.append(node)
            node['child_ids'] = [visit(child) for child in element.findall('node')]
            return uid

        for child in root.findall('node'):
            visit(child)
        if not nodes:
            raise AccessibilityUnavailable('SECONDARY_TREE_EMPTY')
        return {'windows': [{'is_active': True, 'window_type': 'TYPE_APPLICATION', 'tree': {'nodes': nodes}}]}

    def fresh_text(self):
        """Supply a second tree source to text-only models during an outage."""
        from grpc import RpcError

        observation = self.fresh()
        if observation[0]['consistency'] != 'SCREENSHOT_ONLY':
            return observation
        fallback, before, _ = observation
        try:
            forest = self.secondary_tree()
        except (RuntimeError, ValueError, SyntaxError, OSError, RpcError, subprocess.SubprocessError) as error:
            fallback['capture']['secondary_tree_error'] = type(error).__name__
            return observation
        after = self.screenshot()
        obs = observe(forest, after.width, after.height, f'{self.sequence:06d}')
        self.sequence += 1
        if before.size != after.size or frame_delta(before, after, obs) >= .015:
            return observation
        obs['consistency'] = 'STABLE_BRACKETED'
        obs['capture'] = {**fallback['capture'], 'source': 'uiautomator_pixel_bracket',
                          'frame_sha256': hashlib.sha256(after.tobytes()).hexdigest()}
        return obs, after, forest

    def gather_forests(self):
        try:
            return self.servicer.gather_forests()
        except Exception as error:
            if not self.screenshot_fallback:
                raise
            raise AccessibilityUnavailable(type(error).__name__) from error

    def fresh(self,timeout=12):
        self.refresh_servicer()
        if not self.screenshot_fallback:
            return self.fresh_bracket(timeout)
        if self.servicer is None:
            time.sleep(max(0, self.last_action_end+.8-time.monotonic()))
            return self.screenshot_observation('ACCESSIBILITY_SERVICER_MISSING')
        try:
            observation = self.fresh_bracket(min(timeout, 2))
        except AccessibilityUnavailable as error:
            return self.screenshot_observation(str(error))
        consistency = observation[0]['consistency']
        if consistency == 'STABLE_BRACKETED':
            return observation
        fallback = self.screenshot_observation(f'ACCESSIBILITY_{consistency}')
        fallback[0]['capture']['tree_attempts'] = observation[0]['capture']['attempts']
        return fallback

    def fresh_bracket(self, timeout):
        from google.protobuf.json_format import MessageToDict
        started=time.monotonic();deadline=started+timeout;attempts=[];latest=None
        time.sleep(max(0,self.last_action_end+.8-time.monotonic()))
        while time.monotonic()<deadline:
            # Discard the cached queue; only consider newly arriving emissions.
            self.gather_forests();barrier=time.monotonic_ns();before=self.screenshot();time.sleep(.25)
            first=self.gather_forests()
            if not first:
                attempts.append({'reason':'NO_NEW_FOREST'});continue
            forest1=MessageToDict(first[-1],preserving_proto_field_name=True)
            time.sleep(.25);second=self.gather_forests();received=time.monotonic_ns();after=self.screenshot()
            if not second:
                attempts.append({'reason':'NO_SECOND_FOREST'});continue
            forest=MessageToDict(second[-1],preserving_proto_field_name=True)
            obs=observe(forest,after.width,after.height,f'{self.sequence:06d}');self.sequence+=1
            earlier=observe(forest1,after.width,after.height,'earlier');delta=frame_delta(before,after,obs)
            stable=signature(earlier)==signature(obs);nonempty=bool(obs['elements'])
            attempt={'barrier_monotonic_ns':barrier,'forest_dequeued_monotonic_ns':received,'frame_finished_monotonic_ns':time.monotonic_ns(),
                     'new_emissions':len(first)+len(second),'geometry_stable':stable,'changed_pixel_fraction':delta,
                     'pixel_scope':'small_interactive_and_static_text_anchors','global_changed_pixel_fraction':frame_delta(before,after),'nodes':len(obs['elements'])}
            attempts.append(attempt);latest=(obs,after,forest)
            # Two new emissions, with stable geometry and bracketing frames after input.
            if nonempty and stable and delta<.015:
                obs['consistency']='STABLE_BRACKETED';obs['capture']={'attempts':attempts,'wall_ms':round((time.monotonic()-started)*1000,2),
                    'frame_sha256':hashlib.sha256(after.tobytes()).hexdigest(),'source':'fresh_grpc_emissions_with_pixel_bracket',
                    'atomic_snapshot':False}
                return obs,after,forest
        if latest:
            obs,pixels,forest=latest;obs['consistency']='EMPTY' if not obs['elements'] else 'UNSTABLE'
            obs['capture']={'attempts':attempts,'wall_ms':round((time.monotonic()-started)*1000,2),'atomic_snapshot':False}
            return obs,pixels,forest
        if self.screenshot_fallback:
            raise AccessibilityUnavailable('NO_FRESH_ACCESSIBILITY_EMISSION')
        raise TimeoutError('NO_FRESH_ACCESSIBILITY_EMISSION')

def app_catalog(env):
    from android_world.env import adb_utils
    # Upstream public installed-app mapping, independent of selected task names/goals.
    names=sorted(adb_utils.get_all_apps(env.controller));apps=[]
    for name in names:
        activity=adb_utils.get_adb_activity(name)
        if activity:apps.append({'id':'a'+str(len(apps)),'name':name,'package':activity.split('/')[0],'activity':activity})
    return apps

class Executor:
    def __init__(self,env,observer):self.env=env;self.observer=observer
    def execute(self,decision,obs,node=None):
        from android_world.env import adb_utils
        began=time.monotonic_ns();kind=decision['action'];commands=[];acks=[]
        def issue(command):
            response=adb_utils.issue_generic_request(command,self.env.controller);adb_utils.check_ok(response)
            commands.append(command);acks.append({'status':int(response.status),'received_monotonic_ns':time.monotonic_ns()})
        def tap(n):
            x=max(0,min(obs['width']-1,(n['left']+n['right'])//2));y=max(0,min(obs['height']-1,(n['top']+n['bottom'])//2))
            response=adb_utils.tap_screen(x,y,self.env.controller);adb_utils.check_ok(response)
            commands.append(['tap',x,y]);acks.append({'status':int(response.status),'received_monotonic_ns':time.monotonic_ns()})
        if kind in ('CLICK','LONG_PRESS','TYPE_TEXT','SET_PROGRESS') and node is None:raise ValueError('Target required')
        if kind=='OPEN_APP':issue(['shell','am','start','-W','-n',decision['app']['activity']])
        elif kind=='CLICK':tap(node)
        elif kind=='LONG_PRESS':
            x=(node['left']+node['right'])//2;y=(node['top']+node['bottom'])//2
            issue(['shell','input','swipe',str(x),str(y),str(x),str(y),'650'])
        elif kind=='TYPE_TEXT':
            tap(node)
            # No implicit ENTER: replacing text and submitting are distinct actions.
            issue(['shell','input','keycombination','113','29']);issue(['shell','input','keyevent','67'])
            # Reuse upstream text escaping/splitting but retain/check each protobuf ACK.
            from android_env.proto import adb_pb2
            for word in adb_utils._split_words_and_newlines(decision['text']):
                if word=='\n':issue(['shell','input','keyevent','66']);continue
                response=self.env.controller.execute_adb_call(adb_pb2.AdbRequest(
                    input_text=adb_pb2.AdbRequest.InputText(text=adb_utils._adb_text_format(word)),timeout_sec=10))
                adb_utils.check_ok(response);commands.append(['input_text',word]);acks.append({'status':int(response.status),'received_monotonic_ns':time.monotonic_ns()})
        elif kind in ('BACK','HOME','ENTER'):issue(['shell','input','keyevent',{'BACK':'4','HOME':'3','ENTER':'66'}[kind]])
        elif kind=='WAIT':time.sleep(1)
        elif kind=='SET_PROGRESS':
            # A drag starting away from the thumb can be ignored/overridden by
            # SeekBarVolumizer. A tap on the requested track position is absolute.
            left=max(1,node['left']+12);right=min(obs['width']-2,node['right']-12)
            x=int(left+decision['value']*(right-left));y=(node['top']+node['bottom'])//2
            response=adb_utils.tap_screen(x,y,self.env.controller);adb_utils.check_ok(response)
            commands.append(['tap_slider_fraction',x,y,decision['value']]);acks.append({'status':int(response.status),'received_monotonic_ns':time.monotonic_ns()})
        elif kind in ('SCROLL','SWIPE'):
            w,h=obs['width'],obs['height']
            if kind=='SWIPE':x,y,x2,y2=[int(v*d) for v,d in zip(decision['points'],(w-1,h-1,w-1,h-1))]
            else:
                box=node or {'left':0,'right':w,'top':180,'bottom':h-100}
                l,r,t,b=box['left'],box['right'],box['top'],box['bottom'];cx=(l+r)//2;cy=(t+b)//2
                points={'down':(cx,t+.78*(b-t),cx,t+.22*(b-t)),'up':(cx,t+.22*(b-t),cx,t+.78*(b-t)),
                        'right':(l+.78*(r-l),cy,l+.22*(r-l),cy),'left':(l+.22*(r-l),cy,l+.78*(r-l),cy)}
                x,y,x2,y2=map(int,points[decision['direction']])
            issue(['shell','input','swipe',str(x),str(y),str(x2),str(y2),'420'])
        else:raise ValueError('Unsupported executable action: '+kind)
        self.observer.last_action_end=time.monotonic()
        return {'kind':kind,'commands':commands,'acks':acks,'started_monotonic_ns':began,'ended_monotonic_ns':time.monotonic_ns()}

class Progress:
    def __init__(self):self.previous=None;self.repetitions={};self.completion_pending=None;self.feedback={};self.reported_history_count=-1
    def update(self,obs,history):
        state=signature(obs)
        if self.previous and history and len(history)!=self.reported_history_count:
            self.reported_history_count=len(history)
            changed=state!=self.previous
            history[-1]['visible_content_changed']=changed
            self.feedback={'previous_action_changed_ui':changed}
            if not changed:self.feedback['instruction']='Previous action had no observed effect. Wait for loading or use another relevant route; do not blindly repeat.'
        return state
    def permit(self,state,decision):
        key=(state,json.dumps(decision,sort_keys=True));self.repetitions[key]=self.repetitions.get(key,0)+1
        if self.repetitions[key]>2 and decision['action'] not in ('WAIT','BACK','HOME','DONE','STOP'):
            self.feedback={'error':'REPEATED_NO_PROGRESS_ACTION','instruction':'Choose BACK, HOME, another app, or another relevant action.'};return False
        return True
    def complete(self,state):
        if self.completion_pending==state:return True
        self.completion_pending=state;self.feedback={'instruction':'You proposed DONE. Verify ALL goal conditions against this fresh observation; correct anything still incomplete.'};return False
