# Design Decisions

This document records intentional product/design decisions for the WhatsApp app. These are choices that constrain how the app works on purpose — they are not bugs or gaps.

## Templates

### Named variables only (no positional)

WhatsApp Templates created via the Desk UI or through this app always use **named variables** (`{{variable_name}}`). The option to switch to **positional variables** (`{{1}}`, `{{2}}`, …) is not exposed to users.

**Rationale:**
- Named variables are self-documenting — `{{customer_name}}` reads clearly, `{{1}}` does not.
- Avoids off-by-one and ordering bugs when templates are edited.
- Single, consistent authoring experience across the app — users never need to learn or choose between two variable styles.

Meta's Cloud API still supports positional variables; this is purely an app-level UX constraint on **authoring**.

**Sync exception:** positional variables are still supported on the **read path** when syncing templates from Meta. Templates that were originally authored on Meta (or in another tool) using `{{1}}`, `{{2}}`, … sync into this app intact and can be sent normally. Users just cannot create or convert *to* positional templates from within the app.

### Reference DocType drives all parameters

A WA Template stores a **reference DocType**, and all variable values are resolved from a single document of that DocType at send time.

**Rationale:**
- Sending a templated message requires only the reference document — callers do not pass a separate parameters dict.
- One source of truth: the template definition declares both the variable names *and* where their values come from.
- Notifications, Server Scripts, and ad-hoc sends all share the same resolution path, so behavior is predictable.

Consequence: a template cannot mix values from multiple unrelated DocTypes. If you need data from a related record, expose it through a field (or a virtual/fetched field) on the reference DocType.

### A synced template gets a readable label

Meta stores only a template's name, such as `order_shipped`. Sync gives a new template the label "Order shipped", and makes an older synced label readable while it is still the raw name. A label that differs from the name is kept.

**Rationale:**
- The label is what users pick a template by, and a raw name reads as an identifier.
- A label that differs from the name was set by someone, so sync must not overwrite it.

## Accounts

### Each account belongs to one app

A WA Account has an `app`, set when it is created. A record sends only from the numbers of its DocType's app. A DocType whose app owns no number, such as ToDo, sends from the `whatsapp` app's numbers.

**Rationale:**
- Two apps on one site, such as CRM and Helpdesk, have different numbers. A number shared through a site-wide default made CRM reply from Helpdesk's number.
- A conversation (WA Profile) is tied to one account, so it never crosses apps.

### The conversation is the WA Profile, linked to records

A WA Profile is one customer number on one account. Its links connect it to records, and a record shows every message of its linked conversations, plus the messages filed under it. An incoming message carries no reference unless the owning app files it.

**Rationale:**
- A reference on each message splits one chat across records, for example across a lead and the deal it becomes.
- Linking is generic: any app links its own records, with no app-specific fields here.

### Linking a conversation needs read access to one of its records

A send that links a number's conversation to a record checks that the user can read at least one record the conversation is already linked to. Links to deleted records do not count.

**Rationale:**
- A record shows the whole conversation, so linking would otherwise let a user read another record's messages by sending from a record of their own.
- The check runs at send time because incoming messages carry no reference to filter on.

### A linked conversation hides messages filed under a document the user cannot read

A record shows the messages filed under it and the messages of the conversations linked to it. A message of a linked conversation that is filed under another document shows only when the user can read that document. A message filed under nothing, or under a deleted document, shows.

**Rationale:**
- One number's conversation can be linked to several records, such as a lead and the contact of another user's deal. Without the check, a record the user can read shows what was filed under one they cannot.
- The check is per filing document, so a long conversation costs one permission check per document it is filed under.

### One default number per app, and only for a first message

An app can mark one of its numbers as default (`is_default`). It is preselected for a first message when the app has several numbers. A conversation that already exists, and every reply, stays on its own number.

**Rationale:**
- A default only saves a click; it must never move a running conversation to another number.

### One Append action target per account

An account creates documents of one DocType (`append_to`) from new incoming numbers, as Email Account's Append To does. An app's account offers only that app's managed DocTypes.

**Rationale:**
- No real case needs several targets, and a single target keeps the mapping and the account form simple.

### An account's profile photo is public

The account's profile photo is saved as a public file.

**Rationale:**
- It is the business's own WhatsApp profile picture, which anyone who messages the number sees.
- The number chooser shows it to users who cannot read WA Account.

## Flows

### Response mapping lives on the template's Flow button

Flow inputs and Response actions belong to a Flow button on a WA Template, not to the WA Flow.

**Rationale:**
- The template has the reference DocType. Inputs read from it, and Update Reference writes to it.
- One Flow can serve several templates, and each template can do something different with the same answers.

### Inputs and actions are JSON on the button row

`flow_inputs` and `flow_response_actions` are JSON fields on `WA Template Button`, not child tables. Their shapes are fixed and validated on save.

**Rationale:**
- Frappe has no child tables inside child tables.
- A separate table keyed by button position breaks when buttons are reordered. The row owns its own configuration, so reordering buttons is safe.

### The Flow token carries the button index

A template send puts `<flow_token>:<index>` on each Flow button, where the index counts all the template's buttons. The WA Message stores the bare token.

**Rationale:**
- Meta's response names neither the button nor the Flow. The index is the only way to find which button, and so which Response actions, a response answers.
- When the token is missing (some iOS clients), only a template with one Flow button can be matched to its button. Do not guess between several.

### Meta stays the source of truth for a Flow

A Flow is built in the Flow builder (`@whatsapp/ui`) or in Meta's Flow Builder. The Flow builder creates the Flow on Meta first, and every save uploads the Flow JSON to Meta. A WA Flow is then updated through the same sync path that reads Flows from Meta. Desk cannot create a WA Flow by hand. Template sync never overwrites a button's Flow inputs or Response actions.

**Rationale:**
- There is one copy of a Flow, on Meta. A local draft that Meta has not seen would drift from it, and Meta's validation would come too late.
- Meta does not store inputs or actions, so an overwrite on sync would lose them.

### Published Flows are read only

The Flow builder opens a Published, Throttled, Blocked or Deprecated Flow read only, with **Make a copy**. A copy is a new draft on Meta (`clone_flow_id`).

**Rationale:**
- Meta does not allow edits to a published Flow's screens. A copy is the only way to change one.

### Answer keys are stable

The Flow builder generates an answer key once, from the question's label, and keeps it when the label or the screen order changes. Renaming a key that a template maps asks first. Option ids are stable too.

**Rationale:**
- Response actions and Flow inputs refer to answer keys. Meta's own playground regenerates its keys on every edit and every reorder, which would break those mappings without a sign.

### The screen order is the journey

In the Flow builder, each screen's button goes to the next screen in the list, and the last screen completes the Flow. Reordering screens rewires the buttons. The builder writes the `complete` payload from every question on the way, with the answer keys.

A Flow whose JSON already navigates in another order (jumps, several endings, routing inside `If` or `Switch`) keeps that navigation exactly as written, and the builder shows it read only.

**Rationale:**
- This matches Meta's playground, and it is what most Flows need.
- A Flow built by hand must never be rewired by opening it.

### The builder never drops what it can't show

Components and properties that the Flow builder does not edit are kept exactly as written and shown as an **Advanced block**, which can be moved or deleted but not edited. An unedited Flow round-trips to the same JSON.

**Rationale:**
- The builder must not limit what a Flow can do. The JSON editor is always there for the rest.

### Flows belong to the WhatsApp Business Account

A WA Flow stores the `business_id` of the account that synced it. A template can use any Flow with the same `business_id` as its account. A sync from a second account of the same business does not change the Flow's `whatsapp_account`.

**Rationale:**
- Meta keeps Flows on the WhatsApp Business Account. Every phone number of the business can send them.
- If each sync took the Flow, the Flow would move between accounts, and the templates of the other account would fail validation.

### Sensitive values never leave the server

`get_messages` returns labelled answers with sensitive values masked as `null`, and never returns `flow_response`. The message summary leaves sensitive answers out. `flow_response` has permission level 1, which only System Manager can read, so Desk and REST do not return it to other users.

When a response knows its template but not its button, every key that any Flow button of the template marks as sensitive is masked. When a response matches no send, its message text is "Form submitted", and `get_messages` returns the answers unmasked, because nothing says which answers are sensitive.

**Rationale:**
- A client that hides a value it received still leaked it. The server decides what is shown.
- One place applies the Flow's `sensitive` list, so every host masks the same answers.
- Masking more keys than needed is safe. Showing a sensitive key is not.

### Response actions are limited by the permissions of the template author

Response actions run from the webhook with `ignore_permissions`. A template save therefore checks that the user who saves it has `create` permission on a Create Document target, `write` permission on an Update Reference target, and `write` access to the permission level of each target field. The check runs on every save, so a later edit by a user with fewer permissions is checked against that user's permissions. A template sync from Meta skips the check.

A condition gets plain data (`doc` and `message` as dicts, `response` as the answers), not documents.

**Rationale:**
- Without the check, a user who can write WA Template could make the system write a document or a field that the user cannot write.
- A document in a condition gives access to `db_set` and other methods that write without a check.

### Missing answers are never written as empty

A Response action skips a field when its answer is missing or `null`.

**Rationale:**
- A Flow with several outcomes sends different keys on each, and older Flow versions keep answering. An empty write would erase data the customer never answered.

### Throttled and Blocked Flows notify

A Flow status change to Throttled or Blocked fires `on_flow_alert`, as health alerts do.

**Rationale:**
- Meta limits the sends of a Throttled Flow and refuses a Blocked one, so somebody must act. The **WhatsApp Flow Alert** notification already goes to System Manager.
