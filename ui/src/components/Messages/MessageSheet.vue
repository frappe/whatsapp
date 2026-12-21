<!-- A phone's message menu, opened by a long press on a bubble: the reactions in a row, then Reply and Copy. -->
<script setup lang="ts">
import { BottomSheet, Button, ItemListRow } from "frappe-ui";
import type { MessageActions } from "./messageActions";

const props = defineProps<{
	actions: MessageActions;
	emojis: string[];
	/** the agent's current reaction, shown pressed; picking it again removes it */
	selected?: string;
	sheetLabel: string;
	reactLabel: string;
	replyLabel: string;
	copyLabel: string;
}>();

const open = defineModel<boolean>("open", { default: false });

const emit = defineEmits<{
	/** the emoji picked, or "" when the current reaction was picked again to remove it */
	react: [emoji: string];
	reply: [];
	copy: [];
}>();

function run(action: () => void) {
	open.value = false;
	action();
}

function react(emoji: string) {
	run(() => emit("react", emoji == props.selected ? "" : emoji));
}
</script>

<template>
	<BottomSheet v-model:open="open" :aria-label="sheetLabel">
		<div class="flex flex-col px-2 pb-8">
			<div
				v-if="actions.canReact"
				role="group"
				:aria-label="reactLabel"
				class="flex justify-between px-2 pb-2"
			>
				<Button
					v-for="emoji in emojis"
					:key="emoji"
					variant="ghost"
					size="lg"
					class="!size-11 rounded-full"
					:class="{ '!bg-surface-gray-3': emoji == selected }"
					:aria-label="`${reactLabel} ${emoji}`"
					:aria-pressed="emoji == selected"
					@click="react(emoji)"
				>
					<span class="text-2xl leading-none">{{ emoji }}</span>
				</Button>
			</div>
			<!-- a native button around the row: `as="button"` resolves to a host's global `Button` -->
			<button
				v-if="actions.canReply"
				type="button"
				class="group rounded-4 text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
				@click="run(() => emit('reply'))"
			>
				<ItemListRow size="lg" class="group-active:bg-surface-gray-2">
					<template #prefix>
						<span class="lucide-corner-up-left size-4" aria-hidden="true" />
					</template>
					{{ replyLabel }}
				</ItemListRow>
			</button>
			<button
				v-if="actions.copyText"
				type="button"
				class="group rounded-4 text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
				@click="run(() => emit('copy'))"
			>
				<ItemListRow size="lg" class="group-active:bg-surface-gray-2">
					<template #prefix>
						<span class="lucide-copy size-4" aria-hidden="true" />
					</template>
					{{ copyLabel }}
				</ItemListRow>
			</button>
		</div>
	</BottomSheet>
</template>
