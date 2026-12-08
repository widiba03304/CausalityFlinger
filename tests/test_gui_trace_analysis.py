"""Reject missing instrumentation and broken causality even if other logs look healthy."""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('trace_analysis', ROOT/'scripts/analyze-gui-trace.py')
TRACE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TRACE)
MANIFEST = json.loads((ROOT/'instrumentation/probes.json').read_text())


class TraceAnalysis(unittest.TestCase):
    def fixture(self):
        rows = []
        span = 0

        def add(layer, op, id=1, *, extra=None, out_id=None, pid=100, aux=0):
            nonlocal span
            span += 100
            base = dict(schema=1, layer=layer, op=op, span=span, pid=pid, tid=pid,
                        id_kind='event', id=id, aux=aux, out_known=int(out_id is not None),
                        out_id=out_id or 0, result_known=1, result=0)
            for phase, offset in [('IN', 0)] + ([('DATA', 1)] if extra else []) + [('OUT', 2)]:
                row = dict(base, phase=phase, mono_ns=span+offset, duration_ns=offset)
                if phase == 'DATA':
                    row.update(extra)
                rows.append(row)

        # Native unsigned vs Java signed event ID. Both must join without coercing timestamps.
        for kind, native, java in [('Motion', 0xc0000001, -1073741823),
                                   ('Key', 0xc0000002, -1073741822)]:
            timestamp = 777 if kind == 'Motion' else 778
            raw_type = 0 if kind == 'Motion' else 1
            add('InputReader', 'readBatch', timestamp,
                extra={'raw_time_ns': timestamp, 'type': raw_type, 'code': 0, 'value': 0})
            add('InputReader', 'notify' + kind, native, aux=timestamp)
            add('InputDispatcher', 'notify' + kind, native)
            add('InputDispatcher', 'publish', native)
            add('InputDispatcher', 'ack', 7, out_id=native)
            add('InputReceiver', 'dispatchInput', java)
            add('InputReceiver', 'finishInput', java)
            add('ViewRoot', 'deliverInput', java)
            add('ViewRoot', 'finishInput', java)
        add('HWUI', 'drawFrame', 42, extra={'input_id': -1073741823})
        add('SurfaceControl', 'apply', 1234)
        add('SurfaceFlinger', 'transaction', 1234)
        add('BufferQueue', 'queue', 77, out_id=21)
        add('BufferQueue', 'acquire', 77, out_id=21)
        for probe in MANIFEST:
            add(probe['layer'], probe['operation'], 9)
        return rows

    @staticmethod
    def lines(rows):
        return ['11-22 12:00:00.123  100  100 I CausalityGUI: ' +
                ' '.join(f'{k}={v}' for k, v in row.items()) for row in rows]

    def test_paired_scopes_and_signed_event_ids(self):
        report = TRACE.analyze(self.lines(self.fixture()), manifest=MANIFEST)
        self.assertTrue(report['passed'], report)
        self.assertEqual(report['input_event_chains']['motion'], [0xc0000001])
        self.assertEqual(report['input_to_frame_examples'][0]['vsync_id'], 42)
        self.assertEqual(report['matched_transaction_count'], 2)
        self.assertEqual(report['actual_timeline_examples'], [])

    def test_in_without_out_does_not_satisfy_layer_coverage(self):
        rows = [r for r in self.fixture() if not (r['layer'] == 'Skia' and r['phase'] == 'OUT')]
        report = TRACE.analyze(self.lines(rows), manifest=MANIFEST)
        self.assertFalse(report['passed'])
        self.assertIn('Skia', report['missing_layers'])
        self.assertGreater(report['capture_edge_scopes']['unfinished_in'], 0)

    def test_broken_input_ack_is_rejected(self):
        rows = self.fixture()
        for row in rows:
            if row['layer'] == 'InputDispatcher' and row['op'] == 'ack':
                row['out_known'] = 0
        report = TRACE.analyze(self.lines(rows), manifest=MANIFEST)
        self.assertFalse(report['checks']['raw_motion_to_app_and_ack'])
        self.assertFalse(report['checks']['raw_key_to_app_and_ack'])

    def test_normalized_events_without_matching_raw_input_are_rejected(self):
        rows = [r for r in self.fixture() if not (
            r['layer'] == 'InputReader' and r['op'] == 'readBatch' and r['phase'] == 'DATA')]
        report = TRACE.analyze(self.lines(rows), manifest=MANIFEST)
        self.assertTrue(report['checks']['raw_motion_to_app_and_ack'])
        self.assertFalse(report['checks']['raw_motion_timestamp_to_event_id'])
        self.assertFalse(report['passed'])

    def test_invalid_monotonic_times_rejected(self):
        rows = self.fixture()
        rows[1]['mono_ns'] = 0
        report = TRACE.analyze(self.lines(rows), manifest=MANIFEST)
        self.assertFalse(report['checks']['valid_records_and_durations'])

    def test_fixture_must_prove_actual_screen_change_and_toggle(self):
        metadata = dict(probe_pid=100, off_before_records=0, off_after_records=0,
                        counter_after_touch=1, counter_after_key=2,
                        system_processes_stable=True, crash_records=0)
        self.assertTrue(TRACE.analyze(self.lines(self.fixture()), metadata, MANIFEST)['passed'])
        metadata['off_after_records'] = 3
        report = TRACE.analyze(self.lines(self.fixture()), metadata, MANIFEST)
        self.assertFalse(report['passed'])
        self.assertFalse(report['checks']['logging_can_be_disabled_again'])


if __name__ == '__main__':
    unittest.main()
