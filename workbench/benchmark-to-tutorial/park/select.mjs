// Select complete definitions in reviewed sections, without importing the submission into Node.
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
const [path,deps]=process.argv.slice(2);
const {parse}=createRequire(resolve(deps,'package.json'))('acorn');
const src=readFileSync(path,'utf8'), comments=[];
const ast=parse(src,{sourceType:'module',ecmaVersion:'latest',locations:true,onComment:comments});
const headings=comments.filter(c=>/^\s*-{3}/.test(c.value));
const code=[], rows=[], helpers=[];
for (const node of ast.body) {
  const text=src.slice(node.start,node.end);
  const section=headings.filter(c=>c.end<=node.start).at(-1);
  const chapter=section?.value.replace(/^[-\s]+|[-\s]+$/g,'');
  if (node.type==='ImportDeclaration' && node.source.value!=='./signs.mjs') code.push(text);
  if (node.type==='VariableDeclaration' && ['B','def'].includes(node.declarations[0].id.name)) code.push(text);
  if (!['家具','泳圈与皮筏','机械件'].includes(chapter)) continue;
  if (node.type==='ForStatement') continue; // digit glyphs require the excluded signs module
  if (node.type==='VariableDeclaration') {
    helpers.push({name:node.declarations[0].id.name,text});
  } else {
    const call=node.expression;
    if (call?.callee?.name!=='def' || typeof call.arguments[0].value!=='string') throw Error(text);
    const name=call.arguments[0].value;
    const used=helpers.filter(h=>text.includes(h.name+'('));
    rows.push({chapter,name,title:name,line:node.loc.start.line,end:node.loc.end.line,
      source:[...used.map(h=>h.text),text].join('\n\n')});
  }
  code.push(text);
}
if (!rows.length) throw Error('No model definitions');
process.stdout.write(JSON.stringify({rows,code:code.join('\n')+'\nexport default out;'}));
