import "@testing-library/jest-dom/vitest";
import { server } from "@/mocks/server";
import { resetCars } from "@/mocks/handlers";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll } from "vitest";

// This is the ONLY global test setup file; vitest.config.ts points at it.

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));

afterEach(() => {
  cleanup();
  server.resetHandlers();
  resetCars();
});

afterAll(() => server.close());
