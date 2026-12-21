import { beforeEach, describe, expect, it, vi } from "vitest";
import { effectScope, nextTick, ref } from "vue";
import { call } from "frappe-ui";
import { useMessages } from "../../src/components/Messages/useMessages";
import type { UseMessagesOptions } from "../../src/components/Messages/types";

vi.mock("@framework/ui", () => ({ getSocketInstance: () => null, subscribeToDoc: vi.fn() }));

const API = "whatsapp.whatsapp.api.messages";
const ACCOUNT_API = "whatsapp.whatsapp.doctype.wa_account.wa_account";
const INDIA = { name: "Sales India", account_name: "Sales India", display_phone_number: "+91 80 4567 1200" };
const US = { name: "Sales US", account_name: "Sales US", display_phone_number: "+1 415 555 0134" };

type Answer = (args: Record<string, any>) => unknown;

function site(answers: Record<string, Answer> = {}) {
  const defaults: Record<string, Answer> = {
    [`${API}.get_messages`]: () => [],
    [`${API}.get_conversation`]: () => ({ account: null, accounts: [INDIA, US] }),
    [`${API}.send_message`]: () => "MSG-1",
  };
  vi.mocked(call).mockImplementation(async (method: string, args: Record<string, any> = {}) =>
    ({ ...defaults, ...answers })[method](args)
  );
}

async function settle() {
  for (let i = 0; i < 20; i++) await Promise.resolve();
  await nextTick();
}

function calls(method: string) {
  return vi.mocked(call).mock.calls.filter(([name]) => name === `${API}.${method}`);
}

async function conversation(options: Partial<UseMessagesOptions> = {}) {
  const controller = effectScope().run(() =>
    useMessages({ references: [["CRM Lead", "LEAD-1"]], to: "+919812345678", ...options })
  )!;
  await settle();
  return controller;
}

beforeEach(() => {
  vi.mocked(call).mockReset();
  site();
});

describe("useMessages: the sending number", () => {
  it("asks for a number when the record has no conversation and the app has several", async () => {
    const messages = await conversation();

    expect(messages.needsAccount).toBe(true);
    expect(messages.account).toBeNull();
    expect(messages.accounts.map((a) => a.name)).toEqual(["Sales India", "Sales US"]);
    expect(calls("get_conversation")[0][1]).toEqual({
      reference_doctype: "CRM Lead",
      reference_docname: "LEAD-1",
      to: "+919812345678",
    });
  });

  it("takes the number the conversation already uses", async () => {
    site({ [`${API}.get_conversation`]: () => ({ account: "Sales India" }) });

    const messages = await conversation();

    expect(messages.needsAccount).toBe(false);
    expect(messages.account).toBe("Sales India");
    expect(messages.chosenAccount).toBeNull();
  });

  it("keeps a chosen number until it is cleared", async () => {
    const messages = await conversation();

    messages.chooseAccount("Sales US");
    expect(messages.needsAccount).toBe(false);
    expect(messages.account).toBe("Sales US");
    expect(messages.chosenAccount).toEqual(US);

    messages.clearAccount();
    expect(messages.needsAccount).toBe(true);
    expect(messages.chosenAccount).toBeNull();
  });

  it("sends from the chosen number", async () => {
    const messages = await conversation();
    messages.chooseAccount("Sales US");
    messages.setDraft("Hello");

    await messages.send();

    expect(calls("send_message")[0][1]).toMatchObject({ account: "Sales US", message: "Hello" });
  });

  it("asks the server again after the first send, which then decides the number", async () => {
    const answers = [{ account: null, accounts: [INDIA, US] }, { account: "Sales US" }];
    site({ [`${API}.get_conversation`]: () => answers.shift() });
    const messages = await conversation();
    messages.chooseAccount("Sales US");
    messages.setDraft("Hello");

    await messages.send();
    await settle();

    expect(calls("get_conversation")).toHaveLength(2);
    expect(messages.account).toBe("Sales US");
    expect(messages.chosenAccount).toBeNull();
  });

  it("does not ask again once the server has decided", async () => {
    site({ [`${API}.get_conversation`]: () => ({ account: "Sales India" }) });
    const messages = await conversation();

    await messages.reload();

    expect(calls("get_conversation")).toHaveLength(1);
  });

  it("starts on the app's default number, which the user can still change", async () => {
    site({ [`${API}.get_conversation`]: () => ({ account: null, accounts: [INDIA, US], default: "Sales US" }) });

    const messages = await conversation();

    expect(messages.needsAccount).toBe(false);
    expect(messages.chosenAccount).toEqual(US);
    messages.clearAccount();
    expect(messages.needsAccount).toBe(true);
  });

  it("makes a number the app's default and asks the server again", async () => {
    const answers = [
      { account: null, accounts: [INDIA, US], default: null, can_set_default: true },
      { account: null, accounts: [INDIA, US], default: "Sales India", can_set_default: true },
    ];
    site({
      [`${API}.get_conversation`]: () => answers.shift(),
      [`${ACCOUNT_API}.set_default_account`]: () => null,
    });
    const messages = await conversation();
    expect(messages.canSetDefault).toBe(true);
    expect(messages.defaultAccount).toBeNull();

    await messages.setDefaultAccount("Sales India");
    await settle();

    expect(vi.mocked(call).mock.calls.find(([name]) => name === `${ACCOUNT_API}.set_default_account`)?.[1]).toEqual({
      account: "Sales India",
    });
    expect(messages.defaultAccount).toBe("Sales India");
  });

  it("asks about the new conversation, not the messages again, when the number changes", async () => {
    const to = ref("+919812345678");
    const messages = await conversation({ to });

    to.value = "PROFILE-1";
    await settle();

    expect(calls("get_messages")).toHaveLength(1);
    expect(calls("get_conversation").map(([, args]) => args.to)).toEqual(["+919812345678", "PROFILE-1"]);
    expect(messages.needsAccount).toBe(true);
  });

  it("asks nothing without a recipient", async () => {
    const messages = await conversation({ to: ref<string>() });

    expect(calls("get_conversation")).toHaveLength(0);
    expect(messages.needsAccount).toBe(false);
  });
});
