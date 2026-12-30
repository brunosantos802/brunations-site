import json,struct,io,sys,numpy as np
from PIL import Image
src,dst=sys.argv[1],sys.argv[2]; CAP=float(sys.argv[3]) if len(sys.argv)>3 else 196
b=open(src,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; J=json.loads(b[20:20+n]); bl=struct.unpack('<I',b[20+n:24+n])[0]; BIN=bytearray(b[28+n:28+n+bl])
v=J['bufferViews'][J['images'][0]['bufferView']]; o=v.get('byteOffset',0)
a=np.asarray(Image.open(io.BytesIO(bytes(BIN[o:o+v['byteLength']]))).convert('RGBA')).astype(float)
rgb=a[...,:3]; mx=rgb.max(-1,keepdims=True); hot=(rgb.min(-1,keepdims=True)>CAP)
a[...,:3]=np.where(hot, rgb*CAP/np.maximum(mx,1), rgb)      # near-white -> light grey, hue kept
png=io.BytesIO(); Image.fromarray(a.astype(np.uint8),'RGBA').save(png,'PNG'); png=png.getvalue()
BIN+=b'\0'*(-len(BIN)%4); J['bufferViews'].append({'buffer':0,'byteOffset':len(BIN),'byteLength':len(png)}); BIN+=png
J['images'][0]['bufferView']=len(J['bufferViews'])-1
for m in J['materials']:
    if m['name']=='PaletteMaterial001':
        m['pbrMetallicRoughness'].update(metallicFactor=0.15, roughnessFactor=0.55)
# primitives with no material render as glTF's default: pure white, fully metallic
J['materials'].append({'name':'parts-default','pbrMetallicRoughness':{'baseColorFactor':[0.42,0.42,0.42,1],'metallicFactor':0.1,'roughnessFactor':0.6}})
for m in J['meshes']:
    for pr in m['primitives']:
        if 'material' not in pr: pr['material']=len(J['materials'])-1; print('gave material to mesh', m.get('name'))
BIN+=b'\0'*(-len(BIN)%4); J['buffers'][0]['byteLength']=len(BIN)
js=json.dumps(J,separators=(',',':')).encode(); js+=b' '*(-len(js)%4)
out=b'glTF'+struct.pack('<II',2,28+len(js)+len(BIN))+struct.pack('<I',len(js))+b'JSON'+js+struct.pack('<I',len(BIN))+b'BIN\0'+bytes(BIN)
open(dst,'wb').write(out); print('ok', len(out), 'whites capped:', int(hot.sum()))
