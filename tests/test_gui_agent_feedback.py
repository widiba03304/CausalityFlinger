"""Action attribution must not equate event handling or unrelated redraws with success."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('agent_feedback', ROOT/'scripts/gui-agent-feedback.py')
FEEDBACK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FEEDBACK)


class AgentFeedbackTests(unittest.TestCase):
    action = dict(action_id='test', kind='tap', x=20, y=30, display_id=0,
                  expected_package='com.example.probe')

    def fixture(self, *, receiver_pid=100, frame_input=42, ack_seq=7):
        lines = ['100.000000 500 500 I CausalityAction: schema=agent1 action_id=test phase=BEGIN']
        stamp = 100001000000

        def scope(layer, op, id, aux=0, pid=500, data=None, out_id=None, result=0):
            nonlocal stamp
            stamp += 1000
            for phase, offset in [('IN', 0)]+([('DATA', 1)] if data else [])+[('OUT', 2)]:
                row = dict(schema=1, layer=layer, op=op, phase=phase, span=stamp,
                           mono_ns=stamp+offset, pid=pid, tid=pid, id_kind='event', id=id, aux=aux,
                           out_known=int(out_id is not None), out_id=out_id or 0,
                           result_known=int(phase=='OUT'), result=result, duration_ns=offset)
                if phase == 'DATA':
                    row.update(data)
                lines.append('100.001000 500 500 I CausalityGUI: '+
                             ' '.join(f'{k}={v}' for k,v in row.items()))
        for eid, action in [(42, 0), (43, 1)]:
            scope('InputDispatcher', 'inject', eid, data=dict(event_type=2, display_id=0,
                  x=20, y=30, action=action, result_scope='requested_sync'))
        scope('InputDispatcher', 'publish', 42, aux=7)
        scope('InputReceiver', 'dispatchInput', 42, aux=7, pid=receiver_pid)
        scope('ViewRoot', 'deliverInput', 42, pid=100, data=dict(package='com.example.probe'))
        scope('InputDispatcher', 'ack', ack_seq, out_id=42, result=1)
        scope('HWUI', 'drawFrame', 88, pid=100, data=dict(input_id=frame_input))
        scope('HWUI', 'render', 88, pid=100, out_id=2,
              data=dict(input_id=frame_input, frame_number=2, did_draw=1, did_swap=1, error=0))
        lines.append('100.100000 500 500 I CausalityAction: schema=agent1 action_id=test phase=END')
        return lines

    def test_delivery_ack_and_same_input_frame_are_distinct_evidence(self):
        report = FEEDBACK.analyze_action(self.fixture(), self.action)
        self.assertFalse(report['correlation_ambiguous'])
        self.assertTrue(report['app_input_observed'])
        self.assertTrue(report['input_acknowledged'])
        self.assertTrue(report['input_related_frame_observed'])
        self.assertIsNone(report['goal_postcondition'])

    def test_wrong_receiver_pid_cannot_confirm_target_app_delivery(self):
        report = FEEDBACK.analyze_action(self.fixture(receiver_pid=999), self.action)
        self.assertFalse(report['app_input_observed'])
        self.assertFalse(report['input_related_frame_observed'])

    def test_unrelated_frame_does_not_establish_input_rendering(self):
        report = FEEDBACK.analyze_action(self.fixture(frame_input=999), self.action)
        self.assertTrue(report['app_input_observed'])
        self.assertFalse(report['input_related_frame_observed'])

    def test_ack_for_different_transport_sequence_is_not_accepted(self):
        report = FEEDBACK.analyze_action(self.fixture(ack_seq=99), self.action)
        self.assertTrue(report['app_input_observed'])
        self.assertFalse(report['input_acknowledged'])

    def test_handled_and_redrawn_cannot_override_false_ui_postcondition(self):
        before = dict(semantic_sha256='a', png_sha256='a')
        after = dict(semantic_sha256='b', png_sha256='b', postcondition=False)
        report = FEEDBACK.analyze_action(self.fixture(), self.action, before, after)
        self.assertTrue(report['app_handled'])
        self.assertTrue(report['input_related_frame_observed'])
        self.assertFalse(report['goal_postcondition'])

    def test_postcondition_text_in_wrong_package_is_not_accepted(self):
        xml = '<hierarchy><node package="com.android.systemui" text="applied"/>' + \
              '<node package="com.example.probe" text="waiting"/></hierarchy>'
        state = FEEDBACK.summarize_hierarchy(xml, 'com.example.probe', 'applied')
        self.assertTrue(state['expected_package_visible'])
        self.assertFalse(state['postcondition'])

    def test_package_visibility_alone_does_not_establish_business_success(self):
        state = FEEDBACK.summarize_hierarchy('<hierarchy><node package="probe"/></hierarchy>', 'probe')
        self.assertTrue(state['expected_package_visible'])
        self.assertIsNone(state['postcondition'])

    def test_payload_monotonic_clock_overrides_formatted_logcat_clock(self):
        lines = ['1.000000 I CausalityAction: action_id=test phase=BEGIN mono_ns=100000000000',
                 '2.000000 I CausalityAction: action_id=test phase=END mono_ns=100100000000']
        self.assertEqual(FEEDBACK.marker_times(lines, 'test')['BEGIN'], 100000000000)

    def test_text_and_description_must_match_the_same_node(self):
        xml = '<hierarchy><node package="probe" text="applied"/>' + \
              '<node package="probe" text="waiting" content-desc="status"/></hierarchy>'
        self.assertFalse(FEEDBACK.summarize_hierarchy(xml, 'probe', 'applied', 'status')['postcondition'])

    def test_empty_swipe_is_ambiguous(self):
        action = dict(self.action, kind='swipe', x2=40, y2=50)
        self.assertTrue(FEEDBACK.analyze_action([], action)['correlation_ambiguous'])

    def test_wrong_swipe_coordinates_cannot_attribute_input(self):
        action = dict(self.action, kind='swipe', x=900, y=900, x2=1000, y2=1000)
        report = FEEDBACK.analyze_action(self.fixture(), action)
        self.assertTrue(report['correlation_ambiguous'])
        self.assertFalse(report['app_input_observed'])

    def test_default_display_observation_cannot_validate_other_display(self):
        report = FEEDBACK.analyze_action(self.fixture(), dict(self.action, display_id=99),
                                        after=dict(postcondition=True))
        self.assertTrue(report['observation_scope_mismatch'])
        self.assertIsNone(report['goal_postcondition'])

    def test_render_attempt_without_swap_does_not_establish_submitted_frame(self):
        lines = [line.replace('did_swap=1', 'did_swap=0') for line in self.fixture()]
        report = FEEDBACK.analyze_action(lines, self.action)
        self.assertTrue(report['render_attempt_observed'])
        self.assertFalse(report['input_related_frame_observed'])

    def test_missing_focus_observation_is_unknown(self):
        report = FEEDBACK.analyze_action(self.fixture(), self.action, before={}, after={})
        self.assertIsNone(report['command_ui_changes']['focus_changed'])

    def test_offline_device_leaves_failure_evidence(self):
        class OfflineCollector(FEEDBACK.AgentFeedbackCollector):
            def shell(self, command, **kwargs):
                raise RuntimeError('device unavailable')
        with tempfile.TemporaryDirectory() as folder:
            collector = OfflineCollector(output=folder)
            with self.assertRaisesRegex(RuntimeError, 'device unavailable'):
                collector.run_action('tap', x=20, y=30)
            path = next(Path(folder).glob('*/feedback.json'))
            report = json.loads(path.read_text())
            self.assertEqual(report['state'], 'collector_error')
            self.assertIsNone(report['goal_postcondition'])


if __name__ == '__main__':
    unittest.main()
