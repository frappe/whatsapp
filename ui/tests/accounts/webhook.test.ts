import { describe, expect, it } from "vitest";
import { accountMenu, credentialsChanged } from "../../src/components/Account/webhook";
import type { WhatsAppAccount } from "../../src/components/Account/types";

function account(overrides: Partial<WhatsAppAccount> = {}): WhatsAppAccount {
  return {
    doctype: "WA Account",
    name: "Main",
    account_name: "Main",
    business_id: "waba_1",
    app_id: "app_1",
    access_token: "**********",
    phone_id: "155500",
    status: "Active",
    disabled: 0,
    auto_read_receipts: 0,
    append_actions: [],
    ...overrides,
  };
}

describe("credentialsChanged", () => {
  it("is true for a new account", () => {
    expect(credentialsChanged(null, account())).toBe(true);
  });

  it("is false for a save that touched nothing Meta uses", () => {
    expect(credentialsChanged(account(), account({ account_name: "Renamed", auto_read_receipts: 1 }))).toBe(false);
  });

  it.each(["business_id", "app_id"] as const)("is true when %s changes", (field) => {
    expect(credentialsChanged(account(), account({ [field]: "changed" }))).toBe(true);
  });

  it("is true when a new token replaces the masked one", () => {
    expect(credentialsChanged(account(), account({ access_token: "EAAG-new-token" }))).toBe(true);
  });
});

describe("accountMenu", () => {
  const subscribed = { subscribed: true, subscribed_apps: [], shared_with: [] };

  it("offers Disable and no Meta actions until the account has a Business ID", () => {
    expect(accountMenu(account({ business_id: "" }), null)).toEqual(["disable"]);
  });

  it("offers Enable on a disabled account", () => {
    expect(accountMenu(account({ disabled: 1 }), null)).toEqual(["enable", "check"]);
  });

  it("hides Unsubscribe until Meta confirms the app is subscribed", () => {
    expect(accountMenu(account(), null)).toEqual(["disable", "check"]);
    expect(accountMenu(account(), { ...subscribed, subscribed: false })).toEqual(["disable", "check"]);
  });

  it("offers Unsubscribe once subscribed", () => {
    expect(accountMenu(account(), subscribed)).toEqual(["disable", "check", "unsubscribe"]);
  });
});
