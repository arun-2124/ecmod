import React,{useState,useRef,useEffect} from 'react'
import {createRoot} from 'react-dom/client'
import {motion} from 'framer-motion'
import {Activity,Box,Camera,Focus,Grid3X3,Layers,Maximize,Minimize,Orbit,Pause,Play,RefreshCcw,RotateCcw,ScanFace,ScanLine,Settings2,Smile,Upload,X} from 'lucide-react'
import {Scene,initial,readings} from './scene'
import '@fontsource/inter/400.css'
import '@fontsource/inter/600.css'
import './dashboard.css'
import {Helper} from './helper'
import '@fontsource/inter-tight/latin-500.css'
import '@fontsource/inter-tight/latin-700.css'
import '@fontsource/inter-tight/latin-900-italic.css'
import '@fontsource/anton/latin-400.css'

const expressions=['Neutral','Smile','Surprise','Frown']
const tabs=['Dashboard','Face Model','Analysis','Settings']
function Dashboard(){
 const [o,change]=useState({...initial,playing:!matchMedia('(prefers-reduced-motion: reduce)').matches})
 const [r,report]=useState(readings)
 const [file,load]=useState({name:'Atlas',url:'/face.glb'})
 const [message,status]=useState('Loading geometry…')
 const [tab,select]=useState(tabs[0])
 const [full,fullscreen]=useState(false)
 const [error,warn]=useState('')
 const input=useRef<HTMLInputElement>(null)
 const stage=useRef<HTMLDivElement>(null)
 function patch(values:Partial<typeof initial>){change(old=>({...old,...values}))}
 useEffect(()=>{
   const sync=()=>fullscreen(!!document.fullscreenElement)
   document.addEventListener('fullscreenchange',sync)
   return ()=>document.removeEventListener('fullscreenchange',sync)
 },[])
 useEffect(()=>()=>{if(file.url.startsWith('blob:'))URL.revokeObjectURL(file.url)},[file])
 function reset(){
   change({...initial,reset:o.reset+1})
   warn('')
 }
 function upload(f?:File){
   if(!f)return
   if(!f.name.toLowerCase().endsWith('.glb')||f.size>80*1024*1024){warn('Choose a GLB file under 80 MB.');return}
   reset()
   patch({skin:'Original'})
   load({name:f.name.slice(0,-4),url:URL.createObjectURL(f)})
 }
 function capture(){
   const canvas=stage.current?.querySelector('canvas')
   if(!canvas)return
   const image=document.createElement('canvas')
   image.width=canvas.width;image.height=canvas.height
   const ctx=image.getContext('2d')!
   ctx.fillStyle='#071422';ctx.fillRect(0,0,image.width,image.height)
   ctx.drawImage(canvas,0,0)
   const link=document.createElement('a')
   link.href=image.toDataURL();link.download='BlinkBridge-'+Date.now()+'.png';link.click()
 }
 function toggle(label:string,key:'marks'|'wire'|'rotate'|'grid'|'blink'){
   return <button className="toggle" role="switch" aria-checked={o[key]} onClick={()=>patch({[key]:!o[key]})}>{label}<i/></button>
 }
 function range(label:string,key:'speed'|'light',max:number){
   return <label>{label}<output>{o[key]}%</output><input type="range" min={key==='speed'?0:10} max={max} value={o[key]} onChange={e=>patch({[key]:+e.target.value})}/></label>
 }
 const scanning=!!o.scan&&r.progress<100
 const actions=[
   [o.playing?'Pause':'Play',o.playing?Pause:Play,()=>patch({playing:!o.playing}),false],
   ['Scan face',ScanLine,()=>patch({scan:o.scan+1,playing:true}),scanning],
   ['Rotate',Orbit,()=>patch({rotate:!o.rotate,playing:true}),o.rotate],
   ['Expression',Smile,()=>patch({expression:expressions[(expressions.indexOf(o.expression)+1)%4]}),o.expression!=='Neutral'],
   ['Wireframe',Grid3X3,()=>patch({wire:!o.wire}),o.wire],
   ['Reset model',RotateCcw,reset,false],['Capture PNG',Camera,capture,false]
 ] as const
 const ready=!message
 const pose=[r.pitch,r.yaw,r.roll]
 return <div className={'workspace view'+tabs.indexOf(tab)}>
 <header><a href="/"><b><ScanFace size={30}/>BlinkBridge</b></a><nav>{tabs.map(t=><button key={t} onClick={()=>select(t)} aria-current={tab===t}>{t}</button>)}</nav>
 <div className="system"><i/>{ready?'System online':'Model pending'}</div>
 <button title="Toggle fullscreen" onClick={async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}catch{warn('Fullscreen unavailable in this browser.')}}}>{full?<Minimize/>:<Maximize/>}</button></header>
 <div className="desk">
 <aside className="left">
 <section><h2><Box/>Face model</h2><h3>{file.name}<small>GLB</small></h3>
 <dl><dt>Vertices</dt><dd>{r.vertices.toLocaleString()}</dd><dt>Triangles</dt><dd>{r.triangles.toLocaleString()}</dd><dt>Blend shapes</dt><dd>{r.targets}</dd></dl>
 <input type="file" ref={input} hidden accept=".glb" onChange={e=>{upload(e.target.files?.[0]);e.target.value=''}}/>
 <button className="upload" onClick={()=>input.current?.click()}><Upload/>Upload model</button>
 {file.url!=='/face.glb'&&<button className="upload" onClick={()=>{reset();load({url:'/face.glb',name:'Atlas'})}}>Restore Atlas</button>}</section>
 <section><h2><Settings2/>Rendering</h2>
 <label>Skin material<select value={o.skin} onChange={e=>patch({skin:e.target.value})}>{['Porcelain','Original','Titanium','Bronze'].map(s=><option key={s}>{s}</option>)}</select></label>
 {range('Light intensity','light',180)}
 {toggle('Wireframe','wire')}{toggle('Facial landmarks','marks')}
 </section>
 <section><h2><Orbit/>Motion</h2>{toggle('Auto rotation','rotate')}{range('Rotation speed','speed',100)}
 <label>Expression<select value={o.expression} disabled={!r.targets} onChange={e=>patch({expression:e.target.value})}>{expressions.map(s=><option key={s}>{s}</option>)}</select></label></section>
 </aside>
 <div className={'stage '+(o.grid?'gridlines':'')} ref={stage}>
 <div className="rings"/><div className="viewport"><Scene options={o} source={file.url} report={report} status={status}/></div>
 <div className="mode"><Focus/>{o.wire?'Wireframe':'Perspective'} <span>/</span> {o.skin}</div>
 <button className="recenter" title="Reset camera" onClick={()=>patch({reset:o.reset+1,rotate:false,scan:0})}><RefreshCcw/></button>
 {message&&<div className="notice">{message}</div>}
 {scanning&&<div className="scan">Scanning · {r.progress}%</div>}
 <div className="hint"><Helper place={tab} tip={scanning?'The line shows the model scan. Watch the progress in Analysis.':tab==='Analysis'?'Rotate the head to inspect its angles and projected mesh points.':tab==='Face Model'?'Try a material or upload a GLB with embedded textures.':'Drag to rotate. Pinch or scroll to zoom.'}/></div>
 <div className="dock">{actions.map(([name,Icon,run,active])=><button key={name} disabled={!ready||name==='Expression'&&!r.targets} title={name} aria-label={name} className={active?'active':''} onClick={run}><Icon/></button>)}</div>
 </div>
 <aside className="right">
 <section><h2><Activity/>Live analysis</h2>
 <div className="plot"><svg viewBox="-100 -60 200 120">{r.points.map(([x,y],i)=><circle key={i} cx={x*87} cy={-y*68} r="1.5" fill="currentColor"/>)}</svg></div>
 <dl><dt>Sampled points</dt><dd>{r.points.length}</dd><dt>Mesh parts</dt><dd>{r.meshes}</dd></dl>
 <div className="progress"><span>{o.scan?r.progress===100?'Scan complete':'Scanning':'Scan ready'}</span>{r.progress}%</div><progress max="100" value={r.progress}/></section>
 <section><h2><Orbit/>Orientation</h2><div className="axes">{['Pitch','Yaw','Roll'].map((axis,i)=><div key={axis}>{axis}<strong>{pose[i].toFixed(1)}°</strong></div>)}</div></section>
 <section><h2><Smile/>Expression</h2><div className="express">{expressions.map(s=><button key={s} disabled={!r.targets} className={o.expression===s?'active':''} onClick={()=>patch({expression:s})}>{s}</button>)}</div>
 <dl><dt>Peak morph weight</dt><dd>{Math.round(r.weight*100)}%</dd></dl></section>
 <section><h2><Layers/>Performance</h2><div className="fps">{r.fps} <small>FPS</small></div>
 <svg className="graph" viewBox="0 0 230 46" preserveAspectRatio="none"><polyline fill="none" stroke="currentColor" strokeWidth="1.7" points={r.history.map((v,i)=>[230-5*(r.history.length-i-1),44-v*39/Math.max(60,...r.history)].join(',')).join(' ')}/></svg>
 <dl><dt>Draw calls</dt><dd>{r.calls}</dd><dt>Rendering</dt><dd>{ready?'WebGL 2':'Waiting'}</dd></dl></section>
 </aside></div>
 {tab==='Settings'&&<motion.dialog open initial={{opacity:0,y:12}} animate={{opacity:1,y:0}}><h2>Settings<button aria-label="Close" onClick={()=>select('Dashboard')}><X/></button></h2>
 <Helper place="Settings" tip="Adjust the grid, blinking and display resolution here."/>
 {toggle('Viewport grid','grid')}{toggle('Idle blinking','blink')}
 <label>Pixel ratio limit<select value={o.quality} onChange={e=>patch({quality:+e.target.value})}>{[1,1.5,2].map(q=><option key={q}>{q}</option>)}</select></label>
 <a href="?mode=gallery">Open BlinkBridge communication site ↗</a></motion.dialog>}
 {error&&<button className="notice" onClick={()=>warn('')}>{error} ×</button>}
 </div>
}
createRoot(document.getElementById('root')!).render(<Dashboard/>)
