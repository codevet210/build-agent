import "@testing-library/jest-dom/vitest";
import { server } from "@/mocks/server";
import { resetMockCars } from "@/mocks/handlers";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll } from "vitest";

// This is the ONLY global test setup file; vitest.config.ts points at it.
// Add global test setup here rather than creating a second setup module.

// Start MSW server before all tests
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));

// Reset handlers and mutable mock state between tests
afterEach(() => {
  cleanup();
  server.resetHandlers();
  resetMockCars();
});

// Clean up after all tests
afterAll(() => server.close());
