// R7-B codec benchmark Node-side helper: parse + decode mirror of the Python codecs.
// Usage: node geometry_codec_bench_node.js <codec>  (payload JSON on stdin)
const fs = require('fs');
const zlib = require('zlib');

const codec = process.argv[2];
const input = fs.readFileSync(0, 'utf8');

function zigzag(n) { return (n >> 1) ^ -(n & 1); }
function readVarint(buf, pos) {
  let result = 0, shift = 0;
  for (;;) {
    const b = buf[pos++];
    result |= (b & 0x7f) << shift;
    if (!(b & 0x80)) return [zigzag(result), pos];
    shift += 7;
  }
}

function decodePoolJson(p) {
  const coords = [];
  for (let i = 0; i < p.pool.length; i += 3) coords.push(p.pool.slice(i, i + 3));
  const lastByLen = new Map();
  const out = [];
  for (const enc of p.rows) {
    let row;
    if (enc.length && enc[0] < 0) {
      const count = -enc[0];
      const base = lastByLen.get(count);
      row = base.slice();
      for (let j = 1; j < enc.length; j += 2) row[enc[j]] = coords[enc[j + 1]];
    } else {
      row = enc.map(i => coords[i]);
    }
    lastByLen.set(row.length, row);
    out.push(row);
  }
  return out;
}

function decodePoolBinary(p) {
  const width = p.precision === 'f32' ? 4 : 8;
  const pool = Buffer.from(p.pool_b64, 'base64');
  const rows = Buffer.from(p.rows_b64, 'base64');
  const coords = [];
  for (let i = 0; i < pool.length; i += width * 3) {
    const t = [];
    for (let k = 0; k < 3; k++) {
      t.push(p.precision === 'f32'
        ? pool.readFloatLE(i + k * width)
        : pool.readDoubleLE(i + k * width));
    }
    coords.push(t);
  }
  const out = [];
  let cursor = 0;
  for (let r = 0; r < p.row_meta.length; r++) {
    const meta = p.row_meta[r], size = p.row_sizes[r];
    const rowBytes = rows.slice(cursor, cursor + meta);
    cursor += meta;
    let acc = 0; const idx2 = []; let pos = 0;
    for (let j = 0; j < size; j++) {
      const [d, np] = readVarint(rowBytes, pos);
      pos = np; acc += d; idx2.push(acc);
    }
    out.push(idx2.map(i => coords[i]));
  }
  return out;
}

const t0 = process.hrtime.bigint();
const payload = JSON.parse(input);
let decoded;
switch (codec) {
  case 'raw_json': decoded = payload.frames; break;
  case 'pool_json': decoded = decodePoolJson(payload); break;
  case 'pool_json_delta': decoded = decodePoolJson(payload); break;
  case 'f64_bin': decoded = decodePoolBinary(payload); break;
  case 'f32_bin': decoded = decodePoolBinary(payload); break;
  case 'fixed_point': {
    const coords = [];
    for (let i = 0; i < payload.pool.length; i += 3)
      coords.push(payload.pool.slice(i, i + 3).map(v => v / payload.scale));
    decoded = payload.rows.map(r => r.map(i => coords[i]));
    break;
  }
  default: decoded = null;
}
const ms = Number(process.hrtime.bigint() - t0) / 1e6;
console.log(JSON.stringify({
  ms,
  heap_kb: Math.round(process.memoryUsage().heapUsed / 1024),
  frames: decoded ? decoded.length : 0,
}));
