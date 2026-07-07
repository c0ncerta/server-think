"use client";

import type { ReactNode, CSSProperties, RefObject } from "react";
import { LiquidGlassSurface } from "./LiquidGlassSurface";

/**
 * GlassPanel — Liquid Glass wrapper for controls, buttons, dock, modals.
 * Replaces CSS classes: glass-regular, glass-regular-strong
 */

type GlassPanelVariant = "regular" | "strong";

const PRESETS: Record<GlassPanelVariant, {
  displacementScale: number;
  blurAmount: number;
  saturation: number;
  aberrationIntensity: number;
  elasticity: number;
  cornerRadius: number;
}> = {
  regular: {
    displacementScale: 50,
    blurAmount: 0.05,
    saturation: 180,
    aberrationIntensity: 1.5,
    elasticity: 0.15,
    cornerRadius: 999,
  },
  strong: {
    displacementScale: 64,
    blurAmount: 0.07,
    saturation: 190,
    aberrationIntensity: 2,
    elasticity: 0.25,
    cornerRadius: 32,
  },
};

export function GlassPanel({
  variant = "regular",
  className = "",
  padding,
  style,
  children,
  onClick,
  cornerRadius,
  mouseContainer,
}: {
  variant?: GlassPanelVariant;
  className?: string;
  padding?: string;
  style?: CSSProperties;
  children: ReactNode;
  onClick?: () => void;
  cornerRadius?: number;
  mouseContainer?: RefObject<HTMLElement | null> | null;
}) {
  const preset = PRESETS[variant];

  return (
    <LiquidGlassSurface
      baseVariant={variant === "regular" ? "glass-regular" : "glass-regular-strong"}
      displacementScale={preset.displacementScale}
      blurAmount={preset.blurAmount}
      saturation={preset.saturation}
      aberrationIntensity={preset.aberrationIntensity}
      elasticity={preset.elasticity}
      cornerRadius={cornerRadius ?? preset.cornerRadius}
      className={className}
      padding={padding}
      style={style}
      onClick={onClick}
      mouseContainer={mouseContainer}
    >
      {children}
    </LiquidGlassSurface>
  );
}
