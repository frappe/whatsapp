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
    enable: vi.fn(async () => {}),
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

  it("names what the list should draw", async () => {
    const list = new AccountListSession(fakeApi());
    expect(list.state).toBe("loading");

    await list.load();
    expect(list.state).toBe("rows");

    const empty = new AccountListSession(fakeApi({ list: vi.fn(async () => []) }));
    await empty.load();
    expect(empty.state).toBe("empty");
  });

  it("reports a failed first load, and keeps the rows when a later load fails", async () => {
    const failing = new AccountListSession(fakeApi({ list: vi.fn().mockRejectedValue(new Error("offline")) }));
    await failing.load();
    expect(failing.state).toBe("error");

    const list = new AccountListSession(
      fakeApi({ list: vi.fn().mockResolvedValueOnce([row("Main")]).mockRejectedValueOnce(new Error("offline")) })
    );
    await list.load();
    await list.load();
    expect(list.state).toBe("rows");
  });

  describe("the Enabled switch", () => {
    function deferred() {
      let finish!: () => void;
      let fail!: (e: unknown) => void;
      const promise = new Promise<void>((resolve, reject) => {
        finish = resolve;
        fail = reject;
      });
      return { promise, finish, fail };
    }

    const disabled = (list: AccountListSession, name: string) => list.rows.find((r) => r.name === name)!.disabled;

    it("enables a disabled account at once and shows it busy until the server answers", async () => {
      const save = deferred();
      const api = fakeApi({
        list: vi.fn(async () => [row("Main"), row("Support", { disabled: 1 })]),
        enable: vi.fn(() => save.promise),
      });
      const list = new AccountListSession(api);
      await list.load();

      const done = list.setEnabled("Support", true);

      expect(disabled(list, "Support")).toBe(0);
      expect(list.isToggling("Support")).toBe(true);
      expect(list.isToggling("Main")).toBe(false);

      save.finish();
      await done;
      expect(api.enable).toHaveBeenCalledWith("Support");
      expect(list.isToggling("Support")).toBe(false);
      expect(disabled(list, "Support")).toBe(0);
      expect(api.list).toHaveBeenCalledTimes(1);
    });

    it("disables an enabled account", async () => {
      const api = fakeApi();
      const list = new AccountListSession(api);
      await list.load();

      await list.setEnabled("Support", false);

      expect(api.disable).toHaveBeenCalledWith("Support");
      expect(disabled(list, "Support")).toBe(1);
    });

    it("puts the switch back and throws when the save fails", async () => {
      const api = fakeApi({
        disable: vi.fn(async () => {
          throw new Error("Not permitted");
        }),
      });
      const list = new AccountListSession(api);
      await list.load();

      await expect(list.setEnabled("Support", false)).rejects.toThrow("Not permitted");

      expect(disabled(list, "Support")).toBe(0);
      expect(list.isToggling("Support")).toBe(false);
    });

    it("ignores a second toggle while the first is saving", async () => {
      const save = deferred();
      const api = fakeApi({ disable: vi.fn(() => save.promise) });
      const list = new AccountListSession(api);
      await list.load();

      const first = list.setEnabled("Support", false);
      await list.setEnabled("Support", true);

      expect(api.enable).not.toHaveBeenCalled();
      save.finish();
      await first;
      expect(disabled(list, "Support")).toBe(1);
    });
  });

  it("does not call a list empty when its reload failed", async () => {
    const answers = [async () => [] as AccountListRow[], async () => Promise.reject(new Error("offline"))];
    const api = fakeApi({ list: vi.fn(() => answers.shift()!()) });
    const list = new AccountListSession(api);
    await list.load();
    expect(list.state).toBe("empty");

    await list.load();

    expect(list.state).toBe("error");
  });
});
