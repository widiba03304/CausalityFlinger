"""One deterministic PNG attachment transform, shared by both model backends."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import base64,hashlib,io,struct

def png_dimensions(data):
    if len(data)<24 or data[:8]!=b'\x89PNG\r\n\x1a\n' or data[12:16]!=b'IHDR':raise ValueError('Invalid PNG header')
    size=struct.unpack('>II',data[16:24])
    if min(size)<=0:raise ValueError('Invalid PNG dimensions')
    return size

def encode_screenshot(path,observation,max_long_edge=1280, *, shared=False):
    from PIL import Image
    path=pathlib.Path(path);source=path.read_bytes()
    with Image.open(io.BytesIO(source)) as opened:
        image=opened.convert('RGB');original=image.size
        if original!=(observation['width'],observation['height']):raise ValueError('Screenshot dimensions do not match this observation')
        if shared and max(image.size)>max_long_edge:
            scale=max_long_edge/max(image.size)
            image=image.resize(tuple(max(1,int(side*scale+.5)) for side in image.size),Image.Resampling.NEAREST)
        else:
            image.thumbnail((max_long_edge,max_long_edge),Image.Resampling.LANCZOS)
        buffer=io.BytesIO();image.save(buffer,format='PNG');data=buffer.getvalue()
    return {'mime_type':'image/png','base64':base64.b64encode(data).decode(),'sha256':hashlib.sha256(data).hexdigest(),
        'source_sha256':hashlib.sha256(source).hexdigest(),'source_path':str(path),'original_width':original[0],'original_height':original[1],'width':image.width,'height':image.height}

def decode_screenshot(attachment,observation):
    if not isinstance(attachment,dict) or attachment.get('mime_type')!='image/png':raise ValueError('A real PNG screenshot attachment is required')
    data=base64.b64decode(attachment['base64'],validate=True)
    if not 24<len(data)<=8*1024*1024 or data[:8]!=b'\x89PNG\r\n\x1a\n':raise ValueError('Invalid/oversized image bytes')
    width,height=struct.unpack('>II',data[16:24])
    if [width,height]!=[attachment['width'],attachment['height']] or width<=0 or height<=0:raise ValueError('Image header/metadata mismatch')
    if [attachment['original_width'],attachment['original_height']]!=[observation['width'],observation['height']]:raise ValueError('Image/observation geometry mismatch')
    if hashlib.sha256(data).hexdigest()!=attachment['sha256']:raise ValueError('Screenshot hash mismatch')
    return data,{k:v for k,v in attachment.items() if k!='base64'}

def qwen_content(text,attachment):
    return [{'type':'image_url','image_url':{'url':'data:image/png;base64,'+attachment['base64']}},{'type':'text','text':text}]

def gemma_content(lm,text,image_bytes):
    return lm.Contents.of(lm.Content.ImageBytes(image_bytes),lm.Content.Text(text))
