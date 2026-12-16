<script setup lang="ts">
import { Tooltip } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";

/** The first account's step bar. On step 2, Account goes back to step 1. */
const step = defineModel<1 | 2>({ required: true });
const steps = [
	{ value: 1, label: __("Account") },
	{ value: 2, label: __("Setup") },
] as const;
</script>

<template>
	<ol class="flex items-center gap-2.5 text-base text-ink-gray-5">
		<template v-for="item in steps" :key="item.value">
			<li
				v-if="item.value > 1"
				aria-hidden="true"
				class="w-8 border-t border-outline-gray-2"
			/>
			<li
				class="flex items-center gap-2"
				:class="step === item.value && 'font-medium text-ink-gray-8'"
				:aria-current="step === item.value ? 'step' : undefined"
			>
				<span
					class="grid size-5 place-items-center rounded-full text-xs"
					:class="
						step === item.value
							? 'bg-surface-gray-10 text-ink-base'
							: 'bg-surface-gray-2 text-ink-gray-6'
					"
				>
					<span
						v-if="item.value < step"
						class="lucide-check size-3"
						aria-hidden="true"
					/>
					<template v-else>{{ item.value }}</template>
				</span>
				<Tooltip v-if="item.value < step" :text="__('Go back to edit')">
					<button
						type="button"
						class="text-ink-gray-7 underline-offset-4 hover:underline"
						@click="step = item.value"
					>
						{{ item.label }}
					</button>
				</Tooltip>
				<template v-else>{{ item.label }}</template>
			</li>
		</template>
	</ol>
</template>
