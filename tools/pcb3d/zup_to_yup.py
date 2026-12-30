import json,struct,sys
src,dst=sys.argv[1],sys.argv[2]
b=open(src,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; J=json.loads(b[20:20+n]); rest=b[20+n:]
sc=J['scenes'][J.get('scene',0)]
J['nodes'].append({'name':'z-up-to-y-up','rotation':[-0.7071067811865476,0,0,0.7071067811865476],'children':sc['nodes']})
sc['nodes']=[len(J['nodes'])-1]
js=json.dumps(J,separators=(',',':')).encode(); js+=b' '*(-len(js)%4)
out=b'glTF'+struct.pack('<II',2,12+8+len(js)+len(rest))+struct.pack('<I',len(js))+b'JSON'+js+rest
open(dst,'wb').write(out); print('ok',len(out))
