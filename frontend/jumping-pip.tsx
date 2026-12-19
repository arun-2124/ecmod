import React, { useEffect, useState } from 'react'
import { motion, useReducedMotion } from 'framer-motion'

/**
 * Cute transparent cutout of handmade cotton-plush Pip that hops along a
 * parabolic spring arc from button to button — zero circle or box border.
 */
export function JumpingPip({
  targets,
  activeIndex,
  containerRef,
}: {
  targets: React.RefObject<(HTMLElement | null)[]>
  activeIndex: number
  containerRef: React.RefObject<HTMLElement | null>
}) {
  const reduced = useReducedMotion()
  const [pos, setPos] = useState<{ x: number; y: number; ready: boolean }>({
    x: 0,
    y: 0,
    ready: false,
  })
  const [hopping, setHopping] = useState(false)

  useEffect(() => {
    function measure() {
      const container = containerRef.current
      const target = targets.current?.[activeIndex]
      if (!container || !target) return
      const cr = container.getBoundingClientRect()
      const tr = target.getBoundingClientRect()
      const x = tr.left - cr.left + tr.width * 0.5 - 30
      const y = tr.top - cr.top - 58
      setPos((prev) => {
        if (prev.ready && (Math.abs(prev.x - x) > 4 || Math.abs(prev.y - y) > 4)) {
          setHopping(true)
          window.setTimeout(() => setHopping(false), 520)
        }
        return { x, y, ready: true }
      })
    }
    measure()
    const onResize = () => measure()
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [activeIndex, containerRef, targets])

  if (!pos.ready) return null

  return (
    <motion.div
      aria-hidden="true"
      className="jumpingPip"
      initial={false}
      animate={{ x: pos.x, y: pos.y }}
      transition={
        reduced
          ? { duration: 0 }
          : {
              x: { type: 'spring', stiffness: 210, damping: 20 },
              y: { type: 'spring', stiffness: 210, damping: 20 },
            }
      }
    >
      <motion.div
        className="jumpingPipCutout"
        animate={
          hopping && !reduced
            ? {
                y: [0, -34, 2, 0],
                rotate: [0, -10, 7, 0],
                scaleX: [1, 0.94, 1.07, 1],
                scaleY: [1, 1.08, 0.92, 1],
              }
            : reduced
              ? { y: 0 }
              : {
                  y: [0, -5, 0],
                  rotate: [-2, 2, -2],
                }
        }
        transition={
          hopping
            ? { duration: 0.48, ease: 'easeOut' }
            : { duration: 2.3, repeat: Infinity, ease: 'easeInOut' }
        }
      >
        <img src="/pip-hopper.png" alt="" draggable={false} />
      </motion.div>
      <motion.span
        className="jumpingPipShadow"
        animate={
          hopping && !reduced
            ? { scale: [1, 0.45, 1.15, 1], opacity: [0.36, 0.14, 0.42, 0.36] }
            : { scale: [1, 0.86, 1], opacity: [0.34, 0.24, 0.34] }
        }
        transition={
          hopping
            ? { duration: 0.48, ease: 'easeOut' }
            : { duration: 2.3, repeat: Infinity, ease: 'easeInOut' }
        }
      />
    </motion.div>
  )
}
