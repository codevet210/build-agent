import { render, screen } from "@testing-library/react";
import { MockedProvider } from "@apollo/client/testing";
import { describe, it, expect } from "vitest";
import { GET_CARS } from "@/graphql/queries";
import Example from "@/components/Example";

const car = { id: "1", make: "Toyota", model: "Camry", year: 2024, color: "Silver", mobile: "mobile", tablet: "tablet", desktop: "desktop", __typename: "Car" as const };
const mocks = [{ request: { query: GET_CARS }, result: { data: { cars: [car] } } }];

describe("Example compatibility component", () => {
  it("renders GraphQL data", async () => {
    render(<MockedProvider mocks={mocks}><Example /></MockedProvider>);
    expect(await screen.findByText("Inventory preview")).toBeInTheDocument();
  });
});
