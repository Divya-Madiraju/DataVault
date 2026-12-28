import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import * as authMod from "@/features/auth/AuthContext";
import { DatasetDetailPage } from "@/features/datasets/DatasetDetailPage";

const mockAuth = {
  user: null,
  permissions: ["dataset:upload", "dataset:share"],
  loading: false,
  hasPermission: (perm: string) => perm === "dataset:upload" || perm === "dataset:share",
  refreshUser: vi.fn(),
  logout: vi.fn(),
};

describe("DatasetDetailPage New Version Upload", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("opens upload version modal, rejects unsupported files, and submits multipart upload", async () => {
    vi.spyOn(authMod, "useAuth").mockReturnValue(mockAuth as never);
    const fetchMock = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      if (url.endsWith("/datasets/d1") && (!init || !init.method)) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            id: "d1",
            name: "Customer Churn",
            description: "Synthetic churn records",
            file_format: "csv",
            current_version: 1,
            row_count: 100,
            file_size_bytes: 2048,
            quality_score: 96.5,
            validation_status: "passed",
            is_synthetic: true,
            classification: "internal",
            updated_at: "2026-01-01T00:00:00Z",
          }),
        });
      }
      if (url.includes("/preview")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ columns: ["id"], rows: [{ id: 1 }], total_rows: 1, returned_rows: 1 }),
        });
      }
      if (url.endsWith("/datasets/d1/upload") && init?.method === "POST") {
        return Promise.resolve({
          ok: true,
          status: 201,
          json: async () => ({ id: "v2", version_number: 2 }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, json: async () => ({}) });
    });
    vi.stubGlobal("fetch", fetchMock);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter initialEntries={["/datasets/d1"]}>
            <Routes>
              <Route path="/datasets/:id" element={<DatasetDetailPage />} />
            </Routes>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );

    const btn = await screen.findByRole("button", { name: /New Version/i });
    fireEvent.click(btn);
    expect(screen.getByRole("dialog")).toHaveTextContent("Upload New Dataset Version");

    const fileInput = screen.getByLabelText("New version file") as HTMLInputElement;
    fireEvent.change(fileInput, {
      target: { files: [new File(["bad"], "malware.exe", { type: "application/octet-stream" })] },
    });
    expect(screen.getByText(/Unsupported file extension/i)).toBeInTheDocument();

    fireEvent.change(fileInput, {
      target: { files: [new File(["id\n2\n"], "churn_v2.csv", { type: "text/csv" })] },
    });
    fireEvent.change(screen.getByLabelText("Change summary"), {
      target: { value: "Added Q4 updates" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Upload Version" }));

    await waitFor(() => {
      const uploadCalls = fetchMock.mock.calls.filter(([u]) => String(u).endsWith("/datasets/d1/upload"));
      expect(uploadCalls.length).toBe(1);
      const body = uploadCalls[0][1]?.body as FormData;
      expect(body.get("change_summary")).toBe("Added Q4 updates");
      expect((body.get("file") as File).name).toBe("churn_v2.csv");
    });
    expect(await screen.findByText("Uploaded new dataset version.")).toBeInTheDocument();
  });
});
