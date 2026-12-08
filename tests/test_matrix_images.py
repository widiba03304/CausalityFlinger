"""Image attachments must reach both backends as identical actual PNG bytes."""
import base64,copy,importlib.util,pathlib,sys,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'benchmarks'))
from matrix_images import encode_screenshot,decode_screenshot,qwen_content,gemma_content

@unittest.skipUnless(importlib.util.find_spec('PIL'),'Run image checks also inside benchmark environment')
class ImagesTests(unittest.TestCase):
    def setUp(self):
        from PIL import Image
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.path=pathlib.Path(self.temp.name)/'screen.png';Image.new('RGB',(1080,2400),'red').save(self.path);self.obs={'width':1080,'height':2400}
    def test_same_encoded_png_reaches_qwen_and_gemma_api_types(self):
        image=encode_screenshot(self.path,self.obs);data,meta=decode_screenshot(image,self.obs)
        self.assertEqual(meta['height'],1280);self.assertEqual(meta['original_height'],2400)
        qwen=qwen_content('instruction',image);self.assertEqual(base64.b64decode(qwen[0]['image_url']['url'].split(',',1)[1]),data)
        class LM:
            class Content:
                ImageBytes=staticmethod(lambda value:('image',value))
                Text=staticmethod(lambda value:('text',value))
            class Contents:
                of=staticmethod(lambda *values:list(values))
        gemma=gemma_content(LM,'instruction',data);self.assertEqual(gemma[0],('image',data));self.assertNotIn('base64',meta)
    def test_missing_image_bad_hash_and_wrong_geometry_are_rejected(self):
        with self.assertRaises(ValueError):decode_screenshot(None,self.obs)
        image=encode_screenshot(self.path,self.obs)
        for key,value in [('sha256','bad'),('width',1),('original_height',1),('base64','invalid!')]:
            broken=copy.deepcopy(image);broken[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):decode_screenshot(broken,self.obs)
        with self.assertRaises(ValueError):encode_screenshot(self.path,{'width':3,'height':4})
    def test_same_ui_and_text_but_different_pixels_change_the_image_hash(self):
        from PIL import Image
        first=encode_screenshot(self.path,self.obs);Image.new('RGB',(1080,2400),'blue').save(self.path);second=encode_screenshot(self.path,self.obs)
        self.assertNotEqual(first['sha256'],second['sha256']);self.assertEqual(first['width'],second['width'])
if __name__=='__main__':unittest.main()
