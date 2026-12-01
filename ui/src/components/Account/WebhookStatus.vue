<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { Badge, Button, Dialog, Dropdown, toast } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";
import { serverErrorMessage } from "../../utils/serverError";
import { webhookMenu } from "./webhook";
import type { AccountController, WebhookAction } from "./types";

const props = defineProps<{ controller: AccountController; canWrite?: boolean }>();

const checkError = ref("");
const confirmingRemoval = ref(false);

const state = computed(() => props.controller.webhook);
const error = computed(() => state.value?.error || checkError.value);
const appNames = computed(() =>
	(state.value?.subscribed_apps ?? [])
		.map((app) => app.name || app.id)
		.filter(Boolean)
		.join(", ")
);

const LABELS: Record<WebhookAction, () => { label: string; icon: string }> = {
	check: () => ({ label: __("Check subscription"), icon: "lucide-refresh-cw" }),
	subscribe: () => ({ label: __("Subscribe"), icon: "lucide-link" }),
	unsubscribe: () => ({ label: __("Remove subscription"), icon: "lucide-unlink" }),
};

const options = computed(() =>
	webhookMenu(props.controller.doc, state.value).map((action) => ({
		...LABELS[action](),
		onClick: () => (action === "unsubscribe" ? (confirmingRemoval.value = true) : run(action)),
	}))
);

const RUN: Record<WebhookAction, () => Promise<void>> = {
	check: () => props.controller.checkWebhook(),
	subscribe: () => props.controller.subscribeWebhook(),
	unsubscribe: () => props.controller.unsubscribeWebhook(),
};

async function run(action: WebhookAction) {
	checkError.value = "";
	try {
		await RUN[action]();
		if (action === "subscribe") toast.success(__("Subscribed the app to the WABA"));
		if (action === "unsubscribe") toast.success(__("Removed the webhook subscription"));
	} catch (e) {
		checkError.value = serverErrorMessage(e);
	}
}

async function remove() {
	await run("unsubscribe");
	confirmingRemoval.value = false;
}

watch(state, (value) => {
	if (value?.action === "subscribed") toast.success(__("Subscribed the app to the WABA"));
});

// The check needs write permission; a reader sees the form without it.
watch(
	() => [props.controller.doc.name, props.controller.loading] as const,
	([name, loading]) => {
		const { doc, webhook, webhookBusy } = props.controller;
		if (!props.canWrite || !name || loading || !doc.business_id || webhook || webhookBusy)
			return;
		run("check");
	},
	{ immediate: true }
);
</script>

<template>
	<div
		v-if="controller.doc.business_id"
		class="flex items-center justify-between gap-4 rounded-lg border border-outline-elevation-2 px-4 py-3"
		data-testid="whatsapp-webhook-status"
	>
		<div class="flex min-w-0 flex-col gap-1">
			<div class="flex items-center gap-2">
				<span class="text-base-medium text-ink-gray-8">{{ __("Webhooks") }}</span>
				<Badge
					v-if="controller.webhookBusy && !state"
					variant="subtle"
					theme="gray"
					:label="__('Checking')"
				/>
				<Badge
					v-else-if="state?.subscribed"
					variant="subtle"
					theme="green"
					:label="__('Subscribed')"
				/>
				<Badge
					v-else-if="state"
					variant="subtle"
					theme="amber"
					:label="__('Not subscribed')"
				/>
			</div>
			<p v-if="error" class="text-p-sm text-ink-red-4">{{ error }}</p>
			<p v-else-if="state?.subscribed" class="truncate text-p-sm text-ink-gray-5">
				{{ __("Meta sends this WABA's messages and status updates here.") }}
				<template v-if="appNames">{{ __("App: {0}", [appNames]) }}</template>
			</p>
			<p v-else-if="state" class="text-p-sm text-ink-gray-5">
				{{
					__(
						"Meta sends no webhooks for this WABA, so incoming messages and status updates won't arrive."
					)
				}}
			</p>
			<p v-else class="text-p-sm text-ink-gray-5">
				{{ __("Whether Meta sends this WABA's messages and status updates here.") }}
			</p>
		</div>
		<div v-if="canWrite && !controller.isNew" class="flex shrink-0 items-center gap-1">
			<Button
				v-if="state && !state.subscribed"
				:label="__('Subscribe')"
				:loading="controller.webhookBusy"
				@click="run('subscribe')"
			/>
			<Dropdown :options="options" align="end">
				<Button
					variant="ghost"
					icon="lucide-more-horizontal"
					:loading="controller.webhookBusy && Boolean(state?.subscribed)"
					:aria-label="__('Webhook actions')"
				/>
			</Dropdown>
		</div>

		<Dialog
			v-model:open="confirmingRemoval"
			:title="__('Remove webhook subscription?')"
			:actions="[
				{
					label: __('Remove subscription'),
					theme: 'red',
					variant: 'solid',
					loading: controller.webhookBusy,
					onClick: remove,
				},
			]"
		>
			<template #default>
				<p class="text-p-base text-ink-gray-7">
					{{
						__(
							"Meta stops sending this WABA's webhooks to the site, so incoming messages and status updates stop arriving. Saving a new Business ID, App ID or token subscribes again."
						)
					}}
				</p>
				<p v-if="state?.shared_with.length" class="mt-3 text-p-base text-ink-gray-7">
					{{
						__("These accounts share the WABA and stop receiving webhooks too: {0}", [
							state.shared_with.join(", "),
						])
					}}
				</p>
			</template>
		</Dialog>
	</div>
</template>
