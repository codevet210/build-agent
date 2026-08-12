import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import CarList from "@/components/CarList";
import type { Car } from "@/types";

const car: Car = { id: "1", make: "Toyota", model: "Camry", year: 2024, color: "Silver", mobile: "mobile", tablet: "tablet", desktop: "desktop" };

describe("CarList", () => {
  it("shows loading, error, and empty states", () => {
    const { rerender } = render(<CarList cars={[]} loading />);
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
    rerender(<CarList cars={[]} error={new Error("Network unavailable")} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Network unavailable");
    rerender(<CarList cars={[]} />);
    expect(screen.getByRole("status")).toHaveTextContent("No cars match");
  });

  it("renders supplied car data", () => {
    render(<CarList cars={[car]} />);
    expect(screen.getByText("2024 Toyota Camry")).toBeInTheDocument();
    expect(screen.getByText("Color: Silver")).toBeInTheDocument();
  });
});
