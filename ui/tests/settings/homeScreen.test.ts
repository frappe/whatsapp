import { describe, expect, it } from "vitest";
import { homeScreen } from "../../src/components/Settings/homeScreen";

describe("homeScreen", () => {
  it("waits until the permissions have answered", () => {
    expect(homeScreen({ permissionsKnown: false, accounts: "rows" })).toBe("loading");
    expect(homeScreen({ permissionsKnown: false, accounts: "empty" })).toBe("loading");
  });

  it("waits until the accounts have answered", () => {
    expect(homeScreen({ permissionsKnown: true, accounts: "loading" })).toBe("loading");
  });

  it("shows the setup screen to a site with no account", () => {
    expect(homeScreen({ permissionsKnown: true, accounts: "empty" })).toBe("setup");
  });

  it("shows the tabs to a site with accounts", () => {
    expect(homeScreen({ permissionsKnown: true, accounts: "rows" })).toBe("tabs");
  });

  it("shows the tabs when the accounts fail to load, where the Accounts tab offers Retry", () => {
    expect(homeScreen({ permissionsKnown: true, accounts: "error" })).toBe("tabs");
  });

  it("keeps the tabs while that Retry loads", () => {
    expect(homeScreen({ permissionsKnown: true, accounts: "loading" }, "tabs")).toBe("tabs");
  });

  it("goes from the tabs to the setup screen when the last account is deleted", () => {
    expect(homeScreen({ permissionsKnown: true, accounts: "empty" }, "tabs")).toBe("setup");
  });

  it("goes from the setup screen to the tabs when the first account is created", () => {
    expect(homeScreen({ permissionsKnown: true, accounts: "rows" }, "setup")).toBe("tabs");
  });
});
