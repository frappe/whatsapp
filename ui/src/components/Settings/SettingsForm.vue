<script setup lang="ts">
import { computed, provide } from "vue";
import { Button, ErrorMessage, LoadingIndicator, TextInput, toast } from "frappe-ui";
import { CommitKey, FormLayout, NO_COMMIT } from "@framework/ui/components/FormLayout";
import type { FormLayoutSchema } from "@framework/ui/components/FormLayout";
import { translate as __ } from "@framework/ui/utils/translate";
import { serverErrorMessage } from "../../utils/serverError";
import type { WhatsAppSettingsController } from "./useWhatsAppSettings";

const props = defineProps<{ controller: WhatsAppSettingsController; canWrite?: boolean }>();

provide(CommitKey, NO_COMMIT);

const WEBHOOK_PATH = "/api/method/whatsapp.whatsapp.webhook.handler";
const webhookUrl = `${window.location.origin}${WEBHOOK_PATH}`;

const layout = computed<FormLayoutSchema>(() => [
	{
		sections: [
			{
				hideLabel: true,
				hideBorder: true,
				columns: [
					{
						fields: [
							{
								fieldname: "whatsapp_api_url",
								fieldtype: "Data",
								label: __("API URL"),
								readOnly: !props.canWrite,
							},
							{
								fieldname: "whatsapp_api_version",
								fieldtype: "Data",
								label: __("API version"),
								readOnly: !props.canWrite,
							},
						],
					},
					{
						fields: [
							{
								fieldname: "webhook_verify_token",
								fieldtype: "Data",
								label: __("Webhook verify token"),
								description: __(
									"Paste the same token into the webhook settings of your Meta app."
								),
								readOnly: !props.canWrite,
							},
							{
								fieldname: "webhook_secret",
								fieldtype: "Data",
								label: __("Webhook secret"),
								description: __(
									"Your Meta app's App Secret, used to check that webhooks come from Meta."
								),
								readOnly: !props.canWrite,
							},
						],
					},
				],
			},
		],
	},
]);

async function copyUrl() {
	try {
		await navigator.clipboard.writeText(webhookUrl);
		toast.success(__("Webhook URL copied"));
	} catch {
		toast.error(__("Couldn't copy. Select the URL and copy it instead."));
	}
}
</script>

<template>
	<div v-if="controller.loading && !controller.doc.modified" class="flex justify-center py-16">
		<LoadingIndicator class="size-6" />
	</div>
	<div v-else class="flex flex-col gap-6 text-ink-gray-8">
		<div class="flex flex-col gap-1.5">
			<span class="text-xs text-ink-gray-5">{{ __("Callback URL") }}</span>
			<div class="flex items-center gap-2">
				<TextInput class="min-w-0 flex-1" :model-value="webhookUrl" readonly />
				<Button icon-left="lucide-copy" :label="__('Copy')" @click="copyUrl" />
			</div>
			<p class="text-p-sm text-ink-gray-5">
				{{
					__(
						"Set this as the callback URL in your Meta app's WhatsApp webhook configuration."
					)
				}}
			</p>
		</div>
		<FormLayout v-model:doc="controller.doc" :layout="layout" />
		<ErrorMessage :message="serverErrorMessage(controller.error)" />
	</div>
</template>
