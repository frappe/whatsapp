<script lang="ts">
// Permissions outlive the panel, so reopening it draws its buttons at once.
let knownPermissions: import("./types").SettingsPermissions | null = null;
</script>

<script setup lang="ts">
import { computed, ref, shallowRef, useTemplateRef, watchEffect } from "vue";
import { useElementSize } from "@vueuse/core";
import { Badge, Button, LoadingIndicator, Select, Tabs, call, dialog, toast } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";
import AccountList from "../Account/AccountList.vue";
import ListEmptyState from "../common/ListEmptyState.vue";
import WhatsAppIcon from "../common/WhatsAppIcon.vue";
import { useAccountList } from "../Account/useAccountList";
import type { AccountController, WhatsAppAccount } from "../Account/types";
import FlowList from "../FlowBuilder/FlowList.vue";
import NewFlowDialog from "../FlowBuilder/NewFlowDialog.vue";
import { useFlowList } from "../FlowBuilder/useFlowBuilder";
import type { FlowListSession } from "../FlowBuilder/listSession";
import TemplateList from "../Template/TemplateList.vue";
import { useTemplateList } from "../Template/useTemplateList";
import AccountPage from "./AccountPage.vue";
import { builderChrome as translatedBuilderChrome, buttonChrome } from "./chromeTranslations";
import FlowBuilderDialog from "./FlowBuilderDialog.vue";
import { flowAccounts } from "./flowAccounts";
import { homeScreen, type HomeScreen } from "./homeScreen";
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
		/** Shows the account's Append action section; a host that chooses `append_to` itself passes false. */
		showAppendActions?: boolean;
		/**
		 * The host app, such as "crm". Every tab then shows only that app's accounts and their
		 * templates and Flows, and a new account belongs to it. Without it, everything shows.
		 */
		app?: string;
		/** More tabs, drawn by the host app in the `custom-tab` slot. They edit `WA Settings`, so they share the Advanced tab's Save. */
		customTabs?: { value: string; label: string }[];
	}>(),
	{ initialTab: "templates", showAppendActions: true }
);
const emit = defineEmits<{ created: [kind: "template" | "account", name: string] }>();
defineSlots<{
	/** Replaces the panel's title and description. The primary button stays beside it. */
	header?: (props: { title: string; dirty: boolean }) => unknown;
	/** More account settings, right under the form's Settings section. The host sets the spacing. */
	"account-settings"?: (props: {
		doc: WhatsAppAccount;
		controller: AccountController;
	}) => unknown;
	/** The content of one of `customTabs`, editing the same `WA Settings` as the Advanced tab. */
	"custom-tab"?: (props: {
		tab: string;
		settings: WhatsAppSettingsController;
		canWrite: boolean;
	}) => unknown;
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
const { width, height } = useElementSize(root);
const narrow = computed(() => width.value > 0 && width.value < 640);

// A tab's empty state centres on the whole panel rather than on the space under the header
// and tabs, so the tab content gets bottom padding as tall as what sits above it.
const tabContent = useTemplateRef<HTMLElement>("tabContent");
const centringOffset = ref(0);
watchEffect(
	() => {
		void width.value;
		void height.value;
		const content = tabContent.value;
		if (!content || !root.value) return;
		const innerTop = (el: HTMLElement) =>
			el.getBoundingClientRect().top + parseFloat(getComputedStyle(el).paddingTop);
		centringOffset.value = Math.max(0, innerTop(content) - innerTop(root.value));
	},
	{ flush: "post" }
);

const tab = ref<SettingsTab | string>(props.initialTab);
const view = shallowRef<View>({ kind: "home" });
const page = useTemplateRef<{
	title: string;
	dirty: boolean;
	saving: boolean;
	save(): Promise<boolean>;
	discard(): Promise<void>;
	/** A page with steps goes back a step; true when it did. */
	back?(): boolean;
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

const builderChrome = translatedBuilderChrome();
const flowChrome = buttonChrome();

const accounts = useAccountList({ app: props.app });
const templates = useTemplateList(
	props.app
		? { accounts: () => (accounts.loaded ? accounts.rows.map((row) => row.name) : null) }
		: {}
);
const flows = shallowRef<FlowListSession | null>(null);
const chosenFlowAccount = ref("");
const flowBusinessIds = ref<string[] | null>(null);
const settings = shallowRef<WhatsAppSettingsController | null>(null);
const creatingFlow = ref(false);
const openFlow = ref("");

const screen = computed<HomeScreen>((previous) =>
	homeScreen(
		{ permissionsKnown: Boolean(permissions.value), accounts: accounts.state },
		previous
	)
);

const tabs = computed(() =>
	[
		{ value: "templates", label: __("Templates"), doctype: "WA Template" as const },
		{ value: "flows", label: __("Flows"), doctype: "WA Flow" as const },
		{ value: "accounts", label: __("Accounts"), doctype: "WA Account" as const },
		...(props.customTabs ?? []).map((t) => ({ ...t, doctype: "WA Settings" as const })),
		{ value: "advanced", label: __("Advanced"), doctype: "WA Settings" as const },
	].filter((t) => !permissions.value || can(t.doctype, "read"))
);

const onSettingsTab = computed(
	() => tab.value === "advanced" || Boolean(props.customTabs?.some((t) => t.value === tab.value))
);

const flowChoice = computed(() => flowAccounts(accounts.rows, flowBusinessIds.value));
const flowAccountOptions = computed(() => flowChoice.value.options);
const flowAccount = computed(() =>
	flowAccountOptions.value.some((option) => option.value === chosenFlowAccount.value)
		? chosenFlowAccount.value
		: flowChoice.value.first
);

// Refetched as the shown list changes, so a first Flow created or synced brings the choice.
watchEffect(() => {
	if (tab.value !== "flows" || !flows.value?.loaded) return;
	void flows.value.rows.length;
	call<string[]>("whatsapp.whatsapp.flows.builder_reads.get_flow_business_ids").then(
		(ids) => (flowBusinessIds.value = ids)
	);
});

watchEffect(() => {
	const account = flowAccount.value;
	if (tab.value !== "flows" || screen.value !== "tabs" || !accounts.loaded) return;
	if (flows.value && flows.value.account === account) return;
	flows.value = useFlowList({ account });
});

watchEffect(() => {
	if (onSettingsTab.value && !settings.value) settings.value = useWhatsAppSettings();
});

watchEffect(() => {
	dirty.value =
		view.value.kind === "home"
			? onSettingsTab.value && Boolean(settings.value?.isDirty)
			: Boolean(page.value?.dirty);
});

const title = computed(() =>
	view.value.kind === "home" ? __("WhatsApp") : page.value?.title ?? ""
);
const saving = computed(() =>
	view.value.kind === "home" ? Boolean(settings.value?.saving) : Boolean(page.value?.saving)
);

const setupCopy = computed(() => {
	if (!can("WA Account", "write"))
		return {
			title: __("WhatsApp is not set up yet"),
			description: __("Ask an administrator to connect a WhatsApp number."),
		};
	return {
		title: __("Connect a WhatsApp number"),
		description: __(
			"Message your customers on WhatsApp. To connect, you need the phone number ID and access token from your Meta app."
		),
	};
});

const primary = computed(() => {
	if (view.value.kind !== "home" || screen.value === "loading") return null;
	if (screen.value === "setup")
		return can("WA Account", "write")
			? { label: __("New"), icon: "lucide-plus", run: () => openAccount("") }
			: null;
	if (tab.value === "templates" && can("WA Template", "write"))
		return { label: __("New"), icon: "lucide-plus", run: () => newTemplate() };
	if (tab.value === "flows" && can("WA Flow", "write") && flows.value?.account && !narrow.value)
		return {
			label: __("New"),
			icon: "lucide-plus",
			run: () => (creatingFlow.value = true),
		};
	if (tab.value === "accounts" && can("WA Account", "write"))
		return { label: __("New"), icon: "lucide-plus", run: () => openAccount("") };
	if (onSettingsTab.value && settings.value?.isDirty)
		return {
			label: __("Save"),
			icon: undefined,
			loading: settings.value.saving,
			run: () => save(),
		};
	return null;
});

function newTemplate(referenceDoctype = "") {
	// A template is sent from an account, so the setup screen stays until there is one.
	if (screen.value === "setup") return;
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
	if (page.value?.back?.()) return;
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

async function created(kind: "template" | "account", name: string) {
	emit("created", kind, name);
	if (kind === "account" && screen.value === "setup") {
		// The page stays until the list has the first account, so the setup screen never shows again.
		tab.value = "accounts";
		await accounts.load();
		view.value = { kind: "home" };
		return;
	}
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
			:name="view.name"
			:list-row="templates.rows.find((row) => row.name === view.name)"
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
			:name="view.name"
			:list-row="accounts.rows.find((row) => row.name === view.name)"
			:can-write="can('WA Account', 'write')"
			:show-append-actions="showAppendActions"
			:app="app"
			:setup="!view.name && screen === 'setup'"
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
			<div class="flex items-start justify-between gap-4 pb-4" :class="{ hidden: headless }">
				<div class="flex min-w-0 flex-col gap-1">
					<slot name="header" :title="title" :dirty="dirty">
						<h2 class="flex items-center gap-2 text-md-semibold text-ink-gray-8">
							{{ title }}
							<Badge
								v-if="dirty"
								:label="__('Not Saved')"
								variant="subtle"
								theme="amber"
							/>
						</h2>
						<p class="max-w-md text-p-sm text-ink-gray-6">
							{{
								__("Templates, Flows, accounts and the Meta Cloud API connection.")
							}}
						</p>
					</slot>
				</div>
				<!-- On the setup screen the button sits under the text, unless the host has a place for it. -->
				<Teleport
					v-if="primary && (screen !== 'setup' || actionsTarget)"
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
				class="py-16 text-center text-p-base text-ink-gray-7"
			>
				{{ serverErrorMessage(permissionsError) }}
			</p>
			<div
				v-else-if="screen === 'loading'"
				class="flex flex-1 items-center justify-center py-16"
			>
				<LoadingIndicator class="size-6" />
			</div>
			<div v-else-if="screen === 'setup'" class="flex min-h-0 flex-1 overflow-auto">
				<ListEmptyState
					class="m-auto max-w-sm"
					:title="setupCopy.title"
					:description="setupCopy.description"
				>
					<template #icon>
						<WhatsAppIcon class="size-6 text-ink-gray-6" />
					</template>
					<template v-if="primary && !actionsTarget" #default>
						<Button
							variant="solid"
							:icon-left="primary.icon"
							:label="primary.label"
							@click="primary.run"
						/>
					</template>
				</ListEmptyState>
			</div>
			<Tabs
				v-else
				v-model="tab"
				as="div"
				:tabs="tabs"
				class="min-h-0 flex-1 [&>[data-slot=tab-panel]]:flex [&>[data-slot=tab-panel]]:min-h-0 [&>[data-slot=tab-panel]]:flex-col [&>[data-slot=tab-panel]]:overflow-auto"
			>
				<template #tab-panel="{ tab: panel }">
					<div
						ref="tabContent"
						class="flex flex-1 flex-col pt-4 sm:pt-5"
						:style="{ paddingBottom: `${centringOffset}px` }"
					>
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
								<Select
									v-if="flowAccountOptions.length > 1"
									class="mb-4 w-56"
									:label="__('Account')"
									:options="flowAccountOptions"
									:model-value="flowAccount"
									@update:model-value="
										(value) => (chosenFlowAccount = String(value))
									"
								/>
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
						<slot
							v-else-if="settings && panel.value !== 'advanced'"
							name="custom-tab"
							:tab="panel.value"
							:settings="settings"
							:can-write="can('WA Settings', 'write')"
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
}

/* The panel has no padding, so the scroll box reaches past its content: 12px at the sides for a
   list row's hover surface, 4px below for a focused control's ring. */
.wa-settings-tabs :deep([role="tabpanel"]) {
	margin: 0 -0.75rem -0.25rem;
	padding: 0 0.75rem 0.25rem;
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
