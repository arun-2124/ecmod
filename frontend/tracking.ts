import { useEffect, useRef, useState } from "react";
import { FaceLandmarker, FilesetResolver } from "@mediapipe/tasks-vision";
import { Gate, type Sample, type Settings } from "./gate";
export function useCalibration() {
  return useState(() => new Gate())[0];
}
export function useSafetyGate(g: Gate, p: Settings, select: () => void) {
  const current = useRef({ p, select });
  current.current = { p, select };
  return (t: number, f: Sample) => {
    if (g.feed(t, f, current.current.p)) current.current.select();
  };
}
export function useFaceTracking(g: Gate, p: Settings, select: () => void) {
  const process = useSafetyGate(g, p, select);
  const [live, setLive] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [, refresh] = useState(0);
  const data = useRef({
    video: document.createElement("video"),
    stamp: 0,
    left: 0,
    right: 0,
    points: [] as { x: number; y: number }[],
    sample: { ear: 0.3, brow: 0, quality: 1, light: 120, issue: "" },
    cover: false,
    dim: false,
    drift: false,
    held: false,
  });
  const d = data.current;
  const detector = useRef<FaceLandmarker | null>(null);
  function stop() {
    const stream = d.video.srcObject as MediaStream | null;
    stream?.getTracks().forEach((track) => track.stop());
    d.video.srcObject = null;
    detector.current?.close();
    detector.current = null;
    d.points = [];
    setLive(false);
    g.reset();
  }
  async function camera() {
    setError("");
    d.cover = d.dim = d.drift = d.held = false;
    setLoading(true);
    try {
      d.video.srcObject = await navigator.mediaDevices.getUserMedia({
        video: { width: 640, height: 480 },
      });
      await d.video.play();
      detector.current = await FaceLandmarker.createFromOptions(
        await FilesetResolver.forVisionTasks("/wasm"),
        {
          baseOptions: { modelAssetPath: "/face.task" },
          runningMode: "VIDEO",
          outputFaceBlendshapes: true,
          minFaceDetectionConfidence: 0.8,
          minFacePresenceConfidence: 0.8,
          minTrackingConfidence: 0.8,
        },
      );
      g.reset();
      setLive(true);
    } catch {
      stop();
      setError("Camera unavailable. Check permissions or use the demo.");
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    g.reset();
    g.reason = "";
    if (p.mode === "Single Switch") {
      if (live) stop();
      g.state = "READY_SCANNING";
      g.ready = true;
      refresh(performance.now());
      return;
    }
    const ctx = document
      .createElement("canvas")
      .getContext("2d", { willReadFrequently: true })!;
    let lastVideo = -1,
      lastFrame = performance.now(),
      previous: { x: number; y: number; size: number } | undefined;
    function measure(t: number): Sample {
      const video = d.video;
      ctx.drawImage(video, 0, 0, 48, 36);
      const pixels = ctx.getImageData(0, 0, 48, 36).data;
      let light = 0,
        bright = 0;
      for (let i = 0; i < pixels.length; i += 4) {
        const value = (pixels[i] + pixels[i + 1] + pixels[i + 2]) / 3;
        light += value;
        if (value > 245) bright++;
      }
      light /= 1728;
      const result = detector.current!.detectForVideo(video, t);
      const face = result.faceLandmarks[0];
      d.points = face || [];
      d.stamp = t;
      const scores = result.faceBlendshapes[0]?.categories;
      d.left =
        scores?.find((c) => c.categoryName === "eyeBlinkLeft")?.score || 0;
      d.right =
        scores?.find((c) => c.categoryName === "eyeBlinkRight")?.score || 0;
      let issue =
        light < 12
          ? "Camera covered"
          : light < 45
            ? "Low light · improve lighting"
            : bright > 360
              ? "High glare · reduce glare"
              : "";
      if (!face)
        return {
          ear: 0,
          brow: 0,
          light,
          quality: 0,
          issue: issue || "Face out of view",
        };
      const dist = (a: number, b: number) =>
        Math.hypot(
          (face[a].x - face[b].x) * video.videoWidth,
          (face[a].y - face[b].y) * video.videoHeight,
        );
      const size = dist(33, 263) / video.videoWidth;
      const { x, y } = face[1];
      const velocity = previous
        ? (Math.hypot(x - previous.x, y - previous.y) * 1000) /
          Math.max(1, t - lastFrame)
        : 0;
      const change = previous ? Math.abs(size / previous.size - 1) : 0;
      previous = { x, y, size };
      const left = dist(159, 145) / dist(33, 133),
        right = dist(386, 374) / dist(362, 263);
      const quality = Math.max(0, 1 - velocity * 0.3 - change * 1.5);
      if (
        size < 0.13 ||
        size > 0.65 ||
        Math.abs(left - right) > 0.14 ||
        !Number.isFinite(left + right) ||
        [33, 263, 159, 386].some(
          (i) =>
            face[i].x < 0.03 ||
            face[i].x > 0.97 ||
            face[i].y < 0.03 ||
            face[i].y > 0.97,
        )
      )
        issue ||= "Center your face";
      if (quality < 0.75) issue ||= "Hold still";
      return {
        ear: (left + right) / 2,
        brow:
          result.faceBlendshapes[0]?.categories.find(
            (c) => c.categoryName === "browInnerUp",
          )?.score || 0,
        light,
        quality,
        issue,
      };
    }
    const timer = setInterval(() => {
      const t = performance.now();
      if (document.hidden || loading) {
        g.block("Tracking paused");
        return;
      }
      let sample = {
        ear: d.held ? 0.04 : 0.3,
        brow: d.held ? 0.9 : 0,
        quality: 0.99,
        light: 125,
        issue: "",
      };
      if (live) {
        if (d.video.currentTime === lastVideo || d.video.readyState < 2) {
          if (t - lastFrame > 300) {
            g.block("Camera stalled");
            refresh(t);
          }
          return;
        }
        lastVideo = d.video.currentTime;
        try {
          sample = measure(t);
        } catch {
          g.block("Tracking unavailable");
          refresh(t);
          return;
        }
        if (performance.now() - t > 300) {
          g.block("Slow camera frames");
          refresh(t);
          return;
        }
        lastFrame = t;
      }
      if (d.cover || d.dim || d.drift) {
        sample.issue = d.cover
          ? "Camera covered"
          : d.dim
            ? "Low light · improve lighting"
            : "Head movement · hold still";
        sample.quality = 0;
        if (!d.drift) sample.light = d.cover ? 0 : 25;
      }
      d.sample = sample;
      process(t, sample);
      refresh(t);
    }, 40);
    return () => clearInterval(timer);
  }, [live, loading, p.mode]);
  return { d, live, loading, camera, stop, error };
}
