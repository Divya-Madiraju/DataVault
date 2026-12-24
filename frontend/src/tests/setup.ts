import "@testing-library/jest-dom/vitest";

class ResizeObserverStub {
  observe() {
    // no-op in jsdom
  }
  unobserve() {
    // no-op in jsdom
  }
  disconnect() {
    // no-op in jsdom
  }
}

if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = ResizeObserverStub;
}
