<script setup lang="ts">
import { computed, ref } from "vue";
import { Button, LoadingIndicator, toast } from "frappe-ui";
import { serverErrorMessage } from "../../utils/serverError";
import { translate as __ } from "@framework/ui/utils/translate";
import AccountEnabledSwitch from "../Account/AccountEnabledSwitch.vue";
import AccountForm from "../Account/AccountForm.vue";
import AccountMenu from "../Account/AccountMenu.vue";
import { REQUIRED_FIELDS } from "../Account/accountLayout";
import { useAccount } from "../Account/useAccount";
import type { AccountController, AccountListRow, WhatsAppAccount } from "../Account/types";
import SetupSteps from "./SetupSteps.vue";
import SubpageHeader from "./SubpageHeader.vue";
import { useWhatsAppSettings } from "./useWhatsAppSettings";
import WebhookSetup from "./WebhookSetup.vue";

const props = defineProps<{
	/** Empty for a new account, which the first save creates. */
	name: string;
	/** The accounts list's row for this account, which the header draws from until the account loads. */
	listRow?: AccountListRow;
	canWrite?: boolean;
	showAppendActions?: boolean;
	/** The host's app: a new account belongs to it, and the form does not ask. */
	app?: string;
	/** The panel's host renders the back button and Save itself, on a phone. */
	headless?: boolean;
	actionsTarget?: string;
	/** The site's first account: a second step sets up Meta's webhook, and Create saves both. */
	setup?: boolean;
}>();
const emit = defineEmits<{ back: []; created: [name: string] }>();
defineSlots<{
	settings?: (props: { doc: WhatsAppAccount; controller: AccountController }) => unknown;
}>();

const account = useAccount({
	name: () => props.name,
	defaults: props.app ? { app: props.app } : {},
});

// From the prop, not the controller: a created account leaves this page, so until then the
// header stays the new account's.
const isNew = computed(() => !props.name);
const step = ref<1 | 2>(1);
const settings = props.setup ? useWhatsAppSettings() : null;
const onSetupStep = computed(() => Boolean(settings) && step.value === 2);
const title = computed(() =>
	onSetupStep.value ? __("Connect to Meta") : props.name || __("New account")
);
const saveLabel = computed(() => {
	if (settings) return step.value === 1 ? __("Next") : __("Create");
	return isNew.value ? __("Create") : __("Save");
});
const missingField = computed(() => REQUIRED_FIELDS.some((field) => !account.doc[field]));
const saveDisabled = computed(() => {
	if (account.loading || missingField.value) return true;
	if (!settings) return !account.isDirty && !isNew.value;
	if (step.value === 1) return settings.loading;
	return !settings.doc.webhook_verify_token || !settings.doc.webhook_secret;
});
const loadFailed = computed(() => Boolean(account.error) && !account.isNew && !account.doc.name);
const editable = computed(() => props.canWrite && !loadFailed.value);
// A new account starts enabled, so the switch waits until there is an account to disable.
const showEnabled = computed(() => !isNew.value && !loadFailed.value);

async function save() {
	if (settings && step.value === 1) return next(settings);
	if (settings?.isDirty && !(await settings.save())) return false;
	const wasNew = account.isNew;
	const saved = await account.save();
	if (!saved) return false;
	toast.success(wasNew ? __("Account created") : __("Account updated"));
	reportSubscription();
	if (wasNew) emit("created", saved);
	return true;
}

/** Opens the webhook step, with a verify token made for the admin when the site has none. */
function next(setup: NonNullable<typeof settings>) {
	setup.doc.webhook_verify_token ||= randomToken();
	step.value = 2;
	return false;
}

/** Hex, from `getRandomValues`, which works where `randomUUID` needs HTTPS. */
function randomToken() {
	const bytes = crypto.getRandomValues(new Uint8Array(12));
	return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Step 2 goes back to step 1; true when it did, so the panel stays on this page. */
function back() {
	if (!onSetupStep.value) return false;
	step.value = 1;
	return true;
}

/** There is no webhook status on the page, so a save that subscribed (or could not) says so. */
function reportSubscription() {
	const result = account.subscribedOnSave;
	if (result?.error) toast.error(__("Webhooks are not set up: {0}", [result.error]));
	else if (result?.action === "subscribed") toast.success(__("Subscribed the app to the WABA"));
}

defineExpose({
	title,
	dirty: computed(() => editable.value && (account.isDirty || Boolean(settings?.isDirty))),
	saving: computed(() => account.saving || Boolean(settings?.saving)),
	save,
	back,
	discard: () => account.reload(),
});
</script>

<template>
	<div class="flex h-full flex-col gap-6">
		<SubpageHeader
			:headless="headless"
			:actions-target="actionsTarget"
			:title="title"
			:indicator="account.isDirty && !isNew ? { label: 'Not Saved', theme: 'amber' } : null"
			:show-save="editable"
			:save-disabled="saveDisabled"
			:saving="account.saving || settings?.saving"
			:save-label="saveLabel"
			@back="back() || emit('back')"
			@save="save"
		>
			<template v-if="!headless" #actions>
				<AccountEnabledSwitch
					v-if="showEnabled"
					:controller="account"
					:read-only="!canWrite"
					:enabled-while-loading="!listRow?.disabled"
				/>
			</template>
			<template #menu>
				<AccountMenu v-if="editable && !isNew" :controller="account" />
			</template>
		</SubpageHeader>
		<SetupSteps v-if="settings" v-model="step" />
		<div v-if="account.loading" class="flex flex-1 items-center justify-center">
			<LoadingIndicator class="size-6" />
		</div>
		<div
			v-else-if="loadFailed"
			class="flex flex-1 flex-col items-center justify-center gap-3 text-center"
		>
			<p class="text-p-base text-ink-gray-7">
				{{ __("Couldn't load the account") }}: {{ serverErrorMessage(account.error) }}
			</p>
			<div class="flex gap-2">
				<Button :label="__('Back')" @click="emit('back')" />
				<Button :label="__('Retry')" @click="account.reload()" />
			</div>
		</div>
		<!-- p-1/-m-1 leaves room for a focused control's ring at the scroll box's edge. -->
		<div v-else class="-m-1 flex flex-1 flex-col gap-6 overflow-y-auto p-1">
			<!-- A host that draws the header itself has no place for the switch, so it leads the form. -->
			<div v-if="headless && showEnabled" class="flex">
				<AccountEnabledSwitch :controller="account" :read-only="!canWrite" />
			</div>
			<WebhookSetup
				v-if="settings && onSetupStep"
				:settings="settings"
				:app-id="account.doc.app_id"
			/>
			<AccountForm
				v-else
				:controller="account"
				:show-append-actions="showAppendActions"
				:show-app="!app"
			>
				<template v-if="$slots.settings" #settings="{ doc }">
					<slot name="settings" :doc="doc" :controller="account" />
				</template>
			</AccountForm>
		</div>
	</div>
</template>
