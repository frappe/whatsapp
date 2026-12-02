<script setup lang="ts">
import { Button, Dialog } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";

defineProps<{
	/** The account's name, for the title. */
	account?: string;
	/** A last line under the consequences, such as when the change takes effect. */
	note?: string;
}>();
const emit = defineEmits<{ confirm: [] }>();
const open = defineModel<boolean>("open", { default: false });
</script>

<template>
	<Dialog
		v-model:open="open"
		:title="account ? __('Disable {0}?', [account]) : __('Disable WhatsApp account')"
		size="md"
	>
		<template #default>
			<ul class="list-disc space-y-1.5 pl-5 text-p-base text-ink-gray-7">
				<li>{{ __("You won't be able to send messages from this number.") }}</li>
				<li>{{ __("New messages still arrive and are saved.") }}</li>
				<li>
					{{
						__(
							"Automations, notifications, read receipts and the automatic daily sync are paused until you enable it again."
						)
					}}
				</li>
			</ul>
			<p v-if="note" class="mt-3 text-p-sm text-ink-gray-6">{{ note }}</p>
		</template>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button :label="__('Cancel')" @click="open = false" />
				<Button
					variant="solid"
					theme="red"
					:label="__('Disable')"
					data-testid="whatsapp-account-disable-confirm"
					@click="emit('confirm')"
				/>
			</div>
		</template>
	</Dialog>
</template>
