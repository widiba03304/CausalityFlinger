"""Prevent a rerun from silently comparing different tasks, weights or sampling."""
import importlib.util,json,pathlib,sys,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
spec=importlib.util.spec_from_file_location('world_comparison',ROOT/'scripts/compare-androidworld.py');comparison=importlib.util.module_from_spec(spec);spec.loader.exec_module(comparison)

class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.old=pathlib.Path(self.temp.name)/'old';self.new=pathlib.Path(self.temp.name)/'new'
        for folder in (self.old,self.new):
            self.write(folder,'evaluation-config.json',{'inference':{'seed':0}})
            self.write(folder,'inference-server.json',{'model_sha256':'same'})
            self.write(folder,'androidworld/selection.json',{'seed':30,'tasks':['Example']})
            self.write(folder,'androidworld/summary.json',{'status':'completed','completed_evaluations':1,'errors':0,
                'rows':[{'task':'Example','agent_done':True,'official_agent_success':0.,'official_goal_success':0.,'steps':1,'wall_seconds':1.}]})
            self.write(folder,'androidworld/Example/000.json',{'observation':{'elements':[{}]},'reply':{'status':'ok','decision':{'action':'DONE'}}})
    def write(self,folder,name,value):
        p=folder/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value))
    def test_mismatched_selection_weights_or_sampling_are_rejected(self):
        for name,value in [('androidworld/selection.json',{'seed':31}),('inference-server.json',{'model_sha256':'different'}),('evaluation-config.json',{'inference':{'seed':1}})]:
            path=self.new/name;original=path.read_text();self.write(self.new,name,value)
            with self.subTest(name=name),self.assertRaises(ValueError):comparison.compare(self.old,self.new)
            path.write_text(original)
    def test_partial_candidate_cannot_be_reported_as_a_complete_comparison(self):
        self.write(self.new,'androidworld/summary.json',{'status':'running'})
        with self.assertRaises(ValueError):comparison.compare(self.old,self.new)
    def test_explicit_decoding_change_is_recorded_but_sampler_change_cannot_be_excused(self):
        self.write(self.new,'evaluation-config.json',{'inference':{'seed':0,'max_output_tokens':96}})
        with self.assertRaises(ValueError):comparison.compare(self.old,self.new)
        r=comparison.compare(self.old,self.new,['max_output_tokens']);self.assertFalse(r['same_inference_settings'])
        self.assertEqual(r['inference_setting_changes']['max_output_tokens']['candidate'],96)
        self.write(self.new,'evaluation-config.json',{'inference':{'seed':1}})
        with self.assertRaises(ValueError):comparison.compare(self.old,self.new,['seed'])
    def test_pending_completion_review_is_not_a_confirmed_false_done(self):
        report=json.loads((self.new/'androidworld/summary.json').read_text());report['rows'][0]['agent_done']=False
        self.write(self.new,'androidworld/summary.json',report)
        result=comparison.compare(self.old,self.new)
        self.assertEqual(result['baseline_metrics']['false_done_tasks'],1)
        self.assertEqual(result['candidate_metrics']['false_done_tasks'],0)
    def test_fractional_goal_credit_is_not_reported_as_another_completed_task(self):
        report=json.loads((self.new/'androidworld/summary.json').read_text());row=report['rows'][0]
        row['agent_done']=False;row['official_goal_success']=1.
        report['rows'].append({**row,'task':'Composite','official_goal_success':.5})
        self.write(self.new,'androidworld/summary.json',report)
        result=comparison.metrics(self.new)
        self.assertEqual(result['official_goal_success_sum'],1.5)
        self.assertEqual(result['fully_achieved_goal_tasks'],1)
        self.assertEqual(result['partially_achieved_goal_tasks'],1)
        self.assertEqual(result['official_success_sum'],0.)
    def test_format_regeneration_is_counted_as_an_additional_model_generation(self):
        self.write(self.new,'androidworld/Example/000.json',{'observation':{'elements':[{}]},
            'reply':{'status':'ok','raw_responses':['invalid first output','valid second output'],'format_retries':1}})
        result=comparison.metrics(self.new)
        self.assertEqual(result['policy_requests'],1)
        self.assertEqual(result['model_generation_requests'],2)
        self.assertEqual(result['total_model_generation_requests'],2)

if __name__=='__main__':unittest.main()
