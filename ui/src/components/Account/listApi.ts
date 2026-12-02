import { call } from "frappe-ui";
import type { AccountListApi } from "./types";

const ACCOUNT_API = "whatsapp.whatsapp.doctype.wa_account.wa_account";

export const frappeAccountListApi: AccountListApi = {
  list: () =>
    call("frappe.client.get_list", {
      doctype: "WA Account",
      fields: ["name", "account_name", "phone_id", "disabled"],
      order_by: "creation asc",
      limit_page_length: 0,
    }),
  defaultAccount: async () =>
    (await call("frappe.client.get_single_value", { doctype: "WA Settings", field: "default_account" })) ||
    "",
  setDefault: (name) =>
    call("frappe.client.set_value", {
      doctype: "WA Settings",
      name: "WA Settings",
      fieldname: "default_account",
      value: name,
    }),
  usage: (account) => call(`${ACCOUNT_API}.get_account_usage`, { account }),
  remove: (name) => call("frappe.client.delete", { doctype: "WA Account", name }),
  disable: (name) => setDisabled(name, 1),
  enable: (name) => setDisabled(name, 0),
};

function setDisabled(name: string, value: 0 | 1) {
  return call("frappe.client.set_value", { doctype: "WA Account", name, fieldname: "disabled", value });
}
