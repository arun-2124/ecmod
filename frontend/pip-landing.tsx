import React, { useLayoutEffect, useRef } from "react";
import gsap from "gsap";
import { talk } from "./bot";

export function PipLanding({ reduced }: { reduced: boolean }) {
  const [run,again]=React.useState(0)
  const scene = useRef<HTMLDivElement>(null);
  const replay = useRef<() => void>(() => {});
  useLayoutEffect(() => {
    const node = scene.current!;
    const doll = node.querySelector<HTMLImageElement>(".fallingPip")!;
    const bubble = node.querySelector(".pipHello")!;
    let active = true,
      started = false;
    const ctx = gsap.context(() => {
      const tl = gsap.timeline({ paused: true });
      replay.current = () => {
        started = true;
        if (reduced) {
          talk("Hiii!");
          return;
        }
        tl.restart();
      };
      if (reduced) return;
      gsap.set(doll, { yPercent: -165, rotation: -13 });
      gsap.set(".pipHello,.stoneChip", { autoAlpha: 0 });
      gsap.set(".crackMap path", { strokeDasharray: 1, strokeDashoffset: 1 });
      gsap.set(".seatShadow", { opacity: 0.05, scale: 0.44 });
      tl.to(
        doll,
        { yPercent: 0, rotation: 0, duration: 0.88, ease: "power1.in" },
        0,
      )
        .to(
          ".seatShadow",
          { opacity: 1, scale: 1, duration: 0.58, ease: "power3.in" },
          0.3,
        )
        .to(doll, { scaleY: 0.91, scaleX: 1.045, duration: 0.08 }, 0.88)
        .to(doll, {
          scaleY: 1,
          scaleX: 1,
          yPercent: -8,
          rotation: 3,
          duration: 0.2,
          ease: "power2.out",
        })
        .to(doll, {
          yPercent: 0,
          rotation: 0,
          duration: 0.21,
          ease: "power1.in",
        })
        .to(doll, {
          yPercent: -1.8,
          duration: 0.1,
          repeat: 1,
          yoyo: true,
          ease: "power1.out",
        })
        .to(
          ".crackMap path",
          {
            strokeDashoffset: 0,
            duration: 0.23,
            stagger: 0.013,
            ease: "power2.out",
          },
          0.88,
        )
        .to(
          ".seatShadow",
          { opacity: 0.55, scale: 0.87, duration: 0.2, yoyo: true, repeat: 1 },
          0.96,
        )
        .to(".stoneChip", { autoAlpha: 1, duration: 0.03 }, 0.88)
        .to(
          ".stoneChip",
          {
            x: (i) => (i % 2 ? 1 : -1) * (22 + i * 5),
            rotation: (i) => i * 64,
            duration: 0.56,
            ease: "none",
          },
          0.88,
        )
        .to(
          ".stoneChip",
          { y: (i) => -20 - (i % 5) * 8, duration: 0.24, ease: "power1.out" },
          0.88,
        )
        .to(
          ".stoneChip",
          { y: 12, autoAlpha: 0, duration: 0.32, ease: "power1.in" },
          1.12,
        )
        .fromTo(
          bubble,
          { autoAlpha: 0, scale: 0, rotation: -16 },
          {
            autoAlpha: 1,
            scale: 1,
            rotation: -7,
            duration: 0.48,
            ease: "back.out(2.5)",
          },
          1.18,
        )
        .call(
          () => {
            if (
              !document.hidden &&
              node.getBoundingClientRect().bottom > 0 &&
              !window.speechSynthesis?.speaking
            )
              talk("Hiii!");
          },
          [],
          1.26,
        )
        .to(
          doll,
          {
            rotation: -6,
            yPercent: -2.2,
            duration: 0.19,
            repeat: 5,
            yoyo: true,
            ease: "sine.inOut",
          },
          1.22,
        )
        .to(
          doll,
          {
            rotation: 0,
            yPercent: 0,
            duration: 0.25,
            ease: "power2.out",
          },
          2.38,
        )
        .to(bubble, { scale: 0.75, autoAlpha: 0, duration: 0.25 }, 4.2);
    }, node);
    if (!reduced)
      Promise.all([
        doll.decode(),
        node.querySelector<HTMLImageElement>(".emptyStage")!.decode(),
      ])
        .catch(() => {})
        .then(() => {
          if (active && !started) replay.current();
        });
    return () => {
      active = false;
      ctx.revert();
    };
  }, [reduced,run]);
  return (
    <div className="heroMedia pipScene" ref={scene}>
      <div className="stageAnchor">
        <div className="heroPhoto">
          <img
            className="emptyStage"
            src="/hero-stage.jpg"
            alt=""
            draggable={false}
          />
          <div className="heroScrim" />
          <div key={run} className="landingZone">
            <svg aria-hidden="true" className="crackMap" viewBox="0 0 400 80">
              {[
                "M150 21l-30 6 -14 -3 -19 6 -21 -2 -43 7",
                "M85 30l-8 9 -20 4",
                "M194 21l-5 9 -20 4 6 6 -22 9 3 5 -19 11",
                "M174 40l-18 -1 -14 6 -13 -1",
                "M225 20l21 7 -2 5 22 4 11 6 17 -1 24 9",
                "M266 36l-4 8 13 8 -4 8",
                "M235 19l31 1 19 -4 16 6 33 -2 22 6 27 -2",
                "M318 21l13 8 17 1",
              ].map((d) => (
                <path key={d} pathLength="1" d={d} />
              ))}
            </svg>
            <div className="seatShadow" />
            {Array.from({ length: 12 }, (_, i) => (
              <i
                key={i}
                className="stoneChip"
                style={{ left: (i % 2 ? 79 : 20) + (i % 4) * 2 + "%" }}
              />
            ))}
            <button
              type="button"
              className="pipReplay"
              onClick={() => reduced?talk("Hiii!"):again(n=>n+1)}
              aria-label="Replay Pip’s landing and greeting"
            >
              <img
                className="fallingPip"
                src="/pip-wave.png"
                alt=""
                draggable={false}
              />
            </button>
            <span className="pipHello">Hiii!</span>
          </div>
        </div>
      </div>
    </div>
  );
}
