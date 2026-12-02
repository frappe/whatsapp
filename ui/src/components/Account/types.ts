/**
 * The `@whatsapp/ui` account contract: a `WhatsApp Account` document as `frappe.client.get`
 * returns it, under the DocType's own fieldnames.
 */

import type { MaybeRefOrGetter } from "vue";

export type AppendTrigger = "Incoming" | "Outgoing" | "Both";

/** The four mapping slots on an append action, each naming a field on `append_to`. */
export type MappingSlot =
  "message_field" | "sender_field" | "sender_name_field" | "timestamp_field";

export const MAPPING_SLOTS: readonly MappingSlot[] = [
  "message_field",
  "sender_field",
  "sender_name_field",
  "timestamp_field",
];

/** One `WhatsApp Account Append` row. */
export interface AppendAction {
  /** docname once saved; a new row has none until the first save */
  name?: string;
  append_to: string;
  trigger_on: AppendTrigger;
  message_field?: string;
  sender_field?: string;
  sender_name_field?: string;
  timestamp_field?: string;
  idx?: number;
  [key: string]: unknown;
}

export interface WhatsAppAccount {
  doctype: "WA Account";
  /** docname; absent on an account that has not been created yet */
  name?: string;
  account_name?: string;
  status?: "Active";
  app_id?: string;
  business_id?: string;
  phone_id?: string;
  /**
   * Arrives masked (`*****`) and must go back untouched: Frappe reads that as "unchanged",
   * an empty value as "delete the stored token", anything else as a new token.
   */
  access_token?: string;
  auto_read_receipts?: 0 | 1;
  disabled?: 0 | 1;
  append_actions: AppendAction[];
  modified?: string;
  [key: string]: unknown;
}

/** One entry from `get_append_field_options`, in the shape Combobox takes. */
export interface FieldOption {
  label: string;
  value: string;
  description?: string;
}

export interface UseAccountOptions {
  /** Account to load. Empty or absent renders a blank account that `save()` creates. */
  name?: MaybeRefOrGetter<string | undefined>;
  /** Values a new account starts with. They count as the clean state, so a blank form isn't dirty. */
  defaults?: Partial<WhatsAppAccount>;
}

/**
 * The account controller: one document, its save, and the per-doctype option lists the
 * append action mappings choose from.
 */
export interface AccountController {
  doc: WhatsAppAccount;
  loading: boolean;
  saving: boolean;
  isDirty: boolean;
  /** true until the first successful save creates the record */
  isNew: boolean;
  /** the last load or save failure, cleared when the next one starts */
  error: unknown;
  /**
   * Inserts or saves the whole document and adopts the server's answer in place, without
   * `loading`. Resolves to the docname, or null on failure.
   */
  save(): Promise<string | null>;
  reload(): Promise<void>;
  /** Blanks the row's four mapping slots and loads the options for the new doctype. */
  setAppendTo(row: AppendAction, doctype: string | null): Promise<void>;
  /** Options for one slot on one doctype; empty until loaded. Shared by every row on that doctype. */
  optionsFor(doctype: string | undefined, slot: MappingSlot): FieldOption[];
  /**
   * Append-to doctypes the installed host apps create records for themselves (their
   * `whatsapp_managed_doctypes` hook). Their rows are switched by the host's settings, so the
   * table leaves them out; they are still saved with the account.
   */
  managedDoctypes: string[];
  /** Meta's subscription state, null until checked; a save that changes the credentials fills it too. */
  webhook: WebhookState | null;
  /** True only while a check or an unsubscribe the user started is running. */
  webhookBusy: boolean;
  /** What the last save did about the subscription, when it changed the credentials; null otherwise. */
  subscribedOnSave: WebhookState | null;
  /** These two throw Meta's refusal for the caller to show. A `silent` check leaves `webhookBusy` alone. */
  checkWebhook(options?: { silent?: boolean }): Promise<void>;
  unsubscribeWebhook(): Promise<void>;
}

export interface AccountFormProps {
  controller: AccountController;
  /** Shows the Append Actions table; a host that manages the rows itself passes false. */
  showAppendActions?: boolean;
}

export interface AppendActionsTableProps {
  controller: AccountController;
}

/** The row a host's toggle adds when switched on; its mappings are the host's presets. */
export type AppendToggleRow = Pick<AppendAction, "append_to" | "trigger_on"> &
  Partial<Pick<AppendAction, MappingSlot>>;

/** Meta's answer on whether the app is subscribed to the account's WhatsApp Business Account. */
export interface WebhookState {
  subscribed: boolean;
  subscribed_apps: { id?: string; name?: string }[];
  /** Other accounts on the same WABA, whose webhooks a removal stops too. */
  shared_with: string[];
  /** "subscribed" when a save just subscribed the app. */
  action?: "none" | "subscribed";
  /** Why subscribing after a save failed; the account is saved regardless. */
  error?: string;
}

export type AccountAction = "check" | "unsubscribe";

export interface AccountListRow {
  name: string;
  account_name?: string;
  phone_id?: string;
  disabled?: 0 | 1;
}

export interface AccountUsage {
  doctype: string;
  count: number;
}

/** The server calls behind the accounts list; a story or test passes its own. */
export interface AccountListApi {
  list(): Promise<AccountListRow[]>;
  defaultAccount(): Promise<string>;
  setDefault(name: string): Promise<void>;
  /** Records per doctype that still link to the account. */
  usage(name: string): Promise<Record<string, number>>;
  remove(name: string): Promise<void>;
  disable(name: string): Promise<void>;
  enable(name: string): Promise<void>;
}
