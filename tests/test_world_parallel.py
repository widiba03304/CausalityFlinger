"""Parallel scheduling must keep old results, avoid duplicate tasks and sum all tasks."""
import json,pathlib,sys,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'benchmarks'));sys.path.insert(0,str(ROOT/'scripts'))
from world_parallel import claim,summarize
from world_instances import slots,instance

class ParallelTests(unittest.TestCase):
    def test_same_task_cannot_be_claimed_twice_but_another_task_can(self):
        with tempfile.TemporaryDirectory() as folder:
            out=pathlib.Path(folder)
            with claim(out,'taskA') as first,claim(out,'taskA') as duplicate,claim(out,'taskB') as other:
                self.assertTrue(first);self.assertFalse(duplicate);self.assertTrue(other)
            with claim(out,'taskA') as released:self.assertTrue(released)
    def test_completed_failure_is_preserved_and_never_retried(self):
        with tempfile.TemporaryDirectory() as folder:
            out=pathlib.Path(folder);task=out/'taskA';task.mkdir();data=b'{"task":"taskA","status":"completed","official_agent_success":0}\n';(task/'result.json').write_bytes(data)
            with claim(out,'taskA') as owned:self.assertFalse(owned)
            report=summarize(out,['taskA','taskB'],{});self.assertEqual(report['attempted_tasks'],1);self.assertEqual(report['status'],'running');self.assertEqual((task/'result.json').read_bytes(),data)
    def test_aggregation_covers_all_116_once_and_retains_the_full_denominator(self):
        with tempfile.TemporaryDirectory() as folder:
            out=pathlib.Path(folder);names=[f'task{i}' for i in range(116)]
            for name in names:
                p=out/name;p.mkdir();(p/'result.json').write_text(json.dumps({'task':name,'status':'completed','official_agent_success':1 if name=='task0' else 0,'steps':1}))
            report=summarize(out,names,{})
            self.assertEqual(report['attempted_tasks'],116);self.assertEqual(report['status'],'completed');self.assertEqual(report['official_success_rate'],1/116);self.assertEqual(len({r['task'] for r in report['rows']}),116)
    def test_unscored_episode_does_not_count_as_model_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            root=pathlib.Path(folder)
            rows=[('success','completed',1),('failure','completed',0),('outage','error',None)]
            for task,status,score in rows:
                path=root/task;path.mkdir()
                (path/'result.json').write_text(json.dumps({'task':task,'status':status,'official_agent_success':score}))
            report=summarize(root,[row[0] for row in rows],{})
            self.assertEqual(report['attempted_tasks'],3)
            self.assertEqual(report['valid_official_trials'],2)
            self.assertEqual(report['evaluator_errors'],1)
            self.assertEqual(report['official_success_rate'],.5)
    def test_instances_have_distinct_state_and_namespaces_and_cover_assignments(self):
        entries=slots();self.assertEqual(len(entries),4)
        for key in ('container','avd_home','android_user_home','tmp'):self.assertEqual(len({s[key] for s in entries}),4)
        self.assertEqual(instance(3)['id'],3)
        with self.assertRaises(ValueError):instance(4)
