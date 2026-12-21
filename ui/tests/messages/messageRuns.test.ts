import { describe, expect, it } from "vitest";
import { getWriterName, isRunStart } from "../../src/components/Messages/messageRuns";
import type { WhatsAppMessage } from "../../src/components/Messages/types";

function message(fields: Partial<WhatsAppMessage> = {}): WhatsAppMessage {
  return {
    name: "m1",
    direction: "Incoming",
    creation: "2026-12-21 10:00:00",
    to: "profile-meera",
    ...fields,
  };
}

describe("isRunStart", () => {
  it("starts a run on the first incoming message of a day", () => {
    expect(isRunStart(message())).toBe(true);
  });

  it("continues a run from the same writer", () => {
    expect(isRunStart(message({ name: "m2" }), message())).toBe(false);
  });

  it("starts a run when another writer follows", () => {
    expect(isRunStart(message({ to: "profile-ravi" }), message())).toBe(true);
  });

  it("starts a run after an outgoing message", () => {
    expect(isRunStart(message(), message({ direction: "Outgoing" }))).toBe(true);
  });

  it("never starts one on an outgoing message", () => {
    expect(isRunStart(message({ direction: "Outgoing" }))).toBe(false);
  });
});

describe("getWriterName", () => {
  const fallback = { senderName: "Contact" };

  it("takes the host's name first", () => {
    const named = message({ sender_name: "Ravi K", sender_phone: "+919930044551" });
    expect(getWriterName(named, { ...fallback, getSenderName: () => "Ravi Kulkarni" })).toBe(
      "Ravi Kulkarni"
    );
  });

  it("falls back to the WhatsApp name, then the number, then senderName", () => {
    const getSenderName = () => "";
    expect(getWriterName(message({ sender_name: "Priya" }), { ...fallback, getSenderName })).toBe(
      "Priya"
    );
    expect(getWriterName(message({ sender_phone: "+919820012345" }), fallback)).toBe(
      "+919820012345"
    );
    expect(getWriterName(message(), fallback)).toBe("Contact");
  });

  it("names a quote of a message the list does not hold with senderName", () => {
    expect(getWriterName(undefined, fallback)).toBe("Contact");
  });

  it("never asks the host to name an outgoing message", () => {
    const getSenderName = () => {
      throw new Error("asked for an outgoing message");
    };
    expect(getWriterName(message({ direction: "Outgoing" }), { ...fallback, getSenderName })).toBe(
      "Contact"
    );
  });
});
