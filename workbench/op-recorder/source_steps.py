"""Blender workbench: follow a trusted, straight-line Python session statement by statement."""
import ast
import html
import inspect
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from trace_to_lesson import step_to_cmd


def whole_shell(step):
    g = step.get('geometry')
    return (g and step['id']=='mesh.extrude_region_move' and not g['boundary']
            and g['selected'][2] == g['before'][2] > 0)


def keys(step, mode):
    """Only surface operator shapes whose arguments survive the existing converter."""
    if whole_shell(step) or (step.get('geometry') and not step['geometry']['changed']):
        return None
    if step['ret'] != ['FINISHED'] or step['args']:
        return None
    op, kw = step['id'], step['kwargs']
    if op == 'object.mode_set':
        if kw != {'mode': 'OBJECT' if mode == 'EDIT_MESH' else 'EDIT'}:
            return None
    elif mode != 'EDIT_MESH':
        return None
    elif op == 'mesh.select_all':
        if kw not in ({'action': 'SELECT'}, {'action': 'DESELECT'}):
            return None
    elif op == 'mesh.extrude_region_move':
        if set(kw) != {'TRANSFORM_OT_translate'} or set(kw['TRANSFORM_OT_translate']) != {'value'}:
            return None
    elif op in ('transform.resize', 'transform.translate'):
        if set(kw) != {'value'}:
            return None
    elif op == 'mesh.inset':
        if set(kw) - {'thickness', 'depth', 'use_even_offset'} or kw.get('depth', 0) or not kw.get('use_even_offset', True):
            return None
        if 'thickness' not in kw:
            return None
    else:
        return None
    try:
        cmd = step_to_cmd(step)['cmd']
    except ValueError:
        return None
    if op == 'mesh.inset' and float(cmd.split()[1]) != kw['thickness']:
        return None
    return {'TAB': 'Tab', 'EXIT': 'Tab', 'ALL': 'A', 'DESEL': 'Alt+A'}.get(cmd, cmd + ' ↵')


def capture(fn):
    import bpy
    import recorder

    lines, first = inspect.getsourcelines(fn)
    body = ast.parse(''.join(lines)).body[0].body
    if isinstance(body[-1], ast.Return) and isinstance(body[-1].value, (ast.Name, ast.Constant, type(None))):
        body = body[:-1]
    if any(not isinstance(n, (ast.Expr, ast.Assign)) for n in body):
        raise ValueError("Expected a straight-line session")
    starts = {first+n.lineno-1: n for n in body}
    if len(starts) != len(body):
        raise ValueError('Use separate lines for statements')
    pages = []

    def trace(frame, event, arg):
        if frame.f_code is not fn.__code__:
            return None
        if event == 'line' and frame.f_lineno in starts:
            n = starts[frame.f_lineno]
            if not isinstance(n, ast.Return) and (not pages or pages[-1][0] != frame.f_lineno):
                pages.append((frame.f_lineno, n, len(log), bpy.context.mode))
        return trace

    original, previous = recorder.CATEGORIES, sys.gettrace()
    recorder.CATEGORIES += ('transform',)
    import edit_audit
    log = recorder.install(audit=edit_audit)
    try:
        sys.settrace(trace)
        fn()
    finally:
        sys.settrace(previous)
        recorder.uninstall()
        recorder.CATEGORIES = original
    for i, (line, node, start, mode) in enumerate(pages):
        calls = log[start:pages[i+1][2] if i+1 < len(pages) else len(log)]
        code = ''.join(lines[node.lineno-1:node.end_lineno]).strip()
        hint = None
        if len(calls) == 1 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            if ast.unparse(node.value.func) == 'bpy.ops.' + calls[0]['id']:
                hint = keys(calls[0], mode)
        evidence = calls[0].get('geometry') if len(calls)==1 else None
        yield line, code, hint, evidence


def render(name, pages):
    cards = []
    for i, (line, code, hint, evidence) in enumerate(pages, 1):
        label = '等效按键建议 · ' + hint if hint else '阅读源码 · 手动继续'
        if evidence:
            if not evidence['boundary'] and evidence['selected'][2] == evidence['before'][2] > 0:
                label += ' · 全部面已选，网格无边界'
            if not evidence['changed']:
                label += ' · ' + ('空选区' if not any(evidence['selected']) else '选区非空') + ' · 网格未变化，核对操作参数'
            label += f" · 顶点/边/面 {evidence['before']} → {evidence['after']}"
        cards.append(f'<section hidden><small>{i} / {len(pages)}　{html.escape(name)} · L{line}</small>'
                     f'<pre>{html.escape(code)}</pre><strong>{html.escape(label)}</strong></section>')
    return """<!doctype html><meta charset="utf-8"><title>BAMS · 源码跟练</title>
<style>body{background:#141b25;color:#bac9d8;font:20px system-ui;margin:12vh 8vw}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#202c3a;padding:2rem;color:#fff}
strong{color:#70e1cb}button{padding:.7rem 1rem;margin:2rem 1rem 0 0}</style>
<h2>源码跟练</h2>""" + ''.join(cards) + """
<button id="back">← 上一步</button><button id="next">下一步 →</button>
<script>
const pages=document.querySelectorAll('section'), prev=document.querySelector('#back'),
forward=document.querySelector('#next'); let i=0;
function show(n){
 pages[i].hidden=true; i=Math.max(0,Math.min(n,pages.length-1)); pages[i].hidden=false;
 prev.disabled=i===0; forward.disabled=i===pages.length-1;
}
prev.onclick=()=>show(i-1); forward.onclick=()=>show(i+1);
onkeydown=e=>{if(e.key==='ArrowRight')show(i+1);if(e.key==='ArrowLeft')show(i-1)};show(0);
</script>"""


if __name__ == '__main__':
    src, dst = map(Path, sys.argv[sys.argv.index('--')+1:])
    pages = list(capture(runpy.run_path(str(src))['session']))
    if not pages:
        raise ValueError('No statements captured')
    dst.write_text(render(src.name, pages), encoding='utf-8')
    print(len(pages), 'steps;', sum(bool(k) for _, _, k, _ in pages), 'key hints')
