# @whatsapp/ui

Shared WhatsApp components for Frappe apps: the messages attached to one or more reference
documents, drawn as a flat list in send order, the input that sends into it, and the settings
panel an admin configures templates, Flows and numbers with.

The package ships **raw `.vue`/`.ts` source** — there is no build step and no published
bundle. The host app's bundler compiles it in place, so the host owns the toolchain,
the Tailwind scan, and the typecheck.

It ships components *and* the composables that feed them. `useMessages()` and
`useTemplates()` call the WhatsApp app's own whitelisted endpoints, so a host mounts the UI
and binds a controller — it does not write an API or a mapping layer. See [Usage](#usage).

## Installation into a host app

1. Link the package from the host's `frontend/package.json`:

   ```json
   "dependencies": {
     "@whatsapp/ui": "link:../../whatsapp/ui"
   }
   ```

2. Alias it in the host's `vite.config.js` and dedupe the shared singletons:

   ```js
   resolve: {
     alias: {
       // point at the package's src dir, not src/index.ts, so subpath imports
       // like `@whatsapp/ui/components/Messages` resolve to a real file
       '@whatsapp/ui': path.resolve(__dirname, '../../whatsapp/ui/src'),
     },
     dedupe: ['vue', 'frappe-ui', 'reka-ui', 'dompurify'],
   }
   ```

   The account and template forms are built on `@framework/ui`'s `FormLayout`, `Grid` and
   `Link`, so the host links that package too (`"@framework/ui": "link:../../frappe/ui"`) and adds its `frameworkUI()` vite
   plugin, which dedupes the same singletons and resolves the package's own dependencies.

   Instead of hand-writing the `dedupe` array you can add the plugin, which sets the
   same list via `config()`:

   ```js
   import whatsappUI from '@whatsapp/ui/vite'
   // ...
   plugins: [whatsappUI()]
   ```

See `apps/crm-eventfix/frontend/vite.config.js` for the same setup applied to
`@framework/ui`.

## Host build requirements for icons

Icons come from frappe-ui's lucide integration, in both of its forms — so a host has to
enable **both**, or icons go missing.

1. **The vite plugin**, for the `~icons/lucide/*` imports (`TemplateButtons` picks its icon
   from `button_type` at runtime, which a class name cannot express):

   ```js
   frappeui({ lucideIcons: true })
   ```

2. **A Tailwind `content` glob covering this package**, for the `lucide-*` utility classes
   used everywhere else. Tailwind only generates CSS for classes it finds as complete strings
   in the files it scans, and it does not scan a linked package by default:

   ```js
   // tailwind.config.js
   content: [
     './src/**/*.{vue,js,ts,jsx,tsx}',
     '../../whatsapp/ui/src/**/*.{vue,js,ts,jsx,tsx}',   // ← this package
   ]
   ```

   **Miss this one and nothing errors** — every class-form icon simply renders as empty
   space. `crm-eventfix` already carries the equivalent line for `@framework/ui`.

## Do not install `frappe-ui` or `vue` here

`frappe-ui` and `vue` are **peer dependencies** and must never end up in this package's
`node_modules`. A second copy of either means two module instances at runtime: Vue's
`provide`/`inject` keys stop matching across the boundary (reka-ui, which frappe-ui builds
on, relies on injected context throughout), and two Vue runtimes break reactivity between
host and library components. The host supplies the single copy; the `dedupe` list above is
what keeps it single.

`dompurify` is the only real dependency.

## Usage

The components are **UI only**. Call `useMessages()` to get a controller, then bind it onto
the list and spread it onto the input. The controllers own the fetching and the writing, so
there is no host adapter to write and no host endpoint to build — the same shape as
`@framework/ui`'s `useNotifications()`.

There is no all-in-one panel component. The host composes the list, the input and the
template picker, because it is the host that decides where a conversation sits, what scrolls,
and what the toolbar above it does.

```vue
<script setup lang="ts">
import { MessageInput, MessageList, useMessages } from "@whatsapp/ui";
import type { ReactPayload } from "@whatsapp/ui";

const props = defineProps<{
  doctype: string;
  docname: string;
  contactName: string;
  phone: string;
}>();

const messages = useMessages({
  references: () => [[props.doctype, props.docname]],
  to: () => props.phone,
});

function react({ messageName, emoji }: ReactPayload) {
  messages.react(messageName, emoji);
}
</script>

<template>
  <div class="flex h-full flex-col">
    <!--
      the host owns the scroll container; MessageList is layout-neutral. The gutter goes on
      a wrapper inside it, not on the scroller: padding there would hold the list's sticky
      bottom fade that far above the composer.
    -->
    <div class="min-h-0 flex-1 overflow-y-auto">
      <div class="px-3 py-4 sm:px-10">
        <MessageList
          :messages="messages.messages"
          :loading="messages.loading"
          :error="messages.error"
          :sender-name="contactName"
          @reply="messages.setReplyTo"
          @react="react"
        />
      </div>
    </div>
    <!-- the composer draws no page padding of its own either -->
    <MessageInput
      v-bind="messages"
      :sender-name="contactName"
      class="mx-3 mb-2.5 sm:mx-10"
    />
  </div>
</template>
```

`MessageList` takes explicit props, so bind the three it reads (`messages`, `loading`,
`error`) rather than spreading the whole controller — the controller's verbs would otherwise
land on it as fall-through attrs and be stamped into the DOM. Its actions are **events**: wire
`@reply` to `setReplyTo` so a message picked in the list becomes the reply the input quotes,
and `@react` to `react()`.

Each bubble has a **message menu** with the same actions as its hover buttons, plus Copy:
right-click opens it as a menu (React is a submenu of the six emojis, the agent's own one
marked; picking it again removes it). The browser's own menu stays on selected text, links
and media. Pass `phone` on a phone: the hover buttons and the right-click menu are off, and a
long press on a bubble opens a bottom sheet with the emoji row, Reply and Copy. Copy takes the
text the bubble shows (a template's rendered body, a text, or a caption) and toasts
`copiedLabel`.

If the host can run on a site where the WhatsApp app is not installed or not set up, pass
`enabled` (a ref or getter). While it is false, `useMessages()` fetches nothing and joins no
realtime room, so the host does not get an "App whatsapp is not installed" error.

Bind `error` as well as `loading`: without it a failed fetch falls through to the empty state
and reads as "this conversation has no messages", which is a different and untrue claim.

The conversation runs flat in send order, broken only by a **day separator** between calendar
days (`todayLabel` / `yesterdayLabel` are props, like every other string). Consecutive messages
are not grouped.

`MessageInput` is the one component that *does* take the whole controller.
`v-bind="messages"` spreads its data members as props (the controller is a `reactive` object,
so each binds as a live value — don't destructure it) along with its verbs, which is how the
input writes back. It has no privileged access, so you can replace it with your own without
losing any behaviour.

It calls `messages.send()` itself and emits `send` only **after** the send lands — that is a
notification (scroll to the bottom, close a drawer), not a request to perform the call. The
controller clears what the send consumed as soon as the send starts: a text send clears the
draft, the attachment and the reply, a media send only the attachment and the reply, because
its body was the caption and whatever is still typed in the box is a separate unsent message.

### The settings panel

`<WhatsAppSettings>` is the whole WhatsApp settings screen: tabs for Templates, Flows,
Accounts and Advanced (the `WA Settings` single), with a page for each template and account.
It loads and saves by itself, so a host only mounts it.

```vue
<script setup>
import { WhatsAppSettings } from "@whatsapp/ui/Settings";

const dirty = ref(false);
const builderOpen = ref(false);
</script>

<template>
  <!-- the panel draws no padding of its own -->
  <div class="h-full px-10 py-8">
    <WhatsAppSettings v-model:dirty="dirty" v-model:builder-open="builderOpen" />
  </div>
</template>
```

**It draws no outer padding**, so its heading, tabs and lists sit flush with the box the host
gives it, and the host's own padding lines it up with the host's other settings pages. It fills
that box's height and scrolls inside it. Leave at least 12px around it: a list row's hover
surface reaches that far past the row's text, which stays in line with the heading and the
search box. A page's back button and a focused control's ring also reach past the content.

**A site with no WhatsApp account gets one setup screen and no tabs.** It says what connecting a
number gives and what the user needs from their Meta app, and its New (the screen's one solid
button, so the header has none) opens the new-account page. A user who cannot create accounts
sees no button and is told to ask an administrator. The tabs appear when the first account is
created, on Accounts with the new account in the list, and the setup screen comes back when
the last account is deleted. Until both the permissions and the accounts have answered, the
panel draws only its heading and a loader, so neither screen shows before the other. If the
accounts fail to load, the panel shows the tabs, and the Accounts tab has the error and Retry.
The screen to draw is `homeScreen()` in `Settings/homeScreen.ts`.

- **`initialTab`**: `templates` (the default), `flows`, `accounts` or `advanced`.
- **`dirty`**: true while a page or the Advanced tab has unsaved changes. The panel asks before
  its own Back drops them; the host uses `dirty` to guard its own navigation.
- **`builderOpen`**: true while the Flow builder is open over the panel. A host that shows the
  panel in a dialog stops that dialog from closing on an outside click while it is true.
- **`headless`**: leaves out the panel's titles, back buttons and Save. A host that draws
  them itself (a phone header) calls the exposed `back()`, `save()` and `discard()` and reads
  `title`, `saving` and `view`.
- **`actionsTarget`**: a selector the active tab's primary button (New, Save) teleports to,
  such as a phone action bar. The setup screen's New goes there too, and is then not drawn on
  the screen.
- **`app`**: the host's app, such as `"crm"`. Every tab then shows only the accounts that app
  owns, their templates and their Flows, and a new account belongs to the app without asking.
  Without it, the panel shows every account and the account form asks which app uses it.
- **`showAppendActions`**: `false` hides the account's Append action section, for a host that
  chooses `append_to` itself.
- **`#header="{ title, dirty }"`**: replaces the panel's title and description on the tabs
  screen, for a host that draws its own heading. The primary button stays beside it. The default
  is a `text-md-semibold` title with a Not Saved badge while `dirty`, over a `text-p-sm`
  description.
- **`#account-settings="{ doc, controller }"`**: more settings right under the account form's
  Settings section; `controller` is the page's `useAccount()`. The slot
  has no margin or gap of its own, so the host spaces its content (`mt-4` matches the form's
  fields).
- **`created(kind, name)`**: a template or an account was created.
- **`newTemplate(referenceDoctype?)`** (exposed): opens a new template, for a picker on a
  document that offers "create a template". A template is sent from an account, so on the
  setup screen the call does nothing and the screen stays. Before the accounts have answered,
  the call opens the form.

The tabs follow the user's permissions, from `get_settings_permissions`, so a reader sees no
New, Sync, Delete or Save. Strings go through the host's global `__`.

**Templates** are listed with a search box, `@framework/ui`'s `Filter` (status, type,
language, account, reference DocType, created on, created by) and Sync. The filters run on the
server. Sync pulls each active account's templates from Meta.

**Accounts** are listed with their profile photo (or initial) and number from Meta, and an
Enabled switch on each row. The switch saves
at once: turning an account on needs no confirmation, turning it off asks first and lists what
stops. If the save fails the switch goes back and a toast says why. A reader sees the switch but
cannot change it. "Set as default" makes a number its app's default for first messages; a
conversation always stays on the number it started from. An account that messages,
contacts or templates still link to cannot be deleted, so the panel lists what links to it
and offers to disable it instead. Logs do not block a delete; they keep the account's name.

**Account page**: Save stays in the header, inactive until something changes, with an Enabled
switch to its left. On the page the switch is a field like any other: it makes the page unsaved
and takes effect on Save, and turning it off asks first. A new account has no switch, because it
starts enabled. The ⋯ menu has Check subscription. Meta sends an account's events only when the
app is subscribed to its WhatsApp Business Account (WABA), so the menu also shows Unsubscribe
from Meta, but only once Meta says the app is subscribed. The panel asks Meta about that in the
background when the account opens; the menu shows a spinner only for a check or an unsubscribe
the user started. An account without a Messaging ID has no menu. A save that creates the account
or changes its Messaging ID, App ID or access token subscribes the app if it is not subscribed,
and a toast says so or says why Meta refused. Any other save leaves the subscription as it is,
so an unsubscribed account stays unsubscribed. Unsubscribing stops webhooks for every account on
the same WABA, and the confirmation names them.

**Flows** belong to one account's business. The tab shows the first account's Flows, with an
Account select above the list when there are several.

**Opening and saving a page.** The header of a template or account page does not move: Save is
there from the first frame and inactive until there is a change, and the title and status come
from the list's row until the document loads. A save does not load the document again.
`useAccount().save()` and `useTemplate().save()` adopt the server's answer in place and leave
`loading` false, so the form stays mounted and only Save shows the wait.

The parts are exported too, for a host that lays them out itself: `TemplateList` with
`useTemplateList()`, `AccountList` with `useAccountList()`, `AccountEnabledSwitch` and
`AccountMenu` (each on a `useAccount()` controller) and `SettingsForm` with
`useWhatsAppSettings()`. `AccountForm` does not show whether the account is enabled, so a host
that draws its own page puts `AccountEnabledSwitch` beside its Save.

A list's rows keep their text flush with the list's edges, and the hover surface reaches 12px
past them on each side, so leave 12px beside a list.

**One solid button per screen.** `TemplateList` draws no solid button. The host draws the
screen's solid New beside its own heading and runs the same handler as the list's `new` event.
An empty list hides its toolbar and offers New and Sync as subtle buttons in the empty state, so
the host's New stays the only solid one. A search or filters that match nothing keep the toolbar
and offer Clear filters. A user without `can-write` sees no buttons. Delete is in each row's
menu and asks with `dialog.danger`, so the host mounts `<Dialogs />`.

### The account form

`useAccount()` and `AccountForm` render one `WA Account`: its photo and number from Meta
(read-only, at the top once known), the plain fields and Append action. Append action is the doctype
a new sender's chat is linked to (`append_to`), found by their number or created from four
mappings: Phone number, Contact name, Message text and Message time. Changing the doctype blanks
the mappings and loads their options (`controller.setAppendTo(doctype)`), so a host does not
write that rule. The App field (`app`, "Used by") is set once, when the account is created;
`:show-app="false"` hides it for a host that sets it through `defaults`.

```vue
<script setup lang="ts">
import { AccountForm, useAccount } from "@whatsapp/ui";

const props = defineProps<{ name?: string }>();
const account = useAccount({ name: () => props.name });
</script>

<template>
  <Button
    v-if="account.isDirty || account.isNew"
    :label="account.isNew ? 'Create' : 'Save'"
    :loading="account.saving"
    @click="account.save()"
  />
  <AccountForm :controller="account" />
</template>
```

No `name` renders a blank account that the first `save()` inserts; `save()` resolves to the
docname, so the host can navigate or re-key. The form draws no save button: the host decides
where it sits. The save error shows under the form, not as a toast, so it survives the host's
own toasts.

Save sends the whole document through `frappe.client.insert` or `frappe.client.save`, and the
doctype's own validation is what reports a missing mapping. The access token arrives masked
and goes back untouched unless the admin types over it; never blank it, Frappe reads an empty
value as "delete the stored token".

#### Host settings

A host that creates records for some doctypes itself (CRM its leads and deals, Helpdesk its
tickets) lists them in its `hooks.py` (see [Managed doctypes](#managed-doctypes)). Append action
offers an account only its own app's managed doctypes, not another app's
(`controller.managedDoctypes`). A host may also set `controller.doc.append_to` from its own control.

The host draws that control in the `settings` slot (scoped with `doc`), rendered as further
fields of the Settings section, under Auto Send Read Receipts. The slot adds no margin or gap, so
the host spaces what it draws there (`mt-4` matches the form's fields). `defaults` sets what a
new account starts with, and counts as its clean state. Helpdesk:

```vue
<script setup lang="ts">
import { computed } from "vue";
import { AccountForm, useAccount } from "@whatsapp/ui";
import { Checkbox } from "frappe-ui";

const props = defineProps<{ name?: string }>();
const account = useAccount({
  name: () => props.name,
  defaults: { app: "helpdesk", append_to: "HD Ticket" },
});
const createTickets = computed({
  get: () => account.doc.append_to === "HD Ticket",
  set: (on) => (account.doc.append_to = on ? "HD Ticket" : ""),
});
</script>

<template>
  <AccountForm :controller="account" :show-app="false" :show-append-actions="false">
    <template #settings>
      <Checkbox v-model="createTickets" class="mt-4" label="Create tickets" />
    </template>
  </AccountForm>
</template>
```

The plain fields are a `FormLayout` schema (`accountLayout.ts`) rather than hand-drawn markup,
so the account and template forms render their sections, labels and controls the same way.

### The template form

`useTemplate()` renders one `WA Template` through two views the host swaps between:
`TemplateForm`, a `FormLayout` schema (`templateLayout.ts`) with a body editor and the variables
grid, and `TemplatePreview`, the message as the contact will read it. The page header, the
toggle between them and the Save button are the host's, so they sit in its own header the way
CRM's record pages do.

```vue
<script setup lang="ts">
import { TemplateForm, TemplatePreview, useTemplate } from "@whatsapp/ui";

const props = defineProps<{ name?: string }>();
const template = useTemplate({ name: () => props.name });
const preview = ref(false);
</script>

<template>
  <LayoutHeader>
    <template #left-header>
      <Breadcrumbs :items="crumbs" />
      <Badge v-if="template.indicator" v-bind="template.indicator" variant="subtle" />
    </template>
    <template #right-header>
      <Button :label="preview ? 'Edit' : 'Preview'" @click="preview = !preview" />
      <Button
        v-if="template.editable"
        variant="solid"
        :label="template.isNew ? 'Create' : 'Save'"
        :loading="template.saving"
        :disabled="!template.isDirty && !template.isNew"
        @click="template.save()"
      />
    </template>
  </LayoutHeader>
  <TemplateForm v-if="!preview" :controller="template" />
  <TemplatePreview v-else :controller="template" />
</template>
```

**One indicator.** `template.indicator` is the single badge beside the title, as desk shows it:
`Not Saved` while the document is new or dirty, otherwise the Meta status with its colour. Do not
show the status and the unsaved state side by side.

**Locked while Meta holds it.** Meta edits only approved or rejected templates, so a pending or
deleted one is read-only: every field locks, the form says why above the fields, and
`template.editable` is false so the host hides Save. `template.lockReason` is that sentence for a
host that wants it elsewhere. The status is as fresh as the last webhook or sync, so a form that
looks locked after Meta has moved on wants a `reload()`.

Save goes through `frappe.client.insert` or `frappe.client.save`; the doctype's own
`before_save` pushes the template to Meta, so a rejection from Meta comes back through `save()`
and shows under the fields like any other error.

**The body is a tiptap editor, not a textarea.** WhatsApp bodies are plain text with `*bold*`,
`_italic_` and `~strike~`, so the editor holds a paragraph-only document and `whatsappText.ts`
translates both ways on every edit; `doc.message` is always the plain text Meta receives. Typing
`{{` lists the fields of `doc.reference_doctype` by label (from `get_variable_fields`) and inserts
`{{fieldname}}`; there is no free-form variable, because a variable is filled from that document
at send time (see `DESIGN_DECISIONS.md`).

**Variables follow the text.** The controller keeps one `template_variables` row per distinct
`{{name}}` in the header and body, preserving the example typed for a name that is still there.
`TemplateVariablesField` shows each one by its field label and asks only for the example Meta
reviews the template with: rows are never added, removed or reordered by hand. `variable_field` is set on
save to the variable's own name when it is a field of the reference DocType.

**Preview.** `TemplatePreview` renders through `TemplateContent`, the component a sent template
renders with, fed the text with the examples substituted. It is the message, not a phone around
it, and it is a view of its own rather than a split, so the form keeps its width.

`header_media` uploads through `@framework/ui`'s default transport (`upload_file`). A media
header still needs a Meta upload handle to push, which only the sync path sets today, so a
template created here with a media header will be refused by Meta until that lands.

#### Flow buttons

A button of type Flow gets a section of its own below the buttons grid, titled by the button's
text, holding one `FlowButtonEditor`. The editor is a Part: it draws the three groups (the Flow,
its Flow inputs, its Response actions) and no container, so a host that lays the template out
differently mounts it wherever it likes:

```vue
<FlowButtonEditor :controller="template" :button="row" :disabled="!template.editable" />
```

It writes to the row in place, as a grid cell does: `flow`, `flow_screen`, `flow_icon`,
`flow_action`, and `flow_inputs` and `flow_response_actions` as JSON strings in the shapes the
server validates. Nothing else is written.

**Everything it lists comes from the controller.** `template.flows` is the Flows of the account's WhatsApp Business Account,
`template.outline(flow)` one Flow's screens and answers, and `template.inputSourceFields()` and
`template.mappableFields()` the field pickers (`get_input_source_fields` and
`get_mappable_fields` in `whatsapp/mapping.py`). Each is a `Loaded` value cached per key, so
switching between Flow buttons or rows does not fetch again. `reload()` clears these caches, so a
reloaded form shows freshly synced Flows. A failed load stays where it
happened: the Flow list and the outline say so in the Flow group, a field picker inside its
popover, each with a Retry.

**Errors from save** come back through `template.save()` and show under the form, as for every
other field. A mapping whose answer the current Flow no longer sends shows an amber warning on
its line and on its collapsed row; the server warns about it too, without refusing the save.

**Links to the Flows.** `@new-flow="() => …"` shows "New flow" under the Flow picker's options
(only when the template has an account), and `@manage-flows="() => …"` shows "Manage Flows" there
too. The host opens `NewFlowDialog`, or takes the user to its Flows list. A published Flow can't be
edited, so the editor has no link into the builder for the chosen Flow; "Preview" opens the
Flow's phone preview in a dialog instead. Leave a listener off and its link is not drawn, so a
host that can't create Flows passes no `@new-flow`. They are props (`onNewFlow`, `onManageFlows`),
not emits, so the editor can tell whether anyone listens. `TemplateForm` takes the same two and
passes them to every editor. After a Flow is created, call `template.refreshFlows()`: it fetches
the Flows and the outlines again in place, keeping each one's data until the answer comes and
keeping the form's unsaved edits (`reload()` would drop them).

```vue
<TemplateForm
  :controller="template"
  @new-flow="creating = true"
  @manage-flows="showFlowsList"
/>
```

**Chrome** is one `chrome` prop (`FLOW_BUTTON_CHROME` lists every key and its English default),
not a prop per string: the editor has some sixty strings. `TemplateForm` passes its own
`flowChrome` prop on to every editor.

### The Flow builder

Three Parts and two controllers, in `components/FlowBuilder` (also exported as
`@whatsapp/ui/FlowBuilder`). They call the methods in `whatsapp/flows/builder_reads.py`,
`authoring.py` and `manage.py` through `frappeFlowApi`; pass your own `api` to either
controller to point them elsewhere.

```vue
<script setup>
import { FlowList, NewFlowDialog, FlowBuilder, useFlowList, useFlowBuilder } from "@whatsapp/ui"

const flows = useFlowList({ account: "Sales Line" })   // get_flow_list, create_flow, delete_flow, sync_flows
const builder = useFlowBuilder({ name: flowName, canWrite })  // get_flow_for_builder, save_flow, publish_flow, copy_flow
</script>

<FlowList :controller="flows" can-write @new="creating = true" @open="openBuilder" />
<NewFlowDialog v-model:open="creating" :controller="flows" account="Sales Line" @created="openBuilder" />

<Dialog size="6xl" bare :dismissible="false">
  <div class="h-[calc(100vh-6rem)]">
    <FlowBuilder :controller="builder" @close="closeBuilder" @copied="openBuilder" />
  </div>
</Dialog>
```

- **`FlowList`** draws the title, the table, its skeleton, its empty state and a load error with
  Retry. It emits `open(name)` and `new`. With `can-write` it also draws New (solid in the header,
  subtle in the empty state), Sync (when the controller has an account), and a ⋯ menu on each
  row with Edit and, on a Draft, Delete: Delete asks with `dialog.danger`, then calls `delete_flow`
  and reloads the list. A refusal, such as templates still using the Flow, shows in the dialog.
  Without `can-write` the list
  is read only. The host decides `can-write` from the user's permission; the server checks it again.
  An empty list hides its search, filter and Sync, and offers New and Sync in the empty state.
  With `hide-header`, the title, description and the solid New are left out, for a host that
  draws them in its own header. The screen has one solid button either way: the list's own
  header New, or with `hide-header` the host's.
- **`NewFlowDialog`** asks for the name, the categories and a starting point (Blank, or a copy
  of a listed Flow, which is `create_flow` with `clone_from`). `FlowNameError` and
  `FlowCategoriesError` show on their field; other errors under the form. It emits
  `created(name)`.
- **`FlowBuilder`** fills the box the host gives it with Meta's playground layout: our header
  (the "Flows" breadcrumb, the name, status and save state; the problem count and Publish on the right), then two equal
  columns. On the left, **Screens** (the list order is the journey; drag by the grip, ✕ with
  Undo in a toast, "+ Add new", Opt-in "Read more" screens indented under their parent) and
  **Edit content** (an accordion: Screen title, the components, Button; "Add content ▾" with
  Meta's groups). On the right, the preview column. It emits `close` from the "Flows"
  breadcrumb or Escape, after it saves what is pending (it asks only when that save fails), and
  `copied(name)` (after "Make a copy" on a read-only Flow). It needs
  frappe-ui's `<Dialogs />` and `<ToastProvider />` mounted.

**Navigation is the list order**, as in Meta's playground: each screen's button goes to the next
screen and the last one finishes the form. Adding, moving and deleting screens rewires the
buttons (`addScreenInJourney`, `moveScreenInJourney`, `deleteScreenInJourney`). A Flow whose JSON
says otherwise (jumps, more than one ending, navigation in Advanced blocks or a
`routing_model`) is kept exactly as written; its Button rows say where they go, read only.

**The controller owns the state.** `useFlowBuilder` returns a `BuilderSession`: `model`,
`dirty`, `saveState` (`saved`, `saving`, `failed`, `conflict`), `problems` (the model's rules,
run 300 ms after an edit stops, plus Meta's `validation_errors` located on the blocks),
`errorCount` (Publish waits for it to be 0), `selection` and `readOnly` (any status but Draft,
or `canWrite: false`).

**A user without write permission sees every Flow read only.** Pass `canWrite: false` to
`useFlowBuilder` when the user can read `WA Flow` but not write it (it defaults to `true`). The
builder then never saves, has no Publish and no "Make a copy", and a Draft shows "You can view
this Flow, but you don't have permission to change it." in place of the status banner. The
server refuses the writes anyway; this keeps the user from editing into a save that fails.

**Escape** closes the builder even when the host's Dialog marks the key handled (a
non-dismissible frappe-ui Dialog prevents every Escape). It is ignored while a dialog, menu or
listbox opened after the builder is open; a host dialog under the builder, such as CRM's
Settings, does not count. Escape in a text field does not close the builder.

**It saves by itself.** 1500 ms after the last edit the session calls `save_flow`, which stores
the Flow and uploads it to Meta. One save runs at a time; edits made during it are saved once
more after it. Each save sends the `modified` it holds and keeps the one that comes back. Meta's
validation errors are a normal save result, not a failure. A `TimestampMismatchError` sets
`conflict`, stops saving and shows "Changed in WhatsApp Manager" with Reload. Any other failure
shows "Couldn't save · Retry"; `save()` retries at once, and the next edit saves again. A
read-only Flow is never saved. `flush()` saves what is pending at once and resolves to `true`
when everything is saved; Publish, closing, "Make a copy" and Edit JSON's Apply wait for it.
When the host unmounts the builder without closing it, the session starts the pending save and
does not wait for it. To block navigation until it is saved, `await controller.flush()` in a
route-leave guard.
Publish is the one primary button: it is off while there are errors, and it saves, confirms,
then publishes. Every edit replaces `model` through the model's pure
operations, so the session is plain TypeScript and is tested without a DOM.

**Asks before it changes a template's mapping.** Renaming an answer key that `used_keys` lists,
and turning off prefill on a key in `used_inputs`, ask first. A question's answer key follows
its text while the key is still the generated one and no template maps it.

**Chrome** is one `chrome` prop on each Part; `FLOW_BUILDER_CHROME` lists every key with its
English default. "This field cannot be empty" is in the chrome; other problem messages come
from the model's rules and are English only.

**The preview** is a WhatsApp-like phone in WhatsApp's own colours (one token map,
`preview/phoneTokens.ts`), not the host's theme. It shows the selected screen and catches up
300 ms after typing stops. `${data.x}` text shows the screen's `__example__`, `${form.x}` the
answer or `[its label]`. Clicking a component opens its row on the left; the row being edited
gets a gray ring. The toolbar has Copy Flow JSON (works with problems too) and ⚙: Interactive
mode, Theme (Light, Dark, the phone only) and Edit JSON (a dialog;
Apply parses, and a parse error keeps it open at its line). The settings are
`session.preview` / `session.setPreview()`. Interactive mode is `PreviewRun`
(`preview/interactive.ts`, plain TypeScript): the screen, the answers, what each button
passed on; required questions gate the button; the last screen shows "Sent" with Restart.
Below 720 px of builder width the preview leaves the columns and opens from a Preview button
over them.

Not built yet: renaming the Flow (its name in the header is read only), undo beyond a deleted
screen.

### Sending a template

`TemplateSelector` is the picker: a search, a category filter, a grid of the approved templates
and a Send button. It fetches, previews and sends by itself, and emits `sent` with the new
message's docname. It draws no dialog or title, so wrap it in your own.

```vue
<script setup lang="ts">
import { TemplateSelector } from "@whatsapp/ui";
</script>

<template>
  <Dialog v-model:open="show" title="WhatsApp Templates" size="4xl">
    <template #default>
      <TemplateSelector
        reference-doctype="HD Ticket"
        :reference-docname="ticket.name"
        :to="phone"
        :filters="{ name: ['in', allowed] }"
        @sent="show = false; messages.reload()"
      >
        <template #actions><!-- sits right of the search and filter --></template>
        <template #empty><!-- replaces "No approved templates" --></template>
      </TemplateSelector>
    </template>
  </Dialog>
</template>
```

- **`reference-docname`** fills each card's mapped variables from that document on the server,
  as the sent message will be. Unmapped ones stay as `{{1}}`.
- **`to`** is the recipient: a `WA Profile` name or a phone number. Pass the profile when you
  have one, such as the sender of the conversation's last incoming message. A profile is one
  contact on one business number, so it is used as is. A phone number goes out on the number
  the server picks for the conversation; when the app owns several and none is decided yet,
  pick one with `useMessages().account` (see [Choosing the number](#choosing-the-number)) and
  pass it to `useTemplates({ account })`. While `to` is empty, Send is
  disabled and the footer says "Add a phone number to send a template."
- **`#actions`** sits right of the search and the category filter, for a host's own buttons
  such as Create. **`#empty`** replaces the state shown when no template is approved yet; a
  search or filter with no match keeps the built-in "No matching templates".
- The search box takes focus when the selector mounts, so opening its dialog lets you type.
- **`filters`** narrows the templates in the query. It cannot bring back what the reference
  doctype or the Approved status leave out.
- The two controllers are independent, so a send does not refresh the conversation by itself.
  (With a socket wired up the realtime event does it for you.)

For a picker of your own, `useTemplates()` fetches and sends, and `TemplateContent` draws one
template, as each card of the selector does.

A template's buttons can include **Flow** buttons. `TemplateButtons` picks a Flow button's icon
from `flow_icon` (Document, Promotion or Review), or draws a form icon when it is empty.

`TemplateContent` is the template-side counterpart of `MessageBubble`, and the bubble's own
template branch renders through it — so a preview cannot drift from the message it becomes.
Feed it a `WhatsAppTemplate`'s `header_text`/`message`/`footer`, or a sent
`WhatsAppMessage`'s `header`/`template`/`footer`.

`body-class` is for a fixed-height card of your own: only the body scrolls, so the footer and
buttons stay pinned rather than being clipped by a long body.

### Roll your own input

The same controller, no `MessageInput`:

```vue
<script setup lang="ts">
import { useMessages } from "@whatsapp/ui";

const props = defineProps<{
  doctype: string;
  docname: string;
  contactName: string;
  phone: string;
}>();

const messages = useMessages({
  references: () => [[props.doctype, props.docname]],
  to: () => props.phone,
});

async function submit() {
  // send() applies the empty-send guard itself and returns null when there was nothing
  // to send, no recipient, or the call failed — see `messages.error`.
  await messages.send();
}
</script>

<template>
  <div v-if="messages.replyTo">
    Replying to {{ messages.replyTo.direction === "Incoming" ? contactName : "You" }}
    <button @click="messages.clearReply()">×</button>
  </div>
  <!-- MessageInput sends on enter or cmd/ctrl+enter, leaving shift+enter to break the line -->
  <textarea v-model="messages.draft" @keydown.enter.exact.prevent="submit" />
  <button :disabled="!messages.canSend" @click="submit">Send</button>
</template>
```

A controller you hold directly can be written straight (`messages.draft = "hi"`, because it is
`reactive`); one arriving through `v-bind` is read-only, which is what `setDraft` is for.

If you build your own media flow, stage the upload with `attach(file, type)` and send the
caption as an **override** rather than writing it into the draft — the draft is whatever the
user has typed in the box, and a caption typed in a preview dialog is a different message:

```ts
async function sendMedia(file: MediaFile, caption: string) {
  messages.attach(file, "image");
  await messages.send({ message: caption });
}
```

The empty-send guard applies to whichever body wins, so an attachment with no caption still
sends and a bare empty text send still returns `null`. `buildPayload(overrides?)` exposes the
same assembly if you want to inspect what would go out; it never sends.

### Flows

`MessageBubble` draws two more kinds of Message, from fields `get_messages` already returns:

- A **Flow send** (`flow` on an outgoing, non-template Message) is its body plus the button the
  contact saw (`flow_cta`), drawn by `TemplateButtons`. The Flow's name (`flow_name`) is in the
  footer, outside the body.
- A **Flow response** (`flow_answers` set) draws the answers through the `FlowAnswers` Part, as
  label and value lines in a fixed label lane, with `flow_name` as a heading. The Quote of its
  send shows even when the response arrived without a context id, because the server falls
  back to the send it was matched to.

The new Chrome is `flowSubmittedLabel`, `flowSensitiveLabel`, `flowYesLabel`, `flowNoLabel`,
`flowOneFileLabel` and `flowFilesLabel` (`{0}` is the count), on `MessageList` and
`MessageBubble`. `FlowAnswers` takes the same strings without the `flow` prefix.

### `useMessages`

```ts
const messages = useMessages({
  references, // [doctype, docname] pairs — the conversation's scope
  to, // recipient: a WA Profile name or a phone number
  initialDraft, // optional: text the draft starts with
});

// controller (a reactive object):
// messages, loading, sending, error, serviceWindow, reload, send, react,
// draft, pendingMedia, pendingType, replyTo, canSend,
// setDraft, setReplyTo, clearReply, attach, clearAttachment, buildPayload, reset,
// account, accounts, chosenAccount, needsAccount, chooseAccount, clearAccount
```

`references` and `to` each accept a plain value, a ref, or a getter. Pass a getter (or a ref)
whenever they can change — the conversation refetches when the reference list changes.

**`references[0]` is where a send attaches.** Extra references only widen the read. So a CRM
Deal that should also show the messages of the Lead it was converted from passes both, and new
messages still land on the Deal:

```ts
import { computed } from "vue";
import type { MessageReference } from "@whatsapp/ui";

const references = computed<MessageReference[]>(() => {
  const list: MessageReference[] = [["CRM Deal", props.deal]];
  if (props.lead) list.push(["CRM Lead", props.lead]);
  return list;
});

const messages = useMessages({ references, to: () => props.phone });
```

`messages` is sorted oldest-first across every reference: each one is read by its own query,
so the rows arrive grouped, and a conversation is one chronological run through all of them.

A send is optimistic. The message joins `messages` at once with a Sent tick, and the composer
is cleared, so the next message can be typed and sent straight away; `sending` is true until
every send in flight has landed. Sends go out one at a time, in the order they were made. When
a send lands, the reload replaces the placeholder with the real row, so its later Delivered and
Read ticks, or a Failed state with WhatsApp's error, arrive the way they do for any other
message. Only a request that fails outright drops the placeholder: the error is on `error`,
and a text send goes back in the box if the box is still empty.

`serviceWindow` is Meta's 24-hour customer service window, `{ status, expiresAt }`, worked
out from the latest message in the loaded conversation, `null` until it has loaded, and
re-evaluated at the instant it lapses. `status` is `unopened` while the conversation is
empty, `open` for 24 hours from the latest message in either direction, then `closed`.
`MessageInput` shows a banner above the box while the window is not open — `windowClosedLabel`
or `windowUnopenedLabel` — but leaves the field and the send live: the status is a guess from
the loaded rows, and a send Meta really refuses comes back as a send error. The window is
only as wide as `references`: a message on a document outside them does not count here.

`error` holds the last failure of the fetch, a send or a reaction, and is `null` while
healthy. The verbs never throw — they return `null` — because this package has no notification
surface of its own and a host's is its own choice. Render `error` where your app renders
errors.

`useMessages()` injects, so it must be called during `setup()`.

#### Choosing the number

The server decides which of the app's numbers a conversation uses (`get_conversation`): the
one it already runs on, or the app's only number. Only a first message, when the app owns
several numbers, is the user's choice. Then `needsAccount` is true and `accounts` lists them;
`chooseAccount(name)` picks one for the next send (`chosenAccount`), and `clearAccount()` takes
it back. After the first send the server has decided, so `account` holds the number,
`chosenAccount` is `null` and nothing asks again. Show no number anywhere after that.

An app can mark one of its numbers as the **default** (`WA Account.is_default`, or "Set as
default" in the accounts list). A first message then starts on it as if chosen:
`defaultAccount` names it, `chosenAccount` holds it, and `clearAccount()` still shows the cards.
When `canSetDefault` is true, `AccountChooser` offers "Use this number by default"; bind its
`set-default` event to `setDefaultAccount(name)`.

A conversation with no messages yet can only start with a template, so show no composer
until the first message exists: an empty state with a button that opens the template picker
(see [Sending a template](#sending-a-template)), passing it `messages.account`.

```vue
<template>
  <AccountChooser
    v-if="messages.needsAccount"
    :accounts="messages.accounts"
    :recipient-name="lead.name"
    :default-account="messages.defaultAccount"
    :can-set-default="messages.canSetDefault"
    @set-default="messages.setDefaultAccount"
    @choose="messages.chooseAccount"
  />
  <div v-else-if="!messages.messages.length && messages.account">
    <Button label="Send Template" @click="showTemplates = true" />
  </div>
  <template v-else>
    <MessageList :messages="messages.messages" />
    <MessageInput v-bind="messages" />
  </template>
</template>
```

`AccountChooser` is a grid of cards, each a button with the number's photo (or initial), name
and phone number, at most 28rem wide and centred. It draws no side padding: give it the gutter
of the conversation around it. Its labels are English-defaulted props. The way back to the
chooser is the host's: a ghost back button beside its own conversation header, shown while
`chosenAccount` is set, calling `clearAccount()`.

### `useTemplates`

```ts
const templates = useTemplates({
  referenceDoctype, // decides which templates are offered
  referenceDocname, // optional: the document a sent template attaches to and fills from
  to, // optional: default recipient for sendTemplate()
  filters, // optional: frappe.get_all filters that narrow the offering
  account, // optional: the number to send from, such as useMessages().account
});

// controller (a reactive object):
// templates, loading, error, reload, sendTemplate, createTemplate
```

Kept apart from `useMessages()` because a template send composes nothing — the body is
rendered server-side from the reference document — and because the offering is a property of
the DocType, not of the conversation. `sendTemplate(name, { to?, referenceDocname? })` returns
the new message's docname or `null`; `createTemplate(fields, accountName)` creates a
`WA Template` and pushes it to Meta, then refreshes the list (a new template is not
sendable until Meta approves it, so it will not appear yet).

### Who wrote a message

One conversation can hold several writers: a deal's thread also shows the messages of the lead
it came from, and a second contact can write from another number. So each incoming message
names its own writer, from its WA Profile (`to`): `sender_name` (the name the contact set in
WhatsApp, `""` when WhatsApp sent none) and `sender_phone`.

`MessageList` names the writer over the first incoming message of each **run**. A run ends at
another writer, an outgoing message or a day separator. A reply's quote names the writer of
the message it quotes. The name is the first one set of:

- `getSenderName(message)`: the host's name for the writer, such as the contact whose number
  wrote (CRM). Return `""` to fall through.
- `sender_name`, then `sender_phone`.
- `senderName` (default `"Contact"`).

`Outgoing` → `youLabel` (default `"You"`). The `sender` slot (`{ message, label }`) replaces the
plain name, for example with a hover card:

```vue
<MessageList v-bind="messages" :get-sender-name="contactName">
  <template #sender="{ message, label }">
    <PersonCard :phone="message.sender_phone">{{ label }}</PersonCard>
  </template>
</MessageList>
```

`MessageInput` takes the same `getSenderName` and names its reply preview the same way. A host
that passes only `senderName` now sees it only as the last fallback. The reaction tooltip
(`reactedByLabel`) still uses `senderName`. All three components prefix a quoted name with `replyingToLabel` (default
`"Replying to"`).

### Realtime

`useMessages()` resolves the host's **existing** socket.io connection and subscribes to the
app's `whatsapp_message` event, reloading when the event names one of its references. That
covers an inbound message, a status change, and another agent's send.

It never calls frappe-ui's `initSocket()`: that opens a *new* connection, and a second one
alongside the host's would mean duplicate room joins and doubled events. What it reads is the
`$socket` global frappe-ui's own plugin sets, so a host using that plugin needs no extra
wiring.

The app publishes that event to each reference **document's** room rather than site-wide, so
the controller joins every reference's room — the socket server checks read permission on the
document before joining, which is what keeps the event off other users' connections. Rooms
belong to the connection, not to the controller, and the server's `doc_unsubscribe` leaves
outright, so they are held through `subscribeToDoc` from `@framework/ui`: the room is left only
when its last holder releases it, whether that holder is another controller or a host's
`ActivityTimeline` on the same document. The holds follow the reference list when it changes
and are released on effect-scope dispose along with the handler, so a controller held longer
than a component is still cleaned up correctly. After a reconnect the rooms are rejoined and
the conversation is refetched once, since nothing that arrived while disconnected was buffered.

Expose the socket at your app root with `provide("socket", socket)` (`"$socket"` and an
`app.config.globalProperties.$socket` global are also read). **With no socket the subscription
is skipped entirely** — everything else works, the conversation just refreshes only on the
controller's own writes and on `reload()`.

### Finding rows in the DOM

`MessageList` takes a `rowClass`, applied to every message row, for a host that has to locate
rows itself:

```vue
<MessageList :messages="messages.messages" row-class="activity" />
```

CRM needs this: `Activities.vue` collects `.activity` elements to position its scroll, and
WhatsApp rows have to be among them. The class name is the host's, so it is passed in rather
than baked into the package.

### Exposed methods

`MessageInput` exposes `focus()`, and focuses itself whenever `replyTo` becomes set.

### Attaching a file

Three ways in, all landing on the same preview dialog: the attach menu, a **drop** anywhere on
the composer, and a **paste** carrying a file. Pasting text is still a paste. `sendLabel` is
the send button's tooltip and accessible name — the button is icon-only, and the keyboard hint
is rendered as a `<kbd>` in that tooltip with the modifier detected from the platform, so do
**not** append it to the label yourself.

### Host controls in the input

`MessageInput` is one control, not a field beside a button row: the reply preview and the
actions both sit **inside** the bordered box, so they share its focus ring and its drop
target. The `leading-actions` slot is
rendered at the start of that action row — before the attach and send buttons — for controls
that are the host's rather than the package's. Leave the icon's colour to the `Button`, as the
built-in two do, so the row stays uniform:

```vue
<MessageInput v-bind="messages" :sender-name="contactName">
  <template #leading-actions>
    <Button variant="ghost" :tooltip="__('Send Template')" @click="showTemplates = true">
      <template #icon>
        <span class="lucide-layout-template size-4.5" aria-hidden="true" />
      </template>
    </Button>
  </template>
</MessageInput>
```

CRM uses it for the template picker, since the picker itself is host chrome — see
[Sending a template](#sending-a-template).

### Host actions on a message

`MessageList`'s `actions` slot renders after the reply and react buttons of each bubble, with
the same hover reveal, and gets the row's `message`. Render nothing for messages it doesn't
apply to:

```vue
<MessageList v-bind="messages">
  <template #actions="{ message }">
    <Button v-if="linkFor(message)" variant="ghost" size="xs" :route="linkFor(message)">
      <template #icon>
        <span class="lucide-arrow-up-right size-4" aria-hidden="true" />
      </template>
    </Button>
  </template>
</MessageList>
```

### Where a `class` lands

`MessageInput`'s reply preview sits **inside** the composer's border, above the field, so there
is only one box for a host to inset. **It draws no page padding of its own**, so a `class` is
where a host supplies its gutter; it lands on the root above the composer. (The preview was
once a separate card floating above the box, which left the two to be kept flush by hand.)

`MessageList` inherits attrs normally, so a `class` lands on the list root. It is bound with
explicit props rather than `v-bind="controller"`, which is what makes that safe: spreading the
controller onto it would land the verbs as fall-through attrs and stamp function-valued
attributes into the DOM.

## What a host still needs to know about the data

The server returns the view model directly: `get_messages` folds reactions onto their targets,
renders template bodies, resolves reply quotes, joins `File` for attachment name and size, and
reduces Meta's raw failure payload to a human sentence. There is nothing to derive on the
client and nothing to rename.

Two things do not come from a column, and a host writing its own rendering needs them:

- **`status` is Title Case.** `Pending` / `Sent` / `Delivered` / `Read` / `Failed`, exactly as
  stored. Do not lowercase it at any boundary — the tick renderer compares against these
  literals, and `Pending` (the DocType default) deliberately renders no tick.
- **Render kind comes from `mime_type`.** `contentTypeFromMime()` maps an `image/`, `audio/` or
  `video/` prefix to that kind, any other MIME type to `document`, and no MIME type at all to
  `text`. There is no stored column behind it and nothing to override.

## Backend

Requires the `whatsapp` app on the site: the controllers call these whitelisted methods
directly. The components themselves are pure UI and render whatever they are handed, but the
batteries-included path assumes the endpoints are there.

From `whatsapp.whatsapp.api.messages`:

```
get_messages(references)
send_message(to, message, attach, content_type, reply_to, reference_doctype, reference_docname)
react_to_message(message, emoji)
send_template(template, to, reference_doctype, reference_docname)
```

From `whatsapp.whatsapp.doctype.wa_template.wa_template`:

```
get_sendable_templates(reference_doctype, reference_docname, filters)
create_template_and_push(doc_data, account_name)
```

The settings panel also calls these, from `whatsapp.whatsapp.doctype.wa_account.wa_account`:

```
get_settings_permissions()
get_account_usage(account)
check_webhook_subscription(account)
subscribe_webhook(account)
unsubscribe_webhook(account)
ensure_webhook_subscription(account)
```

`get_settings_permissions` and `get_account_usage` run the host's `whatsapp_access_guard`
hooks.

`references` travels as a **JSON string** — the app validates whitelisted arguments against
their type annotations, and that parameter is annotated `str`, so a raw array is rejected
before the method runs. `useMessages()` stringifies it for you.

Realtime updates listen on the `whatsapp_message` event, published by
`WA Message.notify_change()` with the reference doctype and docname, on that document's
room.

### Security

The endpoints guard on the **reference document**: every `[doctype, docname]` pair handed to
`get_messages` is checked for existence and `has_permission("read")`, and the write endpoints
check the message and its reference the same way.

The WhatsApp app has **no role model of its own yet** (its open gap
[#10](https://github.com/ps173/frappe-whatsapp/issues/10) — everything else requires System
Manager). So this check is *orthogonal* to a host's role policy, not a superset of it: passing
it says the caller may read the deal, not that the caller is allowed to use WhatsApp at all.

A host with its own policy registers a guard in its `hooks.py`:

```python
whatsapp_access_guard = ["crm.api.whatsapp.validate_access"]
```

Every endpoint listed above calls the registered guards before it does anything else, and a
guard throws to deny — `frappe.throw(_("Not permitted"), frappe.PermissionError)` is the usual
body. A guard takes no arguments: the reference document is already checked per call, so what
is left for the host to answer is the one question the app cannot, whether this user may use
WhatsApp at all. The app registers nothing itself, so an unregistered hook leaves the endpoints
exactly as they were.

### Managed doctypes

A host that creates records from incoming messages itself, rather than through Append action's
field mapping, declares those doctypes:

```python
whatsapp_managed_doctypes = ["CRM Lead", "CRM Deal"]
```

`process_append_to` skips an account whose `append_to` is one of these doctypes. The host then
sets the message's reference itself (in a `WA Message` `validate` or `before_insert` doc event)
when the account's `append_to` is its doctype. `get_managed_append_doctypes` returns the list
to the account form.

## Conventions

- `.vue` files are **tab-indented, width 4**, per the repo `.editorconfig`. Prettier runs
  in pre-commit and reads that config, so write tabs.
- `.ts` files are **2-space** — the editorconfig glob does not cover `*.ts`, so prettier's
  default applies.
- No build step and no `tsconfig.json`. The consuming host typechecks this source.

## Design decisions

Three choices that look odd without their reasoning.

**The view model uses the DocType's own fieldnames.** CRM's old endpoint returned a dialect
of its own — `direction` as `type`, `media_url` as `attach`, `whatsapp_template` as
`template`, `status` lowercased — built by popping the real fieldnames off each row. The
renames were undocumented and lossy: `mime_type` never reached the client, and `template`
held a docname in one place and rendered prose in another. This package takes the WhatsApp
app's fieldnames unrenamed, and since the endpoint filling them is now the app's own, the
contract and the query behind it share one vocabulary. Keeping that dialect would have
encoded one host's history into a shared package; a shim to undo it would have been a
translation layer nobody deletes.

A pure DocType shape isn't achievable, and `types.ts` says so rather than pretending:
`reactions[]`, `file_name`/`file_size`, the rendered `template`/`header`/`footer`/`buttons`
and the `reply_*` fields need reaction folding, a `File` join, variable substitution and
linked-document resolution. The interface is split into two labelled groups — **DocType
fields** and **server-derived** — because which group a field is in tells you where to look
when it's wrong.

**Host-specific data arrives as arguments, not hooks.** Two things in the old endpoints
genuinely were CRM-specific. The obvious fix was `frappe.get_hooks` callbacks; both are
better as arguments.

`get_from_name()` was deleted rather than hooked. It reads only the reference
doctype/docname, so across a whole fetch it resolves to *one string* — and the rule it feeds
(outgoing → "You", incoming → the contact) is presentation the client can already decide
from `direction`. A hook would have bought indirection to compute a known constant. It's the
`senderName` prop now, and `from_name`/`reply_to_from` are gone from the wire. The later
`sender_name`/`sender_phone` are not that field back: they come from each message's own WA
Profile, not from the reference, and differ within one conversation.

The Deal→Lead union became the `references` argument. A host decides what a conversation
spans; the endpoint checks `has_permission("read")` on every pair it's handed. That's
*stronger* than a hook — a registered resolver is trusted to return a safe scope, an
argument is assumed hostile and checked.

**`frappe-ui` is a peer, never a dependency** — see the section above for the failure mode.
Worth stating plainly because the work started from "add frappe-ui to the whatsapp app" and
the answer was the opposite.

**A note on `FP2`.** `@framework/ui`'s PHILOSOPHY scopes FP2 ("the host owns fetching") to
*list-view controls* — SortBy, Filter, ColumnSettings, QuickFilter. It does not forbid a
composable from fetching, and the closest precedents do exactly that: `useNotifications`
owns a `createListResource`, `useActivityTimeline` a `createResource`. Reading FP2 as a
blanket rule is what kept this package fetch-free for longer than it should have been.

## Not included

- **No emoji picker.** Reactions are a fixed six-emoji bar (`REACTION_EMOJIS`, overridable via
  `reactionEmojis`). Typing emoji is the OS keyboard's job.
- **No i18n.** Every user-facing string is an English-defaulted prop — `placeholder`,
  `youLabel`, `replyLabel`, `emptyLabel`, and so on. Pass your own translations in.
- **No toasts or error dialogs.** Failures are surfaced on the controller's `error`; where an
  app shows errors is the app's decision.
- **No template picker.** `TemplateContent` renders one template; the container, the search
  and the grid are host layout. See [Sending a template](#sending-a-template).
- **No socket of its own.** `useMessages()` uses the host's, via `provide("socket", …)` or a
  `$socket` global; without one, live updates are simply off.
- **No scroll container, and so no autoscroll or jump-to-latest.** `MessageList` is
  layout-neutral; the host owns the element that scrolls. Where a host puts several kinds of
  activity in one feed, scroll behaviour belongs to that feed rather than to WhatsApp — see
  [CONTEXT.md](CONTEXT.md#design-decisions).
- **No avatars.** `MessageList` has an `avatar` slot (`{ message, startsRun }`) that renders
  nothing, and reserves no width, unless a host fills it: this package knows a writer's name
  and number, not a contact record.
- **No message grouping.** Consecutive messages are not merged; the list draws a **day
  separator** and the writer's name over each run, nothing more.

## Types

From `@whatsapp/ui` (or the `./Messages` subpath): `WhatsAppMessage`, `WhatsAppTemplate`,
`WhatsAppReaction`, `WhatsAppTemplateButton`, `WhatsAppDirection`, `WhatsAppStatus`,
`WhatsAppContentType`, `MediaFile`, `MessageReference`, `SendMessagePayload`, `ReactPayload`,
`WhatsAppFlowAnswer`, `WhatsAppFlowStatus`, `FlowAnswersProps`, `WhatsAppAccountOption`,
`AccountChooserProps`,
`UseMessagesOptions`, `MessagesController`, `UseTemplatesOptions`, `TemplatesController`,
`SendTemplateOverrides`, `MessageListProps`, `MessageBubbleProps`, `MessageInputProps`,
`TemplateContentProps`, `TemplateButtonsProps`.

From `./Account`: `WhatsAppAccount`, `AccountController`, `UseAccountOptions`,
`AccountFormProps`. From `./Template`: `WhatsAppTemplateDoc`, `TemplateVariableRow`,
`TemplateButtonRow`, `TemplateController`, `TemplateIndicator`, `UseTemplateOptions`,
`TemplateFormProps`, `TemplatePreviewProps`, `TemplateBodyEditorProps`, `FlowButtonEditorProps`,
`FlowButtonChrome`, `FlowInput`, `ResponseAction`, `ResponseActionKind`, `ResponseMapping`,
`FlowOutline`, `FlowOutlineAnswer`, `WhatsAppFlowOption`, `Loaded`.

From `./Settings`: `SettingsTab`, `SettingsPermissions`, `WhatsAppSettingsDoc`,
`WhatsAppSettingsController`. The list parts add `TemplateListRow`, `TemplateListApi`,
`TemplateFilters`, `TemplateSyncResult` (from `./Template`) and `AccountListRow`,
`AccountListApi`, `AccountUsage`, `WebhookState`, `AccountAction` (from `./Account`).

The generic helper components live beside them, under `./common`: `MediaPreviewDialogProps`,
`ReactionPickerProps`. `MediaKind` and `MediaAttachment` come from the package root.
