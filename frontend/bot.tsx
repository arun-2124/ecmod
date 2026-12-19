import React, { useEffect, useRef } from "react";
import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

let speaking = false;

export function talk(text: string) {
  const s = window.speechSynthesis;
  if (!s) return false;
  const u = new SpeechSynthesisUtterance(text);
  const voice = s
    .getVoices()
    .find((v) => v.localService && v.lang.startsWith("en"));
  if (voice) u.voice = voice;
  else if (s.getVoices().length) return false;
  s.cancel();
  u.lang = "en-US";
  u.rate = 0.96;
  u.onstart = () => {
    speaking = true;
  };
  u.onend = u.onerror = () => {
    speaking = false;
  };
  s.speak(u);
  return true;
}

/** Generate subtle procedural sherpa-fleece albedo & bump textures on a canvas. */
function makeFleeceTextures() {
  const size = 256;
  const colorCanvas = document.createElement("canvas");
  const bumpCanvas = document.createElement("canvas");
  colorCanvas.width = bumpCanvas.width = size;
  colorCanvas.height = bumpCanvas.height = size;
  const cCtx = colorCanvas.getContext("2d")!;
  const bCtx = bumpCanvas.getContext("2d")!;

  cCtx.fillStyle = "#efe0c4";
  cCtx.fillRect(0, 0, size, size);
  bCtx.fillStyle = "#787878";
  bCtx.fillRect(0, 0, size, size);

  let seed = 4219;
  const rand = () => {
    seed = (seed * 16807) % 2147483647;
    return (seed - 1) / 2147483646;
  };

  for (let i = 0; i < 4200; i++) {
    const cx = rand() * size;
    const cy = rand() * size;
    const r = 1.6 + rand() * 3.8;
    const shade = 212 + Math.floor(rand() * 36);
    const warm = Math.floor(rand() * 14);
    const g = cCtx.createRadialGradient(cx, cy, 0, cx, cy, r);
    g.addColorStop(0, `rgb(${Math.min(255, shade + 10)}, ${shade - 8 + warm}, ${shade - 32})`);
    g.addColorStop(1, "rgba(210, 190, 155, 0)");
    cCtx.fillStyle = g;
    cCtx.beginPath();
    cCtx.arc(cx, cy, r, 0, Math.PI * 2);
    cCtx.fill();

    const bv = 95 + Math.floor(rand() * 155);
    const bg = bCtx.createRadialGradient(cx, cy, 0, cx, cy, r);
    bg.addColorStop(0, `rgba(${bv}, ${bv}, ${bv}, 0.85)`);
    bg.addColorStop(1, "rgba(60, 60, 60, 0)");
    bCtx.fillStyle = bg;
    bCtx.beginPath();
    bCtx.arc(cx, cy, r, 0, Math.PI * 2);
    bCtx.fill();
  }

  const map = new T.CanvasTexture(colorCanvas);
  const bumpMap = new T.CanvasTexture(bumpCanvas);
  for (const t of [map, bumpMap]) {
    t.wrapS = t.wrapT = T.RepeatWrapping;
    t.repeat.set(3, 3);
  }
  map.colorSpace = T.SRGBColorSpace;
  return { map, bumpMap };
}

/** Generate woven sage-olive knit bump texture for headphone pads, backpack & feet. */
function makeKnitTexture() {
  const size = 128;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#5c5c5c";
  ctx.fillRect(0, 0, size, size);

  for (let y = 0; y < size; y += 8) {
    for (let x = 0; x < size; x += 8) {
      const alt = (y / 8) % 2 === 0 ? 0 : 4;
      ctx.fillStyle = "#cfcfcf";
      ctx.beginPath();
      ctx.ellipse(x + alt + 2, y + 3, 2.2, 3.2, 0.35, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#b5b5b5";
      ctx.beginPath();
      ctx.ellipse(x + alt + 5, y + 3, 2.2, 3.2, -0.35, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  const tex = new T.CanvasTexture(canvas);
  tex.wrapS = tex.wrapT = T.RepeatWrapping;
  tex.repeat.set(4, 4);
  return tex;
}

/** Soft radial studio contact shadow texture. */
function makeShadowTexture() {
  const size = 256;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d")!;
  const g = ctx.createRadialGradient(128, 128, 18, 128, 128, 122);
  g.addColorStop(0, "rgba(28, 28, 16, 0.42)");
  g.addColorStop(0.55, "rgba(28, 28, 16, 0.16)");
  g.addColorStop(1, "rgba(28, 28, 16, 0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, size, size);
  const tex = new T.CanvasTexture(canvas);
  tex.colorSpace = T.SRGBColorSpace;
  return tex;
}

export function Bot({
  className = "",
  tip,
  story = false,
}: {
  className?: string;
  tip: string;
  story?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current!;
    let renderer: T.WebGLRenderer;
    try {
      renderer = new T.WebGLRenderer({
        alpha: true,
        antialias: true,
        powerPreference: "high-performance",
      });
    } catch {
      el.style.background = "center / contain no-repeat url(/companion.png)";
      return;
    }

    renderer.outputColorSpace = T.SRGBColorSpace;
    renderer.toneMapping = T.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.06;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = T.PCFSoftShadowMap;
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    el.append(renderer.domElement);

    const scene = new T.Scene();
    const camera = new T.PerspectiveCamera(32, 1, 0.1, 60);

    // Studio IBL reflections for realistic glass visor & lacquered headphones
    const pmrem = new T.PMREMGenerator(renderer);
    const envTarget = pmrem.fromScene(new RoomEnvironment(), 0.04);
    scene.environment = envTarget.texture;

    const fleece = makeFleeceTextures();
    const knit = makeKnitTexture();
    const shadowTex = makeShadowTexture();

    const disposables: (T.Texture | T.Material | T.BufferGeometry)[] = [
      fleece.map,
      fleece.bumpMap,
      knit,
      shadowTex,
    ];

    // Physically based studio materials
    const cream = new T.MeshPhysicalMaterial({
      color: "#fff5e2",
      map: fleece.map,
      bumpMap: fleece.bumpMap,
      bumpScale: 0.045,
      roughness: 0.92,
      metalness: 0.0,
      sheen: 1.0,
      sheenColor: new T.Color("#fff9ee"),
      sheenRoughness: 0.68,
      envMapIntensity: 0.72,
    });
    const sage = new T.MeshPhysicalMaterial({
      color: "#6e7550",
      bumpMap: knit,
      bumpScale: 0.028,
      roughness: 0.86,
      metalness: 0.02,
      sheen: 0.75,
      sheenColor: new T.Color("#9fa77c"),
      sheenRoughness: 0.62,
      envMapIntensity: 0.78,
    });
    const orange = new T.MeshPhysicalMaterial({
      color: "#ff6608",
      roughness: 0.24,
      metalness: 0.16,
      clearcoat: 1.0,
      clearcoatRoughness: 0.12,
      reflectivity: 0.9,
      envMapIntensity: 1.25,
    });
    const visorGlass = new T.MeshPhysicalMaterial({
      color: "#090706",
      roughness: 0.14,
      metalness: 0.08,
      clearcoat: 1.0,
      clearcoatRoughness: 0.06,
      reflectivity: 0.85,
      envMapIntensity: 0.38,
    });
    const glow = new T.MeshStandardMaterial({
      color: "#fff7cc",
      emissive: new T.Color("#ffbe55"),
      emissiveIntensity: 2.1,
      roughness: 0.2,
      toneMapped: false,
    });
    const blush = new T.MeshStandardMaterial({
      color: "#ff8c42",
      emissive: new T.Color("#ff5a00"),
      emissiveIntensity: 1.25,
      roughness: 0.35,
      toneMapped: false,
    });
    const chrome = new T.MeshStandardMaterial({
      color: "#dfd9c8",
      roughness: 0.25,
      metalness: 0.85,
      envMapIntensity: 1.35,
    });
    const shadowMat = new T.MeshBasicMaterial({
      map: shadowTex,
      transparent: true,
      depthWrite: false,
      opacity: 0.85,
    });

    disposables.push(cream, sage, orange, visorGlass, glow, blush, chrome, shadowMat);

    const group = (parent: T.Object3D, x = 0, y = 0, z = 0) => {
      const a = new T.Group();
      parent.add(a);
      a.position.set(x, y, z);
      return a;
    };

    const add = (
      p: T.Object3D,
      geo: T.BufferGeometry,
      m: T.Material,
      x: number,
      y: number,
      z: number,
      cast = true,
    ) => {
      disposables.push(geo);
      const a = new T.Mesh(geo, m);
      a.position.set(x, y, z);
      a.castShadow = cast;
      a.receiveShadow = true;
      p.add(a);
      return a;
    };

    const ball = (
      p: T.Object3D,
      m: T.Material,
      x: number,
      y: number,
      z: number,
      w: number,
      h = w,
      d = w,
      cast = true,
    ) => {
      const a = add(p, new T.SphereGeometry(1, 36, 26), m, x, y, z, cast);
      a.scale.set(w, h, d);
      return a;
    };

    const box = (
      p: T.Object3D,
      m: T.Material,
      w: number,
      h: number,
      d: number,
      r: number,
      y: number,
      z: number,
    ) => add(p, new RoundedBoxGeometry(w, h, d, 8, r), m, 0, y, z);

    const wire = (p: T.Object3D, m: T.Material, pts: number[][], r: number, cast = true) =>
      add(
        p,
        new T.TubeGeometry(
          new T.CatmullRomCurve3(pts.map(([x, y, z]) => new T.Vector3(x, y, z))),
          36,
          r,
          12,
          false,
        ),
        m,
        0,
        0,
        0,
        cast,
      );

    // Grounded soft contact shadow plane
    const shadowPlane = new T.Mesh(new T.PlaneGeometry(4.4, 2.2), shadowMat);
    shadowPlane.rotation.x = -Math.PI / 2;
    shadowPlane.position.set(0, -2.06, 0.15);
    disposables.push(shadowPlane.geometry);
    scene.add(shadowPlane);

    const bot = group(scene);
    const head = group(bot, 0, 0.82);
    const body = group(bot, 0, -0.92);

    // Plush rounded sherpa hood (clean sculpted silhouette with fleece sheen & bump)
    box(head, cream, 3.04, 2.24, 2.02, 0.94, 0, 0);

    // Inner dark bezel + glossy curved glass OLED visor
    box(head, sage, 2.7, 1.76, 1.24, 0.68, -0.02, 0.45);
    box(head, visorGlass, 2.58, 1.65, 1.32, 0.64, -0.03, 0.5);

    // Subtle facial OLED mask + warm inner glow light
    const mask = group(head, 0, 0, 1.185);
    const visorLight = new T.PointLight("#ffbe6b", 0.95, 2.4, 2);
    visorLight.position.set(0, 0.05, 0.38);
    mask.add(visorLight);

    const mouth = ball(mask, glow, 0, -0.3, 0, 0.145, 0.036, 0.022, false);

    // Torso, sculpted knit belly patch, collar & backpack detail
    ball(body, cream, 0, 0, 0, 0.94, 1.01, 0.78);
    box(body, orange, 0.98, 0.18, 0.68, 0.09, -0.05, -0.78); // backpack shell
    box(body, sage, 0.88, 0.51, 0.24, 0.13, 0.04, 0.73);
    wire(
      body,
      glow,
      [
        [-0.22, 0.04, 0.87],
        [-0.11, 0.14, 0.87],
        [0.11, -0.05, 0.87],
        [0.22, 0.04, 0.87],
        [0.11, 0.14, 0.87],
        [-0.11, -0.05, 0.87],
        [-0.22, 0.04, 0.87],
      ],
      0.028,
      false,
    );

    // Headphone headband & top orange cushion pad
    wire(
      head,
      sage,
      [
        [-1.56, 0, 0],
        [-1.28, 1.0, 0],
        [0, 1.25, 0],
        [1.28, 1.0, 0],
        [1.56, 0, 0],
      ],
      0.145,
    );
    box(head, orange, 1.22, 0.19, 0.54, 0.095, 1.28, 0);

    // Collar scarf ring
    ball(body, orange, 0, 0.5, 0, 0.95, 0.19, 0.8);

    const eyes: T.Group[] = [];
    const arms: T.Group[] = [];
    const ears: T.Group[] = [];

    for (const s of [-1, 1]) {
      // Glowing arched happy eyes
      const eye = group(mask, s * 0.52, 0.075);
      eyes.push(eye);
      wire(
        eye,
        glow,
        [
          [-0.22, 0, 0],
          [-0.15, 0.148, 0],
          [0, 0.205, 0],
          [0.15, 0.148, 0],
          [0.22, 0, 0],
        ],
        0.054,
        false,
      );

      // Warm blush cheeks (3 rounded pill bars seated cleanly on the curved visor)
      for (let i = 0; i < 3; i++) {
        ball(
          mask,
          blush,
          s * (0.64 + i * 0.088),
          -0.2,
          0.02 - i * 0.015,
          0.024,
          0.068,
          0.024,
          false,
        );
      }

      // Detailed studio headphones: cushion ring + anodized orange shell + brushed metal accent + ∞ badge
      const ear = group(head, s * 1.54, 0, 0);
      ears.push(ear);
      ball(ear, sage, 0, 0, 0, 0.34, 0.72, 0.73);
      ball(ear, chrome, s * 0.13, 0, 0, 0.25, 0.58, 0.58);
      ball(ear, orange, s * 0.22, 0, 0, 0.26, 0.54, 0.54);
      // Glowing ∞ cap ring on outer ear cup
      const cap = add(
        ear,
        new T.TorusGeometry(0.14, 0.026, 12, 28),
        cream,
        s * 0.46,
        0,
        0,
        false,
      );
      cap.rotation.y = Math.PI / 2;

      // Articulated plush arms + knit mittens
      const arm = group(body, s * 0.74, 0.37);
      arms.push(arm);
      ball(arm, cream, 0, -0.51, 0, 0.35, 0.7, 0.35);
      ball(arm, orange, 0, -0.82, 0, 0.31, 0.09, 0.31);
      ball(arm, sage, 0, -1.04, 0, 0.3, 0.32, 0.3);

      // Seated plush legs + knit soles
      ball(body, cream, s * 0.58, -0.71, 0.5, 0.51, 0.51, 0.68);
      ball(body, sage, s * 0.58, -0.72, 1.01, 0.39, 0.39, 0.2);

      // Subtle orange backpack shoulder strap
      ball(body, orange, s * 0.58, 0.22, 0.52, 0.12, 0.38, 0.16);
    }

    // 3-point cinematic studio lighting rig
    scene.add(new T.HemisphereLight("#fff9eb", "#7e8560", 1.35));

    const key = new T.DirectionalLight("#fff2d6", 2.55);
    key.position.set(-4.5, 6.2, 5.2);
    key.castShadow = true;
    key.shadow.mapSize.set(1024, 1024);
    key.shadow.camera.near = 1;
    key.shadow.camera.far = 18;
    key.shadow.camera.left = -4;
    key.shadow.camera.right = 4;
    key.shadow.camera.top = 4;
    key.shadow.camera.bottom = -4;
    key.shadow.radius = 4;
    key.shadow.bias = -0.0005;
    scene.add(key);

    const fill = new T.DirectionalLight("#dfe8cc", 0.9);
    fill.position.set(4.2, 2.0, 4.0);
    scene.add(fill);

    const rim = new T.DirectionalLight("#ff9d42", 3.15);
    rim.position.set(3.2, 3.6, -4.4);
    scene.add(rim);

    const backRim = new T.DirectionalLight("#ffe8b8", 1.4);
    backRim.position.set(-3.8, 2.4, -3.8);
    scene.add(backRim);

    const size = new ResizeObserver(() => {
      const w = el.clientWidth;
      const h = el.clientHeight;
      if (!w || !h) return;
      renderer.setSize(w, h);
      camera.aspect = w / h;
      camera.position.z = Math.max(8.5, 9.2 / camera.aspect);
      camera.updateProjectionMatrix();
    });
    size.observe(el);

    let x = 0;
    let y = 0;
    let drag = 0;
    let start = 0;
    let wave = 0;
    let visible = false;
    let id = 0;
    let last = 0;

    const reduced =
      !!el.closest(".still,.quiet") ||
      matchMedia("(prefers-reduced-motion: reduce)").matches;
    const state = { p: 0 };
    const tween =
      story && !reduced
        ? gsap.to(state, {
            p: 1,
            ease: "none",
            scrollTrigger: {
              trigger: el.closest(".story"),
              start: "top top",
              end: "bottom bottom",
              scrub: 0.35,
            },
          })
        : null;

    function move(e: PointerEvent) {
      const r = el.getBoundingClientRect();
      x = T.MathUtils.clamp((e.clientX - r.left) / r.width - 0.5, -1, 1);
      y = T.MathUtils.clamp((e.clientY - r.top) / r.height - 0.5, -1, 1);
      if (el.hasPointerCapture(e.pointerId)) {
        drag += (e.clientX - start) * 0.013;
        start = e.clientX;
      }
    }

    el.onpointerdown = (e) => {
      start = e.clientX;
      el.setPointerCapture(e.pointerId);
      wave = performance.now();
    };
    window.addEventListener("pointermove", move);

    function draw(now: number) {
      if (!visible) return;
      id = requestAnimationFrame(draw);
      if (now - last < 16) return;
      last = now;
      const t = reduced ? 0 : now / 1000;
      const p = state.p;
      const f = Math.sin(p * Math.PI);
      const active = speaking && window.speechSynthesis?.speaking;

      bot.rotation.y = drag + p * Math.PI * 2 - 0.2 + 0.08 * Math.sin(t * 0.9);
      bot.position.y = 0.065 * Math.sin(t * 1.9) - 0.04;
      shadowPlane.scale.setScalar(1 - 0.04 * Math.sin(t * 1.9) - f * 0.25);
      shadowMat.opacity = Math.max(0.25, 0.85 - f * 0.45);

      head.rotation.y += (x * 0.56 - head.rotation.y) * 0.12;
      head.rotation.x += (y * 0.36 - head.rotation.x) * 0.12;
      head.rotation.z = 0.075 * Math.sin(t * 1.5) + f * 0.22;
      head.position.y = 0.82 + 0.62 * f;
      body.position.y = -0.92 - 0.58 * f;
      ears.forEach((ear, i) => {
        ear.position.x = (i ? 1 : -1) * (1.54 + f * 1.0);
      });
      camera.position.x = f * 1.3;
      camera.lookAt(0, -0.05, 0);

      eyes.forEach((e) => {
        e.scale.y = 0.08 + 0.92 * Math.min(1, Math.abs((t % 4.2) - 2.1) * 11);
      });
      visorLight.intensity = active
        ? 1.85 + 0.45 * Math.sin(t * 18)
        : 1.25 + 0.15 * Math.sin(t * 2.2);
      mouth.scale.y = active ? 0.085 + 0.065 * Math.sin(t * 22) : 0.036;
      arms[0].rotation.z = -0.42 - f * 1.7;
      arms[1].rotation.z =
        2.16 +
        0.16 * Math.sin(t * 2.8) +
        (active || now - wave < 1500 ? 0.38 * Math.sin(t * 10) : 0);

      renderer.render(scene, camera);
    }

    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      cancelAnimationFrame(id);
      if (visible) id = requestAnimationFrame(draw);
    });
    io.observe(el);

    return () => {
      visible = false;
      io.disconnect();
      size.disconnect();
      cancelAnimationFrame(id);
      window.removeEventListener("pointermove", move);
      tween?.scrollTrigger?.kill();
      tween?.kill();
      envTarget.dispose();
      pmrem.dispose();
      for (const d of disposables) d.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [story]);

  return (
    <div
      ref={ref}
      role="button"
      tabIndex={0}
      aria-label="Hear your guide. Drag to rotate."
      className={"robot " + className}
      style={{ touchAction: "pan-y", cursor: "grab" }}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          talk(tip);
        }
      }}
      onClick={() => talk(tip)}
    />
  );
}
