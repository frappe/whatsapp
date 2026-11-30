<script setup lang="ts">
import { ref } from "vue";
import { Button, Dialog, Switch } from "frappe-ui";
import type { AccountController } from "./types";

const props = defineProps<{ controller: AccountController }>();
const confirming = ref(false);

function toggle(enabled: boolean) {
	if (enabled) props.controller.doc.disabled = 0;
	else confirming.value = true;
}

function disable() {
	props.controller.doc.disabled = 1;
	confirming.value = false;
}
</script>

<template>
	<div class="flex items-center gap-2">
		<Switch
			size="sm"
			:model-value="!controller.doc.disabled"
			aria-label="Enabled"
			data-testid="whatsapp-account-enabled"
			@update:model-value="toggle"
		/>
		<span
			class="cursor-pointer text-sm-medium text-ink-gray-7"
			@click="toggle(Boolean(controller.doc.disabled))"
		>
			Enabled
		</span>
	</div>
	<Dialog v-model:open="confirming" title="Disable this account?" size="md">
		<template #default>
			<ul class="list-disc space-y-1.5 pl-5 text-p-base text-ink-gray-7">
				<li>Nothing can be sent from this number.</li>
				<li>The daily template and flow sync skips it.</li>
				<li>
					Incoming messages are saved, but no automations, notifications or read receipts
					run.
				</li>
			</ul>
			<p class="mt-3 text-p-sm text-ink-gray-6">Save the account to apply it.</p>
		</template>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button label="Cancel" @click="confirming = false" />
				<Button variant="solid" theme="red" label="Disable" @click="disable" />
			</div>
		</template>
	</Dialog>
</template>
