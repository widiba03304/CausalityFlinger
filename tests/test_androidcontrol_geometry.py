"""Recorded portrait dimensions must not invalidate an actual landscape frame."""
import importlib.util,io,pathlib,sys,unittest
from types import SimpleNamespace
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'benchmarks'))

@unittest.skipUnless(importlib.util.find_spec('tensorflow'),'Run in native benchmark environment')
class ControlGeometryTests(unittest.TestCase):
    def fields(self,size,recorded):
        from PIL import Image
        from android_env.proto.a11y import android_accessibility_forest_pb2
        image=io.BytesIO();Image.new('RGB',size,'red').save(image,format='PNG');png=image.getvalue()
        def binary(*values):return SimpleNamespace(bytes_list=SimpleNamespace(value=list(values)))
        def integer(*values):return SimpleNamespace(int64_list=SimpleNamespace(value=list(values)))
        forest=android_accessibility_forest_pb2.AndroidAccessibilityForest().SerializeToString()
        return {'goal':binary(b'Wait'),'actions':binary(b'{"action_type":"wait"}'),'step_instructions':binary(b'Wait'),
                'screenshots':binary(png,png),'accessibility_trees':binary(forest,forest),
                'screenshot_widths':integer(recorded[0],recorded[0]),'screenshot_heights':integer(recorded[1],recorded[1])},png
    def test_rotated_image_is_authoritative_and_raw_pixels_and_labels_are_unchanged(self):
        from androidcontrol_tools import decoded_steps
        fields,png=self.fields((240,108),(108,240));row,actual=next(decoded_steps(1,fields,'high'))
        self.assertEqual((row['screen_width'],row['screen_height']),(240,108))
        self.assertEqual((row['recorded_screen_width'],row['recorded_screen_height']),(108,240))
        self.assertEqual(actual,png);self.assertEqual(row['expected_action'],{'action_type':'wait'})
    def test_matching_dimensions_are_preserved(self):
        from androidcontrol_tools import decoded_steps
        fields,_=self.fields((108,240),(108,240));row,_=next(decoded_steps(1,fields,'low'))
        self.assertEqual((row['screen_width'],row['screen_height']),(108,240))
