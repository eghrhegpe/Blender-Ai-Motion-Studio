// Match the loop header and first angle initializer, not the completed geometry.
const id = (n, name) => n?.type === 'Identifier' && n.name === name;
const op = (n, sign) => n?.type === 'BinaryExpression' && n.operator === sign;

export function recognize(node) {
  if (node.type !== 'ForStatement') return null;
  const {init, test, update, body} = node;
  if (init?.kind !== 'let' || init.declarations.length !== 1 || !op(test, '<')) return null;
  const [start] = init.declarations;
  const index = start.id.name;
  const count = test.right.value;
  if (!index || index === 'TAU' || start.init?.value !== 0 || !id(test.left, index) ||
      !Number.isSafeInteger(count) || count < 2 ||
      update?.operator !== '++' || !id(update.argument, index)) return null;

  const first = body.type === 'BlockStatement' && body.body[0];
  if (first?.kind !== 'const') return null;
  const {id: target, init: product} = first.declarations[0];
  if (!target.name || target.name === index || target.name === 'TAU') return null;
  const scaled = n => op(n, '*') && (
    (id(n.left, 'TAU') && id(n.right, index)) ||
    (id(n.right, 'TAU') && id(n.left, index)));
  const ratio = n => op(n, '/') && n.right.value === count && id(n.left, index);
  const valid = op(product, '*')
    ? (id(product.right, 'TAU') && ratio(product.left)) ||
      (id(product.left, 'TAU') && ratio(product.right))
    : op(product, '/') && product.right.value === count && scaled(product.left);
  if (!valid) return null;

  return {
    title: '整圈等角采样',
    reason: `若 TAU 表示 2π，${index} 从 0 到 ${count - 1} 时，${target.name} 每次增加 360° / ${count}，不重复整圈端点。`,
    parameters: {index, count, angle: target.name, stepDegrees: 360 / count},
  };
}
