import { describe, expect, it, vi } from "vitest";
import { AccountListSession } from "../../src/components/Account/listSession";
import type { AccountListApi, AccountListRow } from "../../src/components/Account/types";

function row(name: string, overrides: Partial<AccountListRow> = {}): AccountListRow {
  return { name, account_name: name, phone_id: "1555", disabled: 0, ...overrides };
}

function fakeApi(overrides: Partial<AccountListApi> = {}): AccountListApi {
  return {
    list: vi.fn(async () => [row("Main"), row("Support")]),
    defaultAccount: vi.fn(async () => "Main"),
    setDefault: vi.fn(async () => {}),
    usage: vi.fn(async () => ({ "WA Message": 0, "WA Template": 0 })),
    remove: vi.fn(async () => {}),
    disable: vi.fn(async () => {}),
    ...overrides,
  };
}

describe("AccountListSession", () => {
  it("loads the accounts and which one is the default", async () => {
    const list = new AccountListSession(fakeApi());

    await list.load();

    expect(list.rows.map((r) => r.name)).toEqual(["Main", "Support"]);
    expect(list.defaultAccount).toBe("Main");
  });

  it("refuses to delete the default while other accounts remain", async () => {
    const list = new AccountListSession(fakeApi());
    await list.load();

    expect(list.deleteBlocked("Main")).toBe(true);
    expect(list.deleteBlocked("Support")).toBe(false);
  });

  it("lets the only account be deleted even though it is the default", async () => {
    const list = new AccountListSession(fakeApi({ list: vi.fn(async () => [row("Main")]) }));
    await list.load();

    expect(list.deleteBlocked("Main")).toBe(false);
  });

  it("returns what still links to an account instead of deleting it", async () => {
    const api = fakeApi({ usage: vi.fn(async () => ({ "WA Message": 12, "WA Template": 0 })) });
    const list = new AccountListSession(api);
    await list.load();

    const linked = await list.remove("Support");

    expect(linked).toEqual([{ doctype: "WA Message", count: 12 }]);
    expect(api.remove).not.toHaveBeenCalled();
  });

  it("deletes an account nothing links to and reloads", async () => {
    const api = fakeApi();
    const list = new AccountListSession(api);
    await list.load();

    const linked = await list.remove("Support");

    expect(linked).toEqual([]);
    expect(api.remove).toHaveBeenCalledWith("Support");
    expect(api.list).toHaveBeenCalledTimes(2);
  });

  it("disables an account and reloads", async () => {
    const api = fakeApi();
    const list = new AccountListSession(api);

    await list.disable("Support");

    expect(api.disable).toHaveBeenCalledWith("Support");
    expect(api.list).toHaveBeenCalled();
  });

  it("records the new default", async () => {
    const api = fakeApi();
    const list = new AccountListSession(api);
    await list.load();

    await list.setDefault("Support");

    expect(api.setDefault).toHaveBeenCalledWith("Support");
    expect(list.defaultAccount).toBe("Support");
  });
});
