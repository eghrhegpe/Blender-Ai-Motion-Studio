// Recognize the angle expression, without inferring a scene's actual period.
const binary = (node, op) => node?.type === 'BinaryExpression' && node.operator === op;
const member = (node, key) => node?.type === 'MemberExpression' && !node.computed &&
  !node.optional && node.property.name === key;

function scalar(node) {
  if (node.type === 'Identifier') return node.name;
  if (node.type === 'Literal' && Number.isFinite(node.value)) return node.value;
  if (node.type === 'UnaryExpression' && node.operator === '-' &&
      node.argument.type === 'Literal' && Number.isFinite(node.argument.value)) return -node.argument.value;
  return null;
}

export function recognize(node) {
  if (node.type !== 'CallExpression' || node.optional || node.arguments.length !== 2 ||
      !member(node.callee, 'setFromAxisAngle')) return null;
  const [axis, angle] = node.arguments;
  if (axis.type !== 'Identifier' || !binary(angle, '*')) return null;
  const factors = [angle.left, angle.right].flatMap(f => binary(f, '*') ? [f.left, f.right] : [f]);
  if (factors.length !== 3) return null;
  const pi = factors.find(f => member(f, 'PI') && f.object.type === 'Identifier' && f.object.name === 'Math');
  const phase = factors.find(f => binary(f, '/') && binary(f.left, '-'));
  if (!pi || !phase || phase.left.left.type !== 'Identifier') return null;
  const time = phase.left.left.name;
  const offset = scalar(phase.left.right);
  const interval = scalar(phase.right);
  const halfTurns = scalar(factors.find(f => f !== pi && f !== phase));
  if (offset === null || interval === null || halfTurns === null ||
      (typeof interval === 'number' && interval <= 0) ||
      (typeof halfTurns === 'number' && (!Number.isInteger(halfTurns) || halfTurns === 0)) ||
      [offset, interval, halfTurns].includes(time)) return null;
  return {
    title: '按半圈数控制轴角旋转',
    reason: `若转轴和其余参数固定，${time} 从 ${offset} 增加一个正间隔（${interval}），角度变化为 π × ${halfTurns} 弧度。奇数个半圈不能恢复原朝向。`,
    parameters: {axis: axis.name, time, offset, interval, halfTurns},
  };
}
