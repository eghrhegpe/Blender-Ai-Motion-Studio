'use strict';
// One presented-frame clock for source-bound films. Never use a rounded PTS
// as a seek target; only requestVideoFrameCallback metadata can enter here.
function createPresentedFrameCursor(video, {fps, frameCount, isActive, onFrame, onUnaligned}) {
 const enabled=typeof video.requestVideoFrameCallback==='function';
 let generation=0,pending=null,time=null;
 function reset(){
  time=null;generation++;
  if(pending!==null&&typeof video.cancelVideoFrameCallback==='function')
   video.cancelVideoFrameCallback(pending);
  pending=null;
 }
 function queue(){
  if(!enabled||pending!==null||video.seeking)return;
  const token=generation;
  pending=video.requestVideoFrameCallback((_now,meta)=>{
   if(token!==generation)return;
   pending=null;
   const pts=meta.mediaTime,frame=Math.round(pts*fps);
   if(isActive()&&!video.seeking&&!video.paused&&Number.isFinite(pts)&&pts>=0&&
      Math.abs(pts-video.currentTime)<=.25*Math.max(1,Math.abs(video.playbackRate))+1/fps){
    if(frame>=0&&frame<frameCount()&&Math.abs(pts*fps-frame)<.001){
     // Container timestamp rounding can be a microsecond below frame N.
     const presented=frame/fps;
     if(time===null||presented>=time){time=presented;onFrame(presented,frame);}
    }else if(pts<frameCount()/fps&&onUnaligned&&(time===null||pts>=time)){
     // Aggregate frame count / average frame rate alone cannot prove CFR.
     // Preserve the caller's media-time fallback for genuinely off-grid PTS.
     time=pts;onUnaligned(pts);
    }
   }
   if(token===generation)queue();
  });
 }
 return {enabled,reset,queue,get time(){return time;}};
}
