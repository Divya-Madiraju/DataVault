import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "@/app/App";

describe("App bootstrap", () => {
  it("renders DataVault heading", () => {
    render(<App />);
    expect(screen.getByRole("heading", { name: "DataVault" })).toBeInTheDocument();
  });
});
