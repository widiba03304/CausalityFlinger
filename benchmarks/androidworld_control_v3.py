"""Bounded recovery and completion confirmation without evaluator access."""
import sys as _gpu_sys,pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import collections,hashlib,json,re
from androidworld_policy import signature
from androidworld_policy_v3 import semantic_key

def app_state(obs):
    values=[(e['package_name'],e['class_name'],e['resource_id'],e['text'],e['content_description'],e['left'],e['top'],e['right'],e['bottom'],e['checked'],e['selected'])
        for e in obs['elements'] if e['visible'] and e['window_type']!='IME']
    return hashlib.sha256(json.dumps(sorted(values),ensure_ascii=False).encode()).hexdigest()

class Controller:
    def __init__(self):
        self.task_app=None;self.history=[];self.visits=collections.Counter();self.attempts=collections.defaultdict(collections.Counter)
        self.previous=None;self.previous_text=None;self.feedback={};self.last_verified=None;self.last_verified_action_count=-1;self.confirmation=None;self.recoveries=0;self.opened_app=None;self.pending_edits=False;self.recovery_requested=False
    @staticmethod
    def text_state(obs):return tuple((e['package_name'],e['text'],e['content_description']) for e in obs['elements'] if e['visible'] and e['window_type']!='IME')
    def observe(self,obs):
        state=app_state(obs);self.visits[state]+=1
        if self.previous is not None and self.history and 'visible_content_changed' not in self.history[-1]:
            changed=state!=self.previous or self.text_state(obs)!=self.previous_text;self.history[-1]['visible_content_changed']=changed
            self.feedback={'previous_action_changed_ui':changed}
            if not changed:self.feedback['instruction']='The last action had no visible effect. Use a different control or route.'
        return state
    def blocked(self,state):return [key for key,n in self.attempts[state].items() if n>=2]
    def should_verify(self,state):return bool(self.history) and (len(self.history)!=self.last_verified_action_count or state!=self.last_verified or self.confirmation is not None)
    def verdict(self,obs,state,verdict):
        self.last_verified=state;self.last_verified_action_count=len(self.history)
        if not verdict['complete']:
            self.confirmation=None;return 'continue'
        package=obs.get('context',{}).get('task_app',obs['package_name'])
        if self.confirmation==package:return 'complete'
        self.confirmation=package;return 'confirm'
    def recovery(self,state):
        if self.visits[state]<5 and not self.recovery_requested:return None
        self.recovery_requested=False
        self.recoveries+=1
        if self.recoveries==1:action='BACK'
        elif self.recoveries==2:action='HOME'
        else:action='STOP'
        self.feedback={'reason':'state_revisited_without_resolving_goal','recovery':action,
            'instruction':'A repeated route failed. Reinspect the UI and choose a different route.'}
        return {'action':action}
    def rejected(self,decision,obs,state,error):
        if decision:self.attempts[state][semantic_key(decision,obs)]+=1
        self.confirmation=None
        self.history.append({'action':'REJECTED','label':(decision or {}).get('target_label',(decision or {}).get('action','invalid response')),
            'reason':str(error),'visible_content_changed':False})
        self.feedback={'error':str(error),'instruction':'The action was not executed. Reinspect the fresh UI and choose another valid route.'}
    def record(self,decision,obs,state,automatic=False):
        self.attempts[state][semantic_key(decision,obs)]+=1
        self.previous=state;self.previous_text=self.text_state(obs);self.confirmation=None
        kind=decision['action']
        if kind in ('TYPE_TEXT','SET_PROGRESS'):self.pending_edits=True
        if kind=='CLICK' and re.search(r'\b(?:save|apply|submit|create|done|ok)\b|저장|적용|확인',decision.get('target_label',''),re.I):self.pending_edits=False
        if kind=='OPEN_APP':self.task_app=decision['app']['package'];self.opened_app=decision['app']['name']
        self.history.append({'action':kind,'label':decision.get('target_label',decision.get('app',{}).get('name',kind)),
            **({'text':decision['text']} if 'text' in decision else {}),
            **({'direction':decision['direction']} if 'direction' in decision else {}),'automatic_recovery':automatic})
    def already_set(self,decision,obs,state):
        self.attempts[state][semantic_key(decision,obs)]+=1
        self.feedback={'reason':'field_already_has_requested_value','instruction':'This field is already correct. Complete the remaining fields or confirm/save the form.'}
        self.history.append({'action':'NO_OP','label':decision.get('target_label',''),'reason':'already_set','visible_content_changed':False})
