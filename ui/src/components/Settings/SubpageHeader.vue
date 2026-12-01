<script setup lang="ts">
import { Badge, Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";
import type { TemplateIndicator } from "../Template/types";

defineProps<{
	title: string;
	/** A status badge beside the title; "Not Saved" takes its place while there are changes. */
	indicator?: TemplateIndicator | null;
	showSave?: boolean;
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
		<slot v-if="actionsTarget" name="actions" />
	</Teleport>
	<div v-else class="flex items-center justify-between gap-4">
		<div class="flex min-w-0 items-center gap-2">
			<Button
				variant="ghost"
				icon="lucide-chevron-left"
				:aria-label="__('Back')"
				class="-ml-2 shrink-0"
				@click="emit('back')"
			/>
			<h2 class="truncate text-xl-semibold text-ink-gray-9">{{ title }}</h2>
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
			<Button
				v-if="showSave"
				variant="solid"
				:loading="saving"
				:label="saveLabel || __('Save')"
				@click="emit('save')"
			/>
		</div>
	</div>
</template>
