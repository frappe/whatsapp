import { afterEach, describe, expect, it, vi } from "vitest";
import { getTimeFormat } from "../../src/utils/time";

describe("getTimeFormat", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("keeps 12-hour time when the host sets no format", () => {
    expect(getTimeFormat()).toBe("hh:mm a");
  });

  it("follows a 24-hour site and drops the seconds", () => {
    vi.stubGlobal("window", { sysdefaults: { time_format: "HH:mm:ss" } });
    expect(getTimeFormat()).toBe("HH:mm");
  });

  it("reads desk's boot when the host has no sysdefaults of its own", () => {
    vi.stubGlobal("window", { frappe: { boot: { sysdefaults: { time_format: "HH:mm" } } } });
    expect(getTimeFormat()).toBe("HH:mm");
  });
});
