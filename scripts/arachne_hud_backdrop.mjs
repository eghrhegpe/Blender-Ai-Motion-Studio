/**
 * A restrained translucent header scrim for chapter-span films. Composition
 * order: V8 background, full native capture/layout, scrim, pinned V8 overlay.
 * The raw capture and the V8 overlay are deliberately not modified.
 */
export const HUD_SCRIM=Object.freeze({
  baseHeight:720,
  textThroughY:171,
  transparentFromY:205,
  rgb:Object.freeze([16,29,36]),
  topAlpha:237,
  textAlpha:230,
});
const smooth=u=>u*u*(3-2*u);

/** Returns straight, unpremultiplied alpha bytes, normalized to 720px height. */
export function hudBackdropAlpha(y,height=HUD_SCRIM.baseHeight){
  if(!Number.isInteger(height)||height<1||!Number.isInteger(y)||y<0||y>=height)
    throw new RangeError('Invalid HUD scrim row or height');
  const py=y*HUD_SCRIM.baseHeight/height;
  const {textThroughY,transparentFromY,topAlpha,textAlpha}=HUD_SCRIM;
  if(py<=textThroughY)
    return Math.round(topAlpha+(textAlpha-topAlpha)*smooth(py/textThroughY));
  if(py>=transparentFromY)return 0;
  return Math.round(textAlpha*(1-smooth((py-textThroughY)/(transparentFromY-textThroughY))));
}

/** Sharp raw composite input, computed once per output extent, reusable as-is. */
export function makeHudBackdrop(width,height){
  if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1)
    throw new RangeError('Invalid HUD scrim extent');
  const input=Buffer.alloc(width*height*4);
  const row=Buffer.alloc(width*4);
  for(let y=0;y<height;y++){
    const alpha=hudBackdropAlpha(y,height);
    if(alpha===0)break;
    const px=Buffer.from([...HUD_SCRIM.rgb,alpha]);
    row.fill(px);
    row.copy(input,y*row.length);
  }
  return {input,raw:{width,height,channels:4},blend:'over'};
}

/** Opt-in for the shared compact floating HUD. Legacy chapter renderers keep
 * makeHudBackdrop unchanged until their independent image verifier supports
 * this measured-mask contract. No native pixels, camera or overlay are edited.
 *
 * The identical header prefix must be present in the actual emitted SVG;
 * this refuses relocated/GUI stills, uncompressed key HUDs and hero cards.
 * Rasterization is the authority for text bounds (including font fallback).
 */
export const MEASURED_HUD_SCRIM=Object.freeze({
  policy:'measured-compact-header-v1',
  baseHeight:720,
  coreMargin:4,
  halo:18,
  columnGap:64,
  rgb:HUD_SCRIM.rgb,
  alpha:HUD_SCRIM.topAlpha,
});

export async function makeMeasuredHudBackdrop({sharp,overlay,floating,render,plan,width,height,previous=null}){
  if(typeof sharp!=='function'||typeof overlay!=='function'||!floating?.frame||!floating?.svg||
      !Number.isInteger(width)||width<1||!Number.isInteger(height)||height<1||
      !Number.isFinite(plan?.W)||!Number.isFinite(plan?.H)||plan.W<1||plan.H<1||
      Math.abs(width/plan.W-height/plan.H)>1e-8)throw Error('Invalid measured HUD source/extent');
  const {frame}=floating;
  if(frame.kind!=='operation'||!frame.op||frame.previewSource||frame.op.keys?.length||
      frame.op.cue||frame.op.detail||frame.op.value)throw Error('Measured scrim requires compact operation header');
  const stripped={...frame,active:null,source:null,popover:null,extraSvg:'',previewSource:null};
  const isolated=String(overlay(stripped,{...render,anchors:{},axisGuide:null},plan));
  const footer='<rect width="'+plan.W+'" height="44" x="0" y="'+(plan.H-44)+'" fill="url(#fade)"/>';
  const end=isolated.indexOf(footer);
  if(end<0||isolated.indexOf(footer,end+1)!==-1)throw Error('Pinned header/footer structure changed');
  const prefix=isolated.slice(0,end);
  if(!String(floating.svg).startsWith(prefix))throw Error('Measured header differs from actual floating overlay');
  const headerSvg=Buffer.from(prefix+'</svg>');
  // Only reuse an already measured, render-local mask if the exact current
  // isolated SVG (including definitions and fonts) and extent still match.
  // The live floating prefix is checked above even on a cache hit.
  if(previous){
    if(previous.layer?.raw?.width!==width||previous.layer?.raw?.height!==height||
       !Buffer.isBuffer(previous.headerSvg)||!previous.headerSvg.equals(headerSvg))
      throw Error('Static measured header changed; cached raster is invalid');
    return previous;
  }
  const {data,info}=await sharp(headerSvg).resize(width,height,{fit:'fill'}).ensureAlpha().raw().toBuffer({resolveWithObject:true});
  if(info.width!==width||info.height!==height||info.channels!==4)throw Error('Measured header raster extent differs');
  const cfg=MEASURED_HUD_SCRIM,scale=height/cfg.baseHeight,margin=Math.max(1,Math.ceil(cfg.coreMargin*scale)),
        halo=Math.max(2,Math.ceil(cfg.halo*scale)),gap=Math.max(1,Math.ceil(cfg.columnGap*scale));
  // Column runs across the real isolated header. The substantial gap between
  // the left editorial stack and right-aligned chapter remains transparent.
  // Merge short intra-word/credit gaps, not the empty central canvas.
  const cols=new Uint8Array(width);
  let glyphPixels=0,glyphMaxY=-1;
  for(let y=0;y<height;y++)for(let x=0;x<width;x++)if(data[(y*width+x)*4+3]){
    cols[x]=1;glyphPixels++;glyphMaxY=y;
  }
  if(!glyphPixels)throw Error('Empty measured header glyph mask');
  const boxes=[];
  let left=-1,right=-1;
  function flush(){
    if(left<0)return;
    let top=height,bottom=-1;
    for(let y=0;y<=glyphMaxY;y++)for(let x=left;x<=right;x++)if(data[(y*width+x)*4+3]){
      top=Math.min(top,y);bottom=Math.max(bottom,y);
    }
    if(bottom<top)throw Error('Empty glyph region');
    boxes.push([left,top,right,bottom]);
  }
  for(let x=0;x<width;x++)if(cols[x]){
    if(left<0)left=x;else if(x-right>gap){flush();left=x;}right=x;
  }
  flush();
  const input=Buffer.alloc(width*height*4);
  for(const [l,t,r,b] of boxes){
    for(let y=Math.max(0,t-margin-halo);y<=Math.min(height-1,b+margin+halo);y++)
      for(let x=Math.max(0,l-margin-halo);x<=Math.min(width-1,r+margin+halo);x++){
        const dx=Math.max(0,l-margin-x,x-r-margin),dy=Math.max(0,t-margin-y,y-b-margin);
        const u=Math.max(0,1-Math.hypot(dx,dy)/halo),a=Math.round(cfg.alpha*smooth(u)),k=(y*width+x)*4;
        if(a>input[k+3]){input[k]=cfg.rgb[0];input[k+1]=cfg.rgb[1];input[k+2]=cfg.rgb[2];input[k+3]=a;}
      }
  }
  let affectedPixels=0,minGlyphAlpha=255,maxY=-1;
  for(let i=3;i<input.length;i+=4){
    if(input[i]){affectedPixels++;maxY=Math.floor((i-3)/4/width);}
    if(data[i])minGlyphAlpha=Math.min(minGlyphAlpha,input[i]);
  }
  if(minGlyphAlpha!==cfg.alpha)throw Error('Measured glyph fails scrim opacity floor');
  return {
    layer:{input,raw:{width,height,channels:4},blend:'over'},
    evidence:{policy:cfg.policy,boxes,glyphPixels,glyphMaxY,minGlyphAlpha,affectedPixels,maxY,margin,halo},
    // Exact isolated header evidence; the displayed SVG stays byte-identical.
    headerSvg,
  };
}

/** Reposition the existing pinned credit glyphs using actual font raster bounds,
 * not a character-count cap. No extra title line, font, or overlay renderer.
 * Keep the original coordinates when there is already a readable gap. */
export async function resolveStaticHeaderPlan({sharp,overlay,plan}){
  if(typeof sharp!=='function'||typeof overlay!=='function'||!Number.isInteger(plan?.W)||
      !Number.isInteger(plan?.H)||plan.W<640||!plan.visual)throw Error('Invalid static header plan');
  const {W,H}=plan,frame={kind:'operation',index:0,phase:-1,active:null};
  async function measure(p){
    const svg=String(overlay(frame,{grid:[],anchors:{}},p));
    const footer='<rect width="'+W+'" height="44" x="0" y="'+(H-44)+'" fill="url(#fade)"/>';
    const end=svg.indexOf(footer);
    if(end<0)throw Error('Pinned header structure changed');
    const texts=[...svg.slice(0,end).matchAll(/<text [^>]*>[\s\S]*?<\/text>/g)].map(m=>m[0]);
    if(texts.length!==3)throw Error('Expected exactly three pinned editorial header texts');
    const bounds=[];
    for(const tag of texts){
      // Use the pinned text element unchanged, in the original top-row
      // viewBox. The isolated raster measures the fonts actually installed.
      const src=Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="'+W+'" height="64" viewBox="0 0 '+W+' 64">'+tag+'</svg>');
      const {data,info}=await sharp(src).ensureAlpha().raw().toBuffer({resolveWithObject:true});
      let l=W,r=-1,t=64,b=-1;
      for(let y=0;y<info.height;y++)for(let x=0;x<info.width;x++)if(data[(y*info.width+x)*4+3]){
        l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y);
      }
      if(r<l||b<t||l===0||r===W-1||b===63)throw Error('Editorial header text empty or clipped');
      bounds.push([l,t,r,b]);
    }
    return bounds;
  }
  const before=await measure(plan),gap=12;
  const oldX=plan.visual.creditX??155;
  // Inclusive pixel bounds: require twelve truly empty pixels.
  const shift=Math.max(0,before[0][2]+gap+1-before[1][0]);
  const placed=shift?{...plan,visual:{...plan.visual,creditX:oldX+shift}}:plan;
  const after=shift?await measure(placed):before;
  if(after[1][0]-after[0][2]-1<gap||after[2][0]-after[1][2]-1<gap)
    throw Error('Editorial header cannot fit title, credit and theme in one row');
  return {plan:placed,evidence:{policy:'pinned-raster-credit-gap-v1',gap,creditX:placed.visual.creditX??155,
    oldCreditX:oldX,titleBounds:after[0],creditBounds:after[1],themeBounds:after[2],
    titleCreditGap:after[1][0]-after[0][2]-1,creditThemeGap:after[2][0]-after[1][2]-1}};
}
