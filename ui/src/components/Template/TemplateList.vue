<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from "vue";
import { useElementSize } from "@vueuse/core";
import { Badge, Button, Skeleton, TextInput, dayjsLocal, toast } from "frappe-ui";
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from "frappe-ui/list";
import { Filter, serializeFilters } from "@framework/ui/components/Filter";
import type { FilterCondition } from "@framework/ui/components/Filter";
import { translate as __ } from "@framework/ui/utils/translate";
import ConfirmDeleteButton from "../common/ConfirmDeleteButton.vue";
import { serverErrorMessage } from "../../utils/serverError";
import { TEMPLATE_LIST_LIMIT } from "./listApi";
import { TEMPLATE_STATUS_THEME } from "./status";
import type { TemplateListSession } from "./listSession";
import type { TemplateFilters, TemplateListRow } from "./types";

const props = defineProps<{ controller: TemplateListSession; canWrite?: boolean }>();
const emit = defineEmits<{ open: [name: string]; new: [] }>();

const FILTER_FIELDS = [
	"status",
	"template_type",
	"language",
	"whatsapp_account",
	"reference_doctype",
	"creation",
	"owner",
];
const SKELETON_ROWS = 4;

const root = useTemplateRef<HTMLElement>("root");
const { width } = useElementSize(root);
const compact = computed(() => width.value > 0 && width.value < 640);

const search = ref("");
watch(search, (query) => props.controller.setSearch(query));
const conditions = ref<FilterCondition[]>([]);
watch(
	conditions,
	(value) => props.controller.setFilters(serializeFilters(value) as TemplateFilters),
	{
		deep: true,
	}
);

const filtering = computed(() =>
	Boolean(props.controller.search || props.controller.filters.length)
);
const firstLoad = computed(() => !props.controller.loaded && !props.controller.error);
const multipleAccounts = computed(() => props.controller.multipleAccounts);

const columns = computed(() => {
	const widths = compact.value
		? ["minmax(0,1fr)", "6rem"]
		: [
				"minmax(0,2fr)",
				"6rem",
				"7rem",
				"5rem",
				...(multipleAccounts.value ? ["minmax(0,1fr)"] : []),
				"7rem",
		  ];
	return props.canWrite ? [...widths, "2.5rem"] : widths;
});

function label(row: TemplateListRow) {
	return row.template_label || row.template_name;
}

function clearFilters() {
	search.value = "";
	conditions.value = [];
}

async function sync() {
	try {
		const result = await props.controller.sync();
		if (!result.accounts) toast.error(__("No active WhatsApp account to sync from"));
		else toast.success(__("{0} new, {1} updated", [result.created, result.updated]));
	} catch (e) {
		toast.error(serverErrorMessage(e));
	}
}

async function remove(row: TemplateListRow) {
	try {
		await props.controller.remove(row.name);
		toast.success(__("Template deleted"));
	} catch (e) {
		toast.error(serverErrorMessage(e));
	}
}
</script>

<template>
	<div ref="root" class="flex flex-col gap-6 text-ink-gray-8">
		<div v-if="!controller.error || controller.loaded" class="flex items-center gap-2">
			<TextInput
				v-model="search"
				class="min-w-0 flex-1"
				:placeholder="__('Search templates')"
				:debounce="200"
			>
				<template #prefix>
					<span class="lucide-search size-4 text-ink-gray-6" aria-hidden="true" />
				</template>
			</TextInput>
			<Filter v-model="conditions" doctype="WA Template" :fields="FILTER_FIELDS" />
			<!-- Meta owns approval, so a template's status moves only on a sync or a webhook. -->
			<Button
				v-if="canWrite"
				class="shrink-0"
				icon-left="lucide-refresh-cw"
				:label="__('Sync')"
				:loading="controller.syncing"
				@click="sync"
			/>
		</div>

		<div
			v-if="controller.error && !controller.loaded"
			class="flex flex-col items-center gap-3 py-16 text-center"
		>
			<p class="text-p-base text-ink-gray-7">
				{{ __("Couldn't load templates") }}: {{ serverErrorMessage(controller.error) }}
			</p>
			<Button :label="__('Retry')" @click="controller.load()" />
		</div>

		<div
			v-else-if="controller.loaded && !controller.rows.length && filtering"
			class="flex flex-col items-center gap-3 py-16 text-center"
		>
			<p class="text-base-medium text-ink-gray-8">{{ __("No templates match") }}</p>
			<Button :label="__('Clear filters')" @click="clearFilters" />
		</div>

		<div
			v-else-if="controller.loaded && !controller.rows.length"
			class="flex flex-col items-center gap-3 py-16 text-center"
		>
			<div class="flex size-12 items-center justify-center rounded-full bg-surface-gray-2">
				<span
					class="lucide-message-square-text size-6 text-ink-gray-6"
					aria-hidden="true"
				/>
			</div>
			<div class="flex flex-col gap-1">
				<p class="text-base-medium text-ink-gray-8">
					{{ __("No WhatsApp templates yet") }}
				</p>
				<p class="text-p-sm text-ink-gray-6">
					{{ __("Create one, or sync the templates already on your Meta account.") }}
				</p>
			</div>
			<Button
				v-if="canWrite"
				variant="solid"
				icon-left="lucide-plus"
				:label="__('New template')"
				@click="emit('new')"
			/>
		</div>

		<List
			v-else
			:columns="columns"
			:row-height="44"
			class="list-row-px-3 [&_[data-slot=list-divider]]:border-outline-elevation-2 [&_[data-slot=list-header-border]]:border-outline-elevation-2"
		>
			<ListHeader>
				<ListHeaderCell>{{ __("Name") }}</ListHeaderCell>
				<ListHeaderCell>{{ __("Status") }}</ListHeaderCell>
				<template v-if="!compact">
					<ListHeaderCell>{{ __("Type") }}</ListHeaderCell>
					<ListHeaderCell>{{ __("Language") }}</ListHeaderCell>
					<ListHeaderCell v-if="multipleAccounts">{{ __("Account") }}</ListHeaderCell>
					<ListHeaderCell>{{ __("Updated") }}</ListHeaderCell>
				</template>
				<ListHeaderCell v-if="canWrite" />
			</ListHeader>
			<ListRows
				v-if="firstLoad"
				:items="Array.from({ length: SKELETON_ROWS }, (_, i) => ({ name: i }))"
			>
				<template #default="{ value }">
					<ListRow :value="value">
						<ListCell><Skeleton class="h-4 w-48 rounded-4" /></ListCell>
						<ListCell><Skeleton class="h-5 w-16 rounded-4" /></ListCell>
						<template v-if="!compact">
							<ListCell><Skeleton class="h-4 w-20 rounded-4" /></ListCell>
							<ListCell><Skeleton class="h-4 w-12 rounded-4" /></ListCell>
							<ListCell v-if="multipleAccounts"
								><Skeleton class="h-4 w-24 rounded-4"
							/></ListCell>
							<ListCell><Skeleton class="h-4 w-16 rounded-4" /></ListCell>
						</template>
						<ListCell v-if="canWrite" />
					</ListRow>
				</template>
			</ListRows>
			<ListRows v-else :items="controller.rows">
				<template #default="{ item, value }">
					<ListRow :value="value" @click="emit('open', (item as TemplateListRow).name)">
						<ListCell>
							<span class="truncate text-base-medium text-ink-gray-8">
								{{ label(item as TemplateListRow) }}
							</span>
						</ListCell>
						<ListCell>
							<Badge
								variant="subtle"
								:theme="TEMPLATE_STATUS_THEME[(item as TemplateListRow).status] ?? 'gray'"
								:label="__((item as TemplateListRow).status)"
							/>
						</ListCell>
						<template v-if="!compact">
							<ListCell>
								<span class="truncate text-base text-ink-gray-7">{{
									__(item.template_type)
								}}</span>
							</ListCell>
							<ListCell>
								<span class="truncate text-base text-ink-gray-7">{{
									item.language
								}}</span>
							</ListCell>
							<ListCell v-if="multipleAccounts">
								<span class="truncate text-base text-ink-gray-7">{{
									item.whatsapp_account
								}}</span>
							</ListCell>
							<ListCell>
								<span class="text-base text-ink-gray-5">{{
									dayjsLocal(item.modified).fromNow()
								}}</span>
							</ListCell>
						</template>
						<ListCell v-if="canWrite">
							<ConfirmDeleteButton
								:label="__('Delete template')"
								:confirm-label="__('Click again to delete')"
								@confirm="remove(item as TemplateListRow)"
							/>
						</ListCell>
					</ListRow>
				</template>
			</ListRows>
		</List>
		<p v-if="controller.rows.length >= TEMPLATE_LIST_LIMIT" class="text-sm text-ink-gray-5">
			{{
				__("Showing the {0} most recently updated. Search or filter to find the others.", [
					TEMPLATE_LIST_LIMIT,
				])
			}}
		</p>
		<p v-if="controller.syncedAt" class="text-sm text-ink-gray-5">
			{{ __("Synced {0}", [dayjsLocal(controller.syncedAt).fromNow()]) }}
		</p>
	</div>
</template>
