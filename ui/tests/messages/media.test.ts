import { describe, expect, it } from "vitest";

import { hasFile } from "../../src/utils/media";

describe("hasFile", () => {
  it("is true for a stored file or an outside link", () => {
    expect(hasFile({ media_url: "/private/files/photo.jpg" })).toBe(true);
    expect(hasFile({ media_url: "https://example.com/photo.jpg" })).toBe(true);
  });

  it("is false before the server has the file", () => {
    expect(hasFile({})).toBe(false);
    expect(hasFile({ media_url: "quote.pdf" })).toBe(false);
  });
});
