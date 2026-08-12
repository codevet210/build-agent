import { ApolloClient, ApolloProvider, HttpLink, InMemoryCache } from "@apollo/client";
import { graphql, HttpResponse } from "msw";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect } from "vitest";
import App from "@/App";
import { server } from "@/mocks/server";

function renderApp() {
  const client = new ApolloClient({ link: new HttpLink({ uri: "/graphql" }), cache: new InMemoryCache() });
  return render(<ApolloProvider client={client}><App /></ApolloProvider>);
}

describe("App inventory behavior", () => {
  it("renders cars from the mocked GraphQL API", async () => {
    renderApp();
    expect(await screen.findByText("2025 Ford Mustang")).toBeInTheDocument();
    expect(screen.getByText("2024 Toyota Camry")).toBeInTheDocument();
  });

  it("shows the query loading state", () => {
    renderApp();
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
  });

  it("shows the query error state", async () => {
    server.use(
      graphql.query("GetCars", () =>
        HttpResponse.json({ errors: [{ message: "Inventory unavailable" }] }, { status: 500 })
      )
    );
    renderApp();
    expect(await screen.findByRole("alert")).toHaveTextContent("Inventory unavailable");
  });

  it("filters models case-insensitively", async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByText("2025 Ford Mustang");
    await user.type(screen.getByLabelText("Search by model"), "cAmRy");
    expect(screen.getByText("2024 Toyota Camry")).toBeInTheDocument();
    expect(screen.queryByText("2025 Ford Mustang")).not.toBeInTheDocument();
  });

  it("sorts by make and year", async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByText("2025 Ford Mustang");
    const cards = () => screen.getAllByTestId("car-card");
    await user.selectOptions(screen.getByLabelText("Sort cars"), "make");
    await waitFor(() => expect(cards()[0]).toHaveTextContent("BMW"));
    await user.selectOptions(screen.getByLabelText("Sort cars"), "year");
    await waitFor(() => expect(cards()[0]).toHaveTextContent("2025 Ford Mustang"));
  });
});
