<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from "vue";
import { Button, ContextMenu, LoadingIndicator, dayjsLocal, toast } from "frappe-ui";
import MessageBubble from "./MessageBubble.vue";
import MessageSheet from "./MessageSheet.vue";
import ReactionPicker, { REACTION_EMOJIS } from "../common/ReactionPicker.vue";
import { getMessageActions, hasMessageActions } from "./messageActions";
import { getWriterName, isRunStart } from "./messageRuns";
import { longPressHandler } from "../../utils/longPress";
import type { MessageListProps, ReactPayload, WhatsAppMessage } from "./types";

const props = withDefaults(defineProps<MessageListProps>(), {
	messages: () => [],
	rowClass: "",
	variant: "tinted",
	canReply: true,
	windowOpen: true,
	senderName: "Contact",
	youLabel: "You",
	reactedByLabel: "Reacted by",
	replyLabel: "Reply",
	replyingToLabel: "Replying to",
	failedMessageLabel: "Failed to send message",
	reactLabel: "React",
	copyLabel: "Copy",
	copiedLabel: "Copied",
	copyFailedLabel: "Couldn't copy. Select the text and copy it instead.",
	messageActionsLabel: "Message actions",
	emptyLabel: "No messages yet",
	emptyDescription: "Messages sent to and from this contact will appear here.",
	errorLabel: "Could not load messages",
	todayLabel: "Today",
	yesterdayLabel: "Yesterday",
	reactionEmojis: () => REACTION_EMOJIS,
	flowSubmittedLabel: "Form submitted",
	flowSensitiveLabel: "Hidden: the form marks this answer as sensitive",
	flowYesLabel: "Yes",
	flowNoLabel: "No",
	flowOneFileLabel: "1 file",
	flowFilesLabel: "{0} files",
});

const emit = defineEmits<{
	reply: [message: WhatsAppMessage];
	react: [payload: ReactPayload];
}>();

const FLASH_MS = 1000;

type Row =
	| { kind: "separator"; key: string; label: string }
	| {
			kind: "message";
			key: string;
			message: WhatsAppMessage;
			followsSameSide: boolean;
			/** the first incoming Message of a run from one writer: it carries the writer's name */
			startsRun: boolean;
	  };

function dayLabel(creation: string) {
	const day = dayjsLocal(creation);
	const today = dayjsLocal();
	if (day.isSame(today, "day")) return props.todayLabel;
	if (day.isSame(today.subtract(1, "day"), "day")) return props.yesterdayLabel;
	return day.format("MMMM D, YYYY");
}

/**
 * The conversation stays flat: a rule between calendar days, and the writer's name over the
 * first incoming Message of each run. A run ends at another writer, an outgoing Message or a
 * day separator.
 */
const rows = computed<Row[]>(() => {
	const out: Row[] = [];
	let previousDay = "";
	let previous: WhatsAppMessage | undefined;
	for (const message of props.messages) {
		const day = dayjsLocal(message.creation).format("YYYY-MM-DD");
		if (day !== previousDay) {
			previousDay = day;
			previous = undefined;
			out.push({ kind: "separator", key: `day-${day}`, label: dayLabel(message.creation) });
		}
		const followsSameSide = message.direction === previous?.direction;
		const startsRun = isRunStart(message, previous);
		previous = message;
		out.push({ kind: "message", key: message.name, message, followsSameSide, startsRun });
	}
	return out;
});

const messagesByName = computed(
	() => new Map(props.messages.map((message) => [message.name, message]))
);

function writerName(message?: WhatsAppMessage) {
	return getWriterName(message, props);
}

/** The name a reply's quote shows for an incoming Message: whoever wrote the quoted one. */
function quotedWriterName(message: WhatsAppMessage) {
	return message.reply_to
		? writerName(messagesByName.value.get(message.reply_to))
		: props.senderName;
}

function ownReaction(message: WhatsAppMessage) {
	return message.reactions?.find((reaction) => reaction.direction == "Outgoing")?.emoji;
}

// —— the message menu: right-click on a computer, a long press and a bottom sheet on a phone ——

/** The message whose menu is open, or about to be. */
const menuMessage = ref<WhatsAppMessage | null>(null);
const sheetOpen = ref(false);

const menuActions = computed(() =>
	menuMessage.value
		? getMessageActions(menuMessage.value, {
				canReply: props.canReply,
				windowOpen: props.windowOpen,
		  })
		: null
);

const hasMenu = computed(() => Boolean(menuActions.value && hasMessageActions(menuActions.value)));

const contextMenuOptions = computed(() => {
	const message = menuMessage.value;
	const actions = menuActions.value;
	if (!message || !actions) return [];
	const own = ownReaction(message);
	return [
		actions.canReply && {
			label: props.replyLabel,
			icon: "lucide-corner-up-left",
			onClick: () => emit("reply", message),
		},
		actions.canReact && {
			label: props.reactLabel,
			icon: "lucide-smile-plus",
			submenu: props.reactionEmojis.map((emoji) => ({
				label: emoji,
				selected: emoji == own,
				onClick: () => react(message, emoji == own ? "" : emoji),
			})),
		},
		actions.copyText && {
			label: props.copyLabel,
			icon: "lucide-copy",
			onClick: () => copy(actions.copyText),
		},
	].filter(Boolean);
});

function messageAt(target: EventTarget | null): WhatsAppMessage | null {
	const bubble = (target as Element | null)?.closest?.("[data-message-name]");
	const name = bubble?.getAttribute("data-message-name");
	return props.messages.find((message) => message.name === name) || null;
}

/**
 * Picks the bubble under the pointer before the menu opens. The browser's own menu stays on
 * selected text, links and media, and anywhere outside a bubble with something to offer.
 */
function onContextMenu(event: MouseEvent) {
	menuMessage.value = messageAt(event.target);
	if (props.phone) {
		// a phone's long press sends `contextmenu` too; the sheet answers it
		event.preventDefault();
		event.stopPropagation();
		return;
	}
	const keepsNativeMenu =
		!hasMenu.value ||
		hasSelectionIn(event.target) ||
		Boolean((event.target as Element).closest?.("a, img, video, audio"));
	if (keepsNativeMenu) event.stopPropagation();
}

function hasSelectionIn(target: EventTarget | null) {
	const selection = window.getSelection();
	const bubble = (target as Element | null)?.closest?.("[data-message-name]");
	return Boolean(selection?.toString() && bubble?.contains(selection.anchorNode));
}

const startLongPress = longPressHandler(() => {
	if (hasMenu.value) sheetOpen.value = true;
});

/**
 * Runs before the menu's own touch long press, which opens the menu whatever its `open`
 * prop says: a phone opens the sheet instead, and a bubble with nothing to offer opens neither.
 */
function onPointerDown(event: PointerEvent) {
	menuMessage.value = messageAt(event.target);
	if (event.pointerType !== "mouse" && (props.phone || !hasMenu.value)) event.preventDefault();
	if (props.phone) startLongPress(event);
}

function react(message: WhatsAppMessage, emoji: string) {
	emit("react", { messageName: message.name, emoji });
}

async function copy(text: string) {
	try {
		await navigator.clipboard.writeText(text);
		toast.success(props.copiedLabel);
	} catch {
		toast.error(props.copyFailedLabel);
	}
}

// Scoped to this list: two lists on one page would otherwise fight over `document`, and a
// docname shares the id namespace with every other element on the page.
const rowElements = new Map<string, HTMLElement>();
const flashed = ref<string | null>(null);
let flashTimer: ReturnType<typeof setTimeout> | undefined;

function registerRow(name: string, element: unknown) {
	if (element) rowElements.set(name, element as HTMLElement);
	else rowElements.delete(name);
}

/** Jump to a quoted message and flash it, so the reader can find it in a long thread. */
function scrollToMessage(name: string) {
	const element = rowElements.get(name);
	if (!element) return;
	// `center`, not the default `start`: this package draws no scroll container, so it
	// cannot know what sticky chrome the host has parked at the top.
	element.scrollIntoView({ behavior: "smooth", block: "center" });

	clearTimeout(flashTimer);
	flashed.value = name;
	flashTimer = setTimeout(() => (flashed.value = null), FLASH_MS);
}

const endHidden = ref(false);
let endObserver: IntersectionObserver | undefined;

// The host's scroll container clips the sentinel whenever a message is scrolled under the
// composer, and the observer honours that clipping without this list knowing the scroller.
// Created on first mount, from the ref callback, so setup itself never touches a browser API.
function observeEnd(element: unknown) {
	endObserver?.disconnect();
	if (!element) return;
	endObserver ??= new IntersectionObserver(
		([entry]) => (endHidden.value = !entry.isIntersecting)
	);
	endObserver.observe(element as HTMLElement);
}

onBeforeUnmount(() => {
	clearTimeout(flashTimer);
	endObserver?.disconnect();
});
</script>

<template>
	<div role="log" aria-relevant="additions">
		<!-- spinner only on first load; cached messages stay visible while revalidating -->
		<div v-if="loading && !messages.length" class="flex justify-center py-8">
			<LoadingIndicator class="size-5 text-ink-gray-5" />
		</div>

		<!-- distinct from empty: a failed fetch must not read as "nothing was ever sent" -->
		<div
			v-else-if="error && !messages.length"
			class="flex flex-col items-center gap-2 rounded-6 border border-dashed border-outline-gray-2 p-6 text-center"
		>
			<span
				class="grid size-7 place-items-center rounded-5 bg-surface-gray-3 text-ink-gray-7"
				aria-hidden="true"
			>
				<span class="lucide-triangle-alert size-4" />
			</span>
			<div class="text-base font-medium text-ink-gray-8">{{ errorLabel }}</div>
		</div>

		<div
			v-else-if="!messages.length"
			class="flex flex-col items-center gap-2 rounded-6 border border-dashed border-outline-gray-2 p-6 text-center"
		>
			<span
				class="grid size-7 place-items-center rounded-5 bg-surface-gray-3 text-ink-gray-7"
				aria-hidden="true"
			>
				<span class="lucide-message-circle size-4" />
			</span>
			<div class="text-base font-medium text-ink-gray-8">{{ emptyLabel }}</div>
			<div v-if="emptyDescription" class="text-sm text-ink-gray-6">
				{{ emptyDescription }}
			</div>
		</div>

		<!--
			One menu for the whole list, so a long thread holds one menu rather than one per bubble.
			The capture listeners pick the bubble before the menu's own listeners open it.
		-->
		<ContextMenu v-else :options="contextMenuOptions">
			<!-- tinted: bubbles from one side sit close together, a change of side opens a gap -->
			<ul
				role="list"
				class="flex flex-col"
				:class="{ 'gap-3': variant !== 'tinted' }"
				@contextmenu.capture="onContextMenu"
				@pointerdown.capture="onPointerDown"
			>
				<template v-for="row in rows" :key="row.key">
					<li
						v-if="row.kind === 'separator'"
						role="presentation"
						class="flex items-center gap-3 py-1"
						:class="{ 'mt-4 first:mt-0': variant === 'tinted' }"
					>
						<!-- a border, not a background: `bg-` registers `surface` only, so
					     `bg-outline-*` produces no colour at all -->
						<span class="flex-1 border-t border-outline-gray-2" />
						<span class="text-xs text-ink-gray-6">{{ row.label }}</span>
						<span class="flex-1 border-t border-outline-gray-2" />
					</li>

					<li
						v-else
						:ref="(el) => registerRow(row.message.name, el)"
						class="group flex gap-2 rounded-6 transition-shadow [contain-intrinsic-size:auto_5rem] [content-visibility:auto]"
						:class="[
							rowClass,
							row.message.direction == 'Outgoing' ? 'flex-row-reverse' : '',
							flashed === row.message.name ? 'ring-2 ring-outline-blue-3' : '',
							variant === 'tinted'
								? row.followsSameSide && !row.startsRun
									? 'mt-0.5'
									: 'mt-2.5'
								: '',
						]"
					>
						<!--
						`empty:hidden` so a slot that renders nothing for this message — an
						outgoing one, say — costs no width and no gap. Aligned to the top of the
						bubble rather than the bottom of the row, which is under the footer.
					-->
						<div v-if="$slots.avatar" class="shrink-0 self-start empty:hidden">
							<slot
								name="avatar"
								:message="row.message"
								:starts-run="row.startsRun"
							/>
						</div>

						<!-- the name and the bubble share one column, so the bubble's width cap keeps its base -->
						<div
							class="flex min-w-0 flex-1 flex-col"
							:class="
								row.message.direction == 'Outgoing' ? 'items-end' : 'items-start'
							"
						>
							<div
								v-if="row.startsRun"
								class="mb-1 max-w-full truncate px-1 text-sm text-ink-gray-5"
							>
								<slot
									name="sender"
									:message="row.message"
									:label="writerName(row.message)"
								>
									{{ writerName(row.message) }}
								</slot>
							</div>

							<MessageBubble
								:data-message-name="row.message.name"
								:message="row.message"
								:variant="variant"
								:can-reply="canReply && windowOpen && !phone"
								:sender-name="quotedWriterName(row.message)"
								:you-label="youLabel"
								:reacted-by-label="reactedByLabel"
								:reply-label="replyLabel"
								:replying-to-label="replyingToLabel"
								:failed-message-label="failedMessageLabel"
								:flow-submitted-label="flowSubmittedLabel"
								:flow-sensitive-label="flowSensitiveLabel"
								:flow-yes-label="flowYesLabel"
								:flow-no-label="flowNoLabel"
								:flow-one-file-label="flowOneFileLabel"
								:flow-files-label="flowFilesLabel"
								@reply="emit('reply', $event)"
								@jump-to="scrollToMessage"
							>
								<!-- the bubble owns the reveal and the Failed guard for this whole pair -->
								<template #actions>
									<ReactionPicker
										v-if="windowOpen && !phone"
										:emojis="reactionEmojis"
										:selected="ownReaction(row.message)"
										@select="
											emit('react', {
												messageName: row.message.name,
												emoji: $event,
											})
										"
									>
										<Button variant="ghost" size="xs" :aria-label="reactLabel">
											<template #icon>
												<span
													class="lucide-smile-plus size-4 text-ink-gray-7"
													aria-hidden="true"
												/>
											</template>
										</Button>
									</ReactionPicker>
									<slot
										name="actions"
										:message="row.message"
										:window-open="windowOpen"
									/>
								</template>
							</MessageBubble>
						</div>
					</li>
				</template>
			</ul>
		</ContextMenu>

		<MessageSheet
			v-if="phone && menuMessage && menuActions"
			v-model:open="sheetOpen"
			:actions="menuActions"
			:emojis="reactionEmojis"
			:selected="ownReaction(menuMessage)"
			:sheet-label="messageActionsLabel"
			:react-label="reactLabel"
			:reply-label="replyLabel"
			:copy-label="copyLabel"
			@react="menuMessage && react(menuMessage, $event)"
			@reply="menuMessage && emit('reply', menuMessage)"
			@copy="copy(menuActions.copyText)"
		/>

		<!--
			Sticks to the host scroller's bottom edge, over whatever is scrolled under the
			composer, and is shown only while the end of the list is out of view — so the last
			message is never tinted when nothing is behind the fade.
		-->
		<div
			v-if="messages.length"
			aria-hidden="true"
			class="pointer-events-none sticky bottom-0 -mt-8 h-8 bg-gradient-to-t from-[color:var(--surface-base)] to-transparent transition-opacity"
			:class="endHidden ? 'opacity-100' : 'opacity-0'"
		/>
		<div v-if="messages.length" :ref="observeEnd" />
	</div>
</template>
