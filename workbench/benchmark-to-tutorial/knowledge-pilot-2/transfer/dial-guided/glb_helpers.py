import json, struct, zipfile
def extract(arcd,dest):
    with zipfile.ZipFile(arcd) as z:
        dest.write_bytes(z.read('registration/model.glb'))
def glb(path):
    raw=path.read_bytes()
    assert raw[:4]==b'glTF'
    size,t=struct.unpack_from('<II',raw,12)
    doc=json.loads(raw[20:20+size])
    return doc,raw[28+size:]
def accessor(doc,buf,i):
    a=doc['accessors'][i]
    v=doc['bufferViews'][a['bufferView']]
    types={5120:'b',5121:'B',5122:'h',5123:'H',5125:'I',5126:'f'}
    dims={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}
    s=struct.Struct('<'+types[a['componentType']]*dims[a['type']])
    start=v.get('byteOffset',0)+a.get('byteOffset',0)
    stride=v.get('byteStride',s.size)
    return [s.unpack_from(buf,start+k*stride) for k in range(a['count'])]
