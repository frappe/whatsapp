<script setup lang="ts">
import { effectScope, onScopeDispose, shallowRef, watch, type EffectScope } from "vue";
import { Dialog } from "frappe-ui";
import FlowBuilder from "../FlowBuilder/FlowBuilder.vue";
import { useFlowBuilder } from "../FlowBuilder/useFlowBuilder";
import type { FlowBuilderChrome } from "../FlowBuilder/chrome";

import type { BuilderSession } from "../FlowBuilder/session";

const props = defineProps<{ chrome: Partial<FlowBuilderChrome>; canWrite?: boolean }>();
const flow = defineModel<string>("flow", { default: "" });
/** After a close or a copy, for whatever lists Flows to reload. */
const emit = defineEmits<{ changed: [] }>();

// One builder per open Flow, in its own scope so its watchers stop when it closes.
const builder = shallowRef<BuilderSession | null>(null);
let scope: EffectScope | undefined;
watch(
	flow,
	(name) => {
		scope?.stop();
		scope = undefined;
		builder.value = null;
		if (!name) return;
		scope = effectScope();
		builder.value =
			scope.run(() => useFlowBuilder({ name, canWrite: props.canWrite })) ?? null;
	},
	{ immediate: true }
);
onScopeDispose(() => scope?.stop());

function close() {
	flow.value = "";
	emit("changed");
}

function openCopy(name: string) {
	flow.value = name;
	emit("changed");
}
</script>

<template>
	<!-- The builder closes itself from its back breadcrumb or Escape, after saving what is pending. -->
	<Dialog
		:open="Boolean(flow)"
		size="6xl"
		bare
		:dismissible="false"
		@update:open="(open) => !open && close()"
	>
		<template #default>
			<div class="h-[calc(100vh_-_6rem)]">
				<FlowBuilder
					v-if="builder"
					:key="flow"
					:controller="builder"
					:chrome="chrome"
					@close="close"
					@copied="openCopy"
				/>
			</div>
		</template>
	</Dialog>
</template>
