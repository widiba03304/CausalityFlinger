"""Same input/frame/buffer joins must survive strict negative and unsupported cases."""
import copy
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('gui_pipeline', ROOT / 'scripts/analyze-gui-pipeline.py')
PIPELINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PIPELINE)


class GuiPipeline(unittest.TestCase):
    def fixture(self, injected=False):
        rows = []
        native = 789 if injected else 0xc0000001
        java = 789 if injected else -1073741823

        def add(layer, op, ident, begin, end, *, pid=100, tid=None, aux=0,
                data=(), out=None, result=0):
            base = dict(schema=1, layer=layer, op=op, span=begin, pid=pid,
                        tid=tid or pid, id_kind='event', id=ident, aux=aux)
            rows.append(dict(base, phase='IN', mono_ns=begin, duration_ns=0,
                             out_known=0, out_id=0, result_known=0, result=0))
            for offset, extra in enumerate(data, 1):
                rows.append(dict(base, phase='DATA', mono_ns=begin + offset,
                                 duration_ns=offset, out_known=0, out_id=0,
                                 result_known=0, result=0, **extra))
            rows.append(dict(base, phase='OUT', mono_ns=end, duration_ns=end - begin,
                             out_known=int(out is not None), out_id=out or 0,
                             result_known=int(result is not None), result=result or 0))

        if injected:
            add('InputDispatcher', 'inject', 123, 10, 50, pid=200,
                data=[dict(source_event_id='123', entry_id='456')])
            add('InputDispatcher', 'splitMotion', 456, 60, 80, pid=200, out=789,
                data=[dict(split_valid='1', parent_event_id='456', child_event_id='789')])
        else:
            add('InputReader', 'notifyMotion', native, 10, 50, pid=200)
        add('InputDispatcher', 'publish', native, 100, 140, pid=200, aux=8,
            data=[dict(target_pid='100')])
        add('InputReceiver', 'dispatchInput', java, 150, 240, aux=8)
        add('ViewRoot', 'deliverInput', java, 160, 220)
        add('ViewRoot', 'finishInput', java, 210, 230)
        add('InputReceiver', 'finishInput', java, 215, 235)
        add('InputDispatcher', 'ack', 8, 250, 270, pid=200, aux=1, out=native, result=1)
        add('HWUI', 'drawFrame', 10, 300, 800, tid=101,
            data=[dict(input_id=str(java))])
        add('HWUI', 'render', 10, 310, 750, tid=101, out=7,
            data=[dict(input_id=str(java), frame_number='7', surface_id='5'),
                  dict(did_swap='1', did_draw='1', error='0', skipped='0')])
        add('SurfaceControl', 'setBuffer', 42, 400, 430, tid=101, out=7,
            data=[dict(buffer_id='9', layer_id='3')])
        # Model an explicit merge: setBuffer's transaction 42 is carried by applied transaction 43.
        add('SurfaceControl', 'apply', 43, 440, 470)
        add('SurfaceFlinger', 'transaction', 43, 480, 510, pid=300,
            data=[dict(vsync_id='10'), dict(frame_number='7'), dict(merged_transaction_id='42')])
        add('SurfaceFlinger', 'latch', 3, 520, 550, pid=300, out=7,
            data=[dict(new_buffer_latched='1', buffer_present='1', active_buffer_id='9',
                       vsync_known='1', vsync_id='20')], result=1)
        add('SurfaceFlinger', 'composite', 20, 560, 900, pid=300)
        add('RenderEngine', 'submitLayers', 55, 600, 700, pid=300, tid=301,
            data=[dict(input_buffer_id='9'), dict(gpu_fence_fd='11', completion='asynchronous')])
        add('SurfaceFlinger', 'presentFence', 20, 800, 850, pid=300, aux=99,
            data=[dict(present_fences_supported='0', present_fence_valid='0',
                       present_time_known='0', present_time_ns='-1')])
        return rows

    def test_one_input_is_joined_without_claiming_display_completion(self):
        rows = self.fixture()
        before = copy.deepcopy(rows)
        report = PIPELINE.analyze_pipeline(rows, probe_pid=100)
        self.assertTrue(report['passed'], report)
        self.assertEqual(report['input_events_with_complete_submission_chain'], 1)
        chain = report['same_input_chain_examples'][0]
        self.assertEqual(chain['origin_event_id'], 0xc0000001)
        self.assertEqual(chain['app_vsync_id'], 10)
        self.assertEqual(chain['sf_vsync_id'], 20)
        self.assertEqual(chain['buffer_id'], 9)
        self.assertEqual(chain['transaction_id'], 42)
        self.assertEqual(chain['sf_transaction_id'], 43)
        self.assertEqual(chain['display_completion']['status'], 'unsupported')
        self.assertEqual(chain['gpu_completion']['status'], 'unknown')
        self.assertEqual(report['actual_display_completion_count'], 0)
        self.assertEqual(report['actual_gpu_completion_count'], 0)
        self.assertEqual(rows, before)

    def test_unrelated_render_buffer_cannot_satisfy_pipeline(self):
        rows = self.fixture()
        for row in rows:
            if row['layer'] == 'RenderEngine' and 'input_buffer_id' in row:
                row['input_buffer_id'] = '999'
        report = PIPELINE.analyze_pipeline(rows, probe_pid=100)
        self.assertEqual(report['observed_complete_scopes_by_operation']['RenderEngine.submitLayers'], 1)
        self.assertFalse(report['passed'])
        self.assertEqual(report['same_input_chain_examples'], [])
        self.assertEqual(report['input_event_stage_counts']['new_buffer_latched'], 1)
        self.assertEqual(report['input_event_stage_counts']['renderengine_submission'], 0)

    def test_unfinished_render_scope_does_not_count_as_submission(self):
        rows = [r for r in self.fixture() if not (
            r['layer'] == 'RenderEngine' and r['phase'] == 'OUT')]
        report = PIPELINE.analyze_pipeline(rows, probe_pid=100)
        self.assertFalse(report['passed'])
        self.assertEqual(report['scope_records_excluded']['unpaired'], 1)
        self.assertEqual(report['actual_display_completion_count'], 0)

    def test_injected_source_entry_and_split_ids_are_preserved(self):
        rows = self.fixture(injected=True)
        # Reuse the source MotionEvent ID in a later injection. Its distinct queue
        # entry must not borrow the first injection's rendered frame as evidence.
        reused = copy.deepcopy([r for r in rows if r['op'] == 'inject'])
        for row in reused:
            row['span'] = 1000
            row['mono_ns'] = 1000 + row['duration_ns']
            if 'entry_id' in row:
                row['entry_id'] = '654'
        rows.extend(reused)
        report = PIPELINE.analyze_pipeline(rows, probe_pid=100)
        self.assertTrue(report['passed'], report)
        chain = report['same_input_chain_examples'][0]
        self.assertEqual(chain['origin_event_id'], 123)
        self.assertEqual(chain['dispatched_event_id'], 789)
        self.assertEqual(chain['event_lineage_ids'], [123, 456, 789])
        self.assertEqual(chain['source_scope_span'], 10)
        self.assertEqual(report['input_event_count'], 2)
        self.assertEqual(report['input_events_with_complete_submission_chain'], 1)
        self.assertEqual(report['input_event_details'][0]['kind'], 'injected')
        self.assertEqual(report['input_event_details'][1]['submission_chain_count'], 0)


if __name__ == '__main__':
    unittest.main()
