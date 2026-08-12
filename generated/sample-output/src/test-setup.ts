import "@testing-library/jest-dom/vitest";
import { server } from "@/mocks/server";
import { resetMockCars } from "@/mocks/handlers";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll } from "vitest";

function stripAbortSignal(fetchImpl: typeof globalThis.fetch): typeof globalThis.fetch {
  return ((input: RequestInfo | URL, init?: RequestInit) => {
    if (!init?.signal) return fetchImpl(input, init);
    const sanitized: RequestInit = { ...init };
    delete sanitized.signal;
    return fetchImpl(input, sanitized);
  }) as typeof globalThis.fetch;
}

beforeAll(() => {
  server.listen({ onUnhandledRequest: "error" });
  globalThis.fetch = stripAbortSignal(globalThis.fetch);
});

afterEach(() => {
  cleanup();
  server.resetHandlers();
  resetMockCars();
});

afterAll(() => server.close());
