import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import AddCarForm from "@/components/AddCarForm";

describe("AddCarForm", () => {
  it("validates required fields without submitting", async () => {
    const user = userEvent.setup();
    const onAddCar = vi.fn().mockResolvedValue(undefined);
    render(<AddCarForm onAddCar={onAddCar} />);
    await user.click(screen.getByRole("button", { name: /^add car$/i }));
    expect(screen.getByText("Make is required")).toBeInTheDocument();
    expect(screen.getByText("Model is required")).toBeInTheDocument();
    expect(screen.getByText("Year is required")).toBeInTheDocument();
    expect(screen.getByText("Color is required")).toBeInTheDocument();
    expect(onAddCar).not.toHaveBeenCalled();
  });

  it("submits valid data and resets after success", async () => {
    const user = userEvent.setup();
    const onAddCar = vi.fn().mockResolvedValue({ id: "6" });
    render(<AddCarForm onAddCar={onAddCar} />);
    await user.type(screen.getByLabelText(/^make/i), "Kia");
    await user.type(screen.getByLabelText(/^model/i), "EV6");
    await user.type(screen.getByLabelText(/^year/i), "2025");
    await user.type(screen.getByLabelText(/^color/i), "Green");
    await user.click(screen.getByRole("button", { name: /^add car$/i }));
    expect(await screen.findByText("Car added successfully.")).toBeInTheDocument();
    expect(screen.getByLabelText(/^make/i)).toHaveValue("");
  });
});
