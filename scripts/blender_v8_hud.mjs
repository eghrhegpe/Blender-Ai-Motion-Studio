// 把事实交给固定 V8 模块：不重画任何字形，只填 plan/frame 字段。
import { createRequire } from "node:module";
import fs from "node:fs/promises";
const require = createRequire(import.meta.url);
const sharp = require(process.env.MOTION_STUDIO_SHARP || "sharp");
const { overlay } = await import(process.env.MOTION_STUDIO_V8 || "./lesson-visuals.mjs");
const facts = JSON.parse(await fs.readFile(process.argv[2], "utf8"));
const { W, H } = facts;
const plan = { W, H, fps: facts.fps, frames: { length: facts.totalFrames }, chapters: facts.chapters ?? [],
  visual: { title: facts.title, credit: facts.credit, creditX: Math.min(320, Math.max(155, 50 + Array.from(facts.title).length * 28)), theme: facts.theme } };
const f = { kind: "operation", index: facts.index, phase: facts.phase, confirmed: facts.confirmed ?? true,
  cueIndex: (facts.keys?.length ?? 1) - 1,
  op: { title: facts.opTitle, status: facts.status, keys: facts.keys, detail: facts.detail, value: facts.value ?? "" } };
const svg = overlay(f, {}, plan);
await fs.writeFile(process.argv[3], await sharp(Buffer.from(svg)).resize(W, H).png().toBuffer());
console.log("hud ok", W, H);
