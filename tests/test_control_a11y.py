"""Additional UI data must fit the reference prompt without removing history."""

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'benchmarks'))
from control_a11y_data import TREE_HEADER, compact_nodes
from run_control_a11y import TEXT_BUDGET, augmented_compiler


class ControlAccessibilityTests(unittest.TestCase):
    def test_projection_preserves_hierarchy_and_scales_bounds(self):
        common = dict(window_type='APP', visible=True, enabled=True, password=False,
                      class_name='android.widget.Button', left=100, top=40, right=200, bottom=120)
        observation = {'width': 400, 'height': 200, 'elements': [
            dict(common, element_id='root', parent_id='', text='Menu', clickable=True),
            dict(common, element_id='child', parent_id='root', text='Save', clickable=True),
            dict(common, element_id='hidden', parent_id='', text='Hidden', visible=False),
        ]}
        nodes = compact_nodes(observation, (200, 400))
        self.assertEqual(nodes, [
            [0, -1, 'Button', (50, 80, 100, 240), 'C', ['Menu']],
            [1, 0, 'Button', (50, 80, 100, 240), 'C', ['Save']],
        ])

    def test_admission_trims_only_the_tree_under_the_reference_context_limit(self):
        def compile_base(request, tokenize):
            return {'system': 'unchanged system', 'user': request['goal'], 'schema': {'kept': True}}

        compile_request = augmented_compiler(compile_base)
        history = 'h' * (TEXT_BUDGET - len(TREE_HEADER) - 75)
        nodes = [[i, -1, 'Button', [1, 2, 3, 4], 'C', [str(i)]] for i in range(8)]
        request = {'goal': history, 'observation': {'accessibility_nodes': nodes}}
        tokenize = lambda text: text
        reply = compile_request(request, tokenize)
        self.assertEqual(reply['system'], 'unchanged system')
        self.assertTrue(reply['user'].startswith(history + TREE_HEADER))
        self.assertEqual(reply['schema'], {'kept': True})
        self.assertGreater(reply['omitted_elements'], 0)
        self.assertLessEqual(len(reply['system'] + '\n' + reply['user']), TEXT_BUDGET)
        with self.assertRaises(ValueError):
            compile_request(dict(request, goal='h' * (TEXT_BUDGET + 1)), tokenize)


if __name__ == '__main__':
    unittest.main()
