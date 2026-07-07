"use client";

import type { ReactNode } from "react";
import { AnimatePresence, motion } from "framer-motion";

type LiquidContentTransitionProps = {
  transitionKey: string;
  children: ReactNode;
  className?: string;
  mode?: "sync" | "wait" | "popLayout";
  // Pure opacity crossfade — no vertical movement or scale. Best for tab
  // switches (e.g. bet slip) where the slide-in/out reads as "jumpy",
  // especially under mode="popLayout".
  crossfade?: boolean;
};

// Snappy spring with a touch of overshoot — keeps the "liquid" character but
// settles in ~0.3s so heavy pages (e.g. the calendar grid) don't spend many
// frames animating.
const CONTENT_TRANSITION = { type: "spring", stiffness: 400, damping: 34, mass: 0.7 } as const;

// Animate ONLY transform + opacity — both stay on the GPU compositor. An
// animated `filter: blur()` over a large subtree forces an offscreen
// re-render every frame and is what made these menu swaps lag.
const CONTENT_VARIANTS = {
  enter: { opacity: 0, y: 12, scale: 0.98 },
  center: { opacity: 1, y: 0, scale: 1 },
  exit: { opacity: 0, y: -10, scale: 0.99 },
};

// Keep the block on its own GPU layer so the swap stays smooth even when the
// content underneath is heavy.
const GPU_LAYER = { willChange: "transform, opacity" } as const;

const CROSSFADE_VARIANTS = {
  enter: { opacity: 0 },
  center: { opacity: 1 },
  exit: { opacity: 0 },
};

const CROSSFADE_TRANSITION = { duration: 0.18, ease: [0.22, 1, 0.36, 1] } as const;

export function LiquidContentTransition({
  transitionKey,
  children,
  className = "relative",
  mode = "wait",
  crossfade = false,
}: LiquidContentTransitionProps) {
  return (
    <AnimatePresence mode={mode} initial={false}>
      <motion.div
        key={transitionKey}
        className={className}
        style={GPU_LAYER}
        variants={crossfade ? CROSSFADE_VARIANTS : CONTENT_VARIANTS}
        initial="enter"
        animate="center"
        exit="exit"
        transition={crossfade ? CROSSFADE_TRANSITION : CONTENT_TRANSITION}
      >
        {children}
      </motion.div>
    </AnimatePresence>
  );
}
