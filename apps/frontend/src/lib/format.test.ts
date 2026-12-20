import { describe, expect, it } from "vitest";
import { formatAge, formatBytes } from "./format";

describe("format helpers", () => {
  it("formats byte values", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1024)).toBe("1.0 KB");
    expect(formatBytes(null)).toBe("—");
  });
  it("formats elapsed time", () => {
    expect(formatAge(12)).toBe("12s ago");
    expect(formatAge(120)).toBe("2m ago");
    expect(formatAge(undefined)).toBe("Never");
  });
});
