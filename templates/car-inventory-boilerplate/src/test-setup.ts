import "@testing-library/jest-dom/vitest";
import { server } from "@/mocks/server";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll } from "vitest";

// This is the ONLY global test setup file; vitest.config.ts points at it.
// Add global test setup here rather than creating a second setup module.

// Apollo's HttpLink attaches an AbortSignal so it can cancel in-flight requests.
// Under jsdom that signal comes from a different realm than the one Node's
// undici validates against, and on Node >= 24 building the Request throws:
//   RequestInit: Expected signal ("AbortSignal {}") to be an instance of AbortSignal
// which fails every Apollo-through-MSW request before MSW ever sees it.
//
// Strip the signal for tests. The wrapper must go around the fetch installed by
// server.listen(), because the rejection happens inside MSW's interceptor as it
// rebuilds the Request. Request cancellation is not something these tests
// exercise, and the browser build is untouched by this.
function stripAbortSignal(fetchImpl: typeof globalThis.fetch): typeof globalThis.fetch {
  return ((input: RequestInfo | URL, init?: RequestInit) => {
    if (!init?.signal) return fetchImpl(input, init);
    const sanitized: RequestInit = { ...init };
    delete sanitized.signal;
    return fetchImpl(input, sanitized);
  }) as typeof globalThis.fetch;
}

// Start MSW server before all tests
beforeAll(() => {
  server.listen({ onUnhandledRequest: "error" });
  globalThis.fetch = stripAbortSignal(globalThis.fetch);
});

// Reset handlers between tests
afterEach(() => {
  cleanup();
  server.resetHandlers();
});

// Clean up after all tests
afterAll(() => server.close());
