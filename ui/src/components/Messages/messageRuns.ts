import type { WhatsAppMessage } from "./types";

/**
 * Whether a Message starts a run: consecutive incoming Messages from one writer (WA Profile).
 * `previous` is the Message drawn just before it on the same day, if any.
 */
export function isRunStart(message: WhatsAppMessage, previous?: WhatsAppMessage): boolean {
  if (message.direction !== "Incoming") return false;
  return previous?.direction !== "Incoming" || previous.to !== message.to;
}

/** Who wrote an incoming Message: the host's name for them, else WhatsApp's, else the number. */
export function getWriterName(
  message: WhatsAppMessage | null | undefined,
  options: { getSenderName?: (message: WhatsAppMessage) => string; senderName: string }
): string {
  if (message?.direction !== "Incoming") return options.senderName;
  return (
    options.getSenderName?.(message) ||
    message.sender_name ||
    message.sender_phone ||
    options.senderName
  );
}
