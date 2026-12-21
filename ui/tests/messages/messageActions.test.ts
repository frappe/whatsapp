import { describe, expect, it } from "vitest";
import {
  getMessageActions,
  hasMessageActions,
} from "../../src/components/Messages/messageActions";
import type { WhatsAppMessage } from "../../src/components/Messages/types";

const open = { canReply: true, windowOpen: true };

function message(fields: Partial<WhatsAppMessage> = {}): WhatsAppMessage {
  return {
    name: "m1",
    direction: "Incoming",
    creation: "2026-12-21 10:00:00",
    message: "Hello there",
    message_id: "wamid.1",
    ...fields,
  };
}

describe("getMessageActions", () => {
  it("offers react, reply and copy on a delivered text", () => {
    expect(getMessageActions(message(), open)).toEqual({
      canReact: true,
      canReply: true,
      copyText: "Hello there",
    });
  });

  it("keeps only copy outside the service window", () => {
    const actions = getMessageActions(message(), { canReply: true, windowOpen: false });
    expect(actions).toEqual({ canReact: false, canReply: false, copyText: "Hello there" });
  });

  it("keeps react but not reply in a thread the host won't answer", () => {
    const actions = getMessageActions(message(), { canReply: false, windowOpen: true });
    expect(actions.canReact).toBe(true);
    expect(actions.canReply).toBe(false);
  });

  it("offers neither react nor reply before WhatsApp has taken the message", () => {
    const actions = getMessageActions(message({ message_id: undefined }), open);
    expect(actions.canReact).toBe(false);
    expect(actions.canReply).toBe(false);
  });

  it("offers neither react nor reply on a message that failed to deliver", () => {
    const actions = getMessageActions(message({ status: "Failed" }), open);
    expect(actions).toEqual({ canReact: false, canReply: false, copyText: "Hello there" });
  });

  it("copies a template's rendered body", () => {
    const actions = getMessageActions(
      message({ is_template: true, message: "{{1}}", template: "Hi Ana" }),
      open
    );
    expect(actions.copyText).toBe("Hi Ana");
  });

  it("copies a media caption, not a legacy file URL", () => {
    const image = { mime_type: "image/png", media_url: "/files/a.png" };
    expect(getMessageActions(message({ ...image, message: "Our office" }), open).copyText).toBe(
      "Our office"
    );
    expect(getMessageActions(message({ ...image, message: "/files/a.png" }), open).copyText).toBe(
      ""
    );
  });

  it("has nothing to copy on a Flow response", () => {
    const actions = getMessageActions(message({ flow_answers: [] }), open);
    expect(actions.copyText).toBe("");
  });
});

describe("hasMessageActions", () => {
  it("is false for a caption-less image outside the window", () => {
    const actions = getMessageActions(
      message({ mime_type: "image/png", message: "" }),
      { canReply: true, windowOpen: false }
    );
    expect(hasMessageActions(actions)).toBe(false);
  });
});
