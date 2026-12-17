<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from "vue";
import { Button, LoadingIndicator, dayjsLocal } from "frappe-ui";
import MessageBubble from "./MessageBubble.vue";
import ReactionPicker, { REACTION_EMOJIS } from "../common/ReactionPicker.vue";
import type { MessageListProps, ReactPayload, WhatsAppDirection, WhatsAppMessage } from "./types";

const props = withDefaults(defineProps<MessageListProps>(), {
	messages: () => [],
	rowClass: "",
	variant: "subtle",
	canReply: true,
	windowOpen: true,
	senderName: "Contact",
	youLabel: "You",
	reactedByLabel: "Reacted by",
	replyLabel: "Reply",
	replyingToLabel: "Replying to",
	failedMessageLabel: "Failed to send message",
	reactLabel: "React",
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
	| { kind: "message"; key: string; message: WhatsAppMessage; followsSameSide: boolean };

function dayLabel(creation: string) {
	const day = dayjsLocal(creation);
	const today = dayjsLocal();
	if (day.isSame(today, "day")) return props.todayLabel;
	if (day.isSame(today.subtract(1, "day"), "day")) return props.yesterdayLabel;
	return day.format("MMMM D, YYYY");
}

/** The conversation stays flat; the only structure imposed is a rule between calendar days. */
const rows = computed<Row[]>(() => {
	const out: Row[] = [];
	let previousDay = "";
	let previousDirection: WhatsAppDirection | undefined;
	for (const message of props.messages) {
		const day = dayjsLocal(message.creation).format("YYYY-MM-DD");
		if (day !== previousDay) {
			previousDay = day;
			previousDirection = undefined;
			out.push({ kind: "separator", key: `day-${day}`, label: dayLabel(message.creation) });
		}
		const followsSameSide = message.direction === previousDirection;
		previousDirection = message.direction;
		out.push({ kind: "message", key: message.name, message, followsSameSide });
	}
	return out;
});

function ownReaction(message: WhatsAppMessage) {
	return message.reactions?.find((reaction) => reaction.direction == "Outgoing")?.emoji;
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

		<!-- tinted: bubbles from one side sit close together, a change of side opens a gap -->
		<ul v-else role="list" class="flex flex-col" :class="{ 'gap-3': variant !== 'tinted' }">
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
						variant === 'tinted' ? (row.followsSameSide ? 'mt-0.5' : 'mt-2.5') : '',
					]"
				>
					<!--
						`empty:hidden` so a slot that renders nothing for this message — an
						outgoing one, say — costs no width and no gap. Aligned to the top of the
						bubble rather than the bottom of the row, which is under the footer.
					-->
					<div v-if="$slots.avatar" class="shrink-0 self-start empty:hidden">
						<slot name="avatar" :message="row.message" />
					</div>

					<MessageBubble
						:message="row.message"
						:variant="variant"
						:can-reply="canReply && windowOpen"
						:sender-name="senderName"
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
								v-if="windowOpen"
								:emojis="reactionEmojis"
								:selected="ownReaction(row.message)"
								@select="
									emit('react', { messageName: row.message.name, emoji: $event })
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
				</li>
			</template>
		</ul>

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
