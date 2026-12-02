import { call } from "frappe-ui";
import type { TemplateListApi } from "./types";

const TEMPLATES = "whatsapp.whatsapp.doctype.wa_template.wa_template";
export const TEMPLATE_LIST_LIMIT = 500;
const FIELDS = [
  "name",
  "template_name",
  "template_label",
  "template_type",
  "language",
  "status",
  "whatsapp_account",
  "modified",
];

export const frappeTemplateListApi: TemplateListApi = {
  list: (filters, search) =>
    call("frappe.client.get_list", {
      doctype: "WA Template",
      fields: FIELDS,
      filters,
      or_filters: search
        ? [
            ["template_label", "like", `%${search}%`],
            ["template_name", "like", `%${search}%`],
          ]
        : [],
      order_by: "modified desc",
      limit_page_length: TEMPLATE_LIST_LIMIT,
    }),
  remove: (name) => call("frappe.client.delete", { doctype: "WA Template", name }),
  accounts: () => call(`${TEMPLATES}.get_active_accounts`),
  sync: (account_name) => call(`${TEMPLATES}.sync_from_account`, { account_name }),
};
