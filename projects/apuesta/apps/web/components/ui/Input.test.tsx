import { render, screen } from "@testing-library/react";

import { Input } from "@/components/ui/Input";

describe("Input", () => {
  it("renders label, hint and required indicator", () => {
    render(<Input id="email" label="Email" hint="Solo correos allowlisted." required />);

    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
    expect(screen.getByText(/solo correos allowlisted/i)).toBeInTheDocument();
    expect(screen.getByText("*")).toBeInTheDocument();
  });

  it("marks the field as invalid when an error is present", () => {
    render(<Input id="code" label="Codigo" error="Codigo invalido." />);

    expect(screen.getByLabelText(/codigo/i)).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText(/codigo invalido/i)).toBeInTheDocument();
  });
});
