import { createRequire } from "node:module";
import fs from "node:fs/promises";
const require = createRequire(import.meta.url);
const sharp = require("/opt/vm/preinstall/npm-global/lib/node_modules/sharp");
const { background } = await import("/tmp/v8/lesson-visuals.mjs");
const [w,h,out]=process.argv.slice(2);
await fs.writeFile(out, await sharp(background({kind:"operation"},{grid:[]},+w,+h)).png().toBuffer());
console.log("bg ok");
