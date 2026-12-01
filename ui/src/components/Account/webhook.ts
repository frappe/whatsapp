import type { AccountAction, WebhookState, WhatsAppAccount } from "./types";

const CREDENTIAL_FIELDS = ["business_id", "app_id", "access_token"] as const;

/**
 * Whether a save changed how the account reaches Meta, which is when it subscribes the app.
 * An unrelated save leaves a removed subscription removed.
 */
export function credentialsChanged(before: WhatsAppAccount | null, after: WhatsAppAccount): boolean {
  if (!before) return true;
  return CREDENTIAL_FIELDS.some((field) => (before[field] || "") !== (after[field] || ""));
}

/** The account page's ⋯ menu. Unsubscribe shows only once Meta has said the app is subscribed. */
export function accountMenu(account: WhatsAppAccount, state: WebhookState | null): AccountAction[] {
  const actions: AccountAction[] = [account.disabled ? "enable" : "disable"];
  if (!account.business_id) return actions;
  actions.push("check");
  if (state?.subscribed) actions.push("unsubscribe");
  return actions;
}
