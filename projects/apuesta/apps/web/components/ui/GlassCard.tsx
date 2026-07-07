"use client";

import type { ReactNode, CSSProperties } from "react";
import { LiquidGlassSurface } from "./LiquidGlassSurface";

/**
 * GlassCard — Liquid Glass wrapper for cards and content panels.
 * Replaces CSS classes: surface-content, surface-elevated
 */

type GlassCardVariant = "content" | "elevated";

const PRESETS: Record<GlassCardVariant, {
  displacementScale: number;
  blurAmount: number;
  saturation: number;
  aberrationIntensity: number;
  elasticity: number;
  cornerRadius: number;
}> = {
  content: {
    displacementScale: 35,
    blurAmount: 0.04,
    saturation: 190,
    aberrationIntensity: 1,
    elasticity: 0.06,
    cornerRadius: 22,
  },
  elevated: {
    displacementScale: 45,
    blurAmount: 0.05,
    saturation: 175,
    aberrationIntensity: 1.5,
    elasticity: 0.08,
    cornerRadius: 22,
  },
};

export function GlassCard({
  variant = "content",
  className = "",
  padding,
  style,
  children,
  onClick,
  cornerRadius,
}: {
  variant?: GlassCardVariant;
  className?: string;
  padding?: string;
  style?: CSSProperties;
  children: ReactNode;
  onClick?: () => void;
  cornerRadius?: number;
}) {
  const preset = PRESETS[variant];

  return (
    <LiquidGlassSurface
      baseVariant={variant === "content" ? "surface-content" : "surface-elevated"}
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
    >
      {children}
    </LiquidGlassSurface>
  );
}
