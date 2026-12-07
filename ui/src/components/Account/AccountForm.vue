<script setup lang="ts">
import { computed, provide } from "vue";
import { Avatar, Combobox, ErrorMessage } from "frappe-ui";
import { CommitKey, FormLayout, NO_COMMIT } from "@framework/ui/FormLayout";
import { Link } from "@framework/ui";
import { translate as __ } from "@framework/ui/utils/translate";
import { accountLayout } from "./accountLayout";
import { serverErrorMessage } from "../../utils/serverError";
import type { AccountFormProps, MappingSlot } from "./types";

const props = withDefaults(defineProps<AccountFormProps>(), {
	showAppendActions: true,
	showApp: true,
});

defineSlots<{
	/** Host settings, right under the Settings section. The host sets the spacing. */
	settings?: (props: { doc: AccountFormProps["controller"]["doc"] }) => unknown;
}>();

provide(CommitKey, NO_COMMIT);

const layout = computed(() => accountLayout(props.controller, { showApp: props.showApp }));

const errorMessage = computed(() => serverErrorMessage(props.controller.error));
const doc = computed(() => props.controller.doc);

// Only documents a message can be linked to: child rows and singles have no list, and a
// host's managed doctype is chosen from that host's settings instead.
const appendToFilters = computed(() => {
	const managed = props.controller.managedDoctypes;
	const base = { istable: 0, issingle: 0 };
	return managed.length ? { ...base, name: ["not in", managed] } : base;
});

const mappings: { slot: MappingSlot; label: () => string }[] = [
	{ slot: "sender_field", label: () => __("Phone number") },
	{ slot: "sender_name_field", label: () => __("Contact name") },
	{ slot: "message_field", label: () => __("Message text") },
	{ slot: "timestamp_field", label: () => __("Message time") },
];
</script>

<template>
	<div class="flex flex-col text-ink-gray-8">
		<div
			v-if="doc.display_phone_number || doc.profile_photo"
			class="mb-5 flex items-center gap-3"
		>
			<Avatar size="xl" :image="doc.profile_photo" :label="doc.account_name || doc.name" />
			<div class="flex min-w-0 flex-col gap-0.5">
				<span class="truncate text-base-medium text-ink-gray-8">
					{{ doc.account_name || doc.name }}
				</span>
				<span class="text-sm tabular-nums text-ink-gray-5">
					{{ doc.display_phone_number }}
				</span>
			</div>
		</div>

		<FormLayout v-model:doc="controller.doc" :layout="layout" />
		<slot name="settings" :doc="controller.doc" />

		<div v-if="showAppendActions" class="mt-5 border-t border-outline-elevation-2 pt-5">
			<div class="text-base-medium text-ink-gray-9">{{ __("Append action") }}</div>
			<p class="mt-1 text-p-sm text-ink-gray-6">
				{{
					__(
						"Append messages from a new number to the record with that number, or to a new one made from these fields."
					)
				}}
			</p>
			<div class="mt-4 grid gap-4 sm:grid-cols-2">
				<Link
					class="sm:col-span-2"
					doctype="DocType"
					:label="__('Link to')"
					:filters="appendToFilters"
					:model-value="doc.append_to || null"
					placeholder=""
					@update:model-value="
						(v) => controller.setAppendTo(v == null ? null : String(v))
					"
				/>
				<Combobox
					v-for="mapping in mappings"
					:key="mapping.slot"
					:label="mapping.label()"
					:model-value="doc[mapping.slot] || null"
					:options="controller.optionsFor(doc.append_to, mapping.slot)"
					:disabled="!doc.append_to"
					placeholder=""
					@update:model-value="
						(v) => (controller.doc[mapping.slot] = v == null ? '' : String(v))
					"
				/>
			</div>
		</div>

		<ErrorMessage class="mt-4" :message="errorMessage" />
	</div>
</template>
