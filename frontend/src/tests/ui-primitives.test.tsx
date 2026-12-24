import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ConfirmDialog } from "@/components/Modal";
import { Pagination } from "@/components/Pagination";
import { Tabs } from "@/components/Tabs";
import { ToastProvider } from "@/components/ToastProvider";
import { useToast } from "@/components/toastContext";

function ToastTrigger() {
  const { notify } = useToast();
  return <button onClick={() => notify("Dataset saved", "success")}>Trigger</button>;
}

describe("Shared UI primitives", () => {
  it("opens ConfirmDialog and fires confirm/cancel callbacks", () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(
      <ConfirmDialog
        open
        title="Delete dataset?"
        description="Moves dataset to trash."
        confirmLabel="Delete"
        destructive
        onConfirm={onConfirm}
        onCancel={onCancel}
      />,
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it("switches active tab and exposes aria-selected", () => {
    const onChange = vi.fn();
    render(
      <Tabs
        items={[
          { id: "overview", label: "Overview" },
          { id: "schema", label: "Schema", badge: 4 },
        ]}
        active="overview"
        onChange={onChange}
      />,
    );
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("tab", { name: /Schema/ }));
    expect(onChange).toHaveBeenCalledWith("schema");
  });

  it("paginates and disables Prev on first page", () => {
    const onPageChange = vi.fn();
    render(<Pagination page={1} pageSize={10} total={35} onPageChange={onPageChange} />);
    expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(onPageChange).toHaveBeenCalledWith(2);
  });

  it("renders toast notifications via ToastProvider", () => {
    render(
      <ToastProvider>
        <ToastTrigger />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Trigger" }));
    expect(screen.getByRole("status")).toHaveTextContent("Dataset saved");
  });

  it("catches render errors inside ErrorBoundary", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const Boom = () => {
      throw new Error("Simulated failure");
    };
    render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>,
    );
    expect(screen.getByText("Something went wrong")).toBeInTheDocument();
    expect(screen.getByText("Simulated failure")).toBeInTheDocument();
    spy.mockRestore();
  });
});
