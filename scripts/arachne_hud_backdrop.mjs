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
