// Parse staged modules without importing submission code.
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import {recognize as angular} from './angular.mjs';
import {recognize as projection} from './projection.mjs';
import {recognize as spacing} from './spacing.mjs';

import {refine} from './radial.mjs';

const [deps, root] = process.argv.slice(2);
const {parse} = createRequire(resolve(deps, 'package.json'))('acorn');
const rules = Object.entries({angular, projection, spacing});
const matches = [];

function scan(file, code) {
  function visit(node, next) {
    if (!node?.type) return;
    for (const [kind, recognize] of rules) {
      const result = recognize(node);
      if (!result) continue;
      // Show only the loop header and angle initializer, not the entire body.
      const detail = kind === 'spacing' && refine(node, result.parameters, next);
      if (detail) {
        const {title, reason, end: _, ...layout} = detail;
        result.title = title;
        result.reason += reason;
        result.parameters.layout = layout;
      }
      const last = detail ? detail.end : kind === 'spacing' ? node.body.body[0].declarations[0] : node;
      const start = node.loc.start, end = last.loc.end;
      matches.push({kind, file, start, end, ...result, excerpt: code.slice(node.start, last.end)});
    }
    for (const child of Object.values(node)) {
      if (Array.isArray(child)) child.forEach((entry, i) => visit(entry, child[i+1]));
      else if (child?.type) visit(child);
    }
  }
  visit(parse(code, {sourceType: 'module', ecmaVersion: 'latest', locations: true}));
}

for (const file of JSON.parse(readFileSync(0, 'utf8'))) {
  scan(file, readFileSync(resolve(root, file), 'utf8'));
}
process.stdout.write(JSON.stringify(matches));
