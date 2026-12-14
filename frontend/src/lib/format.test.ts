import { describe, expect, it } from "vitest";
import { capitalize, formatHours, formatRelative, pct, statusLabel } from "./format";

describe("format helpers", () => {
  it("formats durations and keeps null explicit", () => {
    expect(formatHours(null)).toBe("No data");
    expect(formatHours(0.25)).toBe("15 min");
    expect(formatHours(2)).toBe("2.0 h");
    expect(formatHours(72)).toBe("3.0 days");
  });
  it("formats percentages, labels and relative times", () => {
    expect(pct(0.4231)).toBe("42%");
    expect(capitalize("medium")).toBe("Medium");
    expect(capitalize("")).toBe("");
    expect(statusLabel("in_progress")).toBe("In progress");
    const now = Date.parse("2026-12-14T12:00:00Z");
    expect(formatRelative("2026-12-14T11:59:30Z", now)).toBe("just now");
    expect(formatRelative("2026-12-14T11:00:00Z", now)).toBe("1 h ago");
  });
});
