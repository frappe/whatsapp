import { call } from "frappe-ui";
import type { AccountListApi } from "./types";

const ACCOUNT_API = "whatsapp.whatsapp.doctype.wa_account.wa_account";

export const frappeAccountListApi: AccountListApi = {
  list: (app) =>
    call("frappe.client.get_list", {
      doctype: "WA Account",
      fields: [
        "name",
        "account_name",
        "app",
        "phone_id",
        "business_id",
        "display_phone_number",
        "profile_photo",
        "disabled",
        "is_default",
      ],
      filters: app ? { app } : {},
      order_by: "creation asc",
      limit_page_length: 0,
    }),
  usage: (account) => call(`${ACCOUNT_API}.get_account_usage`, { account }),
  remove: (name) => call("frappe.client.delete", { doctype: "WA Account", name }),
  disable: (name) => setDisabled(name, 1),
  enable: (name) => setDisabled(name, 0),
  setDefault: (name) => call(`${ACCOUNT_API}.set_default_account`, { account: name }),
};

function setDisabled(name: string, value: 0 | 1) {
  return call("frappe.client.set_value", { doctype: "WA Account", name, fieldname: "disabled", value });
}
