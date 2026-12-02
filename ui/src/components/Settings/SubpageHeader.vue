<script setup lang="ts">
import { Badge, Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";
import type { TemplateIndicator } from "../Template/types";

defineProps<{
	title: string;
	/** A status badge beside the title; "Not Saved" takes its place while there are changes. */
	indicator?: TemplateIndicator | null;
	showSave?: boolean;
	/** Keeps Save in place but inactive, so the header does not shift as changes come and go. */
	saveDisabled?: boolean;
	saving?: boolean;
	saveLabel?: string;
	/** Draws only the actions, teleported to `actionsTarget`, for a host that draws the rest. */
	headless?: boolean;
	actionsTarget?: string;
}>();
const emit = defineEmits<{ back: []; save: [] }>();
</script>

<template>
	<Teleport v-if="headless" defer :to="actionsTarget || 'body'" :disabled="!actionsTarget">
		<template v-if="actionsTarget">
			<slot name="actions" />
			<slot name="menu" />
		</template>
	</Teleport>
	<div v-else class="flex items-center justify-between gap-4">
		<div class="flex min-w-0 items-center gap-2">
			<!-- `!` because frappe-ui's own size and colour utilities would otherwise race these on stylesheet order. -->
			<Button
				variant="ghost"
				size="md"
				icon-left="lucide-chevron-left"
				:label="title"
				:aria-label="title ? undefined : __('Back')"
				class="-ml-2 min-w-0 max-w-96 !shrink !justify-start !pl-1 !pr-1.5 !text-md-semibold !text-ink-gray-7 hover:!bg-transparent hover:opacity-70 active:!bg-transparent active:!text-ink-gray-5"
				@click="emit('back')"
			/>
			<Badge
				v-if="indicator"
				variant="subtle"
				:theme="indicator.theme"
				:label="__(indicator.label)"
				class="shrink-0"
			/>
		</div>
		<div class="flex shrink-0 items-center gap-2">
			<slot name="actions" />
			<!-- Save grows by a spinner while it saves. An unseen copy, already that wide, holds the room, so nothing beside it moves. -->
			<div v-if="showSave" class="grid justify-items-end">
				<span class="invisible col-start-1 row-start-1" inert aria-hidden="true">
					<Button variant="solid" loading :label="saveLabel || __('Save')" />
				</span>
				<Button
					class="col-start-1 row-start-1"
					variant="solid"
					:disabled="saveDisabled"
					:loading="saving"
					:label="saveLabel || __('Save')"
					@click="emit('save')"
				/>
			</div>
			<slot name="menu" />
		</div>
	</div>
</template>
