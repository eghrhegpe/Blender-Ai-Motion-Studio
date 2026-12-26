// Recognize a possible projection correction, without assigning scene units.
function mathArg(node, name) {
  if (node.type !== 'CallExpression' || node.optional || node.arguments.length !== 1) return null;
  const fn = node.callee;
  return fn.type === 'MemberExpression' && !fn.optional && !fn.computed &&
    fn.object.type === 'Identifier' && fn.object.name === 'Math' &&
    fn.property.name === name ? node.arguments[0] : null;
}

function scalar(node) {
  if (node.type === 'Identifier') return node.name;
  if (node.type === 'Literal' && Number.isFinite(node.value)) return node.value;
  if (node.type !== 'MemberExpression' || node.optional || node.object.type !== 'Identifier') return null;
  if (node.object.name === 'Math') return null;
  if (!node.computed) return `${node.object.name}.${node.property.name}`;
  const index = node.property.value;
  return Number.isSafeInteger(index) && index >= 0 ? `${node.object.name}[${index}]` : null;
}

export function recognize(node) {
  if (node.type !== 'BinaryExpression' || node.operator !== '/') return null;
  const arg = mathArg(node.right, 'cos');
  if (!arg) return null;
  const angle = scalar(arg);
  if (angle === null || (typeof angle === 'number' && angle >= Math.PI / 2)) return null;
  let run = scalar(node.left);
  const span = mathArg(node.left, 'abs');
  if (span?.type === 'BinaryExpression' && span.operator === '-') {
    const a = scalar(span.left), b = scalar(span.right);
    if (a === null || b === null || a === b) return null;
    run = `|${a} − ${b}|`;
  }
  if (run === null || run === 0) return null;
  return {
    title: '用投影长度反推斜长',
    reason: `若 ${run} 是投影长度，${angle} 是与投影方向的夹角（弧度），则斜长乘夹角余弦等于投影长度。反推时须确认余弦为正且远离零。`,
    parameters: {run, angle},
  };
}
