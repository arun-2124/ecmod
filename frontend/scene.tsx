import React, { useEffect, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { ContactShadows, OrbitControls } from '@react-three/drei'
import * as T from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { KTX2Loader } from 'three/examples/jsm/loaders/KTX2Loader.js'
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'

export const initial = {
  playing: true,
  rotate: false,
  speed: 20,
  light: 100,
  skin: 'Porcelain',
  wire: false,
  marks: true,
  expression: 'Neutral',
  grid: true,
  blink: true,
  scan: 0,
  reset: 0,
  quality: 1.75,
}

export const readings = {
  fps: 0,
  vertices: 0,
  triangles: 0,
  meshes: 0,
  targets: 0,
  yaw: 0,
  pitch: 0,
  roll: 0,
  progress: 0,
  points: [] as number[][],
  weight: 0,
  history: [] as number[],
  calls: 0,
}

type Props = {
  options: typeof initial
  source: string
  report: (s: typeof readings) => void
  status: (message: string) => void
}

function StudioEnvironment({ intensity }: { intensity: number }) {
  const { gl, scene } = useThree()
  useEffect(() => {
    const pmrem = new T.PMREMGenerator(gl)
    const target = pmrem.fromScene(new RoomEnvironment(), 0.04)
    scene.environment = target.texture
    return () => {
      scene.environment = null
      target.dispose()
      pmrem.dispose()
    }
  }, [gl, scene])
  useEffect(() => {
    scene.environmentIntensity = 0.85 * (intensity / 100)
  }, [scene, intensity])
  return null
}

function prepare(root: T.Group) {
  const meshes: T.Mesh[] = []
  root.traverse((obj) => {
    if (obj instanceof T.Mesh && obj.geometry.attributes.position) {
      meshes.push(obj)
      obj.frustumCulled = false
      obj.castShadow = true
      obj.receiveShadow = true
      obj.morphTargetInfluences?.fill(0)
      obj.userData.original = obj.material
    }
  })
  if (!meshes.length) throw Error('No triangle meshes')
  const box = new T.Box3().setFromObject(root, true)
  const size = box.getSize(new T.Vector3())
  const scale = 2.85 / Math.max(size.x, size.y, size.z * 0.82)
  if (!Number.isFinite(scale)) throw Error('Invalid bounds')
  const group = new T.Group()
  group.add(root)
  root.position.sub(box.getCenter(new T.Vector3()))
  group.scale.setScalar(scale)
  group.updateMatrixWorld(true)
  const face = meshes.sort(
    (a, b) =>
      b.geometry.attributes.position.count -
      a.geometry.attributes.position.count,
  )[0]
  const vertices = meshes.reduce(
    (n, m) => n + m.geometry.attributes.position.count,
    0,
  )
  const triangles = meshes.reduce(
    (n, m) =>
      n + (m.geometry.index?.count ?? m.geometry.attributes.position.count) / 3,
    0,
  )
  const targets = face.morphTargetInfluences?.length || 0
  const sample = new T.Vector3()
  const indices: number[] = []
  const positions: T.Vector3[] = []
  const step = Math.max(
    1,
    Math.ceil(face.geometry.attributes.position.count / 12000),
  )
  for (let i = 0; i < face.geometry.attributes.position.count; i += step) {
    face.getVertexPosition(i, sample).applyMatrix4(face.matrixWorld)
    if (
      sample.z > 0.18 &&
      Math.abs(sample.y) < 1.1 &&
      !positions.some((pt) => pt.distanceToSquared(sample) < 0.038)
    ) {
      positions.push(sample.clone())
      indices.push(i)
    }
  }
  if (!indices.length) {
    for (
      let i = 0;
      i < face.geometry.attributes.position.count;
      i += Math.ceil(face.geometry.attributes.position.count / 80)
    ) {
      indices.push(i)
    }
  }
  const eyes = ['grp_eyeLeft', 'grp_eyeRight']
    .map((name) => root.getObjectByName(name))
    .filter(Boolean) as T.Object3D[]
  const rest = eyes.map((eye) => eye.quaternion.clone())
  return {
    group,
    meshes,
    face,
    indices,
    eyes,
    rest,
    vertices,
    triangles,
    targets,
  }
}

function Model({ options: o, source, status, report }: Props) {
  const { gl, camera } = useThree()
  const controls = useRef<any>(null)
  const [model, setModel] = useState<ReturnType<typeof prepare>>()
  const dots = useRef<T.InstancedMesh>(null)
  const plane = useRef<T.Mesh>(null)
  const clock = useRef({
    time: 0,
    elapsed: 0,
    frames: 0,
    scan: 0,
    progress: 0,
    history: [] as number[],
  })

  useEffect(() => {
    const decoder = new KTX2Loader().setTranscoderPath('/basis/').detectSupport(gl)
    const manager = new T.LoadingManager()
    manager.setURLModifier((url) => {
      if (url === source || url.startsWith('blob:') || url.startsWith('data:'))
        return url
      throw Error('External resources require a self-contained GLB')
    })
    const loader = new GLTFLoader(manager)
      .setKTX2Loader(decoder)
      .setMeshoptDecoder(MeshoptDecoder)
    let active = true
    status('Loading geometry…')
    loader
      .loadAsync(source)
      .then((file) => {
        if (!active) return
        const next = prepare(file.scene)
        setModel(next)
        status('')
      })
      .catch(() => {
        if (active)
          status('Unable to load model. Choose a self-contained GLB.')
      })
    return () => {
      active = false
      decoder.dispose()
    }
  }, [source, gl])

  useEffect(
    () => () => {
      model?.meshes.forEach((m) => {
        m.geometry.dispose()
        for (const mat of [m.userData.original].flat()) {
          mat.map?.dispose()
          mat.dispose()
        }
      })
    },
    [model],
  )

  useEffect(() => {
    if (!model) return
    const materials: T.Material[] = []
    for (const mesh of model.meshes) {
      const eye = mesh.parent?.name.includes('eye')
      const native =
        o.skin === 'Original' || eye || mesh.parent?.name === 'teeth'
      let mat: T.Material
      if (native) {
        mat = ([mesh.userData.original].flat()[0] as T.Material).clone()
        if (eye && mat instanceof T.MeshStandardMaterial) {
          mat.roughness = 0.08
          mat.metalness = 0.05
          mat.envMapIntensity = 1.6
        }
      } else if (o.skin === 'Titanium') {
        mat = new T.MeshPhysicalMaterial({
          color: '#8ca6bd',
          metalness: 0.88,
          roughness: 0.24,
          clearcoat: 0.5,
          clearcoatRoughness: 0.16,
          envMapIntensity: 1.45,
        })
      } else if (o.skin === 'Bronze') {
        mat = new T.MeshPhysicalMaterial({
          color: '#c98758',
          metalness: 0.78,
          roughness: 0.28,
          clearcoat: 0.4,
          clearcoatRoughness: 0.22,
          envMapIntensity: 1.35,
        })
      } else {
        // Porcelain — sculpted ceramic with soft sheen and subtle clearcoat
        mat = new T.MeshPhysicalMaterial({
          color: '#e8e4da',
          metalness: 0.04,
          roughness: 0.34,
          clearcoat: 0.75,
          clearcoatRoughness: 0.18,
          sheen: 0.35,
          sheenColor: new T.Color('#fff5e0'),
          sheenRoughness: 0.55,
          envMapIntensity: 1.1,
        })
      }
      if (o.wire) {
        mat.dispose()
        mesh.material = new T.MeshBasicMaterial({
          color: '#ff9033',
          wireframe: true,
          transparent: true,
          opacity: 0.65,
        })
      } else {
        mesh.material = mat
      }
      materials.push(mesh.material)
    }
    return () => materials.forEach((m) => m.dispose())
  }, [model, o.skin, o.wire])

  useEffect(() => {
    camera.position.set(0, 0, 6.2)
    controls.current?.target.set(0, 0, 0)
    controls.current?.update()
    clock.current.time = 0
    clock.current.progress = 0
  }, [o.reset, model])

  useFrame(({ pointer }, dt) => {
    if (!model || !controls.current) return
    const c = clock.current
    const { face, group, indices, eyes, rest } = model
    if (o.playing) c.time += Math.min(0.1, dt)
    if (c.scan !== o.scan) {
      c.scan = o.scan
      c.progress = 0
    }
    if (o.scan && o.playing) c.progress = Math.min(1, c.progress + dt / 4)
    const scanning = o.scan > 0 && c.progress < 1
    if (plane.current) {
      plane.current.visible = scanning
      plane.current.position.y = 1.5 - c.progress * 3
    }
    group.rotation.set(
      0.02 * Math.sin(c.time * 1.2),
      0.055 * Math.sin(c.time * 0.65),
      0.012 * Math.sin(c.time * 0.8),
    )
    const blink = o.blink
      ? Math.max(0, 1 - Math.abs((c.time % 4.1) - 3.6) * 7)
      : 0
    let weight = 0
    for (const [key, index] of Object.entries(
      face.morphTargetDictionary || {},
    )) {
      let value = 0
      if (/eyeBlink/i.test(key)) value = blink
      if (o.expression === 'Smile' && /mouthSmile|cheekSquint/i.test(key))
        value = 0.85
      if (
        o.expression === 'Surprise' &&
        /eyeWide|brow.*Up|jawOpen/i.test(key)
      )
        value = 0.62
      if (o.expression === 'Frown' && /mouthFrown|browDown/i.test(key))
        value = 0.85
      const values = face.morphTargetInfluences!
      values[index] = T.MathUtils.damp(values[index], value, 30, dt)
      weight = Math.max(weight, values[index])
    }
    if (o.playing) {
      eyes.forEach((eye, i) => {
        const target = rest[i]
          .clone()
          .multiply(
            new T.Quaternion().setFromEuler(
              new T.Euler(
                -T.MathUtils.clamp(pointer.y, -1, 1) * 0.09,
                T.MathUtils.clamp(pointer.x, -1, 1) * 0.16,
                0,
              ),
            ),
          )
        eye.quaternion.slerp(target, Math.min(1, dt * 9))
      })
    }
    group.updateMatrixWorld(true)
    const position = new T.Vector3()
    const matrix = new T.Matrix4()
    const points: number[][] = []
    c.frames++
    c.elapsed += dt
    const update = c.elapsed >= 0.25
    indices.forEach((index, i) => {
      face.getVertexPosition(index, position).applyMatrix4(face.matrixWorld)
      if (dots.current) {
        const r = 0.014 + 0.003 * Math.sin(i + c.time * 3)
        dots.current.setMatrixAt(
          i,
          matrix.makeScale(r, r, r).setPosition(position),
        )
      }
      if (update) {
        position.project(camera)
        points.push([position.x, position.y])
      }
    })
    if (dots.current) dots.current.instanceMatrix.needsUpdate = true
    if (update) {
      const fps = Math.round(c.frames / c.elapsed)
      c.history = [...c.history.slice(-45), fps]
      const deg = T.MathUtils.radToDeg
      report({
        fps,
        vertices: model.vertices,
        triangles: model.triangles,
        targets: model.targets,
        meshes: model.meshes.length,
        yaw: deg(group.rotation.y - controls.current.getAzimuthalAngle()),
        pitch: deg(
          group.rotation.x + controls.current.getPolarAngle() - Math.PI / 2,
        ),
        roll: deg(group.rotation.z),
        points,
        weight,
        history: c.history,
        progress: Math.floor(c.progress * 100),
        calls: gl.info.render.calls,
      })
      c.frames = c.elapsed = 0
    }
  })

  return (
    <>
      <StudioEnvironment intensity={o.light} />
      <OrbitControls
        ref={controls}
        enablePan={false}
        enableDamping
        dampingFactor={0.08}
        minDistance={3.2}
        maxDistance={12}
        autoRotate={o.playing && o.rotate}
        autoRotateSpeed={o.speed / 10}
      />
      {/* Cinema 3-point lighting rig */}
      <hemisphereLight
        intensity={0.75 * (o.light / 100)}
        color="#f5f8ee"
        groundColor="#3d4633"
      />
      <directionalLight
        position={[-3.8, 5.2, 4.8]}
        intensity={o.light * 0.028}
        color="#fff3df"
        castShadow
        shadow-mapSize={[1024, 1024]}
        shadow-radius={4}
      />
      <directionalLight
        position={[4.2, 1.5, -2.5]}
        intensity={o.light * 0.042}
        color="#ff8c33"
      />
      <directionalLight
        position={[-4.2, 1.6, -3.2]}
        intensity={o.light * 0.032}
        color="#89e6ff"
      />
      {model && (
        <>
          <primitive object={model.group} />
          <ContactShadows
            position={[0, -1.82, 0]}
            opacity={0.42}
            scale={7}
            blur={2.4}
            far={4.5}
          />
          <instancedMesh
            key={model.indices.length}
            ref={dots}
            args={[undefined, undefined, model.indices.length]}
            visible={o.marks}
            frustumCulled={false}
          >
            <sphereGeometry args={[1, 8, 6]} />
            <meshBasicMaterial color="#ff9234" toneMapped={false} />
          </instancedMesh>
        </>
      )}
      <mesh ref={plane} visible={false}>
        <planeGeometry args={[4.0, 0.018]} />
        <meshBasicMaterial
          color="#ff9d42"
          depthTest={false}
          transparent
          opacity={0.92}
        />
      </mesh>
    </>
  )
}

export function Scene(props: Props) {
  return (
    <Canvas
      shadows
      gl={{
        antialias: true,
        preserveDrawingBuffer: true,
        alpha: true,
        toneMapping: T.ACESFilmicToneMapping,
        toneMappingExposure: 1.05,
      }}
      dpr={[1, props.options.quality]}
      camera={{ position: [0, 0, 6.2], fov: 34 }}
      fallback={<p>WebGL 2 is required.</p>}
    >
      <Model {...props} />
    </Canvas>
  )
}
