<script setup lang="ts">
import { computed } from "vue";
import { LoadingIndicator, Tooltip, dayjsLocal } from "frappe-ui";
import { getTimeFormat } from "../../utils/time";
import type { WhatsAppMessage } from "./types";

/** A Bubble's time and, on an outgoing Message, its delivery tick. */
const props = defineProps<{ message: WhatsAppMessage }>();

// dayjsLocal, not dayjs: `creation` is naive and in the site's timezone, so plain dayjs
// would read it as browser-local and shift every stamp.
const creation = computed(() => dayjsLocal(props.message.creation));
</script>

<template>
	<span class="flex items-center">
		<Tooltip :text="creation.format('ddd, MMM D, YYYY')">
			<time :datetime="creation.format('YYYY-MM-DDTHH:mm:ssZ')">
				{{ creation.format(getTimeFormat()) }}
			</time>
		</Tooltip>

		<template v-if="message.direction == 'Outgoing'">
			<LoadingIndicator v-if="message.status == 'Pending'" class="size-3" />
			<span
				v-else-if="message.status == 'Sent'"
				class="lucide-check size-4"
				aria-hidden="true"
			/>
			<span
				v-else-if="['Read', 'Delivered'].includes(message.status || '')"
				class="lucide-check-check size-4"
				:class="{ 'text-ink-blue-5': message.status == 'Read' }"
				aria-hidden="true"
			/>
		</template>
	</span>
</template>
