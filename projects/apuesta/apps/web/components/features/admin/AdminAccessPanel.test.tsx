import type { ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { AdminAccessPanel } from "@/components/features/admin/AdminAccessPanel";
import { requestAuthCode } from "@/lib/api";

const replace = vi.fn();
const signIn = vi.fn();
let searchParams = new URLSearchParams();

vi.mock("next/link", () => ({
  default: ({ children, href }: { children: ReactNode; href: string }) => <a href={href}>{children}</a>,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  useSearchParams: () => searchParams,
}));

vi.mock("next-auth/react", () => ({
  signIn: (...args: unknown[]) => signIn(...args),
  useSession: () => ({ data: null, status: "unauthenticated" }),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    requestAuthCode: vi.fn(),
  };
});

describe("AdminAccessPanel", () => {
  beforeEach(() => {
    replace.mockReset();
    signIn.mockReset();
    searchParams = new URLSearchParams();
    vi.mocked(requestAuthCode).mockReset();
  });

  it("requests an auth code and advances to the code step", async () => {
    vi.mocked(requestAuthCode).mockResolvedValue({
      ok: true,
      message: "Codigo enviado.",
    });

    render(<AdminAccessPanel />);

    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "admin@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /enviar codigo/i }));

    await waitFor(() => {
      expect(requestAuthCode).toHaveBeenCalledWith({ email: "admin@example.com" });
    });

    expect(await screen.findByLabelText(/codigo/i)).toBeInTheDocument();
    expect(screen.getByText(/codigo enviado/i)).toBeInTheDocument();
  });

  it("shows an error when sign in fails", async () => {
    vi.mocked(requestAuthCode).mockResolvedValue({
      ok: true,
      message: "Codigo enviado.",
    });
    signIn.mockResolvedValue({ error: "CredentialsSignin", url: null });

    render(<AdminAccessPanel />);

    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "admin@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /enviar codigo/i }));

    expect(await screen.findByLabelText(/codigo/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/codigo/i), {
      target: { value: "123456" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^entrar$/i }));

    expect(await screen.findByText(/codigo invalido o acceso no autorizado/i)).toBeInTheDocument();
  });

  it("sanitizes external callback urls before redirecting", async () => {
    searchParams = new URLSearchParams("callbackUrl=https://evil.test/phish");
    vi.mocked(requestAuthCode).mockResolvedValue({
      ok: true,
      message: "Codigo enviado.",
    });
    signIn.mockResolvedValue({ error: null, url: "https://evil.test/phish" });

    render(<AdminAccessPanel />);

    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "admin@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /enviar codigo/i }));
    expect(await screen.findByLabelText(/codigo/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/codigo/i), {
      target: { value: "123456" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^entrar$/i }));

    await waitFor(() => {
      expect(replace).toHaveBeenCalledWith("/ajustes");
    });
  });
});
