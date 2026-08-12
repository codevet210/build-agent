import "@testing-library/jest-dom/vitest";
import { server } from "@/mocks/server";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll } from "vitest";

// This is the ONLY global test setup file; vitest.config.ts points at it.
// Add global test setup here rather than creating a second setup module.

// Start MSW server before all tests
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));

// Reset handlers between tests
afterEach(() => {
  cleanup();
  server.resetHandlers();
});

// Clean up after all tests
afterAll(() => server.close());
