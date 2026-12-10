/**
 * The `@whatsapp/ui` account contract: a `WhatsApp Account` document as `frappe.client.get`
 * returns it, under the DocType's own fieldnames.
 */

import type { MaybeRefOrGetter } from "vue";

/** The four append action mapping slots, each naming a field on `append_to`. */
export type MappingSlot =
  "message_field" | "sender_field" | "sender_name_field" | "timestamp_field";

export const MAPPING_SLOTS: readonly MappingSlot[] = [
  "message_field",
  "sender_field",
  "sender_name_field",
  "timestamp_field",
];

export interface WhatsAppAccount {
  doctype: "WA Account";
  /** docname; absent on an account that has not been created yet */
  name?: string;
  account_name?: string;
  /** the app that owns the account; set once, when it is created */
  app?: string;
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
  /** the doctype a new sender's conversation is linked to, found by `sender_field` or created */
  append_to?: string;
  message_field?: string;
  sender_field?: string;
  sender_name_field?: string;
  timestamp_field?: string;
  /** read from Meta */
  display_phone_number?: string;
  /** a private File URL, read from Meta */
  profile_photo?: string;
  modified?: string;
  [key: string]: unknown;
}

/** One entry from `get_append_fields`, in the shape Combobox takes. */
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
  /** Sets the append action's doctype and blanks its four mappings. */
  setAppendTo(doctype: string | null): void;
  /** Loads the four mapping options of `doctype` in one call; a loaded doctype is not asked again. */
  loadOptions(doctype: string): Promise<void>;
  /** Options for one slot on one doctype; empty until loaded. */
  optionsFor(doctype: string | undefined, slot: MappingSlot): FieldOption[];
  /**
   * Append-to doctypes other host apps create records for themselves (their
   * `whatsapp_managed_doctypes` hook), which the append action does not offer. The account's
   * own app's doctypes stay choosable.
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
  /** Shows the Append action section; a host that chooses `append_to` itself passes false. */
  showAppendActions?: boolean;
  /** Shows the App field; a host that sets `app` itself passes false. */
  showApp?: boolean;
}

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
  app?: string;
  phone_id?: string;
  business_id?: string;
  display_phone_number?: string;
  profile_photo?: string;
  disabled?: 0 | 1;
  /** first messages from its app start on it */
  is_default?: 0 | 1;
}

export interface AccountUsage {
  doctype: string;
  count: number;
}

/** The server calls behind the accounts list; a story or test passes its own. */
export interface AccountListApi {
  /** Every account, or only those `app` owns. */
  list(app?: string): Promise<AccountListRow[]>;
  /** Records per doctype that still link to the account. */
  usage(name: string): Promise<Record<string, number>>;
  remove(name: string): Promise<void>;
  disable(name: string): Promise<void>;
  enable(name: string): Promise<void>;
  /** Makes it its app's default; the app's previous default stops being one. */
  setDefault(name: string): Promise<void>;
}
