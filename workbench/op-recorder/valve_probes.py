"""Read the JX-03 ray assertions as data. No bpy or execution of the model."""
import ast
import math


# Match the actual first-hit test, including its miss branch and strict inequality.
_TEMPLATE = """
def probe(name, p, direction, expected):
    hit, location, _, _ = ev.ray_cast(p, direction)
    distance = (location-Vector(p)).length if hit else None
    assert (distance is None if expected is None else
            hit and abs(distance-expected) < TOL), (name, distance)
    checks[name] = round(distance, 4) if hit else 'clear'
"""


def _number(value):
    if type(value) not in (float, int) or not math.isfinite(value) or abs(value) > 1e9:
        raise ValueError('Expected a finite design number')
    return value


def _vector(values):
    if not isinstance(values, tuple) or len(values) != 3:
        raise ValueError('Expected an XYZ tuple')
    return tuple(map(_number, values))


def _read(node, env):
    """Only the literals, loop substitutions and vector math in this exercise."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name) and node.id in env:
        return env[node.id]
    if isinstance(node, ast.Tuple):
        return tuple(_read(item, env) for item in node.elts)
    if isinstance(node, ast.JoinedStr):
        parts = []
        for part in node.values:
            if isinstance(part, ast.Constant):
                parts.append(part.value)
            elif isinstance(part, ast.FormattedValue) and part.conversion == -1 and not part.format_spec:
                parts.append(str(_number(_read(part.value, env))))
            else:
                raise ValueError('Unsupported label format')
        return ''.join(parts)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = _read(node.operand, env)
        if isinstance(value, tuple):
            return tuple(-v for v in _vector(value))
        return -_number(value)
    if isinstance(node, ast.BinOp):
        a, b = _read(node.left, env), _read(node.right, env)
        if isinstance(node.op, ast.Add) and isinstance(a, tuple):
            return tuple(x+y for x, y in zip(_vector(a), _vector(b)))
        a, b = _number(a), _number(b)
        if isinstance(node.op, ast.Add):
            return a+b
        if isinstance(node.op, ast.Mult):
            return a*b
        if isinstance(node.op, ast.Pow) and b == .5:
            return math.sqrt(a)
    if isinstance(node, ast.Call) and not node.keywords:
        if isinstance(node.func, ast.Name) and node.func.id == 'Vector' and len(node.args) == 1:
            return _vector(_read(node.args[0], env))
        if isinstance(node.func, ast.Attribute) and node.func.attr == 'normalized' and not node.args:
            v = _vector(_read(node.func.value, env))
            length = math.hypot(*v)
            if length:
                return tuple(x/length for x in v)
    raise ValueError(f'Unsupported probe expression at line {node.lineno}')


def extract(source: str):
    """Return (label, origin, direction, expected distance or None, tolerance, line)."""
    tree = ast.parse(source)
    for binding in ("body = bpy.data.objects.new('JX-03', mesh)",
                    "ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())"):
        template = ast.parse(binding).body[0]
        name = template.targets[0].id
        writes = [s for s in tree.body if any(
            isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Store)
            for n in ast.walk(s))]
        if len(writes) != 1 or ast.dump(writes[0]) != ast.dump(template):
            raise ValueError(f'Unsupported binding for {name}')
    helpers = [s for s in tree.body if isinstance(s, ast.FunctionDef) and s.name == 'probe']
    if len(helpers) != 1:
        raise ValueError('Expected one probe helper')
    helper = helpers[0]
    tests = [s.test for s in helper.body if isinstance(s, ast.Assert)]
    if len(tests) != 1 or not isinstance(tests[0], ast.IfExp) or not isinstance(tests[0].orelse, ast.BoolOp):
        raise ValueError('Unsupported probe assertion')
    compare = tests[0].orelse.values[-1]
    if not isinstance(compare, ast.Compare) or not isinstance(compare.comparators[0], ast.Constant):
        raise ValueError('Expected literal ray tolerance')
    tol = _number(compare.comparators[0].value)
    if tol <= 0 or ast.dump(helper) != ast.dump(ast.parse(_TEMPLATE.replace('TOL', repr(tol))).body[0]):
        raise ValueError('Unsupported probe semantics')

    rows = []

    def visit(stmt, env):
        if isinstance(stmt, ast.For) and isinstance(stmt.target, ast.Name) and not stmt.orelse:
            values = ast.literal_eval(stmt.iter)
            if not isinstance(values, (list, tuple)) or not values:
                raise ValueError('Expected a non-empty list of coordinates')
            for value in values:
                for child in stmt.body:
                    visit(child, {**env, stmt.target.id: _number(value)})
            return
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            call = stmt.value
            if isinstance(call.func, ast.Name) and call.func.id == 'probe' and not call.keywords:
                label, origin, direction, distance = (_read(arg, env) for arg in call.args)
                if not isinstance(label, str) or not math.hypot(*_vector(direction)):
                    raise ValueError('Invalid ray label or direction')
                if len(rows) >= 256:
                    raise ValueError('Too many rays')
                rows.append((label, _vector(origin), direction, None if distance is None else
                             _number(distance), tol, call.lineno))
                return
        raise ValueError(f'Unsupported probe statement at line {stmt.lineno}')

    env = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id in ('normal', 'mouth'):
                    env[target.id] = _read(stmt.value, env)
        if any(isinstance(n, ast.Name) and n.id == 'probe' for n in ast.walk(stmt)):
            if stmt.lineno <= helper.lineno:
                raise ValueError('Probe used before definition')
            visit(stmt, env)
    if not rows:
        raise ValueError('Missing probe calls')
    return rows
