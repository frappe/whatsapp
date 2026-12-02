<script setup lang="ts">
import { computed, ref, shallowRef } from "vue";
import { Button, Dialog, LoadingIndicator, toast } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils/translate";
import NewFlowDialog from "../FlowBuilder/NewFlowDialog.vue";
import { useFlowList } from "../FlowBuilder/useFlowBuilder";
import type { FlowListSession } from "../FlowBuilder/listSession";
import type { FlowBuilderChrome } from "../FlowBuilder/chrome";
import TemplateForm from "../Template/TemplateForm.vue";
import TemplatePreview from "../Template/TemplatePreview.vue";
import { LOCK_REASON, useTemplate } from "../Template/useTemplate";
import { TEMPLATE_STATUS_THEME } from "../Template/status";
import type { TemplateListRow } from "../Template/types";
import type { FlowButtonChrome } from "../Template/flowChrome";
import { serverErrorMessage } from "../../utils/serverError";
import FlowBuilderDialog from "./FlowBuilderDialog.vue";
import SubpageHeader from "./SubpageHeader.vue";

const props = defineProps<{
	/** Empty for a new template, which the first save creates. */
	name: string;
	/** The templates list's row for this template, which the header draws from until the template loads. */
	listRow?: TemplateListRow;
	/** Prefilled on a new template, for a picker that opens this page from a document. */
	referenceDoctype?: string;
	canWrite?: boolean;
	canWriteFlows?: boolean;
	canReadFlows?: boolean;
	headless?: boolean;
	actionsTarget?: string;
	flowChrome: Partial<FlowButtonChrome>;
	builderChrome: Partial<FlowBuilderChrome>;
}>();
const emit = defineEmits<{
	back: [];
	created: [name: string];
	"manage-flows": [];
	"builder-open": [open: boolean];
}>();

const template = useTemplate({ name: () => props.name });
const previewing = ref(false);
const creatingFlow = ref(false);
const openFlow = ref("");
const newFlowList = shallowRef<FlowListSession | null>(null);

if (template.isNew && props.referenceDoctype)
	template.doc.reference_doctype = props.referenceDoctype;

// From the prop, not the controller: a created template leaves this page, so until then the
// header stays the new template's.
const isNew = computed(() => !props.name);
const shown = computed(() => (template.loading && props.listRow) || template.doc);
const title = computed(() =>
	isNew.value ? __("New template") : shown.value.template_label || shown.value.template_name || ""
);
const loadFailed = computed(
	() => Boolean(template.error) && !template.isNew && !template.doc.name
);
const editable = computed(() => props.canWrite && template.editable && !loadFailed.value);
const indicator = computed(() => {
	if (loadFailed.value) return null;
	const status = template.loading && props.listRow?.status;
	return status ? { label: status, theme: TEMPLATE_STATUS_THEME[status] } : template.indicator;
});
// Save keeps its place from the first frame: while the template loads, the list's status says
// whether Meta has locked it.
const showSave = computed(() => {
	if (!template.loading) return editable.value;
	return props.canWrite && !(props.listRow && props.listRow.status in LOCK_REASON);
});
// Manage Flows leaves this page, so it waits until nothing is left to lose.
const canLeaveForFlows = computed(
	() => props.canReadFlows && !template.isNew && !template.isDirty
);

async function save() {
	const wasNew = template.isNew;
	const saved = await template.save();
	if (!saved) {
		// The form shows the refusal under itself, below a long form, so the toast repeats it.
		toast.error(serverErrorMessage(template.error) || __("Couldn't save the template"));
		return false;
	}
	toast.success(
		wasNew ? __("Template created and sent to Meta for review") : __("Template updated")
	);
	if (wasNew) emit("created", saved);
	return true;
}

function newFlow() {
	const account = template.doc.whatsapp_account;
	if (!account) return;
	if (newFlowList.value?.account !== account) newFlowList.value = useFlowList({ account });
	creatingFlow.value = true;
}

function setOpenFlow(name: string) {
	openFlow.value = name;
	emit("builder-open", Boolean(name));
}

defineExpose({
	title,
	dirty: computed(() => editable.value && template.isDirty),
	saving: computed(() => template.saving),
	save,
	discard: () => template.reload(),
});
</script>

<template>
	<div class="flex h-full flex-col gap-6">
		<SubpageHeader
			:headless="headless"
			:actions-target="actionsTarget"
			:title="title"
			:indicator="indicator"
			:show-save="showSave"
			:save-disabled="template.loading || (!template.isDirty && !isNew)"
			:saving="template.saving"
			:save-label="isNew ? __('Create') : __('Save')"
			@back="emit('back')"
			@save="save"
		>
			<template #actions>
				<Button :label="__('Preview')" icon-left="lucide-eye" @click="previewing = true" />
			</template>
		</SubpageHeader>
		<div v-if="template.loading" class="flex flex-1 items-center justify-center">
			<LoadingIndicator class="size-6" />
		</div>
		<div
			v-else-if="loadFailed"
			class="flex flex-1 flex-col items-center justify-center gap-3 text-center"
		>
			<p class="text-p-base text-ink-gray-7">
				{{ __("Couldn't load the template") }}: {{ serverErrorMessage(template.error) }}
			</p>
			<div class="flex gap-2">
				<Button :label="__('Back')" @click="emit('back')" />
				<Button :label="__('Retry')" @click="template.reload()" />
			</div>
		</div>
		<div v-else class="-m-1 flex-1 overflow-y-auto p-1">
			<TemplateForm
				:controller="template"
				:flow-chrome="flowChrome"
				:on-new-flow="canWriteFlows && template.doc.whatsapp_account ? newFlow : undefined"
				:on-manage-flows="canLeaveForFlows ? () => emit('manage-flows') : undefined"
			/>
		</div>

		<Dialog v-model:open="previewing" :title="__('Preview')" size="sm">
			<template #default>
				<TemplatePreview :controller="template" />
			</template>
		</Dialog>
		<NewFlowDialog
			v-if="newFlowList"
			v-model:open="creatingFlow"
			:controller="newFlowList"
			:account="newFlowList.account!"
			:chrome="builderChrome"
			@created="setOpenFlow"
		/>
		<FlowBuilderDialog
			:flow="openFlow"
			:chrome="{ ...builderChrome, flowsCrumb: __('Template') }"
			:can-write="canWriteFlows"
			@update:flow="setOpenFlow"
			@changed="template.refreshFlows()"
		/>
	</div>
</template>
