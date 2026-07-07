"use client";

import { motion } from "framer-motion";

type LiquidActivePillProps = {
  layoutId: string;
  // `plain` drops the backdrop-filter blur + sheen. Use it where the pill
  // slides during a heavy route change (e.g. the sidebar nav → calendar):
  // animating backdrop-filter over a re-rendering page is what makes the
  // menu transition stutter.
  plain?: boolean;
};

export function LiquidActivePill({ layoutId, plain = false }: LiquidActivePillProps) {
  return (
    <>
      <motion.span
        layoutId={layoutId}
        className={plain ? "liquid-active-pill liquid-active-pill-plain" : "liquid-active-pill"}
        transition={{ type: "spring", stiffness: 300, damping: 26, mass: 0.72 }}
      />
      {plain ? null : (
        <motion.span
          className="liquid-active-pill-sheen"
          initial={{ x: -24, opacity: 0 }}
          animate={{ x: 96, opacity: [0, 0.55, 0] }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
        />
      )}
    </>
  );
}
