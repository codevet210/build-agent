import { ApolloClient, ApolloProvider, HttpLink, InMemoryCache } from "@apollo/client";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect } from "vitest";
import AddCarForm from "@/components/AddCarForm";

function renderForm() {
  const client = new ApolloClient({ link: new HttpLink({ uri: "/graphql" }), cache: new InMemoryCache() });
  return render(<ApolloProvider client={client}><AddCarForm /></ApolloProvider>);
}

describe("AddCarForm", () => {
  it("validates required fields", async () => {
    const user = userEvent.setup();
    renderForm();
    await user.click(screen.getByRole("button", { name: "Add Car" }));
    expect(screen.getAllByText("This field is required.")).toHaveLength(4);
  });

  it("adds a car, resets the form, and confirms success", async () => {
    const user = userEvent.setup();
    renderForm();
    await user.type(screen.getByLabelText(/^make/i), "Mazda");
    await user.type(screen.getByLabelText(/^model/i), "3");
    await user.type(screen.getByLabelText(/^year/i), "2022");
    await user.type(screen.getByLabelText(/^color/i), "Green");
    await user.click(screen.getByRole("button", { name: "Add Car" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Car added successfully");
    await waitFor(() => expect(screen.getByLabelText(/^make/i)).toHaveValue(""));
    expect(screen.getByLabelText(/^model/i)).toHaveValue("");
  });
});
