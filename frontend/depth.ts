import {CanvasTexture,Mesh,MeshBasicMaterial,PerspectiveCamera,PlaneGeometry,Scene,SRGBColorSpace,WebGLRenderer} from 'three'
import gsap from 'gsap'
import {ScrollTrigger} from 'gsap/ScrollTrigger'

gsap.registerPlugin(ScrollTrigger)

export function mountEyeDepth(source:HTMLCanvasElement,output:HTMLCanvasElement){
 const stage=output.parentElement!
 const context=output.getContext('webgl2',{alpha:true,antialias:true})
 const renderer=context?new WebGLRenderer({canvas:output,context,alpha:true,antialias:true}):null
 const scene=new Scene()
 const camera=new PerspectiveCamera(40,1,.1,10)
 camera.position.z=3
 const texture=new CanvasTexture(source)
 texture.colorSpace=SRGBColorSpace
 const geometry=new PlaneGeometry(2.35,2.35,96,96)
 const position=geometry.attributes.position
 // Approximate the curved cornea, upper lid and brow from the framing of the clip.
 for(let i=0;i<position.count;i++){
   const x=position.getX(i),y=position.getY(i)
   const cornea=.24*Math.exp(-5*x*x-13*y*y)
   const brow=.12*Math.exp(-3*x*x-18*(y-.57)**2)
   position.setZ(i,cornea+brow-.11*(x*x+y*y))
 }
 const surface=new Mesh(geometry,new MeshBasicMaterial({map:texture}))
 scene.add(surface)
 const render=()=>renderer?.render(scene,camera)
 const root=document.documentElement
 root.classList.add('depth')
 stage.classList.toggle('webgl',!!renderer)
 const timeline=gsap.timeline({scrollTrigger:{trigger:'.board-space',start:'top top',end:'bottom bottom',scrub:.65,invalidateOnRefresh:true},onUpdate:render})
 timeline.fromTo(surface.rotation,{y:-.16,x:.06},{y:.21,x:-.08,ease:'none'},0)
   .fromTo(camera.position,{z:3.15},{z:2.36,ease:'sine.inOut'},0)
   .fromTo(stage,{rotateY:-7,rotateX:3},{rotateY:8,rotateX:-4,scale:renderer?1.04:1.24,ease:'none'},0)
   .to('.ambient',{scale:1.2,xPercent:-5,ease:'none'},0)
   .to('.orbit',{rotation:32,scale:1.12,ease:'none'},0)
 function update(){
   texture.needsUpdate=true
   render()
 }
 update()
 return {update,dispose(){
   timeline.scrollTrigger?.kill()
   timeline.revert()
   root.classList.remove('depth')
   stage.classList.remove('webgl')
   geometry.dispose()
   surface.material.dispose()
   texture.dispose()
   renderer?.dispose()
 }}
}
