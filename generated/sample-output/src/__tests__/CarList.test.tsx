import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import CarList from "@/components/CarList";
import type { Car } from "@/types";

const car: Car = { id: "1", make: "Toyota", model: "Camry", year: 2024, color: "Silver", mobile: "m", tablet: "t", desktop: "d" };

describe("CarList", () => {
  it("shows loading and error states", () => {
    const { rerender } = render(<CarList cars={[]} loading />);
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
    rerender(<CarList cars={[]} error={new Error("Request failed")} />);
    expect(screen.getByText("Request failed")).toBeInTheDocument();
  });

  it("renders cards and the empty state", () => {
    const { rerender } = render(<CarList cars={[car]} />);
    expect(screen.getByTestId("car-card-1")).toBeInTheDocument();
    rerender(<CarList cars={[]} />);
    expect(screen.getByText("No cars match your search.")).toBeInTheDocument();
  });
});
