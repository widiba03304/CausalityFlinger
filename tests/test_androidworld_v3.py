"""Contract semantics, permission masking, bounded escape, and evidence verification."""
import copy,json,pathlib,re,sys,unittest,tempfile
from unittest.mock import Mock
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'benchmarks'))
from androidworld_policy import observe,signature
from androidworld_policy_v3 import compile_request,parse,decorate,semantic_key,target_state
from androidworld_control_v3 import Controller,app_state
from androidworld_runtime import rebind
from test_androidworld_v2 import node,obs

class V3Tests(unittest.TestCase):
    def req(self,o=None,**kw):
        return {'observation':o if o is not None else obs(node(1,'Name',is_editable=True,class_name='android.widget.EditText'),node(2,'Apply')),
            'goal':'Fill the example form','apps':[{'id':'a0','name':'example','package':'test.app','activity':'test.app/.Main'},{'id':'a1','name':'other','package':'other.app','activity':'other.app/.Main'}],**kw}
    def test_native_object_and_single_object_array_preserve_the_same_action(self):
        p=compile_request(self.req())['payload']
        expected=parse('{"action":"TYPE_TEXT","target":"t0","text":"hello"}',p)
        self.assertEqual(parse('[{"action":"TYPE_TEXT","target_id":"t0","text":"hello"}]',p),expected)
    def test_multi_action_and_ambiguous_keys_are_not_silently_repaired(self):
        p=compile_request(self.req())['payload']
        for raw in ['[{"action":"BACK"},{"action":"HOME"}]','{"action":"CLICK","target":"t0","target_id":"t1"}','{"action":"CLICK","target":"t0","target":"t1"}','{"action":"TYPE_TEXT","target":"t1","text":"x"}']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):parse(raw,p)
    def test_permission_modal_preserves_task_app_and_disallows_open_app(self):
        f={'windows':[{'is_active':True,'window_type':'TYPE_APPLICATION','bounds_in_screen':{'left':0,'top':700,'right':1080,'bottom':1600},
            'tree':{'nodes':[node(1,'Allow',package_name='com.android.permissioncontroller')]}}]}
        o=decorate(observe(f,1080,2400,'t'),f,'test.app');c=compile_request(self.req(o))
        self.assertTrue(o['context']['permission_prompt']);self.assertEqual(o['context']['task_app'],'test.app')
        self.assertNotIn('OPEN_APP',json.loads(c['user'])['allowed_actions'])
        self.assertIsNone(re.fullmatch(c['regex'],'{"action":"OPEN_APP","target":"a0"}'))
    def test_current_app_relaunch_is_not_an_available_action(self):
        c=compile_request(self.req());self.assertEqual([a['id'] for a in c['payload']['apps']],['a1'])
    def test_container_with_real_child_controls_is_removed(self):
        parent=node(0,'',class_name='android.widget.LinearLayout',child_ids=[1]);child=node(1,'Save')
        o=observe({'windows':[{'is_active':True,'window_type':'TYPE_APPLICATION','tree':{'nodes':[parent,child]}}]},1080,2400,'t')
        c=compile_request(self.req(o));self.assertEqual([t['label'] for t in c['payload']['targets']],['Save'])
    def test_failed_semantic_action_is_masked_without_blocking_back(self):
        r=self.req();p=compile_request(r)['payload'];d=parse('{"action":"CLICK","target":"t1"}',p)
        r['blocked_actions']=[semantic_key(d,r['observation'])];c=compile_request(r)
        self.assertIsNone(re.fullmatch(c['regex'],'{"action":"CLICK","target":"t1"}'))
        self.assertIsNotNone(re.fullmatch(c['regex'],'{"action":"BACK"}'))
        with self.assertRaises(ValueError):parse('{"action":"CLICK","target":"t1"}',c['payload'])
    def test_text_is_json_escaped_and_stays_one_action(self):
        c=compile_request(self.req());raw=json.dumps({'action':'TYPE_TEXT','target':'t0','text':'a "b"\nnext'},separators=(',',':'))
        self.assertIsNotNone(re.fullmatch(c['regex'],raw));self.assertEqual(parse(raw,c['payload'])['text'],'a "b"\nnext')
    def test_editable_field_uses_focus_and_type_macro_not_repeated_focus_clicks(self):
        c=compile_request(self.req())
        self.assertIsNone(re.fullmatch(c['regex'],'{"action":"CLICK","target":"t0"}'))
        with self.assertRaises(ValueError):parse('{"action":"CLICK","target":"t0"}',c['payload'])
    def test_verification_requires_current_evidence_and_rejects_hallucinated_ids(self):
        c=compile_request(self.req(phase='verify'));p=c['payload']
        self.assertEqual(parse('{"complete":true,"evidence":["t1"]}',p)['complete'],True)
        for raw in ['{"complete":true,"evidence":[]}','{"complete":true,"evidence":["t999"]}','{"complete":"true","evidence":["t1"]}']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):parse(raw,p)
    def test_completion_checks_run_after_actions_without_done_proposal(self):
        c=Controller();o=self.req()['observation'];s=app_state(o);c.record({'action':'BACK'},o,s)
        self.assertTrue(c.should_verify(s));self.assertEqual(c.verdict(o,s,{'complete':True,'evidence':['t1']}),'confirm')
        self.assertTrue(c.should_verify(s));self.assertEqual(c.verdict(o,s,{'complete':True,'evidence':['t1']}),'complete')
    def test_negative_fresh_verdict_resets_completion_confirmation(self):
        c=Controller();o=self.req()['observation'];s=app_state(o)
        c.verdict(o,s,{'complete':True,'evidence':['t1']});c.verdict(o,s,{'complete':False,'evidence':[]})
        self.assertEqual(c.verdict(o,s,{'complete':True,'evidence':['t1']}),'confirm')
    def test_completion_with_wrong_user_value_is_rejected_even_with_valid_evidence_id(self):
        c=compile_request(self.req(obs(node(1,'Saved message: river')),phase='verify',required_literals=['zebra']))
        r=parse('{"complete":true,"evidence":["t0"]}',c['payload'])
        self.assertFalse(r['complete']);self.assertEqual(r['rejected_completion']['missing_user_literals'],['zebra'])
    def test_required_values_cannot_be_invented_by_the_extractor(self):
        c=compile_request(self.req(phase='requirements'));self.assertIsNotNone(re.fullmatch(c['regex'],'{"required_literals":[]}'))
        with self.assertRaises(ValueError):parse('{"required_literals":["fabricated"]}',c['payload'])
    def test_requirements_grammar_cannot_copy_the_entire_instruction(self):
        r=self.req(phase='requirements');r['goal']='Save the message zebra.';c=compile_request(r)
        self.assertEqual(c['payload']['candidates'],['zebra'])
        self.assertIsNone(re.fullmatch(c['regex'],'{"required_literals":["Save the message zebra."]}'))
    def test_explicit_quoted_literal_keeps_case_sensitive_proof(self):
        r=self.req(obs(node(1,'Saved value: river')),phase='verify');r['goal']='Save "RIVER".'
        c=compile_request(r);self.assertFalse(parse('{"complete":true,"evidence":["t0"]}',c['payload'])['complete'])
    def test_operation_instructions_are_not_misclassified_as_literal_data(self):
        r=self.req(phase='requirements');r['goal']='Start the operation and leave it running.'
        self.assertEqual(compile_request(r)['payload']['candidates'],[])
    def test_readonly_status_change_and_each_new_action_trigger_completion_checks(self):
        c=Controller();o=obs(node(1,'Save'),node(3,'Not saved',is_clickable=False,class_name='android.widget.TextView'));s=app_state(o);geometry=signature(o)
        c.record({'action':'BACK'},o,s);c.verdict(o,s,{'complete':False,'evidence':[]})
        c.record({'action':'BACK'},o,s)
        self.assertTrue(c.should_verify(s))
        after=copy.deepcopy(o);after['elements'][1]['text']='Saved value';self.assertEqual(signature(after),geometry);self.assertNotEqual(app_state(after),s)
        c.observe(after);self.assertTrue(c.history[-1]['visible_content_changed'])
    def test_keyboard_suggestions_do_not_reset_app_repeat_detection(self):
        o=self.req()['observation'];after=copy.deepcopy(o)
        after['elements'].append({**o['elements'][0],'element_id':'ime1','parent_id':'','window_type':'IME','text':'new suggestion'})
        self.assertEqual(app_state(o),app_state(after))
        c=Controller();s=c.observe(o);d={'action':'CLICK','element_id':o['elements'][1]['element_id']}
        c.record(d,o,s);c.record(d,o,s)
        self.assertTrue(c.blocked(c.observe(after)))
    def test_delete_completion_does_not_require_the_removed_name_to_remain(self):
        r=self.req(obs(node(1,'Deletion complete')),phase='verify',required_literals=['report.txt']);r['goal']='Delete report.txt.'
        c=compile_request(r);self.assertTrue(parse('{"complete":true,"evidence":["t0"]}',c['payload'])['complete'])
        r['observation']=obs(node(1,'report.txt'));c=compile_request(r)
        self.assertFalse(parse('{"complete":true,"evidence":["t0"]}',c['payload'])['complete'])
    def test_unsaved_edited_form_cannot_be_verified_as_saved(self):
        o=self.req()['observation'];o['context']={'pending_edits':True,'modal':False};r=self.req(o,phase='verify');r['goal']='Save the form.'
        c=compile_request(r);self.assertFalse(parse('{"complete":true,"evidence":["t1"]}',c['payload'])['complete'])
    def test_already_correct_field_is_counted_for_masking_without_dirtying_it(self):
        c=Controller();o=self.req()['observation'];s=app_state(o);d={'action':'TYPE_TEXT','element_id':'w0n1','text':'Name'}
        c.already_set(d,o,s);c.already_set(d,o,s)
        self.assertTrue(c.blocked(s));self.assertFalse(c.pending_edits)
    def test_repeated_state_escalates_to_real_recovery_instead_of_infinite_blocking(self):
        c=Controller();o=self.req()['observation'];s=app_state(o)
        for _ in range(4):c.observe(o);self.assertIsNone(c.recovery(s))
        c.observe(o);self.assertEqual(c.recovery(s)['action'],'BACK');self.assertEqual(c.recovery(s)['action'],'HOME');self.assertEqual(c.recovery(s)['action'],'STOP')
    def test_clock_only_label_update_preserves_unique_control_but_not_default_policy(self):
        before=obs(node(1,'00:-33',content_description='00:-33',class_name='android.widget.TextView'));after=copy.deepcopy(before)
        before['elements'][0]['resource_id']=after['elements'][0]['resource_id']='test.app:id/readout'
        after['elements'][0]['text']=after['elements'][0]['content_description']='00:-32'
        d={'action':'CLICK','element_id':'w0n1'}
        with self.assertRaises(ValueError):rebind(d,before,after)
        self.assertEqual(rebind(d,before,after,allow_clock_updates=True)['text'],'00:-32')
        for field,value in [('text','Delete'),('editable',True),('selected',True),('top',700)]:
            changed=copy.deepcopy(after);changed['elements'][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):rebind(d,before,changed,allow_clock_updates=True)
        duplicate=copy.deepcopy(after);duplicate['elements'].append(copy.deepcopy(duplicate['elements'][0]))
        with self.assertRaises(ValueError):rebind(d,before,duplicate,allow_clock_updates=True)
    def test_rejected_actions_are_masked_and_control_errors_request_bounded_recovery(self):
        c=Controller();o=self.req()['observation'];s=app_state(o);d={'action':'CLICK','element_id':'w0n2'}
        c.rejected(d,o,s,'STALE_OR_AMBIGUOUS_TARGET');c.rejected(d,o,s,'STALE_OR_AMBIGUOUS_TARGET')
        self.assertTrue(c.blocked(s));self.assertFalse(c.pending_edits);self.assertEqual(c.history[-1]['action'],'REJECTED')
        for expected in ('BACK','HOME','STOP'):
            c.recovery_requested=True;self.assertEqual(c.recovery('new changing screen')['action'],expected)
        self.assertFalse(c.recovery_requested)
    def test_three_preflight_failures_execute_recovery_instead_of_ending_episode(self):
        from run_androidworld_v3 import LiveAgent
        with tempfile.TemporaryDirectory() as folder:
            a=LiveAgent.__new__(LiveAgent);a.folder=pathlib.Path(folder);a.count=0;a.errors=0;a.termination='budget';a.requirements=[];a.control=Controller();a.last_preflight=None
            o=decorate(self.req()['observation'],{'windows':[]});o['consistency']='STABLE_BRACKETED'
            a.capture=lambda _:copy.deepcopy(o);a.log=lambda *args:None
            d={'action':'CLICK','element_id':'w0n2','target_label':'Apply'}
            a.request=lambda obs,goal,state,phase:({'status':'ok','verification':{'complete':False,'evidence':[]}} if phase=='verify' else {'status':'ok','decision':d})
            a.execute=Mock(side_effect=ValueError('STALE_OR_AMBIGUOUS_TARGET'))
            for _ in range(3):
                done,row=a.step('Fill the form');self.assertFalse(done);self.assertEqual(row['control_status'],'REOBSERVE')
            self.assertTrue(row['recovery_scheduled'])
            a.execute=Mock(return_value=({'kind':'BACK'},o))
            done,row=a.step('Fill the form');self.assertFalse(done);self.assertEqual(row['control_status'],'RECOVERY_EXECUTED')
            self.assertEqual(a.execute.call_args.args[0],{'action':'BACK'})
    def test_clickable_row_exposes_its_nonclickable_switch_state(self):
        parent=node(0,'Wi-Fi',child_ids=[1]);switch=node(1,'',class_name='android.widget.Switch',is_clickable=False,is_checkable=True,is_checked=True)
        o=obs(parent,switch);c=compile_request(self.req(o));t=json.loads(c['user'])['targets'][0]
        self.assertTrue(t['checked']);self.assertEqual(t['toggle_role'],'Switch')
        o['elements'][1]['checked']=False
        self.assertFalse(compile_request(self.req(o))['payload']['targets'][0]['checked'])
        # A row cannot borrow a sibling switch or a separately clickable child's state.
        o['elements'][1]['parent_id']='';self.assertNotIn('checked',compile_request(self.req(o))['payload']['targets'][0])
        self.assertIn('checked=false',compile_request(self.req(o))['payload']['screen_text'][0])
        o['elements'][1]['parent_id']='w0n0';o['elements'][1]['clickable']=True
        self.assertNotIn('checked',target_state(o['elements'][0],o))
    def test_multiple_embedded_toggles_are_observed_without_guessing_parent_state(self):
        o=obs(node(0,'Controls',child_ids=[1,2]),node(1,'First',is_clickable=False,is_checkable=True,is_checked=True),node(2,'Second',is_clickable=False,is_checkable=True))
        c=compile_request(self.req(o));self.assertNotIn('checked',c['payload']['targets'][0])
        self.assertTrue(any('First checked=true' in x for x in c['payload']['screen_text']))
        self.assertTrue(any('Second checked=false' in x for x in c['payload']['screen_text']))
    def test_selected_tabs_and_available_range_values_survive_model_projection(self):
        o=obs(node(1,'Tab',is_selected=True),node(2,'Level',class_name='android.widget.SeekBar',range_info={'min':0,'max':100,'current':80}))
        c=compile_request(self.req(o));self.assertTrue(c['payload']['targets'][0]['selected']);self.assertEqual(c['payload']['targets'][1]['range']['current'],80)
    def test_preflight_rejects_toggle_state_change_before_any_input(self):
        from run_androidworld_v3 import LiveAgent
        o=obs(node(0,'Wi-Fi',child_ids=[1]),node(1,'',is_clickable=False,is_checkable=True,is_checked=True));o=decorate(o,{'windows':[]});o['consistency']='STABLE_BRACKETED'
        fresh=copy.deepcopy(o);fresh['elements'][1]['checked']=False
        a=LiveAgent.__new__(LiveAgent);a.capture=lambda key:fresh;a.executor=Mock();a.control=Controller()
        with self.assertRaisesRegex(ValueError,'PREFLIGHT_CONTROL_STATE_CHANGED'):a.execute({'action':'CLICK','element_id':'w0n0'},o,'test',app_state(o))
        a.executor.execute.assert_not_called()

if __name__=='__main__':unittest.main()
