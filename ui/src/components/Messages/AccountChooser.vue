<script setup lang="ts">
import { ref } from "vue";
import { Avatar, Badge, Checkbox } from "frappe-ui";
import type { AccountChooserProps } from "./types";

const props = withDefaults(defineProps<AccountChooserProps>(), {
	recipientName: "this contact",
	titleLabel: "Message {0} on WhatsApp",
	descriptionLabel: "Choose the number to send from. Replies come back to the same number.",
	defaultAccount: null,
	defaultLabel: "Default",
	setDefaultLabel: "Use this number by default",
});

const emit = defineEmits<{ choose: [name: string]; "set-default": [name: string] }>();

const makeDefault = ref(false);

const title = () => props.titleLabel.replace("{0}", props.recipientName);

function choose(name: string) {
	if (makeDefault.value && name !== props.defaultAccount) emit("set-default", name);
	emit("choose", name);
}
</script>

<template>
	<div class="mx-auto flex w-full max-w-md flex-col gap-5 py-6">
		<div class="flex flex-col gap-1 text-center">
			<h3 class="text-md-semibold text-ink-gray-8">{{ title() }}</h3>
			<p class="text-p-sm text-ink-gray-6">{{ descriptionLabel }}</p>
		</div>
		<!-- Whole cards are the click targets, so they are plain buttons, not frappe-ui Buttons. -->
		<div class="grid grid-cols-2 gap-3">
			<button
				v-for="account in accounts"
				:key="account.name"
				type="button"
				class="relative flex min-w-0 flex-col items-center gap-2 rounded-5 border border-outline-gray-2 px-3 py-4 text-center transition-colors hover:border-outline-gray-3 hover:bg-surface-gray-1"
				@click="choose(account.name)"
			>
				<Badge
					v-if="account.name === defaultAccount"
					class="absolute right-2 top-2"
					theme="gray"
					variant="subtle"
					:label="defaultLabel"
				/>
				<Avatar
					size="3xl"
					:image="account.profile_photo"
					:label="account.account_name || account.name"
				/>
				<span class="w-full truncate text-base-medium text-ink-gray-8">
					{{ account.account_name || account.name }}
				</span>
				<span class="w-full truncate text-sm tabular-nums text-ink-gray-5">
					{{ account.display_phone_number }}
				</span>
			</button>
		</div>
		<Checkbox
			v-if="canSetDefault"
			v-model="makeDefault"
			class="self-center"
			:label="setDefaultLabel"
		/>
	</div>
</template>
