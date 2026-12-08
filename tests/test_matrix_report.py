"""A worker failure and its propagated interruption must be distinguishable."""
import importlib.util,json,pathlib,sys,tempfile,unittest
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
spec=importlib.util.spec_from_file_location('matrix_report',ROOT/'scripts/report-full-matrix.py');reporter=importlib.util.module_from_spec(spec);spec.loader.exec_module(reporter)

class ReportTests(unittest.TestCase):
    def test_failed_matrix_is_not_reported_as_running_and_reason_is_visible(self):
        with tempfile.TemporaryDirectory() as folder:
            out=pathlib.Path(folder);models=[{'id':name,'quantization':'Q4','family':'test','size_class':'small'} for name in ('cause','other')]
            config=out/'config.json';config.write_text(json.dumps({'storage':str(out),'models':models}))
            for name,error in [('cause','A full benchmark worker failed; results remain partial'),('other','Matrix interrupted; preserving partial checkpoints')]:
                p=out/name;p.mkdir();(p/'state.json').write_text(json.dumps({'stage':'failed','error':error}))
            result,lines=reporter.report(config)
            self.assertEqual(result['status'],'failed');self.assertEqual([r['stage'] for r in result['rows']],['failed','interrupted'])
            self.assertIn('A full benchmark worker failed','\n'.join(lines))
