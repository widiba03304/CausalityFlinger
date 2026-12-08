"""Exercise false-positive boundaries in the offline action metric."""
import pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from run_gemma_benchmarks import bbox_match,offline_score
from gemma_policy import completion_score

def node(bounds,clickable=True):
    return {'is_visible_to_user':True,'is_clickable':clickable,'bounds_in_screen':dict(zip(('left','top','right','bottom'),bounds))}
def forest(*nodes):return {'windows':[{'tree':{'nodes':list(nodes)}}]}

class OfflineMatchingTests(unittest.TestCase):
    def test_smallest_actionable_box_prevents_root_false_positive(self):
        f=forest(node((0,0,100,100)),node((10,10,40,40)))
        expected={'action_type':'click','x':20,'y':20}
        self.assertTrue(bbox_match({'action_type':'click','x':35,'y':35},expected,f)[0])
        self.assertFalse(bbox_match({'action_type':'click','x':80,'y':80},expected,f)[0])
        self.assertFalse(bbox_match({'action_type':'click','x':40,'y':20},expected,f)[0])
    def test_wrong_action_kind_is_not_rescued_by_coordinates(self):
        self.assertFalse(bbox_match({'action_type':'click','x':20,'y':20},{'action_type':'long_press','x':20,'y':20},forest(node((0,0,100,100))))[0])
    def test_scroll_direction_is_required(self):
        self.assertFalse(bbox_match({'action_type':'scroll','direction':'up'},{'action_type':'scroll','direction':'down'},forest())[0])
    def test_no_reference_box_requires_exact_coordinates(self):
        self.assertFalse(bbox_match({'action_type':'click','x':21,'y':20},{'action_type':'click','x':20,'y':20},forest())[0])
    def test_open_app_equivalence_requires_exact_visible_label(self):
        n={'element_id':'e','text':'Contacts','content_description':'','left':0,'top':0,'right':40,'bottom':40}
        obs={'elements':[n]};reply={'status':'ok','decision':{'action':'CLICK_ELEMENT','element_id':'e'}}
        self.assertTrue(offline_score(reply,obs,{'action_type':'open_app','app_name':'Contacts'},forest())['correct'])
        n['text']='Contacts settings'
        self.assertFalse(offline_score(reply,obs,{'action_type':'open_app','app_name':'Contacts'},forest())['correct'])
    def test_inference_error_stays_an_incorrect_step(self):
        self.assertFalse(offline_score({'status':'error'},{'elements':[]},{'action_type':'click','x':0,'y':0},forest())['correct'])
    def test_error_termination_cannot_claim_even_an_already_successful_state(self):
        self.assertEqual(completion_score(1.,{'status':'error'},True),0.)
    def test_done_is_not_goal_success_proof(self):
        self.assertEqual(completion_score(0.,{'status':'ok','decision':{'action':'DONE'}},True),0.)
    def test_success_requires_valid_completion_and_official_goal(self):
        self.assertEqual(completion_score(1.,{'status':'ok','decision':{'action':'DONE'}},True),1.)
    def test_budget_termination_is_not_completion(self):
        self.assertEqual(completion_score(1.,{'status':'ok','decision':{'action':'CLICK_ELEMENT'}},False),0.)
    def test_explicit_stop_uses_the_same_official_termination_gate(self):
        self.assertEqual(completion_score(.5,{'status':'ok','decision':{'action':'STOP'}},True),.5)

if __name__=='__main__':unittest.main()
