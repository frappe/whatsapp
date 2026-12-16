import { getFieldComponent } from "@framework/ui/fields";
import type { FormLayoutSchema } from "@framework/ui/FormLayout";
import type { AccountController } from "./types";

/** Fields an account needs to send and receive; the settings page asks for all of them. */
export const REQUIRED_FIELDS = ["account_name", "app_id", "business_id", "phone_id", "access_token"] as const;

export function accountLayout(
  controller: AccountController,
  { showApp = true }: { showApp?: boolean } = {}
): FormLayoutSchema {
  return [
    {
      sections: [
        {
          hideLabel: true,
          hideBorder: true,
          columns: [
            {
              fields: [
                {
                  fieldname: "account_name",
                  reqd: true,
                  fieldtype: "Data",
                  label: "Account name",
                  placeholder: "Enter Account name",
                },
                {
                  fieldname: "app",
                  fieldtype: "Data",
                  // "App" alone would read as Meta's App ID beside it.
                  label: "Used by",
                  placeholder: "crm",
                  description: "The app whose records this number serves. It can't be changed later.",
                  reqd: true,
                  hidden: !showApp,
                  readOnly: !controller.isNew,
                },
                { fieldname: "app_id", fieldtype: "Data", label: "App ID", placeholder: "Enter App ID", reqd: true },
                {
                  fieldname: "display_phone_number",
                  fieldtype: "Data",
                  label: "Phone number",
                  // Fetched from Meta after save, so a new account has none to show.
                  hidden: !controller.doc.display_phone_number,
                  readOnly: true,
                  // A read-only field draws as plain text; its own control draws it as a disabled input.
                  ui: { component: getFieldComponent("Data") },
                },
              ],
            },
            {
              fields: [
                {
                  fieldname: "business_id",
                  reqd: true,
                  fieldtype: "Data",
                  label: "Messaging ID",
                  placeholder: "Enter Messaging ID",
                },
                {
                  fieldname: "phone_id",
                  reqd: true,
                  fieldtype: "Data",
                  label: "Phone ID",
                  placeholder: "Enter Phone ID",
                },
                {
                  fieldname: "access_token",
                  reqd: true,
                  fieldtype: "Password",
                  label: "Access token",
                  placeholder: "Enter Access token",
                },
              ],
            },
          ],
        },
        {
          label: "Settings",
          collapsible: false,
          columns: [
            {
              fields: [
                {
                  fieldname: "auto_read_receipts",
                  fieldtype: "Check",
                  label: "Auto Send Read Receipts",
                  // `isDirty` compares JSON, so the stored 0 | 1 must not become a boolean.
                  ui: {
                    on: {
                      change: (checked: boolean) => {
                        controller.doc.auto_read_receipts = checked ? 1 : 0;
                      },
                    },
                  },
                },
              ],
            },
          ],
        },
      ],
    },
  ];
}
