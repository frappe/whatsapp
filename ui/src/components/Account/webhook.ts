import type { WebhookAction, WebhookState, WhatsAppAccount } from "./types";

const CREDENTIAL_FIELDS = ["business_id", "app_id", "access_token"] as const;

/**
 * Whether a save changed how the account reaches Meta, which is when it subscribes the app.
 * An unrelated save leaves a removed subscription removed.
 */
export function credentialsChanged(before: WhatsAppAccount | null, after: WhatsAppAccount): boolean {
  if (!before) return true;
  return CREDENTIAL_FIELDS.some((field) => (before[field] || "") !== (after[field] || ""));
}

export function webhookMenu(account: WhatsAppAccount, state: WebhookState | null): WebhookAction[] {
  if (!account.business_id) return [];
  if (!state) return ["check"];
  return ["check", state.subscribed ? "unsubscribe" : "subscribe"];
}
