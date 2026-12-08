<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { Button, Dropdown, dialog, toast } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";
import { serverErrorMessage } from "../../utils/serverError";
import { accountMenu } from "./webhook";
import type { AccountAction, AccountController } from "./types";

const props = defineProps<{ controller: AccountController }>();

const state = computed(() => props.controller.webhook);

const ITEMS: Record<AccountAction, () => { label: string; icon: string; theme?: string }> = {
	check: () => ({ label: __("Check subscription"), icon: "lucide-refresh-cw" }),
	unsubscribe: () => ({
		label: __("Unsubscribe from Meta"),
		icon: "lucide-unlink",
		theme: "red",
	}),
};

const RUN: Record<AccountAction, () => void> = { check, unsubscribe: askUnsubscribe };

const options = computed(() =>
	accountMenu(props.controller.doc, state.value).map((action) => ({
		...ITEMS[action](),
		onClick: RUN[action],
	}))
);

async function check() {
	try {
		await props.controller.checkWebhook();
		if (state.value?.subscribed) toast.success(__("The app is subscribed to this WABA"));
		else toast.warning(__("Not subscribed: Meta sends no webhooks for this WABA"));
	} catch (e) {
		toast.error(serverErrorMessage(e));
	}
}

function askUnsubscribe() {
	const consequence = __(
		"Meta stops sending this WABA's webhooks to the site, so incoming messages and status updates stop arriving. Saving a new Messaging ID, App ID or token subscribes again."
	);
	const shared = state.value?.shared_with.length
		? __("These accounts share the WABA and stop receiving webhooks too: {0}", [
				state.value.shared_with.join(", "),
		  ])
		: "";
	dialog.danger({
		title: __("Unsubscribe from Meta?"),
		message: [consequence, shared].filter(Boolean).join(" "),
		confirmLabel: __("Unsubscribe"),
		cancelLabel: __("Cancel"),
		onConfirm: async () => {
			try {
				await props.controller.unsubscribeWebhook();
				toast.success(__("Unsubscribed from Meta"));
			} catch (e) {
				toast.error(serverErrorMessage(e));
			}
		},
	});
}

// Unsubscribe shows only once Meta says the app is subscribed, so ask once the account loads.
let checked = "";
watch(
	() => [props.controller.doc.name, props.controller.loading] as const,
	([name, loading]) => {
		if (!name || loading || !props.controller.doc.business_id || checked === name) return;
		checked = name;
		props.controller.checkWebhook({ silent: true }).catch(() => {});
	},
	{ immediate: true }
);
</script>

<template>
	<!-- The button keeps its place while the account loads; an account with nothing to offer hides it. -->
	<Dropdown :options="options" align="end">
		<Button
			variant="ghost"
			icon="lucide-more-horizontal"
			:class="{ invisible: !controller.loading && !options.length }"
			:disabled="controller.loading"
			:loading="controller.webhookBusy"
			:aria-label="__('Account actions')"
		/>
	</Dropdown>
</template>
