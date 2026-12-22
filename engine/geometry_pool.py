"""Reuse identical mesh components in the offline page's transport only."""
import json
import math

POOL_OPEN = '<script id="lesson-geometry-pool" type="application/json">'
CLOSE = "</script>"


def _json(value, *, strict=False):
    return json.dumps(value, separators=(",", ":"), allow_nan=not strict).replace("<", r"\u003c")


def _pool_sections(pieces):
    ids = {}

    def reference(array):
        # JSON token identity, rather than float equality: do not merge -0 and 0.
        key = _json(array, strict=True)
        return ids.setdefault(key, len(ids))

    refs = {name: [reference(array) for array in arrays] for name, arrays in pieces.items()}
    return _json(refs), "[" + ",".join(ids) + "]"


def encode_pool(pieces, frames, ir):
    refs, pool = _pool_sections(pieces)
    return "[" + refs + "," + _json([frames, ir])[1:-1] + "," + pool + "]"


def compact_selection_pool(ir):
    """Intern repeated per-frame selection arrays into ``ir['selection_pool']``."""
    if not isinstance(ir, dict) or "selection_pool" in ir:
        return False
    track = ir.get("track")
    if not isinstance(track, list):
        return False
    entries = [pose for pose in track if isinstance(pose, list) and len(pose) > 4]
    if not entries:
        return False
    ids = {}
    pool = []
    old_size = 0
    for pose in entries:
        value = pose[4]
        if not isinstance(value, list):
            return False
        try:
            key = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError):
            return False
        old_size += len(key)
        if key not in ids:
            ids[key] = len(pool)
            pool.append(value)
    pool_json = json.dumps(pool, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    new_size = sum(len(str(ids[json.dumps(pose[4], ensure_ascii=False, separators=(",", ":"),
                                             allow_nan=False)])) for pose in entries)
    # Keep the marker name overhead in the comparison so tiny tracks stay plain.
    if new_size + len(pool_json) + len(',"selection_pool":') >= old_size:
        return False
    for pose in entries:
        key = json.dumps(pose[4], ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        pose[4] = ids[key]
    ir["selection_pool"] = pool
    return True


def _restore_selection_pool(ir):
    if not isinstance(ir, dict) or "selection_pool" not in ir:
        return
    pool = ir["selection_pool"]
    if not isinstance(pool, list):
        raise ValueError("Invalid lesson selection pool")
    track = ir.get("track")
    if isinstance(track, list):
        for pose in track:
            if isinstance(pose, list) and len(pose) > 4 and type(pose[4]) is int:
                index = pose[4]
                if not 0 <= index < len(pool) or not isinstance(pool[index], list):
                    raise ValueError("Invalid lesson selection reference")
                pose[4] = pool[index]
    del ir["selection_pool"]


def compact_vertex_pool(ir):
    """Intern repeated per-frame vertex snapshots into ``ir['vertex_pool']``.

    Coordinates are stored once as a flat x,y,z pool ordered by usage frequency
    (keeping common indexes short for raw size and gzip). Each snapshot is a
    list of pool indexes; snapshots with the same vertex count as an earlier one
    reuse that row and store only ``[pos, index]`` changes (negative length
    marker). Apply only when the full payload becomes smaller.
    """
    if not isinstance(ir, dict) or "vertex_pool" in ir or "vertex_frames" in ir:
        return False
    track = ir.get("track")
    if not isinstance(track, list):
        return False
    entries = [pose for pose in track if isinstance(pose, list) and len(pose) > 3
               and pose[3] is not None]
    if not entries:
        return False
    ids = {}
    temp_coords = []
    freq = []
    raw_rows = []
    old_size = 0
    for pose in entries:
        verts = pose[3]
        if not isinstance(verts, list):
            return False
        try:
            old_size += len(json.dumps(verts, ensure_ascii=False, separators=(",", ":"),
                                      allow_nan=False))
        except (TypeError, ValueError):
            return False
        row = []
        for point in verts:
            if not isinstance(point, list) or len(point) != 3:
                return False
            try:
                key = json.dumps(point, ensure_ascii=False, separators=(",", ":"),
                                 allow_nan=False)
            except (TypeError, ValueError):
                return False
            idx = ids.get(key)
            if idx is None:
                idx = len(ids)
                ids[key] = idx
                temp_coords.append(point)
                freq.append(0)
            freq[idx] += 1
            row.append(idx)
        raw_rows.append(row)
    order = sorted(range(len(temp_coords)), key=lambda i: (-freq[i], i))
    remap = [0] * len(order)
    coords = []
    for new_idx, old_idx in enumerate(order):
        remap[old_idx] = new_idx
        coords.extend(temp_coords[old_idx])
    frames = []
    last_by_len = {}
    for raw_row in raw_rows:
        row = [remap[idx] for idx in raw_row]
        base = last_by_len.get(len(row))
        encoded = row
        if base is not None and row:
            changes = []
            for pos, (old_id, new_id) in enumerate(zip(base, row)):
                if old_id != new_id:
                    changes.extend((pos, new_id))
            delta = [-len(row), *changes]
            if len(json.dumps(delta, separators=(",", ":"))) < len(json.dumps(row, separators=(",", ":"))):
                encoded = delta
        frames.append(encoded)
        last_by_len[len(row)] = row
    try:
        pool_json = json.dumps(coords, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        frames_json = json.dumps(frames, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError):
        return False
    refs_size = sum(len(str(index)) for index in range(len(entries)))
    new_size = (len(pool_json) + len(frames_json) + refs_size
                + len(',"vertex_pool":') + len(',"vertex_frames":'))
    if new_size >= old_size:
        return False
    for pose, index in zip(entries, range(len(entries))):
        pose[3] = index
    ir["vertex_pool"] = coords
    ir["vertex_frames"] = frames
    return True

def validate_vertex_pool(ir):
    """Validate the optional per-frame vertex pool without mutating the payload."""
    if not isinstance(ir, dict):
        return
    if "vertex_pool" not in ir and "vertex_frames" not in ir:
        return
    track = ir.get("track")
    copy = {
        "vertex_pool": ir.get("vertex_pool"),
        "vertex_frames": ir.get("vertex_frames"),
        "track": [list(pose) if isinstance(pose, list) else pose for pose in track]
                 if isinstance(track, list) else track,
    }
    _restore_vertex_pool(copy)



def _restore_vertex_pool(ir):
    if not isinstance(ir, dict):
        return
    if "vertex_pool" not in ir and "vertex_frames" not in ir:
        return
    if "vertex_pool" not in ir or "vertex_frames" not in ir:
        raise ValueError("Invalid lesson vertex pool")
    pool = ir["vertex_pool"]
    frames = ir["vertex_frames"]
    if not isinstance(pool, list) or len(pool) % 3 or not isinstance(frames, list):
        raise ValueError("Invalid lesson vertex pool")
    for value in pool:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("Invalid lesson vertex coordinate")
    coords = [pool[i:i + 3] for i in range(0, len(pool), 3)]
    last_by_len = {}
    decoded = []
    for enc in frames:
        if not isinstance(enc, list) or any(type(value) is not int for value in enc):
            raise ValueError("Invalid lesson vertex frame")
        if enc and enc[0] < 0:
            count = -enc[0]
            if count <= 0 or len(enc) % 2 != 1:
                raise ValueError("Invalid lesson vertex frame")
            base = last_by_len.get(count)
            if base is None:
                raise ValueError("Invalid lesson vertex frame base")
            row = list(base)
            for j in range(1, len(enc), 2):
                pos, idx = enc[j], enc[j + 1]
                if not 0 <= pos < count or not 0 <= idx < len(coords):
                    raise ValueError("Invalid lesson vertex frame reference")
                row[pos] = coords[idx]
        else:
            row = []
            for idx in enc:
                if not 0 <= idx < len(coords):
                    raise ValueError("Invalid lesson vertex frame reference")
                row.append(coords[idx])
        last_by_len[len(row)] = row
        decoded.append(row)
    track = ir.get("track")
    cursor = 0
    if isinstance(track, list):
        for pose in track:
            if isinstance(pose, list) and len(pose) > 3 and pose[3] is not None:
                index = pose[3]
                if type(index) is not int or index != cursor or cursor >= len(decoded):
                    raise ValueError("Invalid lesson vertex frame reference")
                pose[3] = decoded[cursor]
                cursor += 1
    if cursor != len(decoded):
        raise ValueError("Invalid lesson vertex frame reference")
    del ir["vertex_pool"]
    del ir["vertex_frames"]


def decode_pool(payload):
    refs, frames, ir, pool = payload

    def array(index):
        if type(index) is not int or not 0 <= index < len(pool) or not isinstance(pool[index], list):
            raise ValueError("Invalid lesson geometry component reference")
        return pool[index]

    _restore_vertex_pool(ir)
    _restore_selection_pool(ir)
    return [{name: [array(index) for index in row] for name, row in refs.items()}, frames, ir]


HYDRATE_JS = """
function restoreGeometry([refs,frames,ir,pool]){
 function array(i){
  if(!Number.isInteger(i)||i<0||i>=pool.length||!Array.isArray(pool[i]))
   throw Error('Invalid lesson geometry component reference');
  return pool[i];
 }
 if(ir&&(Array.isArray(ir.vertex_pool)||Array.isArray(ir.vertex_frames))){
  const rawPool=ir.vertex_pool,rawFrames=ir.vertex_frames,track=ir.track;
  if(!Array.isArray(rawPool)||!Array.isArray(rawFrames)||rawPool.length%3)
   throw Error('Invalid lesson vertex pool');
  const count=rawPool.length/3,coords=new Array(count);
  for(let i=0;i<count;i++){
   const x=rawPool[i*3],y=rawPool[i*3+1],z=rawPool[i*3+2];
   if(!Number.isFinite(x)||!Number.isFinite(y)||!Number.isFinite(z))
    throw Error('Invalid lesson vertex coordinate');
   coords[i]=[x,y,z];
  }
  const lastByLen=new Map(),decoded=[];
  for(const enc of rawFrames){
   if(!Array.isArray(enc)||enc.some(v=>!Number.isInteger(v)))
    throw Error('Invalid lesson vertex frame');
   let row;
   if(enc.length&&enc[0]<0){
    const len=-enc[0],base=lastByLen.get(len);
    if(len<=0||enc.length%2!==1||!base)
     throw Error('Invalid lesson vertex frame');
    row=base.slice();
    for(let j=1;j<enc.length;j+=2){
     const pos=enc[j],id=enc[j+1];
     if(pos<0||pos>=len||id<0||id>=coords.length)
      throw Error('Invalid lesson vertex frame reference');
     row[pos]=coords[id];
    }
   }else{
    row=new Array(enc.length);
    for(let j=0;j<enc.length;j++){
     const id=enc[j];
     if(id<0||id>=coords.length)throw Error('Invalid lesson vertex frame reference');
     row[j]=coords[id];
    }
   }
   lastByLen.set(row.length,row);decoded.push(row);
  }
  let cursor=0;
  if(Array.isArray(track))for(const pose of track){
   if(Array.isArray(pose)&&pose.length>3&&pose[3]!==null&&pose[3]!==undefined){
    if(!Number.isInteger(pose[3])||pose[3]!==cursor||cursor>=decoded.length)
     throw Error('Invalid lesson vertex frame reference');
    pose[3]=decoded[cursor++];
   }
  }
  if(cursor!==decoded.length)throw Error('Invalid lesson vertex frame reference');
  delete ir.vertex_pool;delete ir.vertex_frames;
 }
 if(ir&&Array.isArray(ir.selection_pool)){
  const selections=ir.selection_pool,track=ir.track;
  if(Array.isArray(track))for(const pose of track){
   if(Array.isArray(pose)&&Number.isInteger(pose[4])){
    const index=pose[4];
    if(index<0||index>=selections.length||!Array.isArray(selections[index]))
     throw Error('Invalid lesson selection reference');
    pose[4]=selections[index];
   }
  }
  delete ir.selection_pool;
 }
 return [Object.fromEntries(Object.entries(refs).map(([key,row])=>[key,row.map(array)])),frames,ir];
}
"""
POOL_BINDING = (HYDRATE_JS + "const poolData=document.getElementById('lesson-geometry-pool');\n"
                "const geometry=restoreGeometry(JSON.parse(poolData.textContent));\n"
                "poolData.remove();")


def choose_geometry(pieces, frames, ir):
    # Share serialization of frames and IR across both transports. If the
    # old page used non-JSON numeric constants, retain its legacy JS literal.
    piece_json = _json(pieces)
    try:
        tail = _json([frames, ir], strict=True)[1:]
    except ValueError:
        return "", "const geometry=[" + piece_json + "," + _json([frames, ir])[1:]
    plain = "const geometry=[" + piece_json + "," + tail
    if len(piece_json) >= 65536:
        try:
            refs, pool = _pool_sections(pieces)
        except ValueError:
            return "", plain
        packed = "[" + refs + "," + tail[:-1] + "," + pool + "]"
        block = POOL_OPEN + packed + CLOSE
        if len(block) + len(POOL_BINDING) <= .9 * len(plain):
            return block, POOL_BINDING
    return "", plain


def read_stored_geometry(html):
    """Return geometry exactly as stored: expanded [pieces, frames, timeline] or packed pool 4-tuple."""
    _, marker, suffix = html.partition(POOL_OPEN)
    if not marker:
        return json.JSONDecoder().raw_decode(html.split("const geometry=", 1)[1])[0]
    data, end, _ = suffix.partition(CLOSE)
    if not end:
        raise ValueError("Truncated lesson geometry pool")
    return json.loads(data)


def read_geometry(html):
    payload = read_stored_geometry(html)
    return decode_pool(payload) if len(payload) == 4 else payload
