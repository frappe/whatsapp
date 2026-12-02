<script setup lang="ts">
import { computed, ref, shallowRef } from "vue";
import { Badge, Button, Dialog, Dropdown, Skeleton, toast } from "frappe-ui";
import { List, ListCell, ListRow, ListRows } from "frappe-ui/list";
import { translate as __ } from "@framework/ui/utils/translate";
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

const deleting = shallowRef<AccountListRow | null>(null);
const linked = ref<AccountUsage[]>([]);
const working = ref(false);

const columns = computed(() => ["minmax(0,1fr)", "auto", ...(props.canWrite ? ["2.5rem"] : [])]);
const multiple = computed(() => props.controller.rows.length > 1);
const firstLoad = computed(() => !props.controller.loaded && !props.controller.error);

function title(row: AccountListRow) {
	return row.account_name || row.name;
}

function options(row: AccountListRow) {
	const items = [
		{ label: __("Edit"), icon: "lucide-pencil", onClick: () => emit("open", row.name) },
	];
	if (multiple.value && row.name !== props.controller.defaultAccount) {
		items.push({
			label: __("Set as default"),
			icon: "lucide-check-circle",
			onClick: () => setDefault(row),
		});
	}
	if (!props.controller.deleteBlocked(row.name)) {
		items.push({ label: __("Delete"), icon: "lucide-trash-2", onClick: () => askDelete(row) });
	}
	return items;
}

function askDelete(row: AccountListRow) {
	linked.value = [];
	deleting.value = row;
}

async function setDefault(row: AccountListRow) {
	try {
		await props.controller.setDefault(row.name);
		toast.success(__("{0} is now the default account", [title(row)]));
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
	<div class="flex flex-col gap-6 text-ink-gray-8">
		<div
			v-if="controller.error && !controller.loaded"
			class="flex flex-col items-center gap-3 py-16 text-center"
		>
			<p class="text-p-base text-ink-gray-7">
				{{ __("Couldn't load accounts") }}: {{ serverErrorMessage(controller.error) }}
			</p>
			<Button :label="__('Retry')" @click="controller.load()" />
		</div>

		<div
			v-else-if="controller.loaded && !controller.rows.length"
			class="flex flex-col items-center gap-3 py-16 text-center"
		>
			<div class="flex size-12 items-center justify-center rounded-full bg-surface-gray-2">
				<span class="lucide-phone size-6 text-ink-gray-6" aria-hidden="true" />
			</div>
			<div class="flex flex-col gap-1">
				<p class="text-base-medium text-ink-gray-8">
					{{ __("No WhatsApp accounts yet") }}
				</p>
				<p class="text-p-sm text-ink-gray-6">{{ __("Add one to start messaging.") }}</p>
			</div>
			<Button
				v-if="canWrite"
				variant="solid"
				icon-left="lucide-plus"
				:label="__('Add account')"
				@click="emit('new')"
			/>
		</div>

		<List
			v-else
			:columns="columns"
			:row-height="56"
			class="list-row-px-3 [&_[data-slot=list-divider]]:border-outline-elevation-2"
		>
			<ListRows v-if="firstLoad" :items="[{ name: 0 }, { name: 1 }]">
				<template #default="{ value }">
					<ListRow :value="value">
						<ListCell><Skeleton class="h-4 w-40 rounded-4" /></ListCell>
						<ListCell />
						<ListCell v-if="canWrite" />
					</ListRow>
				</template>
			</ListRows>
			<ListRows v-else :items="controller.rows">
				<template #default="{ item, value }">
					<ListRow :value="value" @click="emit('open', (item as AccountListRow).name)">
						<ListCell>
							<div class="flex min-w-0 flex-col gap-0.5">
								<span class="truncate text-base-medium text-ink-gray-8">
									{{ title(item as AccountListRow) }}
								</span>
								<span class="truncate text-p-sm text-ink-gray-5">
									{{ __("Phone ID: {0}", [item.phone_id || "-"]) }}
								</span>
							</div>
						</ListCell>
						<ListCell>
							<div class="flex items-center gap-2">
								<Badge
									v-if="item.disabled"
									variant="subtle"
									theme="gray"
									:label="__('Disabled')"
								/>
								<!-- With one account there is nothing to choose between, so the default goes unnamed. -->
								<Badge
									v-if="multiple && item.name === controller.defaultAccount"
									variant="subtle"
									theme="blue"
									:label="__('Default')"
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
