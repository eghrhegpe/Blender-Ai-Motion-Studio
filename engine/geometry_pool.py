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


def decode_pool(payload):
    refs, frames, ir, pool = payload

    def array(index):
        if type(index) is not int or not 0 <= index < len(pool) or not isinstance(pool[index], list):
            raise ValueError("Invalid lesson geometry component reference")
        return pool[index]

    return [{name: [array(index) for index in row] for name, row in refs.items()}, frames, ir]


HYDRATE_JS = """
function restoreGeometry([refs,frames,ir,pool]){
 function array(i){
  if(!Number.isInteger(i)||i<0||i>=pool.length||!Array.isArray(pool[i]))
   throw Error('Invalid lesson geometry component reference');
  return pool[i];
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
