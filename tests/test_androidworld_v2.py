"""Boundary tests for wrong-app/stale-target execution and the extended contract."""
import copy,json,pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'benchmarks'))
from androidworld_policy import observe,compile_request,parse,signature
from androidworld_runtime import rebind,Progress

def node(uid,text='',**kw):
    return {'unique_id':uid,'text':text,'package_name':'test.app','class_name':'android.widget.Button',
        'bounds_in_screen':{'left':10,'top':300,'right':400,'bottom':400},'is_visible_to_user':True,'is_enabled':True,'is_clickable':True,**kw}

def obs(*nodes):
    return observe({'windows':[{'is_active':True,'window_type':'TYPE_APPLICATION','tree':{'nodes':list(nodes)}}]},1080,2400,'test')

class WorldContractTests(unittest.TestCase):
    def request(self,o=None):
        return {'observation':o or obs(node(1,'Name',is_editable=True,class_name='android.widget.EditText'),node(2,'Brightness',class_name='android.widget.SeekBar')),
            'goal':'Example goal','apps':[{'id':'a0','name':'example','package':'test.app','activity':'test.app/.Main'}]}
    def test_empty_viewport_can_recover_using_global_actions(self):
        compiled=compile_request(self.request(obs()))
        self.assertEqual(parse('["WAIT"]',compiled['payload']),{'action':'WAIT'})
        self.assertEqual(parse('["OPEN_APP","a0"]',compiled['payload'])['app']['name'],'example')
    def test_type_range_and_gestures_have_validated_arguments(self):
        p=compile_request(self.request())['payload']
        self.assertEqual(parse('["TYPE_TEXT","t0","a b"]',p)['text'],'a b')
        self.assertEqual(parse('["SET_PROGRESS","t1",1]',p)['value'],1)
        self.assertEqual(parse('["SCROLL","DOWN","s0"]',p)['direction'],'down')
        for raw in ['["CLICK","unknown"]','["TYPE_TEXT","t1","x"]','["SET_PROGRESS","t0",1]','["SET_PROGRESS","t1",2]','["SWIPE",0,0,1,2]','["OPEN_APP","evil"]','["BACK","extra"]']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):parse(raw,p)
    def test_regex_accepts_only_the_current_aliases(self):
        import re
        p=compile_request(self.request());regex=re.compile(p['regex'])
        for value in [['CLICK','t0'],['TYPE_TEXT','t0','a "b"'],['SET_PROGRESS','t1',1.0],['SWIPE',0.5,0.9,0.5,0.1],['HOME']]:
            self.assertIsNotNone(regex.fullmatch(json.dumps(value,separators=(',',':'))))
        self.assertIsNone(regex.fullmatch('["CLICK","t999"]'))
    def test_keyboard_owner_is_kept_and_keys_not_flattened_into_app_targets(self):
        forest={'windows':[{'is_active':True,'window_type':'TYPE_APPLICATION','tree':{'nodes':[node(1,'App button')]}},
                           {'window_type':'TYPE_INPUT_METHOD','tree':{'nodes':[node(2,'Settings',package_name='keyboard.app')]}}]}
        o=observe(forest,1080,2400,'t');p=compile_request(self.request(o))['payload']
        self.assertEqual(o['elements'][1]['window_type'],'IME');self.assertEqual(len(p['targets']),1)
        self.assertIn('keyboard.app',p['windows'][1]['owners'])
    def test_button_selected_is_not_reported_as_a_checked_switch(self):
        p=compile_request(self.request(obs(node(1,'Cancel',is_selected=True))))['payload']
        self.assertNotIn('checked',p['targets'][0])
    def test_shifted_bbox_is_rejected_even_when_alias_and_label_match(self):
        before=obs(node(1,'Preferences'));after=copy.deepcopy(before)
        after['elements'][0]['top']+=230;after['elements'][0]['bottom']+=230
        with self.assertRaisesRegex(ValueError,'STALE'):rebind({'element_id':'w0n1'},before,after)
    def test_changed_package_and_duplicate_targets_are_rejected(self):
        before=obs(node(1,'Settings'));other=copy.deepcopy(before);other['package_name']='keyboard.app'
        with self.assertRaises(ValueError):rebind({'element_id':'w0n1'},before,other)
        duplicate=copy.deepcopy(before);duplicate['elements'].append(copy.deepcopy(duplicate['elements'][0]))
        with self.assertRaises(ValueError):rebind({'element_id':'w0n1'},before,duplicate)
    def test_current_target_can_be_rebound_after_id_renumbering(self):
        before=obs(node(1,'Example'));after=obs(node(9,'Example'))
        self.assertEqual(rebind({'element_id':'w0n1'},before,after)['element_id'],'w0n9')
    def test_loop_blocks_repeated_no_progress_and_checks_completion_on_fresh_state(self):
        p=Progress();decision={'action':'CLICK','element_id':'w0n1'}
        self.assertTrue(p.permit('state',decision));self.assertTrue(p.permit('state',decision));self.assertFalse(p.permit('state',decision))
        self.assertFalse(p.complete('state'));self.assertFalse(p.complete('changed'));self.assertTrue(p.complete('changed'))
    def test_click_feedback_does_not_only_cover_scroll(self):
        p=Progress();o=obs(node(1,'Example'));p.previous=signature(o);history=[{'action':'CLICK'}]
        p.update(o,history);self.assertFalse(history[-1]['visible_content_changed'])
    def test_video_motion_does_not_block_stable_controls_but_control_motion_does(self):
        try:from PIL import Image,ImageDraw
        except ImportError:self.skipTest('Pillow/numpy test is also run inside the benchmark environment')
        from androidworld_runtime import frame_delta
        first=Image.new('RGB',(1080,2400),'black');video=first.copy();ImageDraw.Draw(video).rectangle((0,400,1080,2000),fill='white')
        n=node(1,'Shutter',bounds_in_screen={'left':100,'top':2100,'right':400,'bottom':2230});o=obs(n)
        self.assertGreater(frame_delta(first,video),.5)
        self.assertEqual(frame_delta(first,video,o),0.)
        moved=video.copy();ImageDraw.Draw(moved).rectangle((100,2100,400,2230),fill='white')
        self.assertGreater(frame_delta(first,moved,o),.9)

if __name__=='__main__':unittest.main()
