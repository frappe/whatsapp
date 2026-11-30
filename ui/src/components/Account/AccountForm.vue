<script setup lang="ts">
import { computed, provide } from "vue";
import { Badge, ErrorMessage } from "frappe-ui";
import { CommitKey, FormLayout, NO_COMMIT } from "@framework/ui/components/FormLayout";
import AppendActionsTable from "./AppendActionsTable.vue";
import { accountLayout } from "./accountLayout";
import { serverErrorMessage } from "../../utils/serverError";
import type { AccountFormProps } from "./types";

const props = withDefaults(defineProps<AccountFormProps>(), { showAppendActions: true });

defineSlots<{
	/** host settings, spaced as further fields of the Settings section under Auto Send Read Receipts */
	settings?: (props: { doc: AccountFormProps["controller"]["doc"] }) => unknown;
}>();

provide(CommitKey, NO_COMMIT);

const layout = accountLayout(props.controller);

const errorMessage = computed(() => serverErrorMessage(props.controller.error));
</script>

<template>
	<div class="flex flex-col text-ink-gray-8">
		<div
			v-if="controller.doc.disabled"
			class="mb-5 flex flex-col gap-1.5 rounded-lg border border-outline-gray-2 p-4"
			data-testid="whatsapp-account-disabled"
		>
			<Badge theme="gray" variant="subtle" label="Disabled" class="self-start" />
			<div class="text-p-sm text-ink-gray-6">
				This number is paused. Messages are stored but not sent or turned into tickets.
			</div>
		</div>
		<FormLayout v-model:doc="controller.doc" :layout="layout" />
		<div v-if="$slots.settings" class="mt-4 flex flex-col gap-4">
			<slot name="settings" :doc="controller.doc" />
		</div>

		<div v-if="showAppendActions" class="mt-5 border-t border-outline-elevation-2 pt-5">
			<div class="text-base-medium text-ink-gray-9">Append Actions</div>
			<div class="mt-6">
				<AppendActionsTable :controller="controller" />
				<div class="mt-2 text-xs text-ink-gray-5">
					Auto-create documents in linked DocTypes when messages are received or sent
				</div>
			</div>
		</div>

		<ErrorMessage class="mt-4" :message="errorMessage" />
	</div>
</template>
