<script setup lang="ts">
import { computed } from "vue";
import { Button, LoadingIndicator, toast } from "frappe-ui";
import { serverErrorMessage } from "../../utils/serverError";
import { translate as __ } from "@framework/ui/utils/translate";
import AccountEnabledSwitch from "../Account/AccountEnabledSwitch.vue";
import AccountForm from "../Account/AccountForm.vue";
import AccountMenu from "../Account/AccountMenu.vue";
import { useAccount } from "../Account/useAccount";
import type { AccountController, AccountListRow, WhatsAppAccount } from "../Account/types";
import SubpageHeader from "./SubpageHeader.vue";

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
const title = computed(() => props.name || __("New account"));
const loadFailed = computed(() => Boolean(account.error) && !account.isNew && !account.doc.name);
const editable = computed(() => props.canWrite && !loadFailed.value);
// A new account starts enabled, so the switch waits until there is an account to disable.
const showEnabled = computed(() => !isNew.value && !loadFailed.value);

async function save() {
	const wasNew = account.isNew;
	const saved = await account.save();
	if (!saved) return false;
	toast.success(wasNew ? __("Account created") : __("Account updated"));
	reportSubscription();
	if (wasNew) emit("created", saved);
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
	dirty: computed(() => editable.value && account.isDirty),
	saving: computed(() => account.saving),
	save,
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
			:save-disabled="account.loading || (!account.isDirty && !isNew)"
			:saving="account.saving"
			:save-label="isNew ? __('Create') : __('Save')"
			@back="emit('back')"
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
			<AccountForm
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
