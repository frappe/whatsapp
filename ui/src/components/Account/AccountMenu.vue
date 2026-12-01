<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { Button, Dialog, Dropdown, toast } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";
import { serverErrorMessage } from "../../utils/serverError";
import { accountMenu } from "./webhook";
import type { AccountAction, AccountController } from "./types";

const props = defineProps<{ controller: AccountController }>();
/** After Disable or Enable changes the account, for the page to save it. */
const emit = defineEmits<{ save: [] }>();

const confirming = ref<"disable" | "unsubscribe" | null>(null);
const state = computed(() => props.controller.webhook);

const ITEMS: Record<AccountAction, () => { label: string; icon: string; theme?: string }> = {
	disable: () => ({ label: __("Disable"), icon: "lucide-pause-circle" }),
	enable: () => ({ label: __("Enable"), icon: "lucide-play-circle" }),
	check: () => ({ label: __("Check subscription"), icon: "lucide-refresh-cw" }),
	unsubscribe: () => ({
		label: __("Unsubscribe from Meta"),
		icon: "lucide-unlink",
		theme: "red",
	}),
};

const options = computed(() =>
	accountMenu(props.controller.doc, state.value).map((action) => ({
		...ITEMS[action](),
		onClick: () => select(action),
	}))
);

function select(action: AccountAction) {
	if (action === "enable") return setDisabled(0);
	if (action === "check") return check();
	confirming.value = action;
}

function setDisabled(value: 0 | 1) {
	props.controller.doc.disabled = value;
	confirming.value = null;
	emit("save");
}

async function check() {
	try {
		await props.controller.checkWebhook();
		if (state.value?.subscribed) toast.success(__("The app is subscribed to this WABA"));
		else toast.warning(__("Not subscribed: Meta sends no webhooks for this WABA"));
	} catch (e) {
		toast.error(serverErrorMessage(e));
	}
}

async function unsubscribe() {
	try {
		await props.controller.unsubscribeWebhook();
		toast.success(__("Unsubscribed from Meta"));
	} catch (e) {
		toast.error(serverErrorMessage(e));
	} finally {
		confirming.value = null;
	}
}

// What a save that changed the credentials did, since there is no status on the page.
watch(state, (value) => {
	if (value?.error)
		toast.error(__("Saved, but Meta refused the subscription: {0}", [value.error]));
	else if (value?.action === "subscribed") toast.success(__("Subscribed the app to the WABA"));
});

// Unsubscribe shows only once Meta says the app is subscribed, so ask once the account loads.
watch(
	() => [props.controller.doc.name, props.controller.loading] as const,
	([name, loading]) => {
		const { doc, webhook, webhookBusy } = props.controller;
		if (!name || loading || !doc.business_id || webhook || webhookBusy) return;
		props.controller.checkWebhook().catch(() => {});
	},
	{ immediate: true }
);

const dialog = computed(() =>
	confirming.value === "disable"
		? {
				title: __("Disable WhatsApp account"),
				action: __("Disable"),
				run: () => setDisabled(1),
		  }
		: {
				title: __("Unsubscribe from Meta?"),
				action: __("Unsubscribe"),
				run: unsubscribe,
		  }
);
</script>

<template>
	<Dropdown :options="options" align="end">
		<Button
			variant="ghost"
			icon="lucide-more-horizontal"
			:loading="controller.webhookBusy"
			:aria-label="__('Account actions')"
		/>
	</Dropdown>

	<Dialog
		:open="Boolean(confirming)"
		:title="dialog.title"
		size="md"
		@update:open="(open) => !open && (confirming = null)"
	>
		<template #default>
			<ul
				v-if="confirming === 'disable'"
				class="list-disc space-y-1.5 pl-5 text-p-base text-ink-gray-7"
			>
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
			<template v-else>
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
		</template>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button :label="__('Cancel')" @click="confirming = null" />
				<Button
					variant="solid"
					theme="red"
					:label="dialog.action"
					:loading="controller.webhookBusy || controller.saving"
					@click="dialog.run"
				/>
			</div>
		</template>
	</Dialog>
</template>
