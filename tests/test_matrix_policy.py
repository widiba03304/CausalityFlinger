"""Native action coverage, grounding and immediate completion regressions."""
import copy,importlib.util,json,pathlib,sys,tempfile,unittest
from unittest.mock import Mock,patch
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'benchmarks'))
from matrix_policy import compile_request,parse
from matrix_matching import score
from test_androidworld_v2 import node,obs

class MatrixTests(unittest.TestCase):
    def request(self):
        o=obs(node(1,'Save'),node(2,'Message',is_editable=True,class_name='android.widget.EditText'))
        return {'goal':'Save hello','observation':o,'history':[]}
    def test_native_action_space_includes_information_answers_and_immediate_status(self):
        r=self.request();c=compile_request(r)
        for action in [{'action_type':'answer','text':'42'},{'action_type':'status','goal_status':'complete'},{'action_type':'status','goal_status':'infeasible'},
            {'action_type':'input_text','index':1,'text':'hello','clear_text':True},{'action_type':'scroll','direction':'left'},{'action_type':'navigate_back'},{'action_type':'open_app','app_name':'clock'}]:
            self.assertEqual(parse(json.dumps(action),c,r['observation'])['action_type'],action['action_type'])
    def test_invalid_coordinates_indices_truncation_and_duplicate_keys_are_rejected(self):
        r=self.request();c=compile_request(r)
        for raw in ['{"action_type":"click","index":999}','{"action_type":"click","index":true}','{"action_type":"click","x":-1,"y":3}',
            '{"action_type":"answer","text":"unfinished','{"action_type":"wait","action_type":"navigate_home"}','[{"action_type":"wait"}]']:
            with self.subTest(raw=raw),self.assertRaises((ValueError,TypeError)):parse(raw,c,r['observation'])
    def test_evaluator_fields_do_not_enter_prompt(self):
        r=self.request();r['reference']={'text':'SECRET_EXPECTED_ACTION'};r['official_goal_success']=1
        c=compile_request(r);self.assertNotIn('SECRET_EXPECTED_ACTION',c['user']);self.assertNotIn('official_goal_success',c['user'])
    def test_index_is_bound_to_the_presented_element_even_after_prompt_truncation(self):
        r=self.request();c=compile_request(r);a=parse('{"action_type":"click","index":1}',c,r['observation'])
        self.assertEqual(a['_element_id'],'w0n2')
    def test_relaxed_matching_has_both_native_and_all_reference_action_kinds(self):
        r=self.request();o=r['observation']
        for action in [{'action_type':'input_text','text':'hello'},{'action_type':'scroll','direction':'down'},{'action_type':'wait'},{'action_type':'open_app','app_name':'clock'},{'action_type':'navigate_back'},{'action_type':'navigate_home'}]:
            self.assertTrue(score({'status':'ok','action':action},o,action)['relaxed_correct'])
        self.assertTrue(score({'status':'ok','action':{'action_type':'long_press','_element_id':'w0n1'}},o,{'action_type':'long_press','x':30,'y':350})['relaxed_correct'])
        self.assertFalse(score({'status':'error'},o,{'action_type':'click','x':30,'y':350})['relaxed_correct'])
    @unittest.skipUnless(importlib.util.find_spec('android_env'),'Native wrapper also tested inside benchmark environment')
    def test_done_returns_on_first_observation_without_verifier_or_wait(self):
        from run_world_full import NativeActor
        with tempfile.TemporaryDirectory() as folder:
            a=NativeActor(Mock(), 'test', pathlib.Path(folder), [])
            o=self.request()['observation'];o['consistency']='STABLE_BRACKETED';a.capture=Mock(return_value=o)
            with patch('run_world_full.infer',return_value={'status':'ok','image_input':{'count':1},'agent_core':'androidworld-v1','action':{'action_type':'status','goal_status':'complete','_termination':'model_complete'}}) as call:
                done,row=a.step('Already done')
            self.assertTrue(done);self.assertEqual(call.call_count,1);self.assertEqual(a.capture.call_count,1);self.assertEqual(row['completion_model_calls'],0);a.env.execute_action.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec('android_env'), 'Requires AndroidWorld actuation')
    def test_answer_submits_text_and_returns_done_in_the_same_step(self):
        from run_world_full import NativeActor

        with tempfile.TemporaryDirectory() as folder:
            actor = NativeActor(Mock(), 'test', pathlib.Path(folder), [])
            observation = self.request()['observation']
            observation['consistency'] = 'STABLE_BRACKETED'
            actor.capture = Mock(return_value=observation)
            action = {'action_type': 'answer', 'text': '42'}
            reply = {'status': 'ok', 'image_input': {'count': 1}, 'agent_core': 'androidworld-v1',
                     'action': {**action, '_termination': 'model_answer'}}
            with patch('run_world_full.infer', return_value=reply) as infer:
                done, row = actor.step('How many?')
            self.assertTrue(done)
            infer.assert_called_once()
            actor.env.execute_action.assert_called_once()
            self.assertEqual(actor.env.execute_action.call_args.args[0].text, '42')
            self.assertEqual(row['executed_action'], action)
            self.assertIn('immediately ends the episode', compile_request({**self.request(), 'feedback': infer.call_args.args[5]})['system'])

    @unittest.skipUnless(importlib.util.find_spec('android_env'), 'Requires AndroidWorld reset types')
    def test_reset_does_not_block_on_tree_and_restores_official_tree_reader(self):
        from run_world_full import NativeActor

        with tempfile.TemporaryDirectory() as folder:
            env = Mock()
            reader = env.controller.get_a11y_forest
            reader.side_effect = RuntimeError('Could not get a11y tree.')
            env.reset.side_effect = lambda **_: env.controller.get_a11y_forest()
            actor = NativeActor(env, 'test', pathlib.Path(folder), [])
            actor.reset(go_home=True)
            env.reset.assert_called_once_with(go_home=True)
            reader.assert_not_called()
            self.assertIs(env.controller.get_a11y_forest, reader)

    @unittest.skipUnless(importlib.util.find_spec('android_env'), 'Requires AndroidWorld episode types')
    def test_observation_failure_with_no_model_response_is_unscored(self):
        from run_world_full import NativeActor, NoModelInference

        with tempfile.TemporaryDirectory() as folder:
            actor = NativeActor(Mock(), 'test', pathlib.Path(folder), [])
            with patch.object(actor, 'capture', side_effect=TimeoutError('NO_FRESH_ACCESSIBILITY_EMISSION')), patch(
                    'run_world_full.infer') as infer:
                done, _ = actor.step('Tap Save', max_steps=2)
                self.assertFalse(done)
                with self.assertRaisesRegex(NoModelInference, 'NO_FRESH_ACCESSIBILITY_EMISSION'):
                    actor.step('Tap Save', max_steps=2)
            infer.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec('android_env'), 'Requires AndroidWorld episode types')
    def test_invalid_model_output_remains_a_scored_attempt(self):
        from run_world_full import NativeActor

        with tempfile.TemporaryDirectory() as folder:
            actor = NativeActor(Mock(), 'test', pathlib.Path(folder), [])
            observation = self.request()['observation']
            observation['consistency'] = 'STABLE_BRACKETED'
            reply = {'status': 'error', 'image_input': {'count': 1}, 'raw_response': '{', 'error': 'Invalid JSON'}
            with patch.object(actor, 'capture', return_value=observation), patch('run_world_full.infer', return_value=reply):
                done, _ = actor.step('Tap Save', max_steps=1)
            self.assertFalse(done)
            self.assertEqual(actor.model_calls, 1)

    @unittest.skipUnless(importlib.util.find_spec('android_env'), 'Requires AndroidWorld actuation')
    def test_shared_scroll_reports_observed_effect_before_answer(self):
        from android_world.env import adb_utils
        from run_world_full import NativeActor

        viewport=obs(node(1,'List',is_scrollable=True,actions=[{'id':4096}],
                          bounds_in_screen={'left':0,'top':300,'right':1080,'bottom':1700}))
        viewport['consistency']='STABLE_BRACKETED';viewport['context']={'modal':False}
        model_calls=[]

        def predict(model, observation, goal, history, apps, feedback, **unused):
            request={'goal':goal,'observation':observation,'history':history,'feedback':feedback}
            compiled=compile_request(request);model_calls.append(json.loads(compiled['user']))
            raw=('{"action_type":"scroll","direction":"down","index":0}' if len(model_calls)==1
                 else '{"action_type":"answer","text":"Found it"}')
            return {'status':'ok','image_input':{'count':1},'agent_core':compiled['version'],'raw_response':raw,
                    'action':parse(raw,compiled,observation)}

        with tempfile.TemporaryDirectory() as folder:
            actor=NativeActor(Mock(),'test',pathlib.Path(folder),[])
            with patch.object(actor,'capture',return_value=viewport), patch('run_world_full.infer',side_effect=predict), patch.object(
                    adb_utils,'issue_generic_request') as swipe, patch.object(adb_utils,'check_ok'):
                self.assertFalse(actor.step('Find it')[0])
                self.assertTrue(actor.step('Find it')[0])
            swipe.assert_called_once()
            self.assertEqual(model_calls[0]['elements'][0]['scroll_directions'],['down'])
            self.assertIs(model_calls[1]['previous_actions'][0]['visible_content_changed'],False)
            self.assertEqual(actor.termination,'model_answer')
            actor.env.execute_action.assert_called_once()

    def test_empty_accessibility_stream_returns_a_fresh_screenshot(self):
        from PIL import Image
        from androidworld_runtime import FreshObserver

        env = Mock()
        env.controller._servicer = Mock()
        observer = FreshObserver(env, screenshot_fallback=True)
        frame = Image.new('RGB', (1080, 2400))
        with patch.object(observer, 'screenshot', return_value=frame) as screenshot:
            observation, pixels, forest = observer.fresh(timeout=0)
        screenshot.assert_called_once()
        self.assertIs(pixels, frame)
        self.assertEqual(observation['consistency'], 'SCREENSHOT_ONLY')
        self.assertEqual(observation['capture']['accessibility_status'], 'NO_FRESH_ACCESSIBILITY_EMISSION')
        self.assertEqual(observation['elements'], [])
        self.assertEqual(forest, {'windows': []})

    @unittest.skipUnless(importlib.util.find_spec('android_env'), 'Requires AndroidWorld UIAutomator')
    def test_text_backend_can_read_a_secondary_tree_during_forwarder_outage(self):
        from PIL import Image
        from androidworld_runtime import FreshObserver

        observer = FreshObserver(Mock(), screenshot_fallback=True)
        frame = Image.new('RGB', (1080, 2400))
        xml = ('<hierarchy><node text="Save" class="android.widget.Button" package="example" '
               'enabled="true" clickable="true" bounds="[10,20][120,100]"/></hierarchy>')
        with patch.object(observer, 'screenshot', return_value=frame), patch(
                'android_world.env.adb_utils.uiautomator_dump', return_value=xml):
            observation, _, _ = observer.fresh_text()
        self.assertEqual(observation['capture']['source'], 'uiautomator_pixel_bracket')
        self.assertEqual(observation['elements'][0]['text'], 'Save')

    @unittest.skipUnless(importlib.util.find_spec('android_env'), 'Requires AndroidWorld actuation')
    def test_coordinate_inference_continues_during_accessibility_outage(self):
        from PIL import Image
        from run_world_full import NativeActor

        for changed in (False, True):
            with self.subTest(changed=changed), tempfile.TemporaryDirectory() as folder:
                actor = NativeActor(Mock(), 'test', pathlib.Path(folder), [], screenshot_fallback=True)
                frame = Image.new('RGB', (1080, 2400))
                frames = [frame, Image.new('RGB', frame.size, 'white') if changed else frame]
                reply = {'status': 'ok', 'image_input': {'count': 1},'agent_core':'androidworld-v1',
                         'action': {'action_type': 'click', 'x': 40, 'y': 400}}
                with patch.object(actor.observer, 'screenshot', side_effect=frames), patch(
                        'run_world_full.infer', return_value=reply) as infer, patch(
                        'android_world.env.actuation.execute_adb_action') as dispatch:
                    done, row = actor.step('Tap the visible button')
                self.assertFalse(done)
                infer.assert_called_once()
                self.assertEqual(infer.call_args.args[1]['elements'], [])
                self.assertTrue(infer.call_args.args[5]['use_screen_coordinates'])
                if changed:
                    self.assertEqual(row['error'], 'PREFLIGHT_SCREEN_CHANGED')
                    dispatch.assert_not_called()
                else:
                    self.assertEqual(row['control_status'], 'EXECUTED')
                    self.assertEqual(dispatch.call_args.args[0].x, 40)
                    self.assertEqual(dispatch.call_args.args[0].y, 400)

    @unittest.skipUnless(importlib.util.find_spec('android_env'), 'Requires AndroidWorld actuation')
    def test_tree_index_is_rejected_when_accessibility_drops_before_actuation(self):
        from PIL import Image
        from androidworld_runtime import AccessibilityUnavailable
        from run_world_full import NativeActor

        with tempfile.TemporaryDirectory() as folder:
            env = Mock()
            env.controller._servicer = Mock()
            actor = NativeActor(env, 'test', pathlib.Path(folder), [], screenshot_fallback=True)
            observation = self.request()['observation']
            observation['consistency'] = 'STABLE_BRACKETED'
            frame = Image.new('RGB', (1080, 2400))
            reply = {'status': 'ok', 'image_input': {'count': 1},'agent_core':'androidworld-v1',
                     'action': {'action_type': 'click', 'index': 0, '_element_id': 'w0n1'}}
            with patch.object(actor.observer, 'fresh_bracket', side_effect=[
                    (observation, frame, {'windows': []}), AccessibilityUnavailable('stream disconnected')]), patch.object(
                    actor.observer, 'screenshot', return_value=frame), patch(
                    'run_world_full.infer', return_value=reply), patch(
                    'android_world.env.actuation.execute_adb_action') as dispatch:
                _, row = actor.step('Tap save')
            self.assertEqual(row['error'], 'PREFLIGHT_ACCESSIBILITY_REQUIRED_FOR_INDEX')
            dispatch.assert_not_called()
if __name__=='__main__':unittest.main()
