/** Shared launcher for the exact external Arachne browser and renderer.
 * Stable 0.4.0 exports only hardwareRenderArgs; newer native packages expose
 * launchRenderBrowser as well. Use the legacy packaged Playwright path only
 * when that export is absent, never when native launch itself fails.
 */
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createRequire} from 'node:module';

export async function launchNativeBrowser(consoleDir, executablePath){
 const native=await import(pathToFileURL(path.join(consoleDir,'render-browser.mjs')));
 if(typeof native.hardwareRenderArgs!=='function')throw Error('Missing official hardwareRenderArgs export');
 const hardwareArgs=native.hardwareRenderArgs();
 if(!Array.isArray(hardwareArgs)||hardwareArgs.some(arg=>typeof arg!=='string'||/^--(?:no-sandbox|single-process|disable-[\w-]*sandbox)(?:=|$)/.test(arg)))throw Error('Invalid official hardware render args');
 const args=['--disable-background-networking',...hardwareArgs];
 if(typeof native.launchRenderBrowser==='function')return native.launchRenderBrowser({executablePath,args});
 if(native.launchRenderBrowser!==undefined)throw Error('Invalid official launchRenderBrowser export');
 // Use only Playwright installed with the verified Arachne console package.
 const nativeRequire=createRequire(path.join(consoleDir,'package.json'));
 const {chromium}=nativeRequire('playwright-core');
 return chromium.launch({headless:true,chromiumSandbox:true,executablePath,args});
}
