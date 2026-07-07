import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        panel: "rgb(var(--panel) / <alpha-value>)",
        chrome: "rgb(var(--chrome) / <alpha-value>)",
        ink: "rgb(var(--ink) / <alpha-value>)",
        fog: "rgb(var(--fog) / <alpha-value>)",
        line: "rgb(var(--line) / <alpha-value>)",
        signal: "rgb(var(--signal) / <alpha-value>)",
        ember: "rgb(var(--ember) / <alpha-value>)",
        cyan: "rgb(var(--cyan) / <alpha-value>)",
      },
      boxShadow: {
        panel: "0 28px 70px rgb(0 0 0 / 0.35)",
        signal: "0 0 0 1px rgb(var(--signal) / 0.18), 0 14px 30px rgb(var(--signal) / 0.14)",
      },
      backgroundImage: {
        grid: "linear-gradient(rgb(255 255 255 / 0.04) 1px, transparent 1px), linear-gradient(90deg, rgb(255 255 255 / 0.04) 1px, transparent 1px)",
      },
    },
  },
  plugins: [],
};

export default config;
