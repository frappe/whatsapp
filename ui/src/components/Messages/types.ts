/**
 * The `@whatsapp/ui` messages contract: what
 * `whatsapp.whatsapp.api.messages.get_messages` returns, under the DocType's own fieldnames.
 */

import type { MaybeRefOrGetter } from "vue";
import type { MediaFile, MediaKind } from "../../types";

export type { MediaFile };

/** "Outgoing" = sent by the agent, "Incoming" = by the contact. */
export type WhatsAppDirection = "Incoming" | "Outgoing";

/**
 * Title Case exactly as stored — never lowercase it. `Pending` is the initial state and
 * renders no delivery tick.
 */
export type WhatsAppStatus =
  | "Pending"
  | "Sent"
  | "Delivered"
  | "Read"
  | "Failed";

/** Derived from `mime_type` by `contentTypeFromMime()`; never stored, never overridable. */
export type WhatsAppContentType = MediaKind;

/**
 * One participant's reaction, folded onto its target by `get_messages`. Each side keeps at
 * most one, so a message has 0–2.
 */
export interface WhatsAppReaction {
  emoji: string;
  direction: WhatsAppDirection;
}

/** `WA Flow.status`, as stored. */
export type WhatsAppFlowStatus =
  | "Draft"
  | "Published"
  | "Throttled"
  | "Blocked"
  | "Deprecated";

/** Serves both a sent message's rendered buttons and an unsent template's preview. */
export interface WhatsAppTemplateButton {
  button_type:
    | "Quick Reply"
    | "URL"
    | "Copy Code"
    | "Phone Number"
    | "Voice Call"
    | "Flow";
  button_text: string;
  url?: string;
  phone_number?: string;
  // —— `Flow` buttons only ——
  /** the `WA Flow` docname, which is Meta's Flow ID */
  flow?: string;
  /** the entry screen the Flow opens on; empty means its first */
  flow_screen?: string;
  /** picks the button's icon; empty draws a generic form icon */
  flow_icon?: "" | "Document" | "Promotion" | "Review";
  flow_action?: "Navigate" | "Data Exchange";
}

/**
 * One answer of a Flow response, labelled from the Flow's outline. `value` is the raw JSON
 * value the customer submitted, and `null` when `masked`: a sensitive value never leaves the
 * server.
 */
export interface WhatsAppFlowAnswer {
  key: string;
  label: string;
  value: unknown;
  masked: boolean;
}

/**
 * A single message in the conversation. Which group a field is in tells you where to look
 * when it is wrong: a column, or something `get_messages` computed.
 */
export interface WhatsAppMessage {
  // —— `WhatsApp Message` DocType fields ——
  /** docname; also the DOM id a reply quote scrolls to */
  name: string;
  direction: WhatsAppDirection;
  creation: string;
  /** body text, or the caption of a media message */
  message?: string;
  status?: WhatsAppStatus;
  /** the contact's WA Profile: who an outgoing message went to, who an incoming one came from */
  to?: string;
  /** an incoming message's business number id, not the writer; empty on outgoing messages */
  from?: string;
  mime_type?: string;
  media_url?: string;
  is_template?: boolean;
  /** link to the `WhatsApp Template` used, when `is_template` */
  whatsapp_template?: string;
  /** WhatsApp's own message id; what `context_message_id` and reactions point at */
  message_id?: string;
  /** the `message_id` this message replies to (or reacts to) */
  context_message_id?: string;
  reference_doctype?: string;
  reference_docname?: string;
  /** JSON string of the variables used to render the template body */
  template_body_parameters?: string;
  /** JSON string of the variables used to render the template header */
  template_header_parameters?: string;
  /** set only on reaction rows; folded away into {@link reactions} by `get_messages` */
  reaction?: string;
  error_message?: string;
  /** the `WA Flow` a Flow send opened, or a Flow response answered */
  flow?: string;
  /** label of a Flow send's button, as the contact saw it */
  flow_cta?: string;

  // —— server-derived ——
  /** incoming only: the name the writer ({@link to}) set in WhatsApp; "" when WhatsApp sent none */
  sender_name?: string;
  /** incoming only: the writer's phone number, E.164 */
  sender_phone?: string;
  reactions?: WhatsAppReaction[];
  /** `File.file_name` for `media_url`; falls back to the URL basename when absent */
  file_name?: string;
  /** `File.file_size` in bytes */
  file_size?: number;
  /** body of the message this one replies to, quoted above the bubble */
  reply_message?: string;
  /** docname of the replied-to message — the scroll target for the quote block */
  reply_to?: string;
  reply_to_direction?: WhatsAppDirection;
  /** rendered template body, variables already substituted; shown when `is_template` */
  template?: string;
  /** rendered template header text */
  header?: string;
  footer?: string;
  buttons?: WhatsAppTemplateButton[];
  template_name?: string;
  /** `WA Flow.flow_name`, when {@link flow} is set */
  flow_name?: string;
  /** set on every Flow response, in the outline's order; empty when nothing was answered */
  flow_answers?: WhatsAppFlowAnswer[];
}

/** Which reference-document field fills one `{{variable_name}}` in a template's text. */
export interface WhatsAppTemplateVariable {
  variable_name: string;
  /** fieldname on the template's `reference_doctype`; empty when nothing fills it */
  variable_field?: string;
}

/** Exactly what `get_sendable_templates` returns, buttons and variables included. */
export interface WhatsAppTemplate {
  /** opaque docname, and what `sendTemplate` takes */
  name: string;
  /** what to display: the human-facing label */
  template_label?: string;
  /** Meta's template name, shared by every language variant */
  template_name?: string;
  /** template body, may contain unresolved `{{ variables }}` */
  message?: string;
  footer?: string;
  header_text?: string;
  header_type?: "Text" | "Image" | "Document" | "GIF" | "Video";
  /** DocType the template is bound to; empty for unbound templates */
  reference_doctype?: string;
  /** Meta language code, e.g. `en_US`. One template name has one record per language. */
  language?: string;
  /** Meta's category */
  template_type?: "Utility" | "Marketing" | "Authentication";
  /** child table, so it needs its own query — optional for a host supplying its own list */
  buttons?: WhatsAppTemplateButton[];
  /** lets a host preview the body with the reference document's values before sending */
  template_variables?: WhatsAppTemplateVariable[];
}

// —— outbound payloads ——

/**
 * Assembled by {@link MessagesController.buildPayload}. Carries no `to` or reference: those
 * are conversation scope, supplied once as {@link UseMessagesOptions}.
 */
export interface SendMessagePayload {
  /** typed body, or the caption when `attach` is set; may be empty for a bare attachment */
  message: string;
  /** `file_url` of the uploaded media */
  attach?: string;
  contentType: WhatsAppContentType;
  /** docname of the message being replied to */
  replyTo?: string;
}

/** Emitted as `react` when a reaction is picked. */
export interface ReactPayload {
  messageName: string;
  emoji: string;
}

// —— component props ——

/**
 * The conversation. Layout-neutral — no scroll container, no padding — and inherits attrs.
 * Messages run flat in send order; the only structure imposed is a rule between calendar days.
 *
 * Emits: `reply` ({@link WhatsAppMessage} — hand it to `setReplyTo`), `react` ({@link ReactPayload}).
 * Slots: `avatar` (`{ message, startsRun }`) — renders nothing, and reserves no width, unless
 * supplied. `sender` (`{ message, label }`) — the writer's name over the first incoming Message
 * of each run; plain `label` unless supplied. `actions` (`{ message, windowOpen }`) — host
 * buttons beside the built-in ones.
 */
export type MessageBubbleVariant = "subtle" | "tinted";

export interface MessageListProps {
  /** oldest first, as {@link MessagesController.messages} holds them */
  messages: WhatsAppMessage[];
  /** first-load spinner; only meaningful while `messages` is empty */
  loading?: boolean;
  /**
   * last failure, as {@link MessagesController.error} holds it. Shown instead of the empty
   * state while there are no messages, so a failed fetch cannot read as an empty conversation.
   */
  error?: unknown;
  /** applied to every message row, for a host that needs to find rows in the DOM */
  rowClass?: string;
  /**
   * default "tinted": outgoing bubbles in green, the time and ticks inside the bubble (under
   * it when the message has buttons), and consecutive bubbles from one side drawn close
   * together. "subtle": gray bodies, the time and ticks under each bubble.
   */
  variant?: MessageBubbleVariant;
  /** default true; false drops each bubble's reply button, for a thread the host won't answer */
  canReply?: boolean;
  /** default true; pass `serviceWindow?.status === "open"`. False drops reply and react
   *  (Meta error 131047), not the `actions` slot */
  windowOpen?: boolean;
  /**
   * default false. True draws a phone's message menu: a long press on a bubble opens a
   * bottom sheet (react, reply, copy), and the hover buttons and right-click menu are off.
   * False: hover buttons, and right-click opens the same actions as a menu.
   */
  phone?: boolean;

  /**
   * The host's name for the writer of an incoming message, such as the contact whose number
   * wrote. Return "" to fall back to `sender_name`, then `sender_phone`, then `senderName`.
   * Names the run of messages it starts and any reply that quotes it.
   */
  getSenderName?: (message: WhatsAppMessage) => string;

  // — chrome (English defaults; override to translate) —
  /** default "Contact" — an incoming message's writer when nothing names them */
  senderName?: string;
  /** default "You" */
  youLabel?: string;
  /** default "Reacted by" */
  reactedByLabel?: string;
  /** default "Reply" */
  replyLabel?: string;
  /** default "Replying to" — prefixes the sender named in a bubble's reply quote */
  replyingToLabel?: string;
  /** default "Failed to send message" */
  failedMessageLabel?: string;
  /** default "React" — accessible name of the reaction trigger */
  reactLabel?: string;
  /** default "Copy" — the menu item that copies a message's text */
  copyLabel?: string;
  /** default "Copied" — toast after Copy */
  copiedLabel?: string;
  /** default "Couldn't copy. Select the text and copy it instead." */
  copyFailedLabel?: string;
  /** default "Message actions" — accessible name of the phone's message sheet */
  messageActionsLabel?: string;
  /** default "No messages yet" */
  emptyLabel?: string;
  /** default "Messages sent to and from this contact will appear here." — pass "" to omit */
  emptyDescription?: string;
  /** default "Could not load messages" — shown when {@link error} is set and there are none */
  errorLabel?: string;
  /** default "Today" — day separator label for the current day */
  todayLabel?: string;
  /** default "Yesterday" */
  yesterdayLabel?: string;
  /** default `["👍", "❤️", "😂", "😮", "😢", "🙏"]` */
  reactionEmojis?: string[];
  /** default "Form submitted" — a Flow response with no answers */
  flowSubmittedLabel?: string;
  /** default "Hidden: the form marks this answer as sensitive" — tooltip on a masked answer */
  flowSensitiveLabel?: string;
  /** default "Yes" — a Flow answer that is `true` */
  flowYesLabel?: string;
  /** default "No" */
  flowNoLabel?: string;
  /** default "1 file" — a Flow answer holding one uploaded photo or document */
  flowOneFileLabel?: string;
  /** default "{0} files" — `{0}` is the count */
  flowFilesLabel?: string;
}

/**
 * One bubble: the coloured body, plus the footer below it carrying the time, the delivery
 * tick and the reply action. Picks its body renderer from the message's content type.
 *
 * Emits: `reply` ({@link WhatsAppMessage}), `jump-to` (`name: string`) — the list owns the scroll.
 * Slots: `actions` — rendered beside the coloured body, next to the built-in reply button and
 * vertically centred on the bubble. The bubble owns the hover/focus reveal and the `Failed`
 * guard for the whole pair, so slot content needs neither.
 */
export interface MessageBubbleProps {
  message: WhatsAppMessage;
  /** default "tinted"; see {@link MessageListProps.variant} */
  variant?: MessageBubbleVariant;
  /** default "Contact" — used for anything `Incoming`; `youLabel` covers `Outgoing` */
  senderName?: string;
  /** default "You" */
  youLabel?: string;
  /** default "Reacted by" */
  reactedByLabel?: string;
  /** default true */
  canReply?: boolean;
  /** default "Reply" */
  replyLabel?: string;
  /** default "Replying to" — prefixes the sender named in the reply quote */
  replyingToLabel?: string;
  /** default "Failed to send message" */
  failedMessageLabel?: string;
  /** default "Form submitted" — a Flow response with no answers */
  flowSubmittedLabel?: string;
  /** default "Hidden: the form marks this answer as sensitive" — tooltip on a masked answer */
  flowSensitiveLabel?: string;
  /** default "Yes" — a Flow answer that is `true` */
  flowYesLabel?: string;
  /** default "No" */
  flowNoLabel?: string;
  /** default "1 file" — a Flow answer holding one uploaded photo or document */
  flowOneFileLabel?: string;
  /** default "{0} files" — `{0}` is the count */
  flowFilesLabel?: string;
}

/**
 * A Flow response's answers, as label and value lines on the surface it is drawn on: no card,
 * no borders. Labels sit in a fixed-width lane so values line up. Values are formatted for
 * reading (lists joined, booleans as Yes/No, uploads counted); a masked one is a fixed row of
 * dots with no reveal.
 */
export interface FlowAnswersProps {
  answers?: WhatsAppFlowAnswer[];
  /** a small heading above the answers; omitted when empty */
  flowName?: string;
  /** default "Form submitted" — shown when there are no answers */
  submittedLabel?: string;
  /** default "Hidden: the form marks this answer as sensitive" */
  sensitiveLabel?: string;
  /** default "Yes" */
  yesLabel?: string;
  /** default "No" */
  noLabel?: string;
  /** default "1 file" */
  oneFileLabel?: string;
  /** default "{0} files" — `{0}` is the count */
  filesLabel?: string;
}

/**
 * The button row under a template's body. Renders nothing when there are no buttons, and is
 * display only — what WhatsApp will show on the recipient's phone, so no clicks and no emit.
 */
export interface TemplateButtonsProps {
  buttons?: WhatsAppTemplateButton[];
}

// —— the messages controller ——

/** A `[doctype, docname]` pair naming a document messages hang off. */
export type MessageReference = [doctype: string, docname: string];

/**
 * Meta's customer service window: a free-form message reaches the contact only within 24
 * hours of their last message; outside it, only a template does. Derived from the loaded
 * conversation, so it is as wide as the references are.
 */
export interface CustomerServiceWindow {
  /** any message opens a window, so it is `unopened` only while the conversation is empty */
  status: "open" | "closed" | "unopened";
  /** when the window lapses, or lapsed; `null` while unopened */
  expiresAt: Date | null;
}

/** A number the app may send from, as `get_conversation` lists it. */
export interface WhatsAppAccountOption {
  /** the `WA Account` docname */
  name: string;
  account_name?: string;
  display_phone_number?: string;
  /** a private File URL; absent until Meta has returned one */
  profile_photo?: string;
}

/**
 * The setup screen for a first message when the app owns several numbers: one card per
 * number. Emits `choose` with the account's docname; bind it to `MessagesController.chooseAccount`.
 * With "Use this number by default" ticked it emits `set-default` first; bind it to
 * `MessagesController.setDefaultAccount`.
 */
export interface AccountChooserProps {
  /** `MessagesController.accounts` */
  accounts: WhatsAppAccountOption[];
  /** default "this contact" */
  recipientName?: string;
  /** default "Message {0} on WhatsApp"; `{0}` is the recipient's name */
  titleLabel?: string;
  /** default "Choose the number to send from. Replies come back to the same number." */
  descriptionLabel?: string;
  /** `MessagesController.defaultAccount`; its card carries a Default badge */
  defaultAccount?: string | null;
  /** `MessagesController.canSetDefault`; shows "Use this number by default" */
  canSetDefault?: boolean;
  /** default "Default" */
  defaultLabel?: string;
  /** default "Use this number by default" */
  setDefaultLabel?: string;
}

/** Options for `useMessages()`. Each may be a plain value, a ref, or a getter. */
export interface UseMessagesOptions {
  /** the conversation's scope; **the first pair is where a send attaches** */
  references: MaybeRefOrGetter<MessageReference[]>;
  /** recipient — a `WhatsApp Profile` name or a phone number; required to send */
  to: MaybeRefOrGetter<string | undefined>;
  initialDraft?: string;
  /**
   * while false, nothing is fetched and no realtime room is joined — for a host that mounts
   * the conversation on a site where the WhatsApp app may not be installed. Defaults to true
   */
  enabled?: MaybeRefOrGetter<boolean>;
}

/**
 * The controller returned by `useMessages()`. A `reactive` proxy — spread it with
 * `v-bind="messages"` and read members directly; destructuring drops reactivity.
 */
export interface MessagesController {
  /** the conversation, oldest first across every reference */
  messages: WhatsAppMessage[];
  /** a fetch is in flight; pair with `messages.length` for a first-load-only spinner */
  loading: boolean;
  /** a send is in flight. It does not block the next one: sends queue in the order made */
  sending: boolean;
  /** last failure of a fetch, a send or a reaction; `null` while healthy. Verbs never throw */
  error: unknown;
  /** the contact's window; `null` until the conversation has loaded */
  serviceWindow: CustomerServiceWindow | null;
  reload: () => Promise<void>;
  /**
   * Shows the message in `messages` with a Sent tick and clears the composer at once, then
   * resolves with the new message's docname once the server has it, or `null` when there was
   * nothing to send, no recipient, or the call failed. A media send keeps the draft.
   */
  send: (
    overrides?: Pick<SendMessagePayload, "message">
  ) => Promise<string | null>;
  /** returns the reaction message's docname, or `null` on failure */
  react: (messageName: string, emoji: string) => Promise<string | null>;

  // — the sending number —
  /**
   * The account a send goes out on: the conversation's, else the app's only one, else the one
   * chosen with `chooseAccount`. `null` while undecided.
   */
  account: string | null;
  /** the app's numbers to choose from; empty once the server has decided */
  accounts: WhatsAppAccountOption[];
  /** the number chosen for a first message; `null` when none is chosen or the server decides */
  chosenAccount: WhatsAppAccountOption | null;
  /** true while the record has no conversation and the app has numbers to choose from */
  needsAccount: boolean;
  chooseAccount: (name: string) => void;
  /** go back to choosing; only meaningful before the first message */
  clearAccount: () => void;
  /** the app's default number; a first message starts on it, as if chosen */
  defaultAccount: string | null;
  /** whether the user may change the app's default number */
  canSetDefault: boolean;
  setDefaultAccount: (name: string) => Promise<void>;

  // — composing —
  /** the text being typed; also the caption of a media send */
  draft: string;
  /** the upload staged by `attach()`, awaiting a send */
  pendingMedia?: MediaFile;
  /** render kind of {@link pendingMedia}; "document" when nothing is staged */
  pendingType: WhatsAppContentType;
  replyTo: WhatsAppMessage | null;
  /** whether `buildPayload()` would return a payload rather than `null` */
  canSend: boolean;
  /** write the draft — the path for a UI bound by `v-bind`, which sees `draft` read-only */
  setDraft: (text: string) => void;
  setReplyTo: (message: WhatsAppMessage) => void;
  clearReply: () => void;
  /** stage an upload; `type` picks its preview and the outgoing content type */
  attach: (file: MediaFile, type?: WhatsAppContentType) => void;
  clearAttachment: () => void;
  /**
   * What `send()` would send, or `null` when there is nothing to. `overrides.message`
   * supplies a body from outside the draft, e.g. a caption typed in the preview dialog.
   */
  buildPayload: (
    overrides?: Pick<SendMessagePayload, "message">
  ) => SendMessagePayload | null;
  /** clear the draft, the attachment and the reply */
  reset: () => void;
}

// —— the templates controller ——

/** Options for `useTemplates()`. Each may be a plain value, a ref, or a getter. */
export interface UseTemplatesOptions {
  /** decides which templates are offered: those bound to it, plus unbound ones with no variables */
  referenceDoctype: MaybeRefOrGetter<string | undefined>;
  /** document a sent template attaches to; when set, mapped variables come back filled from it */
  referenceDocname?: MaybeRefOrGetter<string | undefined>;
  /** recipient — a `WhatsApp Profile` name or a phone number; required to send */
  to?: MaybeRefOrGetter<string | undefined>;
  /** `frappe.get_all` filters that narrow the offering; they cannot widen it */
  filters?: MaybeRefOrGetter<Record<string, unknown> | undefined>;
  /** the account a template goes out on, such as `MessagesController.account`; offers only its templates */
  account?: MaybeRefOrGetter<string | null | undefined>;
}

/** Per-call overrides for {@link TemplatesController.sendTemplate}. */
export interface SendTemplateOverrides {
  to?: string;
  referenceDocname?: string;
}

/**
 * The controller returned by `useTemplates()`. Kept apart from {@link MessagesController}
 * because a template send composes nothing — the body is rendered server-side.
 */
export interface TemplatesController {
  /** Approved templates sendable from `referenceDoctype`, buttons included */
  templates: WhatsAppTemplate[];
  loading: boolean;
  /** last failure of the fetch or either write; `null` while healthy. Verbs never throw */
  error: unknown;
  reload: () => Promise<void>;
  /** returns the new message's docname, or `null` on failure */
  sendTemplate: (
    templateName: string,
    overrides?: SendTemplateOverrides
  ) => Promise<string | null>;
  /**
   * Create a `WhatsApp Template`, push it to Meta and refresh the list. It will not appear
   * in `templates` until Meta approves it.
   */
  createTemplate: (
    template: Record<string, unknown>,
    accountName: string
  ) => Promise<Record<string, unknown> | null>;
}

/**
 * The default input area. Holds no composing state of its own — it reads and writes the
 * controller spread onto it with `v-bind="messages"`.
 *
 * The reply preview sits inside the composer's border, above the field. Draws no page padding
 * of its own; a host supplies it, and a `class` lands on the root above the composer.
 * Accepts a dropped or pasted file as well as a picked one. Enter or cmd/ctrl+enter sends; shift+enter breaks the line.
 * While the controller's `serviceWindow` is not open a banner above the field says so —
 * {@link MessageInputProps.windowClosedLabel} or {@link MessageInputProps.windowUnopenedLabel}.
 * The field stays live: the window is worked out from the loaded messages, so a send Meta
 * really refuses surfaces as a send error rather than a guess locking the box.
 *
 * Emits: `send` ({@link SendMessagePayload}) **after** the send lands, as a notification.
 * Slots: `leading-actions` — rendered at the start of the action row, inside the composer.
 * Exposes: `focus()`.
 */
export interface MessageInputProps {
  /** default "Type your message here..." */
  placeholder?: string;
  /** default "Contact" — names an incoming message in the reply preview when nothing else does */
  senderName?: string;
  /** The host's name for an incoming message's writer, as on `MessageList`; names the reply preview. */
  getSenderName?: (message: WhatsAppMessage) => string;
  /** default "You" */
  youLabel?: string;
  /** default "Upload Document" */
  uploadDocumentLabel?: string;
  /** default "Upload Image" */
  uploadImageLabel?: string;
  /** default "Upload Video" */
  uploadVideoLabel?: string;
  /** default "Add a caption..." — forwarded to the media preview dialog */
  captionPlaceholder?: string;
  /** default "Replying to" — prefixes the quoted message's sender in the reply preview */
  replyingToLabel?: string;
  /** default "Dismiss reply" — accessible name of the reply preview's close button */
  dismissReplyLabel?: string;
  /**
   * default "The 24-hour customer service window has closed. Send a template to reopen it."
   * Shown in a banner above the field while the window is closed.
   */
  windowClosedLabel?: string;
  /**
   * default "Send a template to start the conversation." Shown in the same banner while the
   * conversation is empty.
   */
  windowUnopenedLabel?: string;
  /**
   * default "Send". The send button is icon-only, so this is its tooltip and its accessible
   * name. Do not append the keyboard hint — the tooltip renders it.
   */
  sendLabel?: string;
  disabled?: boolean;
}

/**
 * One template's body, rendered. Serves both ends of a template's life — a sent
 * {@link WhatsAppMessage}'s `header`/`template`/`footer` and an unsent
 * {@link WhatsAppTemplate}'s `header_text`/`message`/`footer` — so a preview cannot drift
 * from the bubble it becomes.
 */
export interface TemplateContentProps {
  /** `WhatsAppMessage.header` or `WhatsAppTemplate.header_text` */
  header?: string;
  /** `WhatsAppMessage.template` (substituted) or `WhatsAppTemplate.message` (raw) */
  body?: string;
  footer?: string;
  buttons?: WhatsAppTemplateButton[];
  /** class for the body element only, so a fixed-height card can scroll just the body */
  bodyClass?: string;
}
