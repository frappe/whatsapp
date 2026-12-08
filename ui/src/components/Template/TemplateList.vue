<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from "vue";
import { useElementSize } from "@vueuse/core";
import { Badge, Button, Dropdown, Skeleton, TextInput, dialog, toast } from "frappe-ui";
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from "frappe-ui/list";
import { Filter, serializeFilters } from "@framework/ui/Filter";
import type { FilterCondition } from "@framework/ui/Filter";
import { translate as __ } from "@framework/ui/utils/translate";
import ListEmptyState from "../common/ListEmptyState.vue";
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

const state = computed(() => props.controller.state);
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
		  ];
	return props.canWrite ? [...widths, "1.75rem"] : widths;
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

function rowActions(row: TemplateListRow) {
	return [
		{
			label: __("Delete"),
			icon: "lucide-trash-2",
			theme: "red" as const,
			onClick: () => askDelete(row),
		},
	];
}

function askDelete(row: TemplateListRow) {
	dialog.danger({
		title: __("Delete {0}?", [label(row)]),
		message: __("This removes the template from this site. It can't be undone."),
		confirmLabel: __("Delete"),
		cancelLabel: __("Cancel"),
		onConfirm: async ({ close }: { close: () => void }) => {
			await props.controller.remove(row.name);
			close();
			toast.success(__("Template deleted"));
		},
	});
}
</script>

<template>
	<div ref="root" class="flex flex-1 flex-col gap-6 text-ink-gray-8">
		<div v-if="state !== 'error' && state !== 'empty'" class="flex items-center gap-2">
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
			<!-- Filter has no icon-only form, so its label is hidden here, left for screen readers. -->
			<div
				class="flex shrink-0 [&_button>span.truncate]:sr-only [&_button:has(>span.truncate)]:px-1.5"
			>
				<Filter v-model="conditions" doctype="WA Template" :fields="FILTER_FIELDS" />
			</div>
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
			v-if="state === 'error'"
			class="my-auto flex flex-col items-center gap-3 py-16 text-center"
		>
			<p class="text-p-base text-ink-gray-7">
				{{ __("Couldn't load templates") }}: {{ serverErrorMessage(controller.error) }}
			</p>
			<Button :label="__('Retry')" @click="controller.load()" />
		</div>

		<ListEmptyState
			v-else-if="state === 'noMatches'"
			icon="lucide-search-x"
			:title="__('No templates match')"
			:description="__('Try another search, or change the filters.')"
		>
			<Button variant="subtle" :label="__('Clear filters')" @click="clearFilters" />
		</ListEmptyState>

		<!-- The host draws the screen's one solid New, so the buttons here are subtle. -->
		<ListEmptyState
			v-else-if="state === 'empty'"
			icon="lucide-message-square-text"
			:title="__('No WhatsApp templates yet')"
			:description="__('Create one, or sync the templates already on your Meta account.')"
		>
			<template v-if="canWrite" #default>
				<Button
					variant="subtle"
					icon-left="lucide-plus"
					:label="__('New')"
					@click="emit('new')"
				/>
				<Button
					variant="subtle"
					icon-left="lucide-refresh-cw"
					:label="__('Sync')"
					:loading="controller.syncing"
					@click="sync"
				/>
			</template>
		</ListEmptyState>

		<!-- `-mx-3` with `list-row-px-3`: the text stays flush with the search box and the hover surface reaches 12px past it. -->
		<List
			v-else
			:columns="columns"
			:row-height="44"
			class="-mx-3 list-row-px-3 [&_[data-slot=list-divider]]:border-outline-elevation-2 [&_[data-slot=list-header-border]]:border-outline-elevation-2"
		>
			<ListHeader>
				<ListHeaderCell>{{ __("Name") }}</ListHeaderCell>
				<ListHeaderCell>{{ __("Status") }}</ListHeaderCell>
				<template v-if="!compact">
					<ListHeaderCell>{{ __("Type") }}</ListHeaderCell>
					<ListHeaderCell>{{ __("Language") }}</ListHeaderCell>
					<ListHeaderCell v-if="multipleAccounts">{{ __("Account") }}</ListHeaderCell>
				</template>
				<ListHeaderCell v-if="canWrite" />
			</ListHeader>
			<ListRows
				v-if="state === 'loading'"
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
						</template>
						<ListCell v-if="canWrite">
							<Dropdown :options="rowActions(item as TemplateListRow)" align="end">
								<Button
									variant="ghost"
									icon="lucide-more-horizontal"
									:aria-label="__('Template actions')"
									@click.stop
								/>
							</Dropdown>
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
	</div>
</template>
