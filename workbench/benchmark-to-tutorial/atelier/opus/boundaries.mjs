// Analyse a module without importing or executing the submission.
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';

const [file, entry, deps] = process.argv.slice(2);
const {parse} = createRequire(resolve(deps, 'package.json'))('acorn');
const src = readFileSync(file, 'utf8');
const comments = [];
const options = {sourceType:'module', ecmaVersion:'latest', locations:true};
const ast = parse(src, {...options, onComment:comments});
const functions = new Map(ast.body.map(n=>n.declaration ?? n)
  .filter(n=>n.type==='FunctionDeclaration').map(n=>[n.id.name,n]));
const stops = [], edits = [], visited = new Set();

// A utility called from several sites can also run inside a loop or a
// deferred callback. Never emit stops inside such shared definitions.
const calls = new Map();
const methods = new Set(['bb','box','rod','lathe','cyl','sph','torus','plate','tube','mat','RX','RY','RZ']);
function batchRoot(node) {
  while (node.type==='CallExpression' && node.callee.type==='MemberExpression')
    node=node.callee.object;
  return node.type==='Identifier' && node.name==='b';
}
function countCalls(node) {
  if (node.type==='CallExpression' && node.callee.type==='Identifier') {
    const key = node.callee.name;
    calls.set(key,(calls.get(key) ?? 0)+1);
  }
  // Wrap only the receiver. Chained rotations keep their original this
  // and arguments (including random draws) are evaluated exactly once.
  const callee = node.callee;
  if (entry==='buildInterior' && node.type==='CallExpression' &&
      callee.type==='MemberExpression' && !callee.computed &&
      methods.has(callee.property.name) && batchRoot(callee.object)) {
    const key = [callee.property.loc.start.line,callee.property.loc.start.column,JSON.stringify(src.slice(callee.property.start,node.end))];
    edits.push([callee.object.start,'globalThis.__bamsReceiver(']);
    edits.push([callee.object.end,','+key.join(',')+')']);
  }
  for (const child of Object.values(node)) {
    if (Array.isArray(child)) child.filter(x=>x?.type).forEach(countCalls);
    else if (child?.type) countCalls(child);
  }
}
countCalls(ast);

function headings(previous,stmt) {
  return comments.filter(c=>c.start>=previous && c.end<=stmt.start &&
    !src.slice(src.lastIndexOf('\n',c.start-1)+1,c.start).trim());
}

// Keep an unlabelled helper (e.g. a pastry shape) with its caller's chapter.
function hasSections(fn) {
  const body = fn.body.body;
  return body.some((stmt,i)=>headings(i ? body[i-1].end : fn.body.start+1,stmt).length);
}

function analyse(name) {
  if (visited.has(name)) return;
  visited.add(name);
  const fn = functions.get(name);
  if (!fn) throw Error('Missing function '+name);
  const doc = comments.find(c=>c.loc.end.line===fn.loc.start.line-1 &&
    !src.slice(c.end, fn.start).trim());
  let previous = fn.body.start+1, group, chapter = doc?.value.trim() || name;
  function close() {
    if (!group) return;
    const {first,last,title,kind} = group;
    const id = stops.length;
    stops.push({name,title,kind,chapter:group.chapter,line:first.loc.start.line,end:last.loc.end.line,
      source:src.slice(first.start,last.end)});
    // Insert only after a complete statement, never inside loops or callbacks.
    edits.push([last.end,';globalThis.__bamsStop('+id+');']);
    group = undefined;
  }
  for (const stmt of fn.body.body) {
    const notes = headings(previous,stmt);
    const heading = notes.at(-1);
    const section = notes.map(c=>c.value.match(/^\s*={3,}\s*(.+?)\s*={3,}\s*$/u)).find(Boolean);
    const label = heading?.value.replace(/^[\s—=]+|[\s—=]+$/gu,'');
    const call = stmt.expression?.type==='CallExpression' ? stmt.expression : null;
    const helper = call?.callee.type==='Identifier' && functions.has(call.callee.name) &&
      calls.get(call.callee.name)===1 && hasSections(functions.get(call.callee.name))
      ? call.callee.name : null;
    const animation = call && src.slice(call.callee.start,call.callee.end)==='ctx.anim.push';
    // Registering motion does not end a construction chapter. A second
    // component under the same heading may follow the animation callback.
    if (animation) {
      stops.push({name, title:name, kind:'animation', line:stmt.loc.start.line,
        end:stmt.loc.end.line, source:src.slice(stmt.start,stmt.end)});
      previous = stmt.end;
      continue;
    }
    if (label || helper || section) close();
    if (section) chapter = section[1];
    if (helper) {
      analyse(helper);
    } else if (!stmt.directive) {
      group ??= {chapter,first:label ? heading : stmt,title:label || doc?.value.trim() || name,
                 kind:'geometry'};
      group.last = stmt;
    }
    previous = stmt.end;
  }
  close();
}
analyse(entry);
let probe = src;
for (const [index,code] of edits.sort(([a],[b])=>b-a))
  probe = probe.slice(0,index)+code+probe.slice(index);
parse(probe, options);
process.stdout.write(JSON.stringify({stops,probe}));
