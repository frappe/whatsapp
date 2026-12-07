import { beforeEach, describe, expect, it, vi } from "vitest";
import { effectScope, nextTick, ref } from "vue";
import { call } from "frappe-ui";
import { useTemplates } from "../../src/components/Messages/useTemplates";

const TEMPLATE_API = "whatsapp.whatsapp.doctype.wa_template.wa_template";
const MESSAGES_API = "whatsapp.whatsapp.api.messages";

async function settle() {
  for (let i = 0; i < 20; i++) await Promise.resolve();
  await nextTick();
}

function calls(method: string) {
  return vi.mocked(call).mock.calls.filter(([name]) => name === method);
}

beforeEach(() => {
  vi.mocked(call).mockReset();
  vi.mocked(call).mockImplementation(async (method: string) =>
    method === `${MESSAGES_API}.send_template` ? "MSG-1" : []
  );
});

describe("useTemplates: the sending number", () => {
  it("lists only the templates of the account it is given, and reloads when it changes", async () => {
    const account = ref("Sales India");
    effectScope().run(() =>
      useTemplates({ referenceDoctype: "CRM Lead", referenceDocname: "LEAD-1", to: "+91", account })
    );
    await settle();

    account.value = "Sales US";
    await settle();

    const lists = calls(`${TEMPLATE_API}.get_sendable_templates`);
    expect(lists.map(([, args]) => args.account)).toEqual(["Sales India", "Sales US"]);
  });

  it("sends from the account it is given", async () => {
    const templates = effectScope().run(() =>
      useTemplates({
        referenceDoctype: "CRM Lead",
        referenceDocname: "LEAD-1",
        to: "+91",
        account: "Sales US",
      })
    )!;
    await settle();

    await templates.sendTemplate("welcome");

    expect(calls(`${MESSAGES_API}.send_template`)[0][1]).toMatchObject({
      template: "welcome",
      account: "Sales US",
    });
  });
});
