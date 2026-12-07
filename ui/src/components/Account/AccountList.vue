<script setup lang="ts">
import { computed, ref, shallowRef, useTemplateRef } from "vue";
import { useElementSize } from "@vueuse/core";
import { Avatar, Badge, Button, Dialog, Dropdown, Skeleton, Switch, toast } from "frappe-ui";
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from "frappe-ui/list";
import { translate as __ } from "@framework/ui/utils/translate";
import ListEmptyState from "../common/ListEmptyState.vue";
import DisableAccountDialog from "./DisableAccountDialog.vue";
import { serverErrorMessage } from "../../utils/serverError";
import type { AccountListSession } from "./listSession";
import type { AccountListRow, AccountUsage } from "./types";

const props = defineProps<{ controller: AccountListSession; canWrite?: boolean }>();
const emit = defineEmits<{ open: [name: string]; new: [] }>();

const USAGE_LABELS: Record<string, () => string> = {
	"WA Message": () => __("Messages"),
	"WA Profile": () => __("Contacts"),
	"WA Template": () => __("Templates"),
	"WA Log": () => __("Logs"),
};

const SKELETON_ROWS = 2;

const root = useTemplateRef<HTMLElement>("root");
const { width } = useElementSize(root);
const compact = computed(() => width.value > 0 && width.value < 640);

const deleting = shallowRef<AccountListRow | null>(null);
const disabling = shallowRef<AccountListRow | null>(null);
const linked = ref<AccountUsage[]>([]);
const working = ref(false);

const state = computed(() => props.controller.state);

const columns = computed(() => [
	"minmax(0,2fr)",
	...(compact.value ? [] : ["minmax(0,1fr)"]),
	"3.5rem",
	...(props.canWrite ? ["1.75rem"] : []),
]);

function title(row: AccountListRow) {
	return row.account_name || row.name;
}

function options(row: AccountListRow) {
	return [
		{ label: __("Edit"), icon: "lucide-pencil", onClick: () => emit("open", row.name) },
		...(row.is_default || row.disabled
			? []
			: [
					{
						label: __("Set as default"),
						icon: "lucide-star",
						onClick: () => setDefault(row),
					},
			  ]),
		{ label: __("Delete"), icon: "lucide-trash-2", onClick: () => askDelete(row) },
	];
}

async function setDefault(row: AccountListRow) {
	try {
		await props.controller.setDefault(row.name);
		toast.success(__("{0} is the default", [title(row)]));
	} catch (e) {
		toast.error(serverErrorMessage(e));
	}
}

function askDelete(row: AccountListRow) {
	linked.value = [];
	deleting.value = row;
}

function toggle(row: AccountListRow, enabled: boolean) {
	if (enabled) setEnabled(row, true);
	else disabling.value = row;
}

function confirmDisable() {
	const row = disabling.value!;
	disabling.value = null;
	setEnabled(row, false);
}

async function setEnabled(row: AccountListRow, enabled: boolean) {
	try {
		await props.controller.setEnabled(row.name, enabled);
		toast.success(
			enabled ? __("{0} is enabled", [title(row)]) : __("{0} is disabled", [title(row)])
		);
	} catch (e) {
		toast.error(serverErrorMessage(e));
	}
}

async function act(run: () => Promise<void>) {
	working.value = true;
	try {
		await run();
	} catch (e) {
		toast.error(serverErrorMessage(e));
	} finally {
		working.value = false;
	}
}

function confirmDelete() {
	const row = deleting.value!;
	return act(async () => {
		linked.value = await props.controller.remove(row.name);
		if (linked.value.length) return;
		deleting.value = null;
		toast.success(__("Account deleted"));
	});
}

function disable() {
	const row = deleting.value!;
	return act(async () => {
		await props.controller.disable(row.name);
		deleting.value = null;
		toast.success(__("{0} is disabled", [title(row)]));
	});
}

const dialogTitle = computed(() => {
	const name = deleting.value ? title(deleting.value) : "";
	return linked.value.length ? __("Can't delete {0}", [name]) : __("Delete {0}?", [name]);
});

const dialogActions = computed(() => {
	if (!linked.value.length) {
		return [
			{
				label: __("Delete"),
				theme: "red",
				variant: "solid",
				loading: working.value,
				onClick: confirmDelete,
			},
		];
	}
	if (deleting.value?.disabled) return [];
	return [
		{
			label: __("Disable instead"),
			variant: "solid",
			loading: working.value,
			onClick: disable,
		},
	];
});
</script>

<template>
	<div ref="root" class="flex flex-1 flex-col gap-6 text-ink-gray-8">
		<div
			v-if="state === 'error'"
			class="my-auto flex flex-col items-center gap-3 py-16 text-center"
		>
			<p class="text-p-base text-ink-gray-7">
				{{ __("Couldn't load accounts") }}: {{ serverErrorMessage(controller.error) }}
			</p>
			<Button :label="__('Retry')" @click="controller.load()" />
		</div>

		<!-- The host draws the screen's one solid New, so the button here is subtle. -->
		<ListEmptyState
			v-else-if="state === 'empty'"
			icon="lucide-phone"
			:title="__('No WhatsApp accounts yet')"
			:description="__('Add one to start messaging.')"
		>
			<template v-if="canWrite" #default>
				<Button
					variant="subtle"
					icon-left="lucide-plus"
					:label="__('New')"
					@click="emit('new')"
				/>
			</template>
		</ListEmptyState>

		<!-- `-mx-3` with `list-row-px-3`: the text stays flush with the heading and the hover surface reaches 12px past it. -->
		<List
			v-else
			:columns="columns"
			:row-height="44"
			class="-mx-3 list-row-px-3 [&_[data-slot=list-divider]]:border-outline-elevation-2 [&_[data-slot=list-header-border]]:border-outline-elevation-2"
		>
			<ListHeader>
				<ListHeaderCell>{{ __("Name") }}</ListHeaderCell>
				<ListHeaderCell v-if="!compact">{{ __("Number") }}</ListHeaderCell>
				<ListHeaderCell>{{ __("Enabled") }}</ListHeaderCell>
				<ListHeaderCell v-if="canWrite" />
			</ListHeader>
			<ListRows
				v-if="state === 'loading'"
				:items="Array.from({ length: SKELETON_ROWS }, (_, i) => ({ name: i }))"
			>
				<template #default="{ value }">
					<ListRow :value="value">
						<ListCell>
							<div class="flex items-center gap-2">
								<Skeleton class="size-6 shrink-0 rounded-full" />
								<Skeleton class="h-4 w-40 rounded-4" />
							</div>
						</ListCell>
						<ListCell v-if="!compact"
							><Skeleton class="h-4 w-28 rounded-4"
						/></ListCell>
						<ListCell><Skeleton class="h-4 w-[26px] rounded-full" /></ListCell>
						<ListCell v-if="canWrite" />
					</ListRow>
				</template>
			</ListRows>
			<ListRows v-else :items="controller.rows">
				<template #default="{ item, value }">
					<ListRow :value="value" @click="emit('open', (item as AccountListRow).name)">
						<ListCell>
							<div class="flex min-w-0 items-center gap-2">
								<Avatar
									size="md"
									:image="item.profile_photo"
									:label="title(item as AccountListRow)"
								/>
								<span class="truncate text-base-medium text-ink-gray-8">
									{{ title(item as AccountListRow) }}
								</span>
								<Badge
									v-if="item.is_default"
									class="shrink-0"
									theme="gray"
									variant="subtle"
									:label="__('Default')"
								/>
							</div>
						</ListCell>
						<ListCell v-if="!compact">
							<span class="truncate text-base tabular-nums text-ink-gray-7">
								{{ item.display_phone_number || item.phone_id }}
							</span>
						</ListCell>
						<ListCell>
							<!-- The switch saves by itself, so a click on it must not open the row. -->
							<div
								class="flex transition-opacity"
								:class="{
									'pointer-events-none opacity-50': controller.isToggling(
										item.name
									),
								}"
								:aria-busy="controller.isToggling(item.name)"
								@click.stop
							>
								<Switch
									size="sm"
									:model-value="!item.disabled"
									:disabled="!canWrite"
									:aria-label="__('{0} enabled', [title(item as AccountListRow)])"
									@update:model-value="(on: boolean) => toggle(item as AccountListRow, on)"
								/>
							</div>
						</ListCell>
						<ListCell v-if="canWrite">
							<Dropdown :options="options(item as AccountListRow)" align="end">
								<Button
									variant="ghost"
									icon="lucide-more-horizontal"
									:aria-label="__('Account actions')"
									@click.stop
								/>
							</Dropdown>
						</ListCell>
					</ListRow>
				</template>
			</ListRows>
		</List>

		<DisableAccountDialog
			:open="Boolean(disabling)"
			:account="disabling ? title(disabling) : ''"
			@update:open="(open) => !open && (disabling = null)"
			@confirm="confirmDisable"
		/>

		<Dialog
			:open="Boolean(deleting)"
			:title="dialogTitle"
			:actions="dialogActions"
			@update:open="(open) => !open && (deleting = null)"
		>
			<template #default>
				<p v-if="!linked.length" class="text-p-base text-ink-gray-7">
					{{
						__("This removes the account and stops its webhooks. It can't be undone.")
					}}
				</p>
				<template v-else>
					<p class="text-p-base text-ink-gray-7">
						{{
							deleting?.disabled
								? __("Accounts with history can't be deleted.")
								: __(
										"Accounts with history can't be deleted. Disable it instead to stop sending from it."
								  )
						}}
					</p>
					<div class="mt-4 flex flex-col gap-2">
						<div
							v-for="row in linked"
							:key="row.doctype"
							class="flex items-center justify-between text-p-sm"
						>
							<span class="text-ink-gray-5">{{
								USAGE_LABELS[row.doctype]?.() ?? row.doctype
							}}</span>
							<span class="text-ink-gray-8">{{ row.count }}</span>
						</div>
					</div>
				</template>
			</template>
		</Dialog>
	</div>
</template>
