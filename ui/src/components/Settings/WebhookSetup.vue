<script setup lang="ts">
import { computed } from "vue";
import { ErrorMessage, Password } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";
import { serverErrorMessage } from "../../utils/serverError";
import CopyField from "../common/CopyField.vue";
import { WEBHOOK_URL, type WhatsAppSettingsController } from "./useWhatsAppSettings";

/** The first account's second step: the Meta app's webhook values, saved to `WA Settings`. */
const props = defineProps<{ settings: WhatsAppSettingsController; appId?: string }>();

const metaApp = computed(() =>
	props.appId ? `https://developers.facebook.com/apps/${encodeURIComponent(props.appId)}/` : ""
);

const steps = computed(() => [
	{
		label: __("Callback URL"),
		description: __(
			"In WhatsApp › Configuration, click Edit under Webhook and paste this as the Callback URL."
		),
		link: metaApp.value && { href: metaApp.value, label: __("Open your Meta app") },
	},
	{
		label: __("Verify token"),
		description: __(
			"A random token, made for you. Type your own if you like. Paste it as the Verify token in Meta, click Verify and save, then subscribe to messages under Webhook fields."
		),
	},
	{
		label: __("App Secret"),
		description: __(
			"In App settings › Basic, click Show next to App secret and paste it here. It checks that messages come from Meta. Incoming messages are refused until it is set."
		),
		link: metaApp.value && {
			href: `${metaApp.value}settings/basic/`,
			label: __("Open Basic settings"),
		},
	},
]);
</script>

<template>
	<div class="flex flex-col gap-5 text-ink-gray-8">
		<p class="text-p-sm text-ink-gray-6">
			{{
				__(
					"Meta sends new messages to this site through a webhook. Do these three steps in your Meta app."
				)
			}}
		</p>
		<ol class="flex flex-col gap-5">
			<li v-for="(step, index) in steps" :key="step.label" class="flex gap-3">
				<span
					class="grid size-5 shrink-0 place-items-center rounded-full bg-surface-gray-2 text-xs text-ink-gray-6"
				>
					{{ index + 1 }}
				</span>
				<div class="flex min-w-0 flex-1 flex-col gap-1.5">
					<span class="text-base text-ink-gray-8">{{ step.label }}</span>
					<CopyField v-if="index === 0" :model-value="WEBHOOK_URL" :label="step.label" />
					<CopyField
						v-else-if="index === 1"
						v-model="settings.doc.webhook_verify_token"
						:label="step.label"
						editable
					/>
					<Password
						v-else
						v-model="settings.doc.webhook_secret"
						:aria-label="step.label"
						:placeholder="__('Paste the App Secret')"
					/>
					<p class="text-p-sm text-ink-gray-5">
						{{ step.description }}
						<a
							v-if="step.link"
							:href="step.link.href"
							target="_blank"
							rel="noopener noreferrer"
							class="whitespace-nowrap text-ink-gray-7 underline underline-offset-2"
						>
							{{ step.link.label }} ↗
						</a>
					</p>
				</div>
			</li>
		</ol>
		<ErrorMessage :message="serverErrorMessage(settings.error)" />
	</div>
</template>
