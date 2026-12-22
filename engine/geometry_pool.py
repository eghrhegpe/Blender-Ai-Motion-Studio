"""Reuse identical mesh components in the offline page's transport only."""
import json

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


def decode_pool(payload):
    refs, frames, ir, pool = payload

    def array(index):
        if type(index) is not int or not 0 <= index < len(pool) or not isinstance(pool[index], list):
            raise ValueError("Invalid lesson geometry component reference")
        return pool[index]

    _restore_selection_pool(ir)
    return [{name: [array(index) for index in row] for name, row in refs.items()}, frames, ir]


HYDRATE_JS = """
function restoreGeometry([refs,frames,ir,pool]){
 function array(i){
  if(!Number.isInteger(i)||i<0||i>=pool.length||!Array.isArray(pool[i]))
   throw Error('Invalid lesson geometry component reference');
  return pool[i];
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
