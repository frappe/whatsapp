import { beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick, watch } from "vue";
import { call } from "frappe-ui";
import { useTemplate } from "../../src/components/Template/useTemplate";
import type { WhatsAppTemplateDoc } from "../../src/components/Template/types";

function template(overrides: Partial<WhatsAppTemplateDoc> = {}): WhatsAppTemplateDoc {
  return {
    doctype: "WA Template",
    name: "a1b2c3",
    template_name: "order_update",
    template_label: "Order update",
    template_type: "Utility",
    language: "en_US",
    header_type: "Text",
    header_text: "Your order",
    message: "Hi {{first_name}}, your order is on its way.",
    status: "Approved",
    whatsapp_account: "Main",
    whatsapp_template_id: "8812",
    template_variables: [{ variable_name: "first_name", variable_example: "Asha", variable_field: "" }],
    buttons: [],
    ...overrides,
  };
}

type Answer = (args: Record<string, any>) => unknown;

function site(answers: Record<string, Answer> = {}) {
  const defaults: Record<string, Answer> = {
    "frappe.client.get": () => template(),
    "frappe.client.save": ({ doc }) => ({ ...doc, modified: "2026-12-02 10:00:00" }),
    "frappe.client.insert": ({ doc }) => ({ ...doc, name: "n3w", whatsapp_template_id: "9001" }),
  };
  vi.mocked(call).mockImplementation(async (method: string, args: Record<string, any> = {}) =>
    ({ ...defaults, ...answers })[method]?.(JSON.parse(JSON.stringify(args))) ?? []
  );
}

async function settle() {
  for (let i = 0; i < 20; i++) await Promise.resolve();
  await nextTick();
}

function record<T>(read: () => T) {
  const seen: T[] = [];
  watch(read, (value) => seen.push(value), { flush: "sync" });
  return seen;
}

async function loaded() {
  const controller = useTemplate({ name: "a1b2c3" });
  await settle();
  return controller;
}

beforeEach(() => {
  vi.mocked(call).mockReset();
  site();
});

describe("useTemplate: opening", () => {
  it("is not dirty and names no status while a template loads", async () => {
    const controller = useTemplate({ name: "a1b2c3" });

    expect(controller.loading).toBe(true);
    expect(controller.isDirty).toBe(false);
    expect(controller.indicator).toBeNull();

    await settle();
    expect(controller.isDirty).toBe(false);
    expect(controller.indicator).toEqual({ label: "Approved", theme: "green" });
  });

  it("marks a new template Not Saved without calling it dirty", () => {
    const controller = useTemplate();

    expect(controller.isDirty).toBe(false);
    expect(controller.indicator?.label).toBe("Not Saved");
  });
});

describe("useTemplate: saving", () => {
  it("adopts the saved document without loading it again", async () => {
    const controller = await loaded();
    const loading = record(() => controller.loading);
    controller.doc.footer = "Reply STOP to opt out";
    expect(controller.isDirty).toBe(true);

    const saved = await controller.save();

    expect(saved).toBe("a1b2c3");
    expect(loading).toEqual([]);
    expect(controller.doc).toEqual(template({ footer: "Reply STOP to opt out", modified: "2026-12-02 10:00:00" }));
    expect(controller.isDirty).toBe(false);
    expect(vi.mocked(call).mock.calls.filter(([method]) => method === "frappe.client.get")).toHaveLength(1);
  });

  it("drops the nulls a save answers with, as a load does", async () => {
    site({ "frappe.client.save": ({ doc }) => ({ ...doc, footer: null }) });
    const controller = await loaded();
    controller.doc.template_label = "Order shipped";

    await controller.save();

    expect("footer" in controller.doc).toBe(false);
    expect(controller.isDirty).toBe(false);
  });

  it("creates a new template without a load in between", async () => {
    const controller = useTemplate();
    const loading = record(() => controller.loading);
    controller.doc.template_name = "welcome";
    controller.doc.message = "Welcome to Riverside Events";

    const saved = await controller.save();

    expect(saved).toBe("n3w");
    expect(loading).toEqual([]);
    expect(controller.isNew).toBe(false);
    expect(controller.isDirty).toBe(false);
    expect(controller.doc.whatsapp_template_id).toBe("9001");
  });
});
