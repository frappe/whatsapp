import { contentTypeFromMime, hasCaption } from "../../utils/media";
import type { WhatsAppMessage } from "./types";

/** What a bubble's menu offers: the same actions as its hover buttons, plus Copy. */
export interface MessageActions {
  canReact: boolean;
  canReply: boolean;
  /** the text Copy puts on the clipboard; empty when the message has none */
  copyText: string;
}

/**
 * Reply and react point at WhatsApp's id for the message, so a message WhatsApp has not taken
 * yet, or failed to deliver, offers neither; outside the service window Meta refuses both
 * (error 131047).
 */
export function getMessageActions(
  message: WhatsAppMessage,
  options: { canReply: boolean; windowOpen: boolean }
): MessageActions {
  const isAnswerable =
    options.windowOpen && Boolean(message.message_id) && message.status != "Failed";
  return {
    canReact: isAnswerable,
    canReply: isAnswerable && options.canReply,
    copyText: getCopyText(message),
  };
}

export function hasMessageActions(actions: MessageActions): boolean {
  return actions.canReact || actions.canReply || Boolean(actions.copyText);
}

/** The words the bubble shows: a template's rendered body, a text, or a media caption. */
function getCopyText(message: WhatsAppMessage): string {
  if (message.is_template) return message.template || "";
  if (message.flow_answers) return "";
  if (contentTypeFromMime(message.mime_type) === "text") return message.message || "";
  return hasCaption(message.message) ? message.message || "" : "";
}
