import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        surface: "rgb(var(--color-surface) / <alpha-value>)",
        "surface-2": "rgb(var(--color-surface-2) / <alpha-value>)",
        panel: "rgb(var(--color-panel) / <alpha-value>)",
        "panel-hover": "rgb(var(--color-panel-hover) / <alpha-value>)",
        card: "rgb(var(--color-card) / <alpha-value>)",
        "card-hover": "rgb(var(--color-card-hover) / <alpha-value>)",
        "border-subtle": "rgb(var(--color-border-subtle) / <alpha-value>)",
        "border-strong": "rgb(var(--color-border-strong) / <alpha-value>)",
        "text-primary": "rgb(var(--color-text-primary) / <alpha-value>)",
        "text-secondary": "rgb(var(--color-text-secondary) / <alpha-value>)",
        "text-muted": "rgb(var(--color-text-muted) / <alpha-value>)",
        "text-dim": "rgb(var(--color-text-dim) / <alpha-value>)",
        accent: "rgb(var(--color-accent) / <alpha-value>)",
        "accent-hover": "rgb(var(--color-accent-hover) / <alpha-value>)",
        "accent-muted": "rgb(var(--color-accent) / 0.16)",
        secondary: "rgb(var(--color-secondary) / <alpha-value>)",
        "secondary-hover": "rgb(var(--color-secondary-hover) / <alpha-value>)",
        warning: "rgb(var(--color-warning) / <alpha-value>)",
        danger: "rgb(var(--color-danger) / <alpha-value>)",
        gold: "rgb(var(--color-gold) / <alpha-value>)",
        info: "rgb(var(--color-info) / <alpha-value>)",
        muted: "rgb(var(--color-text-muted) / <alpha-value>)",
      },
      boxShadow: {
        glow: "0 0 0 1px rgb(var(--color-accent) / 0.22), 0 14px 28px rgb(var(--color-accent) / 0.18)",
        "glow-sm": "0 0 0 1px rgb(var(--color-accent) / 0.14), 0 8px 16px rgb(var(--color-accent) / 0.14)",
        "glow-accent": "0 0 0 1px rgb(var(--color-accent) / 0.28), 0 20px 36px rgb(var(--color-accent) / 0.2)",
        "glow-gold": "0 0 0 1px rgb(var(--color-gold) / 0.22), 0 16px 30px rgb(var(--color-gold) / 0.18)",
        "card-hover": "0 16px 30px rgb(0 0 0 / 0.3)",
        float: "0 8px 20px rgb(0 0 0 / 0.24)",
        "inner-glow": "inset 0 1px 0 0 rgb(255 255 255 / 0.04)",
        glass: "0 14px 34px rgb(0 0 0 / 0.42), inset 0 1px 0 0 rgb(255 255 255 / 0.04)",
      },
      backgroundImage: {
        "gradient-radial": "radial-gradient(var(--tw-gradient-stops))",
        "glass-gradient": "linear-gradient(145deg, rgb(255 255 255 / 0.04), rgb(255 255 255 / 0.01))",
        "accent-gradient": "linear-gradient(135deg, rgb(var(--color-accent)), rgb(var(--color-accent-hover)))",
        "gold-gradient": "linear-gradient(135deg, rgb(var(--color-gold)), rgb(217 154 33))",
        "section-divider": "linear-gradient(90deg, transparent, rgb(255 255 255 / 0.08), transparent)",
      },
      animation: {
        skeleton: "skeleton 1.5s ease-in-out infinite",
        "fade-in": "fadeIn 0.3s ease-out",
        "slide-in-right": "slideInRight 0.25s ease-out",
        "slide-in-up": "slideInUp 0.2s ease-out",
        "toast-in": "toastIn 0.3s ease-out",
        "toast-out": "toastOut 0.2s ease-in forwards",
        "pulse-glow": "pulseGlow 2s ease-in-out infinite",
        "number-up": "numberUp 0.6s cubic-bezier(0.16, 1, 0.3, 1)",
        "scale-in": "scaleIn 0.2s ease-out",
        "progress-fill": "progressFill 0.8s cubic-bezier(0.16, 1, 0.3, 1)",
        shimmer: "shimmer 2s linear infinite",
        "glass-press": "glassPress 0.35s cubic-bezier(0.2, 0.8, 0.2, 1)",
        "dock-shimmer": "dockShimmer 4s ease-in-out infinite",
      },
      keyframes: {
        skeleton: {
          "0%, 100%": { opacity: "0.4" },
          "50%": { opacity: "0.7" },
        },
        fadeIn: {
          from: { opacity: "0", transform: "translateY(4px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
        slideInRight: {
          from: { transform: "translateX(100%)" },
          to: { transform: "translateX(0)" },
        },
        slideInUp: {
          from: { opacity: "0", transform: "translateY(8px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
        toastIn: {
          from: { opacity: "0", transform: "translateY(-8px) scale(0.96)" },
          to: { opacity: "1", transform: "translateY(0) scale(1)" },
        },
        toastOut: {
          from: { opacity: "1", transform: "scale(1)" },
          to: { opacity: "0", transform: "scale(0.96)" },
        },
        pulseGlow: {
          "0%, 100%": { boxShadow: "0 0 12px rgba(34,197,94,0.15)" },
          "50%": { boxShadow: "0 0 24px rgba(34,197,94,0.3)" },
        },
        numberUp: {
          from: { opacity: "0", transform: "translateY(10px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
        scaleIn: {
          from: { opacity: "0", transform: "scale(0.95)" },
          to: { opacity: "1", transform: "scale(1)" },
        },
        progressFill: {
          from: { width: "0%" },
          to: { width: "var(--progress-width, 100%)" },
        },
        shimmer: {
          from: { backgroundPosition: "-200% 0" },
          to: { backgroundPosition: "200% 0" },
        },
        glassPress: {
          "0%": { transform: "scale(0.985)" },
          "50%": { transform: "scale(1.005)" },
          "100%": { transform: "scale(1)" },
        },
        dockShimmer: {
          "0%, 100%": { opacity: "0.4" },
          "50%": { opacity: "0.8" },
        },
      },
    },
  },
  plugins: [],
};

export default config;
