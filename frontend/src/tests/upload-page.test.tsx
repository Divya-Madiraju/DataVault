import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import { UploadPage } from "@/features/datasets/UploadPage";

describe("UploadPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("rejects unsupported extension and prefills dataset name for valid CSV", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <MemoryRouter>
            <UploadPage />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );

    const fileInput = screen.getByLabelText("Dataset file input");
    const badFile = new File(["binary"], "malware.exe", { type: "application/octet-stream" });
    fireEvent.change(fileInput, { target: { files: [badFile] } });
    expect(await screen.findByText(/Unsupported file extension '\.exe'/)).toBeInTheDocument();

    const csvFile = new File(["id,val\n1,20\n"], "sales_q1.csv", { type: "text/csv" });
    fireEvent.change(fileInput, { target: { files: [csvFile] } });
    expect(screen.getByLabelText("Dataset name")).toHaveValue("sales_q1");
  });

  it("uploads dataset metadata followed by multipart file payload", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.endsWith("/datasets")) {
        return { ok: true, status: 201, json: async () => ({ id: "ds-1", name: "Orders" }) };
      }
      return { ok: true, status: 201, json: async () => ({ id: "ver-1" }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <MemoryRouter>
            <UploadPage />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );

    const fileInput = screen.getByLabelText("Dataset file input");
    fireEvent.change(fileInput, {
      target: { files: [new File(["a,b\n1,2\n"], "orders.csv", { type: "text/csv" })] },
    });
    fireEvent.click(screen.getByRole("button", { name: "Upload dataset" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Uploaded 'Orders' successfully.");
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/datasets/ds-1/upload"),
      expect.objectContaining({ method: "POST" }),
    );
  });
});
