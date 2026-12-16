<script setup lang="ts">
import { Button, TextInput, toast } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";

/** A value with a Copy button; read-only unless `editable`. */
const props = defineProps<{ label: string; editable?: boolean }>();
const value = defineModel<string>({ default: "" });

async function copy() {
	try {
		await navigator.clipboard.writeText(value.value);
		toast.success(__("{0} copied", [props.label]));
	} catch {
		toast.error(__("Couldn't copy. Select the text and copy it instead."));
	}
}
</script>

<template>
	<div class="flex items-center gap-2">
		<TextInput
			v-model="value"
			class="min-w-0 flex-1"
			:aria-label="label"
			:readonly="!editable"
		/>
		<Button icon-left="lucide-copy" :label="__('Copy')" @click="copy" />
	</div>
</template>
