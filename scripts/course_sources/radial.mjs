// Refine an existing spacing hit. Match only directly connected coordinate pairs.
const id = (n, name) => n?.type === 'Identifier' && n.name === name;
const op = (n, sign) => n?.type === 'BinaryExpression' && n.operator === sign;
const number = n => n?.type === 'Literal' && Number.isFinite(n.value) ? n.value : null;

function math(n, method) {
  const f = n?.callee;
  if (n?.type === 'CallExpression' && !n.optional && n.arguments.length === 1 &&
      f.type === 'MemberExpression' && !f.computed && !f.optional &&
      id(f.object, 'Math') && id(f.property, method)) return n.arguments[0];
}

function radius(n, fn, angle) {
  if (op(n, '*') && id(math(n.left, fn), angle)) return n.right;
  if (op(n, '*') && id(math(n.right, fn), angle)) return n.left;
}

function voxelRadius(n, fn, angle, step) {
  const scaled = math(n, 'floor');
  if (op(scaled, '/') && id(scaled.right, step)) return radius(scaled.left, fn, angle);
}

export function refine(loop, {angle, count, index}, next) {
  if ([angle, index].some(name => ['TAU', 'Math'].includes(name))) return;
  const [first, second] = loop.body.body;
  const [, x, y] = first.declarations;
  const r = number(radius(x?.init, 'cos', angle));
  if (r > 0 && number(radius(y?.init, 'sin', angle)) === r) {
    return {end: y, mode: 'fixed', radius: r, title: '等角采样 × 定半径定位',
      reason: `同一角度的余弦和正弦都乘以 ${r}。两坐标的平方和恒为 ${r}²，因此 ${count} 个采样点在同一圆上。改变半径会改变间距，角度步长不变。`};
  }

  if (second?.type !== 'ForStatement' || second.body.type !== 'ForStatement') return;
  const {init, test, update} = second;
  if (init?.kind !== 'let' || init.declarations.length !== 1) return;
  const radial = init.declarations[0].id.name;
  const start = number(init.declarations[0].init), stop = number(test?.right);
  const delta = number(update?.right);
  if (!radial || [angle, 'Math'].includes(radial) || !op(test, '<') || !id(test.left, radial) ||
      update?.operator !== '+=' || !id(update.left, radial) || !(delta > 0) ||
      start === null || start < 0 || !(stop > start + delta)) return;
  const inner = second.body, call = inner.body.expression;
  if (inner.init?.kind !== 'let' || inner.init.declarations.length !== 1 ||
      call?.type !== 'CallExpression' || call.callee.computed || !id(call.callee.property, 'set')) return;
  const z = inner.init.declarations[0].id.name;
  const [a, b, c] = call.arguments;
  const depth = math(c, 'floor'), step = depth?.right?.name;
  if (!z || !step || new Set([angle, radial, z, step, 'Math']).size !== 5 ||
      !op(depth, '/') || !id(depth.left, z) ||
      !id(voxelRadius(a, 'cos', angle, step), radial) ||
      !id(voxelRadius(b, 'sin', angle, step), radial)) return;
  const axis = next?.expression;
  const [cx, cy, size] = axis?.arguments || [];
  const shaft = axis?.type === 'CallExpression' && !axis.callee.computed &&
    id(axis.callee.property, 'cylZ') && id(axis.callee.object, call.callee.object?.name) &&
    number(cx) === 0 && number(cy) === 0 && number(size) > 0;
  return {end: shaft ? next : call, mode: 'radial', start, stop, delta,
    shaftRadius: shaft ? number(size) : null,
    title: '等角采样 × 径向铺设' + (shaft ? ' × 中心轴' : ''),
    reason: `沿 ${count} 个方向，半径从 ${start} 开始，每次增加 ${delta}，小于 ${stop} 时继续。平面坐标除以 ${step} 再向下取整，相邻采样可能写入同一格。` +
      (shaft ? `随后同一对象在原点调用 cylZ，半径为 ${number(size)}。共轴不保证叶片和轴相连。` : '')};
}
