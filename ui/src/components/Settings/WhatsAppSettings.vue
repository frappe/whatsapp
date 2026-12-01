<script lang="ts">
// Permissions outlive the panel, so reopening it draws its buttons at once.
let knownPermissions: import("./types").SettingsPermissions | null = null;
</script>

<script setup lang="ts">
import { computed, ref, shallowRef, useTemplateRef, watchEffect } from "vue";
import { useElementSize } from "@vueuse/core";
import { Badge, Button, LoadingIndicator, Tabs, call, dialog, toast } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";
import AccountList from "../Account/AccountList.vue";
import { useAccountList } from "../Account/useAccountList";
import type { AccountController, WhatsAppAccount } from "../Account/types";
import { FLOW_BUILDER_CHROME } from "../FlowBuilder/chrome";
import FlowList from "../FlowBuilder/FlowList.vue";
import NewFlowDialog from "../FlowBuilder/NewFlowDialog.vue";
import { useFlowList } from "../FlowBuilder/useFlowBuilder";
import type { FlowListSession } from "../FlowBuilder/listSession";
import { FLOW_BUTTON_CHROME } from "../Template/flowChrome";
import TemplateList from "../Template/TemplateList.vue";
import { useTemplateList } from "../Template/useTemplateList";
import AccountPage from "./AccountPage.vue";
import { translateChrome } from "./chrome";
import FlowBuilderDialog from "./FlowBuilderDialog.vue";
import SettingsForm from "./SettingsForm.vue";
import { serverErrorMessage } from "../../utils/serverError";
import TemplatePage from "./TemplatePage.vue";
import { useWhatsAppSettings, type WhatsAppSettingsController } from "./useWhatsAppSettings";
import type { SettingsPermissions, SettingsTab } from "./types";

const props = withDefaults(
	defineProps<{
		initialTab?: SettingsTab;
		/** Leaves out the panel's titles, back buttons and Save, for a host that draws them (a phone). */
		headless?: boolean;
		/** A Teleport target for the active tab's primary button, such as a phone action bar. */
		actionsTarget?: string;
		/** Shows the account's Append Actions table; a host that manages its own rows passes false. */
		showAppendActions?: boolean;
	}>(),
	{ initialTab: "templates", showAppendActions: true }
);
const emit = defineEmits<{ created: [kind: "template" | "account", name: string] }>();
defineSlots<{
	/** More account settings, under the form's Settings section. */
	"account-settings"?: (props: { doc: WhatsAppAccount; controller: AccountController }) => unknown;
}>();

/** True while a page or the Advanced tab has unsaved changes, for the host to guard its own navigation. */
const dirty = defineModel<boolean>("dirty", { default: false });
/** True while the Flow builder is open over the panel, for a host dialog to stop closing on outside clicks. */
const builderOpen = defineModel<boolean>("builderOpen", { default: false });

type View =
	| { kind: "home" }
	| { kind: "template"; name: string; referenceDoctype?: string }
	| { kind: "account"; name: string };

const root = useTemplateRef<HTMLElement>("root");
const { width } = useElementSize(root);
const narrow = computed(() => width.value > 0 && width.value < 640);

const tab = ref<SettingsTab>(props.initialTab);
const view = shallowRef<View>({ kind: "home" });
const page = useTemplateRef<{
	title: string;
	dirty: boolean;
	saving: boolean;
	save(): Promise<boolean>;
	discard(): Promise<void>;
}>("page");

const permissions = ref<SettingsPermissions | null>(knownPermissions);
const permissionsError = ref<unknown>(null);
call<SettingsPermissions>(
	"whatsapp.whatsapp.doctype.wa_account.wa_account.get_settings_permissions"
)
	.then((value) => (permissions.value = knownPermissions = value))
	.catch((e) => (permissionsError.value = e));
const can = (doctype: keyof SettingsPermissions, ptype: "read" | "write") =>
	Boolean(permissions.value?.[doctype]?.[ptype]);

const builderChrome = translateChrome(FLOW_BUILDER_CHROME);
const flowChrome = translateChrome(FLOW_BUTTON_CHROME);

const templates = useTemplateList();
const accounts = useAccountList();
const flows = shallowRef<FlowListSession | null>(null);
const settings = shallowRef<WhatsAppSettingsController | null>(null);
const creatingFlow = ref(false);
const openFlow = ref("");

const tabs = computed(() =>
	[
		{ value: "templates", label: __("Templates"), doctype: "WA Template" as const },
		{ value: "flows", label: __("Flows"), doctype: "WA Flow" as const },
		{ value: "accounts", label: __("Accounts"), doctype: "WA Account" as const },
		{ value: "advanced", label: __("Advanced"), doctype: "WA Settings" as const },
	].filter((t) => !permissions.value || can(t.doctype, "read"))
);

// Flows are listed, synced and created in the default account's business.
watchEffect(() => {
	const account = accounts.defaultAccount;
	if (tab.value !== "flows" || !accounts.loaded) return;
	if (flows.value && flows.value.account === (account || undefined)) return;
	flows.value = useFlowList({ account: account || undefined });
});

watchEffect(() => {
	if (tab.value === "advanced" && !settings.value) settings.value = useWhatsAppSettings();
});

watchEffect(() => {
	dirty.value =
		view.value.kind === "home"
			? tab.value === "advanced" && Boolean(settings.value?.isDirty)
			: Boolean(page.value?.dirty);
});

const title = computed(() =>
	view.value.kind === "home" ? __("WhatsApp") : page.value?.title ?? ""
);
const saving = computed(() =>
	view.value.kind === "home" ? Boolean(settings.value?.saving) : Boolean(page.value?.saving)
);

const primary = computed(() => {
	if (view.value.kind !== "home") return null;
	if (tab.value === "templates" && can("WA Template", "write"))
		return { label: __("New template"), icon: "lucide-plus", run: () => newTemplate() };
	if (tab.value === "flows" && can("WA Flow", "write") && flows.value?.account && !narrow.value)
		return {
			label: __("New flow"),
			icon: "lucide-plus",
			run: () => (creatingFlow.value = true),
		};
	if (tab.value === "accounts" && can("WA Account", "write"))
		return { label: __("Add account"), icon: "lucide-plus", run: () => openAccount("") };
	if (tab.value === "advanced" && settings.value?.isDirty)
		return {
			label: __("Save"),
			icon: undefined,
			loading: settings.value.saving,
			run: () => save(),
		};
	return null;
});

function newTemplate(referenceDoctype = "") {
	tab.value = "templates";
	view.value = { kind: "template", name: "", referenceDoctype };
}

function openTemplate(name: string) {
	view.value = { kind: "template", name };
}

function openAccount(name: string) {
	view.value = { kind: "account", name };
}

function home() {
	view.value = { kind: "home" };
	if (tab.value === "templates") templates.load();
	if (tab.value === "accounts") accounts.load();
}

/** Back to the list the page came from, asking first when that drops unsaved changes. */
function back() {
	if (!page.value?.dirty || view.value.kind === "home") return home();
	(document.activeElement as HTMLElement | null)?.blur();
	dialog.confirm({
		title: __("Unsaved changes"),
		message: __("Leave this page? Your changes will be lost."),
		confirmLabel: __("Leave"),
		cancelLabel: __("Stay"),
		onConfirm: ({ close }: { close: () => void }) => {
			close();
			home();
		},
	});
}

async function save() {
	if (view.value.kind !== "home") return page.value?.save() ?? false;
	const saved = (await settings.value?.save()) ?? false;
	if (saved) toast.success(__("Settings saved"));
	return saved;
}

async function discard() {
	if (view.value.kind !== "home") return page.value?.discard();
	return settings.value?.reload();
}

function created(kind: "template" | "account", name: string) {
	emit("created", kind, name);
	home();
}

function showFlows() {
	home();
	tab.value = "flows";
}

function setOpenFlow(name: string) {
	openFlow.value = name;
	builderOpen.value = Boolean(name);
}

defineExpose({ tab, view, title, saving, back, save, discard, newTemplate });
</script>

<template>
	<div ref="root" class="flex h-full flex-col text-ink-gray-8">
		<TemplatePage
			v-if="view.kind === 'template'"
			ref="page"
			:key="view.name || 'new'"
			class="p-4 sm:p-8"
			:name="view.name"
			:reference-doctype="view.referenceDoctype"
			:can-write="can('WA Template', 'write')"
			:can-read-flows="can('WA Flow', 'read')"
			:can-write-flows="can('WA Flow', 'write') && !narrow"
			:headless="headless"
			:actions-target="actionsTarget"
			:flow-chrome="flowChrome"
			:builder-chrome="builderChrome"
			@back="back"
			@created="(name) => created('template', name)"
			@manage-flows="showFlows"
			@builder-open="(open) => (builderOpen = open)"
		/>
		<AccountPage
			v-else-if="view.kind === 'account'"
			ref="page"
			:key="view.name || 'new'"
			class="p-4 sm:p-8"
			:name="view.name"
			:can-write="can('WA Account', 'write')"
			:show-append-actions="showAppendActions"
			:headless="headless"
			:actions-target="actionsTarget"
			@back="back"
			@created="(name) => created('account', name)"
		>
			<template v-if="$slots['account-settings']" #settings="{ doc, controller }">
				<slot name="account-settings" :doc="doc" :controller="controller" />
			</template>
		</AccountPage>

		<div v-else class="wa-settings-tabs flex h-full flex-col">
			<!-- Hidden rather than removed when headless, so the primary button can still teleport out. -->
			<div
				class="flex items-start justify-between gap-4 px-4 pb-4 pt-4 sm:px-8 sm:pt-8"
				:class="{ hidden: headless }"
			>
				<div class="flex min-w-0 flex-col gap-1">
					<h2 class="flex items-center gap-2 text-2xl-semibold text-ink-gray-9">
						{{ __("WhatsApp") }}
						<Badge
							v-if="dirty"
							:label="__('Not Saved')"
							variant="subtle"
							theme="amber"
						/>
					</h2>
					<p class="text-p-base text-ink-gray-6">
						{{ __("Templates, Flows, accounts and the Meta Cloud API connection.") }}
					</p>
				</div>
				<Teleport
					v-if="primary"
					defer
					:to="actionsTarget || 'body'"
					:disabled="!actionsTarget"
				>
					<Button
						variant="solid"
						:icon-left="primary.icon"
						:label="primary.label"
						:loading="primary.loading"
						@click="primary.run"
					/>
				</Teleport>
			</div>

			<p
				v-if="!permissions && permissionsError"
				class="px-4 py-16 text-center text-p-base text-ink-gray-7 sm:px-8"
			>
				{{ serverErrorMessage(permissionsError) }}
			</p>
			<div v-else-if="!permissions" class="flex flex-1 justify-center py-16">
				<LoadingIndicator class="size-6" />
			</div>
			<Tabs
				v-else
				v-model="tab"
				as="div"
				:tabs="tabs"
				class="min-h-0 flex-1 overflow-hidden [&>[data-slot=tab-panel]]:flex [&>[data-slot=tab-panel]]:min-h-0 [&>[data-slot=tab-panel]]:flex-col [&>[data-slot=tab-panel]]:overflow-auto"
			>
				<template #tab-panel="{ tab: panel }">
					<div class="flex flex-col px-4 py-4 sm:px-8 sm:py-5">
						<TemplateList
							v-if="panel.value === 'templates'"
							:controller="templates"
							:can-write="can('WA Template', 'write')"
							@open="openTemplate"
							@new="newTemplate()"
						/>
						<template v-else-if="panel.value === 'flows'">
							<p v-if="narrow" class="text-p-base text-ink-gray-5">
								{{ __("Edit Flows on a computer.") }}
							</p>
							<template v-else-if="flows">
								<FlowList
									:controller="flows"
									:can-write="can('WA Flow', 'write') && Boolean(flows.account)"
									:chrome="builderChrome"
									hide-header
									@new="creatingFlow = true"
									@open="setOpenFlow"
								/>
								<NewFlowDialog
									v-if="flows.account && can('WA Flow', 'write')"
									v-model:open="creatingFlow"
									:controller="flows"
									:account="flows.account"
									:chrome="builderChrome"
									@created="setOpenFlow"
								/>
							</template>
						</template>
						<AccountList
							v-else-if="panel.value === 'accounts'"
							:controller="accounts"
							:can-write="can('WA Account', 'write')"
							@open="openAccount"
							@new="openAccount('')"
						/>
						<SettingsForm
							v-else-if="settings"
							:controller="settings"
							:can-write="can('WA Settings', 'write')"
						/>
					</div>
				</template>
			</Tabs>
		</div>

		<FlowBuilderDialog
			:flow="openFlow"
			:chrome="builderChrome"
			:can-write="can('WA Flow', 'write')"
			@update:flow="setOpenFlow"
			@changed="flows?.load()"
		/>
	</div>
</template>

<style scoped>
/* frappe-ui bakes px-5 into the tab list; line the labels up with the header and panel instead. */
.wa-settings-tabs :deep([role="tablist"]) {
	padding-left: 0;
	padding-right: 0;
	margin-left: 2rem;
	margin-right: 2rem;
}

@media (max-width: 639.98px) {
	.wa-settings-tabs :deep([role="tablist"]) {
		margin-left: 1rem;
		margin-right: 1rem;
	}
}

/* reka-ui force-mounts every panel and marks the inactive ones `hidden`, but frappe-ui's `flex`
   on them outranks Tailwind's `[hidden]`, so they stay flex items splitting the height. */
.wa-settings-tabs :deep([role="tabpanel"][data-state="inactive"]) {
	display: none;
}

.wa-settings-tabs :deep([role="tabpanel"][data-state="active"]) {
	flex: 1 1 0%;
}
</style>
