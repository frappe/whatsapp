/** The `WA Settings` single, as `frappe.client.get` returns it. */
export interface WhatsAppSettingsDoc {
  doctype: "WA Settings";
  name?: string;
  whatsapp_api_url?: string;
  whatsapp_api_version?: string;
  webhook_verify_token?: string;
  webhook_secret?: string;
  default_account?: string;
  modified?: string;
  [key: string]: unknown;
}

export type SettingsTab = "templates" | "flows" | "accounts" | "advanced";

/** What the current user may see and change, per tab's doctype, from `get_settings_permissions`. */
export type SettingsPermissions = Record<
  "WA Template" | "WA Flow" | "WA Account" | "WA Settings",
  { read: boolean; write: boolean }
>;
