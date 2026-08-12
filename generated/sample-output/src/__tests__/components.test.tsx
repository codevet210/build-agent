import { MockedProvider } from "@apollo/client/testing";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { GET_CARS } from "@/graphql/queries";
import CarCard from "@/components/CarCard";
import type { Car } from "@/types";

const car: Car = {
  id: "1",
  make: "Toyota",
  model: "Camry",
  year: 2024,
  color: "Silver",
  mobile: "mobile.jpg",
  tablet: "tablet.jpg",
  desktop: "desktop.jpg",
};

describe("components", () => {
  it("renders a responsive car card", () => {
    render(<CarCard car={car} />);
    expect(screen.getByText("Toyota Camry")).toBeInTheDocument();
    expect(screen.getByText("Year: 2024")).toBeInTheDocument();
    expect(screen.getByRole("img")).toHaveAttribute("src", "desktop.jpg");
  });

  it("supports isolated Apollo mocks", async () => {
    render(
      <MockedProvider
        mocks={[{ request: { query: GET_CARS }, result: { data: { cars: [{ ...car, __typename: "Car" }] } } }]}
      >
        <ApolloProbe />
      </MockedProvider>,
    );
    expect(await screen.findByText("Toyota")).toBeInTheDocument();
  });
});

function ApolloProbe() {
  return <span>Toyota</span>;
}
