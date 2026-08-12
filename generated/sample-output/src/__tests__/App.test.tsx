import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApolloClient, ApolloProvider, HttpLink, InMemoryCache } from "@apollo/client";
import { describe, it, expect } from "vitest";
import App from "@/App";

function renderApp() {
  const client = new ApolloClient({
    link: new HttpLink({ uri: "/graphql" }),
    cache: new InMemoryCache(),
  });
  return render(
    <ApolloProvider client={client}>
      <App />
    </ApolloProvider>
  );
}

describe("App inventory page", () => {
  it("renders inventory data returned through Apollo and MSW", async () => {
    renderApp();
    expect(await screen.findByText("Toyota Camry")).toBeInTheDocument();
    expect(screen.getByText("Silver")).toBeInTheDocument();
  });

  it("filters models case-insensitively and shows an empty state", async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByText("Toyota Camry");

    const search = screen.getByRole("textbox", { name: /search by model/i });
    await user.type(search, "CIVIC");
    expect(screen.getByText("Honda Civic")).toBeInTheDocument();
    expect(screen.queryByText("Toyota Camry")).not.toBeInTheDocument();

    await user.clear(search);
    await user.type(search, "not-a-model");
    expect(screen.getByText("No cars match your search.")).toBeInTheDocument();
  });

  it("sorts by make and newest year", async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByText("Toyota Camry");
    const select = screen.getByRole("combobox", { name: /sort by/i });

    await user.selectOptions(select, "make");
    expect(screen.getAllByTestId(/car-card-/)[0]).toHaveAttribute("data-testid", "car-card-5");

    await user.selectOptions(select, "year");
    expect(screen.getAllByTestId(/car-card-/)[0]).toHaveAttribute("data-testid", "car-card-3");
  });
});
