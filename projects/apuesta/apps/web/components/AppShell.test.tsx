import { useEffect } from "react";
import type { ReactNode } from "react";
import { screen, waitFor } from "@testing-library/react";

import { AppShell, useMobileChrome } from "@/components/AppShell";
import { renderWithProviders } from "@/test/render";

const signOut = vi.fn();
let mockSession: { data: { user?: { isAdmin?: boolean } } | null; status: string } = {
  data: null,
  status: "unauthenticated",
};

vi.mock("next/link", () => ({
  default: ({
    children,
    href,
    prefetch,
    ...props
  }: {
    children: ReactNode;
    href: string;
    prefetch?: boolean;
  }) => (
    <a
      href={href}
      data-prefetch={prefetch === false ? "false" : undefined}
      {...props}
    >
      {children}
    </a>
  ),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/calendar",
}));

vi.mock("next-auth/react", () => ({
  signOut: (...args: unknown[]) => signOut(...args),
  useSession: () => mockSession,
}));

vi.mock("@/lib/bet-slip-store", () => ({
  useBetSlip: () => ({
    items: [],
    totalStake: 0,
    totalPotentialReturn: 0,
    addItem: vi.fn(),
    removeItem: vi.fn(),
    updateStake: vi.fn(),
    clearAll: vi.fn(),
    confirmBets: vi.fn(async () => ({ ok: true })),
    isInSlip: vi.fn(() => false),
    isConfirming: false,
    confirmError: null,
  }),
}));

describe("AppShell", () => {
  beforeEach(() => {
    signOut.mockReset();
    mockSession = { data: null, status: "unauthenticated" };
  });

  it("disables prefetch for the admin entry links in public mode", () => {
    renderWithProviders(
      <AppShell>
        <div>Contenido</div>
      </AppShell>,
    );

    const adminLinks = screen.getAllByRole("link").filter((link) => link.getAttribute("href") === "/admin-gate");
    expect(adminLinks.length).toBeGreaterThan(0);
    for (const link of adminLinks) {
      expect(link).toHaveAttribute("data-prefetch", "false");
    }

    expect(screen.getByRole("link", { name: /dashboard/i })).not.toHaveAttribute("data-prefetch");
  });

  it("renders the mobile bottom navigation by default", () => {
    renderWithProviders(
      <AppShell>
        <div>Contenido</div>
      </AppShell>,
    );

    expect(screen.getByRole("link", { name: /inicio/i })).toHaveAttribute("href", "/dashboard");
    expect(screen.getAllByRole("link", { name: /análisis/i })[0]).toHaveAttribute("href", "/match-analysis");
    expect(screen.getAllByRole("link", { name: /bet slip/i })[0]).toHaveAttribute("href", "/bet-slip");
  });

  it("does not expose the global refresh action in the shell header for admins", () => {
    mockSession = {
      data: { user: { isAdmin: true } },
      status: "authenticated",
    };

    renderWithProviders(
      <AppShell>
        <div>Contenido</div>
      </AppShell>,
    );

    expect(screen.queryByRole("button", { name: /refresh/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /ejecutar refresh/i })).not.toBeInTheDocument();
  });

  it("renders contextual mobile accessories inside the dock capsule without falling back to nav items", async () => {
    function DockAccessoryProbe() {
      const { setBottomAccessory } = useMobileChrome();

      useEffect(() => {
        setBottomAccessory(<div data-testid="dock-accessory" className="mobile-rail h-full">dock</div>);
        return () => setBottomAccessory(null);
      }, [setBottomAccessory]);

      return <div>Contenido</div>;
    }

    renderWithProviders(
      <AppShell>
        <DockAccessoryProbe />
      </AppShell>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("dock-accessory")).toBeInTheDocument();
    });

    expect(screen.getByTestId("dock-accessory").parentElement).toHaveClass("h-full");
  });
});
