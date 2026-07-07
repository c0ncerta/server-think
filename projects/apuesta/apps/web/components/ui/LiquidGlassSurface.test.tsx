import { act, useEffect } from "react";
import { render, screen } from "@testing-library/react";
import { hydrateRoot } from "react-dom/client";
import { renderToString } from "react-dom/server";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { GlassCard } from "@/components/ui/GlassCard";
import { GlassPanel } from "@/components/ui/GlassPanel";

vi.mock("liquid-glass-react", () => ({
  default: ({
    children,
    className = "",
  }: {
    children: ReactNode;
    className?: string;
  }) => (
    <div data-testid="liquid-glass-enhancer" className={className}>
      {children}
    </div>
  ),
}));

describe("LiquidGlassSurface wrappers", () => {
  it("renders the CSS fallback classes during SSR", () => {
    const cardMarkup = renderToString(
      <GlassCard variant="elevated">Resumen</GlassCard>,
    );
    const panelMarkup = renderToString(
      <GlassPanel variant="strong">Acciones</GlassPanel>,
    );

    expect(cardMarkup).toContain("surface-elevated");
    expect(panelMarkup).toContain("glass-regular-strong");
  });

  it("preserves the same root element and does not remount children after hydration", async () => {
    const mounted = vi.fn();

    function Probe() {
      useEffect(() => {
        mounted();
      }, []);

      return <span data-testid="probe">Probe</span>;
    }

    const container = document.createElement("div");
    container.innerHTML = renderToString(
      <GlassCard variant="content">
        <Probe />
      </GlassCard>,
    );
    document.body.appendChild(container);

    const rootBefore = container.firstElementChild;

    const root = hydrateRoot(
      container,
      <GlassCard variant="content">
        <Probe />
      </GlassCard>,
    );

    await act(async () => {
      await Promise.resolve();
    });

    expect(container.firstElementChild).toBe(rootBefore);
    expect(container.querySelector("[data-testid='probe']")).toBeInTheDocument();
    expect(mounted).toHaveBeenCalledTimes(1);

    root.unmount();
    container.remove();
  });

  it("keeps Card consumers on the content surface fallback", () => {
    render(<Card>Dashboard</Card>);

    expect(screen.getByText("Dashboard").closest(".surface-content")).toBeInTheDocument();
    expect(screen.getByText("Dashboard").closest("[data-surface-id]")).not.toBeInTheDocument();
  });

  it("keeps Badge consumers on the flat badge surface", () => {
    render(<Badge variant="info">Live</Badge>);

    expect(screen.getByText("Live")).toHaveClass("bg-secondary/[0.09]");
    expect(screen.getByText("Live").closest("[data-surface-id]")).not.toBeInTheDocument();
  });
});
