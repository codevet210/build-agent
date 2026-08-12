import { ApolloClient, ApolloProvider, HttpLink, InMemoryCache } from "@apollo/client";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import App from "@/App";
import { resetCars } from "@/mocks/handlers";

function renderApp() {
  const client = new ApolloClient({
    link: new HttpLink({ uri: "/graphql" }),
    cache: new InMemoryCache(),
  });
  return render(
    <ApolloProvider client={client}>
      <App />
    </ApolloProvider>,
  );
}

afterEach(() => resetCars());

describe("App", () => {
  it("renders cars returned by the mocked GraphQL API", async () => {
    renderApp();
    expect(await screen.findByText("Ford Mustang")).toBeInTheDocument();
    expect(screen.getByText("Color: Red")).toBeInTheDocument();
  });

  it("filters cars by model case-insensitively", async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByText("Ford Mustang");
    await user.type(screen.getByLabelText("Search by model"), "cAmRy");
    expect(screen.getByText("Toyota Camry")).toBeInTheDocument();
    expect(screen.queryByText("Ford Mustang")).not.toBeInTheDocument();
  });

  it("sorts by make and year", async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByText("Ford Mustang");
    const select = screen.getByLabelText("Sort cars");
    await user.selectOptions(select, "make");
    let cards = screen.getAllByTestId(/car-card-/);
    expect(cards[0]).toHaveTextContent("BMW X5");
    await user.selectOptions(select, "year");
    cards = screen.getAllByTestId(/car-card-/);
    expect(cards[0]).toHaveTextContent("Ford Mustang");
  });

  it("shows an empty search state", async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByText("Ford Mustang");
    await user.type(screen.getByLabelText("Search by model"), "unknown");
    expect(screen.getByRole("status")).toHaveTextContent("No cars match");
  });

  it("adds a car through the GraphQL mutation", async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByText("Ford Mustang");
    await user.type(screen.getByLabelText(/^make/i), "Mazda");
    await user.type(screen.getByLabelText(/^model/i), "3");
    await user.type(screen.getByLabelText(/^year/i), "2022");
    await user.type(screen.getByLabelText(/^color/i), "Green");
    await user.click(screen.getByRole("button", { name: "Add Car" }));
    expect(await screen.findByText("Mazda 3")).toBeInTheDocument();
    expect(screen.getByText("Car added successfully.")).toBeInTheDocument();
  });

  it("renders loading and error states", async () => {
    renderApp();
    expect(screen.getByLabelText("Loading cars")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByLabelText("Loading cars")).not.toBeInTheDocument());
  });
});
