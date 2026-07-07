import { fireEvent, render, screen } from "@testing-library/react";

import { Button } from "@/components/ui/Button";

describe("Button", () => {
  it("renders the loading state accessibly", () => {
    render(<Button loading>Guardar</Button>);

    const button = screen.getByRole("button", { name: /guardar/i });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
  });

  it("supports semantic variants without dropping click behavior", () => {
    const onClick = vi.fn();
    render(
      <Button variant="danger" onClick={onClick}>
        Borrar
      </Button>,
    );

    fireEvent.click(screen.getByRole("button", { name: /borrar/i }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });
});
