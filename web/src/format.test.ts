import { describe, expect, it } from "vitest";
import { formatBytes, formatDuration } from "./format";

describe("format", () => {
  it("formats sizes", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1536)).toBe("1,5 KB");
    expect(formatBytes(3 * 1024 ** 3)).toBe("3 GB");
  });
  it("formats durations", () => {
    expect(formatDuration(null)).toBe("");
    expect(formatDuration(5)).toBe("0:05");
    expect(formatDuration(65.4)).toBe("1:05");
    expect(formatDuration(3725)).toBe("1:02:05");
  });
});
