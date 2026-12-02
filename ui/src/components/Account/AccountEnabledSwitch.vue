<script setup lang="ts">
import { ref } from "vue";
import { Switch } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";
import DisableAccountDialog from "./DisableAccountDialog.vue";
import type { AccountController } from "./types";

const props = defineProps<{
	controller: AccountController;
	/** Shows the state without letting it change, for a reader. */
	readOnly?: boolean;
	/** What to show until the account has loaded, such as the state the accounts list had. */
	enabledWhileLoading?: boolean;
}>();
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
	<Switch
		size="sm"
		control-position="start"
		:label="__('Enabled')"
		:model-value="controller.loading ? enabledWhileLoading !== false : !controller.doc.disabled"
		:disabled="readOnly || controller.loading"
		data-testid="whatsapp-account-enabled"
		@update:model-value="toggle"
	/>
	<DisableAccountDialog
		v-model:open="confirming"
		:note="__('Changes apply when you save.')"
		@confirm="disable"
	/>
</template>
