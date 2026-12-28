import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {launchNativeBrowser} from '../scripts/arachne_native_browser.mjs';

// Synthetic external-module layouts, not copies of or executions of the
// official Windows package. Its 0.4.0 render-browser.mjs has only a hardware
// argument provider; later packages have a separate launcher too.
async function fixture(t,source,withPlaywright=true){
 const dir=await fs.mkdtemp(path.join(os.tmpdir(),'arachne-browser-'));
 t.after(()=>fs.rm(dir,{recursive:true,force:true}));
 await fs.writeFile(path.join(dir,'package.json'),'{}');
 await fs.writeFile(path.join(dir,'render-browser.mjs'),source);
 if(withPlaywright){
  const dep=path.join(dir,'node_modules','playwright-core');
  await fs.mkdir(dep,{recursive:true});
  await fs.writeFile(path.join(dep,'package.json'),'{"name":"playwright-core","main":"index.cjs"}');
  await fs.writeFile(path.join(dep,'index.cjs'),"module.exports={chromium:{launch:async opts=>({via:'packaged playwright',opts})}}");
 }
 return dir;
}
const legacy="export const hardwareRenderArgs=()=>['--enable-gpu'];";
const expectedArgs=['--disable-background-networking','--enable-gpu'];
const exe='C:/native package/chrome-headless-shell.exe';

test('stable 0.4.0-shaped module uses its packaged Playwright with original scene sandbox and hardware arguments',async t=>{
 const dir=await fixture(t,legacy);
 assert.deepEqual(await launchNativeBrowser(dir,exe),{via:'packaged playwright',opts:{headless:true,chromiumSandbox:true,executablePath:exe,args:expectedArgs}});
});

test('newer native module calls its launcher, without consulting legacy Playwright',async t=>{
 const dir=await fixture(t,legacy+"export const launchRenderBrowser=async opts=>({via:'official',opts});",false);
 assert.deepEqual(await launchNativeBrowser(dir,exe),{via:'official',opts:{executablePath:exe,args:expectedArgs}});
});

test('failed modern native launcher is not retried through legacy browser',async t=>{
 const dir=await fixture(t,legacy+"export const launchRenderBrowser=()=>{throw Error('native launch failed')};");
 await assert.rejects(launchNativeBrowser(dir,exe),/native launch failed/);
});

test('malformed native module or unsafe hardware args fail closed before browser launch',async t=>{
 for(const [source,message] of [
  ['export const hardwareRenderArgs=1;',/Missing official hardwareRenderArgs/],
  ['export const hardwareRenderArgs=()=>[];export const launchRenderBrowser=false;',/Invalid official launchRenderBrowser/],
  ["export const hardwareRenderArgs=()=>['--no-sandbox'];",/Invalid official hardware render args/],
  ["export const hardwareRenderArgs=()=>['--disable-setuid-sandbox'];",/Invalid official hardware render args/],
  ['export const hardwareRenderArgs=()=>null;',/Invalid official hardware render args/],
 ]){
  const dir=await fixture(t,source);
  await assert.rejects(launchNativeBrowser(dir,exe),message);
 }
});
