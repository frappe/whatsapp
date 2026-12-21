# WhatsApp Messages (shared `@whatsapp/ui`)

The domain of the reusable WhatsApp conversation UI being extracted from CRM into
`@whatsapp/ui`: a rendered exchange of messages with one contact, and the
**Controller** that fetches it, composes into it and sends. The components render
and emit; the Controller does the reading and the writing, against the WhatsApp
app's own endpoints.

## Language

**Message**:
One `WA Message` document — the atom of the conversation, inbound or
outbound. Reactions arrive as Messages too, but they are folded away before the
library sees them (see **Reaction**), so a Message in the view model is always
something a **Bubble** is drawn for.
_Avoid_: "chat", "note" (CRM's other feed entries).

**Bubble**:
The rendered form of one Message — the whole of it, including the chrome drawn
outside its coloured body. The Bubble is presentation and the Message is data;
"which side is it on", "does it show a tick", "is the media inline" are all
Bubble questions, even though the tick is not inside the coloured body.
_Avoid_: "activity" (CRM's name for a row in its mixed Deal/Lead feed, where
WhatsApp messages sit alongside calls, notes and tasks — that feed is a host
concern and its vocabulary does not travel with the extracted package); using
"bubble" for the coloured body alone (there is one word here for the whole
rendered Message, and no separate name for the body).

**Participant**:
One of the two sides of a conversation: the **agent** (the app's user, labelled
"You") and the **contact** (the person on WhatsApp). Every Message, and every
**Reaction**, belongs to exactly one Participant.
_Avoid_: "user" (ambiguous — the contact is also a person), "sender" for the
Participant itself (**Sender name** is the string that labels one, not a synonym).

**Sender name**:
The display name shown for whoever wrote a Message: "You" for the agent, and for
the contact the first set of the **Host**'s name for the writer (`getSenderName`),
the name they set in WhatsApp (`sender_name`), their number (`sender_phone`), then
the `senderName` prop. One conversation can hold several contacts (a deal and the
lead it came from, a second number), so each incoming Message names its own writer,
from its WA Profile.
_Avoid_: "from name" (`from_name` was the server-computed field, one string per
reference, that this replaced — see "Design decisions" in [README.md](README.md)),
"reactor name" (a **Reaction** carries only its Direction).

**Run**:
Consecutive incoming Messages from one writer (one WA Profile) on one day. The
**Sender name** sits over its first Message. A run ends at another writer, an
outgoing Message or a **Day separator**.

**Direction**:
Which Participant a Message came from: `Incoming` (the contact) or `Outgoing`
(the agent). Title Case, as stored. Direction is the only axis the UI needs to
place a Bubble on a side; there is no separate "is this mine" concept.
_Avoid_: **"type"** — CRM's legacy name for this field, and now genuinely
misleading, because "type" reads as the *kind* of thing a message is (see
**Render kind**, **Template**) rather than which way it travelled.

**Status**:
A Message's delivery lifecycle: `Pending` → `Sent` → `Delivered` → `Read`, or
`Failed`. Title Case, exactly as stored. `Pending` is the initial state — every
message starts there and stays there until the send call returns, and it
deliberately shows no delivery mark at all.
_Avoid_: lowercased status values (CRM normalizes case at its API boundary; that
is the legacy behaviour this package exists to stop — see
"Design decisions" in [README.md](README.md)), "state", "read
receipt" (that names one Status, not the axis).

**Render kind**:
How a Message's body should be drawn: `text`, `image`, `audio`, `video` or
`document`. Always **derived** from the Message's MIME type, never stored and
never overridable — no MIME type means `text`, and anything that is not image,
audio or video is a `document`.
_Avoid_: treating it as a **field**. CRM's `content_type` was a computed value the
server injected into the payload, not a column; nothing sends one now. Also avoid
"media type" (that is the MIME type it is derived *from*).

**Reaction**:
One emoji a **Participant** attached to a Message. Each Participant keeps at most
one Reaction per Message — reacting again *replaces* that Participant's previous
one — so a Message carries zero to two Reactions, at most one per side. WhatsApp
delivers Reactions as Messages of their own pointing back at a target; the app's
`get_messages` folds those onto their target before the UI sees them.
_Avoid_: "like", "emoji" alone (the emoji is one attribute of a Reaction, and
emoji also appear in message bodies), "reaction count" (there is no tally).

**Quote** (or **reply context**):
The block above a Bubble showing the Message this one replies to. A Quote is a
pointer plus enough of the referenced Message to render a preview and to scroll
to the original.
_Avoid_: **"thread"** — a Quote does not group Messages. The conversation stays a
single flat sequence in send order; nothing nests, collapses, or gets counted as
belonging to a reply.

**Day separator**:
The labelled rule drawn between the last Message of one calendar day and the
first of the next. With the **Sender name** over each **Run**, it is the only
structure the conversation imposes on its Messages — they otherwise run as one
flat sequence in send order.
_Avoid_: "date header" (it separates, it does not head a section), "divider"
(the underlying frappe-ui primitive is called that; the Day separator is the
thing made of one).

**Template**:
A pre-approved `WA Template` document, referenced by docname. This is
*provenance*: "this Message was sent from a Template, and here is which one."
_Avoid_: using "template" bare when you mean the text (see below).

**Rendered template body**:
The Template's text with its variables already substituted — the actual words the
contact received. Only the server can produce it, because substitution reads the
referenced document. A Bubble displays the Rendered template body; it never sees
raw `{{variables}}`.
_Avoid_: collapsing this into **Template**. CRM's API returns both under the same
key, overwriting the docname with the rendered text partway through the response
— live evidence that one word for two things is a trap. Name them separately.

**Controller**:
A composable that owns a slice of data plus the verbs that change it, which a
**Host** binds onto a component (`useMessages`, `useTemplates`). A Controller
fetches, writes, and holds what is being composed; the component it feeds only
renders and emits. Data spreads in with `v-bind`; actions come back as events
wired to the Controller's verbs.
_Avoid_: **"adapter"** — the retired term for a *host-side* function that shaped a
host's API response into the view model. There is no such function now: the app's
own endpoints return the view model, so there is nothing to shape (see
"Design decisions" in [README.md](README.md)). Also avoid "store"
(a Controller is per-conversation, not a singleton) and "hook" (a Frappe hook is
a different mechanism, and one this package deliberately does not use).

**Host**:
The consuming app that owns the surrounding UI — CRM, Helpdesk, or any Frappe app
that mounts these components. The Host decides *what a conversation is* (the
reference documents it spans), *who* it is with (the recipient and the **Sender
name**), and where the UI sits in its layout. It no longer fetches or persists
Messages; a **Controller** does. Anything requiring knowledge of the Host's own
DocTypes or roles is by definition a Host concern.
_Avoid_: "parent app", "consumer" (fine in prose, but "Host" is the term the docs
use).

**Part**:
An individually exported piece of the UI — the message list, a bubble, the input,
a template's rendered body, the reaction bar. Parts are all there is: there is no
composite that assembles them, because assembly is where a **Host**'s layout lives.
Every Part is public and mounted directly.
_Avoid_: "sub-component", "internal" (a Part is public), and **"composite"** /
"panel" — `MessagePanel` was such a component and was removed. It wrapped the list
in loading and empty states and forwarded props, which is not a layer worth the
indirection, and it owned a dialog from inside a scroll region.

A Part draws content, never its container. `MessageBubble` draws one Message and
`TemplateContent` one **Template**; a dialog, a grid or a picker around either is
Host layout. `TemplateSelectorDialog` broke that rule — it shipped a Dialog, a
search box and a grid to deliver one renderer — and was removed for it.

**Flow**:
A form defined on Meta and synced here as one `WA Flow` document. A contact opens it from
a button and fills it in inside WhatsApp. A Flow is not a **Render kind**: Render kind comes
from the MIME type alone, and a Flow message has none.
_Avoid_: "form" alone in code (fine in Chrome, where the contact's word is the right one),
"survey".

**Flow send**:
An outgoing Message that opens a Flow: a body plus one button, drawn like a **Template**'s
buttons and just as inert, because it is the button the contact saw. The Flow's name is
agent-facing, so it sits in the **Bubble**'s footer rather than in the body. A **Template**
with a Flow button is a Template send, not a Flow send.
_Avoid_: "Flow message" (it names a send and a response alike).

**Flow response**:
The incoming Message that carries what a contact submitted. Its Bubble draws the
**Flow answer**s in place of the body text, under the **Quote** of the send it answers.
"Form submitted" stands in when it carries no answers.
_Avoid_: "submission", "reply" (a Flow response does quote its send, but "reply" is any Message
with a Quote).

**Flow answer**:
One label and value line of a Flow response, labelled and masked by the server. The Bubble
formats the value for reading (lists joined, booleans as Yes or No, uploads counted) and never
parses the stored response. A masked answer is a fixed row of dots with no reveal: the value
never reaches the client.
_Avoid_: "field" (that is the reference document's), "response" for one line.

**Flow button**:
A **Template** button of type Flow. It names the Flow, the entry screen it opens on and its icon,
and it owns its **Flow inputs** and **Response action**s. Its settings don't fit a grid row, so
`TemplateForm` draws one `FlowButtonEditor` per Flow button in a section of its own below the
buttons grid, titled by the button's text.
_Avoid_: "Flow" for the button (the Flow is the form it opens), "form button".

**Flow inputs**:
The data a **Flow button** sends to the Flow's first screen: one line per key that screen
declares, each filled from a field of the template's reference document when the message is
sent. Stored on the button as `[{key, source_field}]`. Nobody types a key: the lines come from the
Flow's outline.
_Avoid_: "variables" (those fill the Template's text), "prefill", "initial data".

**Response action**:
One thing a **Flow button** does with a **Flow response**: update the reference document, or
create a document, under an optional condition, through a map from answers and message details
to fields. Stored on the button as `[{action, doctype, condition, fields: [{source, target_field}]}]`.
A mapping whose source the current Flow no longer sends is a warning, not an error, because
older Flow versions on customers' phones still answer with it.
_Avoid_: "automation", "rule", "Append Action" (that adds every Message to a document; a
Response action acts on one Flow response).

### Flow builder

The visual editor for a Flow's JSON. Its core is a pure model in
`components/FlowBuilder/model` (`parse`, `serialize`, operations, `problems`).

**Screen**:
One page of a Flow, as the contact sees it: a title, Blocks, and one footer button. The first
Screen is the entry screen, the only one a **Template** can prefill.
_Avoid_: "page", "step".

**Block**:
One component on a Screen that the builder edits: a text, a question, a file picker, an image
or a link. The footer is not a Block; it is the Screen's button.
_Avoid_: "component" in product words (it is Meta's word), "field".

**Advanced block**:
A component the builder does not model (`If`, `Switch`, `NavigationList`, anything with a
`data_exchange` action, an unknown type). It is kept exactly as written and can be moved and
deleted, but only edited in JSON. This is how the builder never limits a Flow.
_Avoid_: "unsupported", "raw".

**Ending**:
A Screen whose button finishes the form (`terminal`, a `complete` action). A Flow can have
several.
_Avoid_: "terminal screen" in product words, "submit screen".

**Answer key**:
The name a question's answer is stored under: the component `name`, and the key in each
Ending's payload. Generated from the question ("Full name" → `full_name`) and unique in the Flow.
This is what **Flow answer**s and **Response action**s refer to.
_Avoid_: "field name", "variable".

**Custom answers**:
An Ending whose `complete` payload is not what the builder would write, because someone
changed it in JSON. The builder keeps it as written and never rewrites it. Otherwise the builder
writes the payload itself: every question on the paths into the Ending.
_Avoid_: "custom payload", "manual answers".

**Problem**:
One thing wrong with a Flow, shown on the field it is about ("This field cannot be empty"), as
a warning icon on its row and Screen, and in the header's problem count: an error (blocks Publish) or a warning. It comes from the model's rules, as you type, or
from Meta's `validation_errors` after a save, which Meta also stores on the WA Flow.
_Avoid_: "validation error" for the local ones (that is Meta's name for its own), "lint".

**Journey**:
The order a contact goes through the Screens. As in Meta's playground it is the order of the
Screens list: each button goes to the next Screen and the last one is the Ending. A Flow whose
JSON branches keeps its own navigation, shown read only.
_Avoid_: "route", "path" (a JSON path is something else).

**Read more screen**:
A Screen an Opt-in links to for its full terms. It has one text and no button, sits outside the
Journey, and goes and comes back with the Screen that holds the Opt-in.
_Avoid_: "sub-screen" in product words, "terms page".

**Row**:
One line of the builder's "Edit content" accordion: Screen title, a Block, or Button. A collapsed
Row reads "Type · summary"; several can be open at once.
_Avoid_: "item", "card".

**Preview**:
The phone on the right of the builder, drawn as WhatsApp draws a Flow: the sheet with its title
bar, the components, the button and "Managed by the business". It shows the selected Screen,
with sample values in place of `${data.…}` and `${form.…}` text. It draws WhatsApp on Android.
Its Theme (Light, Dark) changes only the phone.
_Avoid_: "canvas", "simulator".

**Interactive mode**:
The Preview run as a contact would: answers can be typed, the button stays off until every
required question has one, moves along the Journey, and the last Screen ends in the "Sent" chat.
The Screens list follows the phone, and Screens can't be added, moved or deleted meanwhile.
_Avoid_: "test mode", "play mode".

**Builder session**:
One Flow open in the builder: its model, the `modified` token the next save sends, the save
state and the Problems. It saves by itself once edits pause (**Autosave**); there is no Save
button. `useFlowBuilder` returns it; it is the builder's **Controller**.
_Avoid_: "editor state", "draft" (Draft is a Flow status).

**Autosave**:
The builder saving a Flow by itself: 1500 ms after the last edit, and at once before Publish,
closing, "Make a copy" or Edit JSON's Apply. A save uploads to Meta, so Meta's validation errors
come back with it. The header says "Saving…" while a save is pending and "Couldn't save · Retry" after a failure; a saved Flow shows nothing.
_Avoid_: "Save button" (there is none), "sync" (Sync from WhatsApp pulls Flows from Meta).

**Chrome**:
User-facing English strings the library renders — placeholders, button labels,
empty states. Every one is exposed with an English default so a Host can pass its
own translation in. The library has no i18n of its own; Chrome is the seam that
replaces it.
_Avoid_: "label" alone (too narrow), "copy", "i18n string".

## Example dialogue

— "The bubble shows the wrong text for a template message — it renders the
docname, `WHATSAPP-TEMPLATE-0007`."
— "Then something put the **Template** where the **Rendered template body**
belongs. They are two different values, and they have two different keys for
exactly that reason; CRM's own API returns both under one key, which is how this
bug gets made."

— "Where do I write the mapping from our API rows to `WhatsAppMessage`?"
— "You don't. There is no adapter any more — the app's `get_messages` returns the
view model, and the **Controller** calls it. What you supply is the scope, the
recipient, and the **Sender name**."

— "Should I send a `content_type` alongside `mime_type` so the bubble knows it's
an image?"
— "No — **Render kind** is derived, never stored. Send the MIME type and nothing
else; there is nothing to override."

— "The contact reacted 👍 and then 😂. Do I get two **Reaction**s?"
— "One. Each **Participant** keeps at most one per Message, so the second
replaces the first. You'd only see two if the agent reacted as well — one per
side."

— "Can I collapse a **Quote** and its replies into a thread view?"
— "There is no thread here. A Quote is a pointer to one earlier Message so we can
preview it and scroll to it; the conversation stays flat. Grouping is a **Host**
feature if you want one."

## Design decisions

Only the rules a later change would otherwise undo without noticing, and why. How
things are built is in the code; what is deliberately absent is in
[README.md](README.md#not-included).

**frappe-ui is the only vocabulary.** Espresso (the design system) and frappe-ui
(its Vue implementation) share one token set — identical gray ramp, `420` body
weight, 14px `text-base`. Reference Espresso for *structure*; write frappe-ui
class names. Three traps when porting from it: its `rounded-lg` is 10px and
frappe-ui's is 12px; its `leading-lg` prose line-height is frappe-ui's separate
`text-p-*` scale; and it is on Tailwind v4 while Hosts are on v3, so
`*:data-[slot=x]:`, `wrap-break-word` and `field-sizing-content` all need the v3
spelling.

**Not every utility registers every scale**, and a class for an unregistered pair
fails *silently*. Per `frappe-ui/tailwind/plugin.js`: `text-`/`stroke-`/
`placeholder-` take `ink`; `bg-` takes `surface`; `border-`/`ring-`/`divide-` take
`outline`; `fill-` takes `ink` or `surface`. Two live bugs came from this —
`ring-surface-base` fell back to Tailwind's default *blue* ring, and
`bg-outline-gray-1` produced no colour at all, leaving the **Day separator**'s
rules invisible.

**Both Directions stay light**, incoming `surface-gray-1` and outgoing
`surface-gray-2`. Two darker treatments were built and reverted: Espresso's
inverted sent Bubble dominated the column and read as an error state, and it
forced an on-dark variant onto seven nested surfaces plus a dual-ground
`TemplateContent`; `surface-gray-3` then sank a Template's button rules and the
**Quote** into the Bubble, needing the same per-surface variants for a far
smaller gain. At `gray-2` one nested value reads on both, so direction styles the
Bubble and nothing inside it. Direction was always carried mainly by row
alignment — the shade is a second, quieter cue.

**A Quote is a rule beside two lines, not a card.** In both places one is drawn — inside a
Bubble, and in the composer above the field — it is a `border-l-2` and two stacked lines,
with no fill of its own. The Bubble's quote takes a fill on hover only, because it is a
button that scrolls to the original and losing the resting fill also lost that affordance;
that fill is one shade for both **Direction**s, per the rule above. The composer's is inside
the box's border rather than floating above it, so the box is a single control and a Host's
gutter has one thing to inset.

**A Bubble's footer sits outside its coloured body.** That is what makes the blue
`Read` mark legible: inside, it was 1.06:1 against the body. It also removes the
padding that was reserving room for an overlaid timestamp, and gives a failure
reason somewhere to be read rather than hovered. It costs ~20px per Message.

**Contrast is measured, not eyeballed.** `ink-gray-5` lands at 3.8–4.2:1 on the
light surfaces used here and fails AA for text — `ink-gray-6` is the floor for
secondary text. The reds are a fill ramp at the low end: `ink-red-4` is 1.5:1,
`ink-red-7` is the first that passes.

**The message scroller is a Host concern.** Autoscroll, scroll anchoring and
jump-to-latest belong to whatever feed a Host embeds the conversation in, not to
WhatsApp. Espresso's implementation is worth reading first: a hidden trailing
spacer sized `targetScrollTop + clientHeight − contentHeight` is what lets the
last turn park at the top while a reply streams in below it, and its four scroll
modes are `following-bottom`, `free-scrolling`, `anchored-to-message` and
`settling-jump`.
