import { beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick, watch } from "vue";
import { call } from "frappe-ui";
import { useAccount } from "../../src/components/Account/useAccount";
import type { WhatsAppAccount } from "../../src/components/Account/types";

const API = "whatsapp.whatsapp.doctype.wa_account.wa_account";
const SUBSCRIBED = { subscribed: true, subscribed_apps: [], shared_with: [], action: "none" };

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
    app: "whatsapp",
    ...overrides,
  };
}

type Answer = (args: Record<string, any>) => unknown;

/** A fake site: each method answers from `answers`, and every call is recorded on the mock. */
function site(answers: Record<string, Answer> = {}) {
  const stored = account();
  const defaults: Record<string, Answer> = {
    "frappe.client.get": () => structuredClone(stored),
    "frappe.client.save": ({ doc }) => ({ ...doc, modified: "2026-12-02 10:00:00" }),
    "frappe.client.insert": ({ doc }) => ({ ...doc, name: doc.account_name, modified: "2026-12-02 10:00:00" }),
    [`${API}.get_managed_append_doctypes`]: () => [],
    [`${API}.get_append_field_options`]: () => [],
    [`${API}.check_webhook_subscription`]: () => SUBSCRIBED,
    [`${API}.ensure_webhook_subscription`]: () => ({ ...SUBSCRIBED, action: "subscribed" }),
    [`${API}.unsubscribe_webhook`]: () => ({ ...SUBSCRIBED, subscribed: false }),
  };
  vi.mocked(call).mockImplementation(async (method: string, args: Record<string, any> = {}) =>
    ({ ...defaults, ...answers })[method](JSON.parse(JSON.stringify(args)))
  );
}

/** Lets every pending fake request, and the code waiting on it, finish. */
async function settle() {
  for (let i = 0; i < 20; i++) await Promise.resolve();
  await nextTick();
}

/** Every value `read` takes from now on. */
function record<T>(read: () => T) {
  const seen: T[] = [];
  watch(read, (value) => seen.push(value), { flush: "sync" });
  return seen;
}

async function loaded(name = "Main") {
  const controller = useAccount({ name });
  await settle();
  return controller;
}

beforeEach(() => {
  vi.mocked(call).mockReset();
  site();
});

describe("useAccount: opening", () => {
  it("is not dirty while an account loads", async () => {
    const controller = useAccount({ name: "Main" });

    expect(controller.loading).toBe(true);
    expect(controller.isDirty).toBe(false);

    await settle();
    expect(controller.loading).toBe(false);
    expect(controller.isDirty).toBe(false);
    expect(controller.doc.phone_id).toBe("155500");
  });

  it("starts a new account clean", () => {
    const controller = useAccount();

    expect(controller.isNew).toBe(true);
    expect(controller.loading).toBe(false);
    expect(controller.isDirty).toBe(false);
  });
});

describe("useAccount: saving", () => {
  it("adopts the saved document without loading it again", async () => {
    const controller = await loaded();
    const loading = record(() => controller.loading);
    controller.doc.account_name = "Renamed";
    expect(controller.isDirty).toBe(true);

    const saved = await controller.save();

    expect(saved).toBe("Main");
    expect(loading).toEqual([]);
    expect(controller.doc).toEqual(account({ account_name: "Renamed", modified: "2026-12-02 10:00:00" }));
    expect(controller.isDirty).toBe(false);
    expect(vi.mocked(call).mock.calls.filter(([method]) => method === "frappe.client.get")).toHaveLength(1);
  });

  it("drops the nulls a save answers with, as a load does", async () => {
    site({
      "frappe.client.save": ({ doc }) => ({
        ...doc,
        phone_id: null,
        append_to: "ToDo",
        timestamp_field: null,
      }),
    });
    const controller = await loaded();
    controller.doc.account_name = "Renamed";

    await controller.save();

    expect("phone_id" in controller.doc).toBe(false);
    expect(controller.doc.append_to).toBe("ToDo");
    expect("timestamp_field" in controller.doc).toBe(false);
  });

  it("loads the mapping options of the saved append action doctype", async () => {
    site({
      "frappe.client.save": ({ doc }) => ({ ...doc, append_to: "ToDo" }),
      [`${API}.get_append_field_options`]: ({ target_doctype, slot }) => [{ label: slot, value: `${target_doctype}.${slot}` }],
    });
    const controller = await loaded();
    controller.doc.account_name = "Renamed";

    await controller.save();

    expect(controller.optionsFor("ToDo", "sender_field")).toEqual([{ label: "sender_field", value: "ToDo.sender_field" }]);
  });

  it("creates a new account without a load in between", async () => {
    const controller = useAccount();
    const loading = record(() => controller.loading);
    controller.doc.account_name = "Support";

    const saved = await controller.save();

    expect(saved).toBe("Support");
    expect(loading).toEqual([]);
    expect(controller.isNew).toBe(false);
    expect(controller.isDirty).toBe(false);
    expect(vi.mocked(call).mock.calls.some(([method]) => method === "frappe.client.get")).toBe(false);
  });

  it("keeps the edits and reports the error when the save fails", async () => {
    site({
      "frappe.client.save": () => {
        throw new Error("Phone ID is taken");
      },
    });
    const controller = await loaded();
    controller.doc.phone_id = "999";

    expect(await controller.save()).toBeNull();

    expect(controller.doc.phone_id).toBe("999");
    expect(controller.isDirty).toBe(true);
    expect(controller.error).toBeInstanceOf(Error);
  });
});

describe("useAccount: append action", () => {
  it("keeps the account's own app's managed doctypes choosable", async () => {
    site({
      "frappe.client.get": () => account({ app: "crm" }),
      [`${API}.get_managed_append_doctypes`]: ({ app }) => (app === "crm" ? ["HD Ticket"] : ["CRM Lead", "HD Ticket"]),
    });
    const controller = await loaded();

    expect(controller.managedDoctypes).toEqual(["HD Ticket"]);
  });

  it("clears the mappings and loads the options of a new append-to doctype", async () => {
    site({
      "frappe.client.get": () => account({ append_to: "ToDo", sender_field: "description" }),
      [`${API}.get_append_field_options`]: ({ target_doctype, slot }) => [{ label: slot, value: `${target_doctype}.${slot}` }],
    });
    const controller = await loaded();

    await controller.setAppendTo("Note");

    expect(controller.doc.append_to).toBe("Note");
    expect(controller.doc.sender_field).toBe("");
    expect(controller.optionsFor("Note", "message_field")).toEqual([{ label: "message_field", value: "Note.message_field" }]);
  });
});

describe("useAccount: the Meta subscription", () => {
  it("checks in the background without reporting busy", async () => {
    const controller = await loaded();
    const busy = record(() => controller.webhookBusy);

    await controller.checkWebhook({ silent: true });

    expect(busy).toEqual([]);
    expect(controller.webhook?.subscribed).toBe(true);
  });

  it("is busy while the user's own check runs", async () => {
    const controller = await loaded();
    const busy = record(() => controller.webhookBusy);

    await controller.checkWebhook();

    expect(busy).toEqual([true, false]);
  });

  it("is busy while unsubscribing", async () => {
    const controller = await loaded();
    const busy = record(() => controller.webhookBusy);

    await controller.unsubscribeWebhook();

    expect(busy).toEqual([true, false]);
    expect(controller.webhook?.subscribed).toBe(false);
  });

  it("subscribes after a save that changes the credentials, under the save's own busy state", async () => {
    const controller = await loaded();
    const busy = record(() => controller.webhookBusy);
    controller.doc.app_id = "app_2";

    await controller.save();

    expect(busy).toEqual([]);
    expect(controller.subscribedOnSave?.action).toBe("subscribed");
  });
});
