import React,{useEffect,useRef} from 'react'
import {FaceLandmarker} from '@mediapipe/tasks-vision'
import clip from './blinkbridge.mp4?url'
import type {useFaceTracking} from './tracking'
import type {Gate} from './gate'
import {mountEyeDepth} from './depth'
type Camera=ReturnType<typeof useFaceTracking>
function FacialMeshOverlay(ctx:CanvasRenderingContext2D,d:Camera['d'],live:boolean){
 ctx.lineWidth=.65
 ctx.strokeStyle='rgba(150,220,245,.35)'
 ctx.fillStyle='#c4faff'
 const node=(x:number,y:number)=>{
   ctx.beginPath();ctx.arc(x,y,1.6,0,Math.PI*2);ctx.fill()
 }
 if(live){
   for(const {start,end} of FaceLandmarker.FACE_LANDMARKS_TESSELATION){
     const a=d.points[start],b=d.points[end]
     if(!a||!b||start>end||a.y>.85)continue
     ctx.beginPath();ctx.moveTo(600-a.x*600,a.y*600);ctx.lineTo(600-b.x*600,b.y*600);ctx.stroke()
     if(start%4===0)node(600-a.x*600,a.y*600)
   }
   return
 }
 const point=(i:number,j:number)=>[300+Math.cos(i*Math.PI/12+j*.065)*(128+j*33),290+Math.sin(i*Math.PI/12+j*.065)*(60+j*36)]
 for(let j=0;j<6;j++)for(let i=0;i<24;i++){
   const [x,y]=point(i,j)
   node(x,y)
   for(const [u,v] of [point(i+1,j),point(i,j+1),point(i-1,j+1)]){
     ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(u,v);ctx.stroke()
   }
 }
}
export function EyeStage({cam,g,hold,reduced}:{cam:Camera,g:Gate,hold:number,reduced:boolean}){
 const output=useRef<HTMLCanvasElement>(null)
 const canvas=useRef<HTMLCanvasElement>(null)
 const source=useRef<HTMLVideoElement>(null)
 const {live,d}=cam
 useEffect(()=>{
   const ctx=canvas.current!.getContext('2d')!
   const video=source.current!
   const depth=!live&&!reduced?mountEyeDepth(canvas.current!,output.current!):null
   let previous=''
   let id=0
   function draw(){
     id=requestAnimationFrame(draw)
     const state=[video.readyState,d.dim,d.cover,g.start].join('/')
     if(!live&&!g.start&&previous===state)return
     previous=state
     ctx.clearRect(0,0,600,600)
     if(d.cover){depth?.update();return}
     ctx.save()
     ctx.filter=d.dim?'brightness(.15)':'saturate(.55) brightness(.8)'
     if(live && d.video.readyState>=2){
       ctx.translate(600,0);ctx.scale(-1,1)
       ctx.drawImage(d.video,0,0,600,600)
     }else if(video.readyState>=2){
       ctx.drawImage(video,697,126,412,412,0,0,600,600)
     }
     ctx.restore()
     FacialMeshOverlay(ctx,d,live)
     if(!g.start){depth?.update();return}
     const eye=live?d.points[159]:null
     const x=eye?600-eye.x*600:300,y=eye?eye.y*600:285
     const progress=Math.min(1,(performance.now()-g.start)/hold)
     ctx.save()
     ctx.shadowBlur=14;ctx.shadowColor='#ffa74c';ctx.strokeStyle='#ffcf86';ctx.lineWidth=4
     ctx.beginPath();ctx.ellipse(x,y+34,125,95,0,3.52,3.52+2.38*progress);ctx.stroke()
     ctx.fillStyle='#ffe5af';ctx.font='bold 20px Inter';ctx.textAlign='center'
     const label=progress===1?'Long Blink Detected':'Holding'
     Array.from(label).forEach((letter,i)=>{
       ctx.save();ctx.translate(x,y+60);ctx.rotate((i-(label.length-1)/2)*.074)
       ctx.fillText(letter,0,-160);ctx.restore()
     })
     ctx.restore()
     depth?.update()
   }
   draw()
   return ()=>{cancelAnimationFrame(id);depth?.dispose()}
 },[live,hold,reduced])
 return <div className="eye"><video hidden muted playsInline preload="auto" ref={source} src={clip}/><canvas className="source" width="600" height="600" ref={canvas}/><canvas className="depthView" width="720" height="720" ref={output}/><div className="orbit"/></div>
}
export function Ambient({reduced}:{reduced:boolean}){
 const ref=useRef<HTMLCanvasElement>(null)
 useEffect(()=>{
   const ctx=ref.current!.getContext('2d')!
   let id=0
   function draw(t:number){
     ctx.clearRect(0,0,1440,900)
     for(let i=0;i<200;i++){
       ctx.fillStyle='rgba(184,231,245,'+(.1+i%6*.065)+')'
       ctx.beginPath();ctx.arc((i*751+t*.002)%1440,i*i*97%900,1+i%4*.26,0,7);ctx.fill()
     }
     ctx.strokeStyle='rgba(157,221,243,.045)'
     for(let i=0;i<25;i++){
       ctx.beginPath()
       for(let x=0;x<1440;x+=6)ctx.lineTo(x,490+Math.sin(x*.009+t*.00045+i*.05)*65+Math.cos(x*.016+i*.08)*22)
       ctx.stroke()
     }
     if(!reduced)id=requestAnimationFrame(draw)
   }
   draw(0)
   return ()=>cancelAnimationFrame(id)
 },[reduced])
 return <canvas className="ambient" ref={ref} width="1440" height="900"/>
}
