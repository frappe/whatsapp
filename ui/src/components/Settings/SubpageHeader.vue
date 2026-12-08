<script setup lang="ts">
import { Badge, Button, Spinner } from "frappe-ui";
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
			<!-- Button's loading state adds a spinner beside the label and widens it; the spinner covers the label instead, so nothing beside Save moves. -->
			<div v-if="showSave" class="relative flex">
				<Button
					variant="solid"
					:class="saving && 'pointer-events-none !text-transparent'"
					:disabled="saveDisabled"
					:aria-busy="saving || undefined"
					:label="saveLabel || __('Save')"
					@click="emit('save')"
				/>
				<Spinner v-if="saving" class="absolute inset-0 m-auto size-4 text-ink-base" />
			</div>
			<slot name="menu" />
		</div>
	</div>
</template>
