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
			<ItemListRow
				v-if="actions.canReply"
				as="button"
				type="button"
				size="lg"
				class="rounded-4 text-start"
				@click="run(() => emit('reply'))"
			>
				<template #prefix>
					<span class="lucide-corner-up-left size-4" aria-hidden="true" />
				</template>
				{{ replyLabel }}
			</ItemListRow>
			<ItemListRow
				v-if="actions.copyText"
				as="button"
				type="button"
				size="lg"
				class="rounded-4 text-start"
				@click="run(() => emit('copy'))"
			>
				<template #prefix>
					<span class="lucide-copy size-4" aria-hidden="true" />
				</template>
				{{ copyLabel }}
			</ItemListRow>
		</div>
	</BottomSheet>
</template>
