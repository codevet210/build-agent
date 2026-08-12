import { renderHook, waitFor } from "@testing-library/react";
import { ApolloClient, ApolloProvider, HttpLink, InMemoryCache } from "@apollo/client";
import { describe, it, expect } from "vitest";
import useCars from "@/hooks/useCars";

function wrapper({ children }: { children: React.ReactNode }) {
  const client = new ApolloClient({ link: new HttpLink({ uri: "/graphql" }), cache: new InMemoryCache() });
  return <ApolloProvider client={client}>{children}</ApolloProvider>;
}

describe("useCars", () => {
  it("loads cars and adds a car through the GraphQL API", async () => {
    const { result } = renderHook(() => useCars(), { wrapper });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.cars).toHaveLength(5);

    await result.current.addCar({ make: "Kia", model: "EV6", year: 2022, color: "Green" });
    await waitFor(() => expect(result.current.cars.some((car) => car.model === "EV6")).toBe(true));
  });

  it("exposes query errors", async () => {
    const { server } = await import("@/mocks/server");
    const { graphql, HttpResponse } = await import("msw");
    server.use(graphql.query("GetCars", () => HttpResponse.json({ errors: [{ message: "Inventory unavailable" }] })));
    const { result } = renderHook(() => useCars(), { wrapper });
    await waitFor(() => expect(result.current.error?.message).toContain("Inventory unavailable"));
  });
});
