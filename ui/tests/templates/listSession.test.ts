import { describe, expect, it, vi } from "vitest";
import { TemplateListSession } from "../../src/components/Template/listSession";
import type { TemplateListApi, TemplateListRow } from "../../src/components/Template/types";

function row(name: string, overrides: Partial<TemplateListRow> = {}): TemplateListRow {
  return {
    name,
    template_name: name.toLowerCase(),
    template_label: name,
    template_type: "Marketing",
    language: "en_US",
    status: "Approved",
    whatsapp_account: "Main",
    modified: "2026-12-01 10:00:00",
    ...overrides,
  };
}

function fakeApi(overrides: Partial<TemplateListApi> = {}): TemplateListApi {
  return {
    list: vi.fn(async () => [row("Welcome")]),
    remove: vi.fn(async () => {}),
    accounts: vi.fn(async () => [{ name: "Main" }]),
    sync: vi.fn(async () => ({ total_synced: 1, total_skipped: 2 })),
    ...overrides,
  };
}

describe("TemplateListSession", () => {
  it("loads the rows with the current filters", async () => {
    const api = fakeApi();
    const list = new TemplateListSession(api);

    await list.setFilters([["status", "=", "Approved"]]);

    expect(api.list).toHaveBeenLastCalledWith([["status", "=", "Approved"]], "");
    expect(list.rows.map((r) => r.name)).toEqual(["Welcome"]);
    expect(list.loaded).toBe(true);
  });

  it("lists and syncs only the accounts it is scoped to", async () => {
    const api = fakeApi({ accounts: vi.fn(async () => [{ name: "Main" }, { name: "Support" }]) });
    const list = new TemplateListSession(api);
    list.accounts = ["Main"];

    await list.setFilters([["status", "=", "Approved"]]);
    await list.sync();

    expect(api.list).toHaveBeenLastCalledWith(
      [
        ["status", "=", "Approved"],
        ["whatsapp_account", "in", ["Main"]],
      ],
      ""
    );
    expect(api.sync).toHaveBeenCalledTimes(1);
    expect(api.sync).toHaveBeenCalledWith("Main");
  });

  it("searches on the server, with the filters", async () => {
    const api = fakeApi();
    const list = new TemplateListSession(api);
    await list.setFilters([["status", "=", "Approved"]]);

    await list.setSearch("  order ");

    expect(api.list).toHaveBeenLastCalledWith([["status", "=", "Approved"]], "order");
  });

  it("counts a search as filtering, so it does not change the columns", async () => {
    const api = fakeApi({
      list: vi
        .fn()
        .mockResolvedValueOnce([row("A"), row("B", { whatsapp_account: "Support" })])
        .mockResolvedValueOnce([row("A")]),
    });
    const list = new TemplateListSession(api);

    await list.load();
    await list.setSearch("A");

    expect(list.multipleAccounts).toBe(true);
  });

  it("keeps the rows of the latest filters when an older load answers last", async () => {
    let answerFirst: (rows: TemplateListRow[]) => void = () => {};
    const api = fakeApi({
      list: vi
        .fn()
        .mockImplementationOnce(() => new Promise((resolve) => (answerFirst = resolve)))
        .mockResolvedValueOnce([row("Approved one")]),
    });
    const list = new TemplateListSession(api);

    const first = list.load();
    await list.setFilters([["status", "=", "Approved"]]);
    answerFirst([row("Stale")]);
    await first;

    expect(list.rows.map((r) => r.name)).toEqual(["Approved one"]);
  });

  it("keeps the last rows and records the error when loading fails", async () => {
    const api = fakeApi();
    const list = new TemplateListSession(api);
    await list.load();
    api.list = vi.fn(async () => {
      throw new Error("down");
    });

    await list.load();

    expect(list.rows).toHaveLength(1);
    expect(list.error).toBeInstanceOf(Error);
  });

  it("counts accounts from the unfiltered list, so a filter does not change the columns", async () => {
    const api = fakeApi({
      list: vi
        .fn()
        .mockResolvedValueOnce([row("A"), row("B", { whatsapp_account: "Support" })])
        .mockResolvedValueOnce([row("A")]),
    });
    const list = new TemplateListSession(api);

    await list.load();
    await list.setFilters([["whatsapp_account", "=", "Main"]]);

    expect(list.multipleAccounts).toBe(true);
  });

  it("is loading until the first answer, then shows rows", async () => {
    const list = new TemplateListSession(fakeApi());
    expect(list.state).toBe("loading");

    await list.load();

    expect(list.state).toBe("rows");
  });

  it("is empty when the site has no templates", async () => {
    const list = new TemplateListSession(fakeApi({ list: vi.fn(async () => []) }));

    await list.load();

    expect(list.state).toBe("empty");
  });

  it("tells no matches from empty, for a search and for filters", async () => {
    const list = new TemplateListSession(fakeApi({ list: vi.fn(async () => []) }));

    await list.setSearch("order");
    expect(list.state).toBe("noMatches");

    await list.setSearch("");
    await list.setFilters([["status", "=", "Rejected"]]);
    expect(list.state).toBe("noMatches");
  });

  it("is an error only while there is nothing to show", async () => {
    const api = fakeApi({
      list: vi
        .fn()
        .mockRejectedValueOnce(new Error("timeout"))
        .mockResolvedValueOnce([row("A")])
        .mockRejectedValueOnce(new Error("timeout")),
    });
    const list = new TemplateListSession(api);

    await list.load();
    expect(list.state).toBe("error");

    await list.load();
    await list.load();
    expect(list.state).toBe("rows");
  });

  it("syncs every active account and totals what each brought in", async () => {
    const api = fakeApi({ accounts: vi.fn(async () => [{ name: "Main" }, { name: "Support" }]) });
    const list = new TemplateListSession(api);

    const result = await list.sync();

    expect(api.sync).toHaveBeenCalledWith("Main");
    expect(api.sync).toHaveBeenCalledWith("Support");
    expect(result).toEqual({ accounts: 2, created: 2, updated: 4 });
    expect(api.list).toHaveBeenCalled();
  });

  it("reports no accounts rather than syncing nothing silently", async () => {
    const api = fakeApi({ accounts: vi.fn(async () => []) });
    const list = new TemplateListSession(api);

    const result = await list.sync();

    expect(result).toEqual({ accounts: 0, created: 0, updated: 0 });
    expect(api.sync).not.toHaveBeenCalled();
    expect(api.list).not.toHaveBeenCalled();
  });

  it("throws a failed sync and clears the syncing flag", async () => {
    const api = fakeApi({
      sync: vi.fn(async () => {
        throw new Error("Code 190");
      }),
    });
    const list = new TemplateListSession(api);

    await expect(list.sync()).rejects.toThrow("Code 190");
    expect(list.syncing).toBe(false);
  });

  it("reloads after deleting a template", async () => {
    const api = fakeApi();
    const list = new TemplateListSession(api);

    await list.remove("Welcome");

    expect(api.remove).toHaveBeenCalledWith("Welcome");
    expect(api.list).toHaveBeenCalled();
  });
});
