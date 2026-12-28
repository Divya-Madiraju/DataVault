import { describe, expect, it } from "vitest";
import { cn, formatBytes, formatDate } from "@/utils/format";

describe("format utilities", () => {
  it("formats byte sizes cleanly including zero, non-finite, and multi-terabyte edge cases", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(-512)).toBe("0 B");
    expect(formatBytes(Number.NaN)).toBe("0 B");
    expect(formatBytes(Number.POSITIVE_INFINITY)).toBe("0 B");
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1024)).toBe("1.0 KB");
    expect(formatBytes(1536)).toBe("1.5 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
    expect(formatBytes(2 * 1024 ** 4)).toBe("2.0 TB");
    expect(formatBytes(2 * 1024 ** 5)).toBe("2048.0 TB");
  });

  it("handles valid, nullish, and malformed date strings", () => {
    expect(formatDate(null)).toBe("—");
    expect(formatDate(undefined)).toBe("—");
    expect(formatDate("")).toBe("—");
    expect(formatDate("not-a-date")).toBe("not-a-date");
    const formatted = formatDate("2026-06-15T12:00:00Z");
    expect(formatted).toMatch(/2026/);
    expect(formatted).toMatch(/15/);
  });

  it("merges conditional Tailwind classes with twMerge precedence", () => {
    const showDanger = false;
    expect(cn("px-2 py-1 text-xs", showDanger && "text-destructive", "px-4")).toBe("py-1 text-xs px-4");
  });
});
