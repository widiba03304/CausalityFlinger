"""Reference actions and scoring must follow the pinned public evaluator exactly."""
import copy,importlib.util,json,pathlib,sys,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'benchmarks'))
from reference_control_policy import compile_request,parse,user_message

class PromptTests(unittest.TestCase):
    def test_low_includes_goal_and_full_author_history_without_current_answer(self):
        ep={'episode':{'goal':'Rename a folder','step_instructions':['Open app','Enter name']},'step_pams':[{'action':'open','text':'Files'},{'action':'type','text':'SECRET_ANSWER'}]}
        prompt=user_message(ep,1,'low');self.assertIn('Rename a folder',prompt);self.assertIn('Enter name',prompt);self.assertIn('Files',prompt);self.assertNotIn('SECRET_ANSWER',prompt)
        compiled=compile_request({'goal':prompt,'observation':{'width':1080,'height':2400}})
        self.assertIn('1080x2400',compiled['system']);self.assertNotIn('SECRET_ANSWER',compiled['user']);self.assertEqual(compiled['schema']['required'],['action'])
    def test_parser_keeps_reference_text_and_swipe_without_native_input_side_effects(self):
        for action in [{'action':'type','text':'hello'},{'action':'swipe','coordinate':[10,90],'coordinate2':[10,10]},{'action':'system_button','button':'Back'}]:self.assertEqual(parse(json.dumps(action)),action)
        with self.assertRaises(ValueError):parse('{"action":"click"}')

@unittest.skipUnless(importlib.util.find_spec('numpy'),'Run evaluator checks in benchmark environment')
class ReferenceMetricTests(unittest.TestCase):
    def test_exact_parity_with_vendor_metric_including_tolerance_and_text(self):
        from reference_control_metrics import score,UPSTREAM
        cases=[({'action':'click','coordinate':[91,150]},{'action':'click','coordinate':[150,150],'candidate_bbox':[[100,100,200,200]]}),
               ({'action':'click','coordinate':[250,150]},{'action':'click','coordinate':[150,150],'candidate_bbox':[]}),
               ({'action':'type','text':' HELLO '},{'action':'type','text':'hello world'}),
               ({'action':'open','text':'wrong'},{'action':'open','text':'Files'}),
               ({'action':'swipe','coordinate':[500,900],'coordinate2':[500,100]},{'action':'swipe','direction':'up'})]
        for pred,gt in cases:
            with self.subTest(pred=pred):
                original=copy.deepcopy(gt);expected=UPSTREAM.evaluate_android_control_action(pred,gt,1080,2400,1080,2400);actual=score({'status':'ok','action':pred},gt,1080,2400)
                self.assertEqual((actual['type_match'],actual['step_success']),expected);self.assertEqual(gt,original)
    def test_invalid_output_remains_in_full_denominator_as_failure(self):
        from reference_control_metrics import score
        result=score({'status':'error'},{'action':'type','text':'hi'},1080,2400);self.assertFalse(result['step_success']);self.assertTrue(result['parse_error'])

@unittest.skipUnless(importlib.util.find_spec('android_world'),'Use real upstream aggregation in benchmark environment')
class WorldNativeAggregationTests(unittest.TestCase):
    def test_transport_retry_moves_only_invalid_adb_attempt_and_checkpoint(self):
        from recover_world_transport import archive_errors
        with tempfile.TemporaryDirectory() as folder:
            out=pathlib.Path(folder)
            attempts={
                'scored_zero':(0.,None),
                'scored_success':(1.,None),
                'offline':(None,'adb: device offline'),
                'missing':(None,"adb: device 'emulator-5554' not found"),
                'oracle_error':(None,'database unavailable'),
            }
            for name,(score,error) in attempts.items():
                task=out/name;task.mkdir()
                (task/'official-metadata.json').write_text(json.dumps(
                    {'task_template':name,'is_successful':score,'exception_info':error}))
                checkpoint=out/'official-checkpoints'/name;checkpoint.mkdir(parents=True)
                (checkpoint/'episode.pkl.gz').write_bytes(name.encode())
            archive,retry=archive_errors(out,attempts)
            self.assertEqual(retry,['offline','missing'])
            for name in attempts:
                location=archive if name in retry else out
                self.assertEqual((location/'official-checkpoints'/name/'episode.pkl.gz').read_bytes(),name.encode())
                self.assertEqual((out/name).exists(),name not in retry)
            self.assertEqual(archive_errors(out,attempts),(None,[]))

    def test_only_known_pre_action_fixture_failures_are_retryable(self):
        from recover_world_transport import retry_reason
        a11y='in get_a11y_forest\nagent.reset(start_on_home_screen)\nRuntimeError: Could not get a11y tree.'
        sms='File "/test/single/sms.py", line 103, in initialize_task\nself._get_received_messages(env.controller)[0]\nIndexError: list index out of range'
        self.assertEqual(retry_reason('VlcCreateTwoPlaylists',a11y),'accessibility_reset')
        self.assertEqual(retry_reason('SimpleSmsReplyMostRecent',sms),'sms_fixture_missing')
        self.assertIsNone(retry_reason('OtherTask',sms))
        self.assertIsNone(retry_reason('VlcCreateTwoPlaylists',a11y.replace('agent.reset','agent.step')))

    def test_real_official_runner_and_checkpointer_api_without_an_emulator(self):
        from android_world import suite_utils,checkpointer
        from android_world.agents import base_agent
        from types import SimpleNamespace
        from unittest.mock import Mock
        task=SimpleNamespace(name='ClockStopWatchRunning',goal='Fixture goal',complexity=1.,start_on_home_screen=False,params={'seed':30},initialize_task=Mock(),is_successful=Mock(return_value=1.),tear_down=Mock())
        agent=SimpleNamespace(env=Mock(),name='fixture',reset=Mock(),set_max_steps=Mock(),step=Mock(return_value=base_agent.AgentInteractionResult(True,{})))
        with tempfile.TemporaryDirectory() as folder:
            suite=suite_utils.Suite({task.name:[task]});suite.suite_family='android_world';cp=checkpointer.IncrementalCheckpointer(folder)
            result=suite_utils.run(suite,agent,checkpointer=cp,process_episodes_fn=lambda *a,**k:None)
            self.assertEqual(len(result),1);self.assertEqual(result[0]['is_successful'],1.);self.assertEqual(cp.load()[0]['is_successful'],1.);task.initialize_task.assert_called_once();task.tear_down.assert_called_once()
    def test_official_aggregator_excludes_nan_errors_and_reports_them(self):
        from run_world_reference import aggregate
        with tempfile.TemporaryDirectory() as folder:
            out=pathlib.Path(folder);names=['taskA','taskB','taskC']
            for name,success,error in [('taskA',1.,None),('taskB',0.,None),('taskC',None,'infrastructure failure')]:
                p=out/name;p.mkdir();(p/'official-metadata.json').write_text(json.dumps({'task_template':name,'is_successful':success,'exception_info':error,'episode_length':1,'run_time':1.}))
            aggregate(out,names);summary=json.loads((out/'summary.json').read_text());self.assertEqual(summary['official_success_rate'],.5);self.assertEqual(summary['valid_official_trials'],2);self.assertEqual(summary['evaluator_errors'],1)
