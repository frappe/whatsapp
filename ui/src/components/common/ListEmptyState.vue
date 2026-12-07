<script setup lang="ts">
/** `icon` is an icon class; the `icon` slot takes its place for an icon that is a component. */
defineProps<{ icon?: string; title: string; description: string }>();
</script>

<template>
	<div class="my-auto flex flex-col items-center gap-3 py-16 text-center">
		<div class="flex size-12 items-center justify-center rounded-full bg-surface-gray-2">
			<slot name="icon">
				<span class="size-6 text-ink-gray-6" :class="icon" aria-hidden="true" />
			</slot>
		</div>
		<div class="flex flex-col gap-1">
			<p class="text-base-medium text-ink-gray-8">{{ title }}</p>
			<p class="text-p-sm text-ink-gray-6">{{ description }}</p>
		</div>
		<div v-if="$slots.default" class="flex items-center gap-2">
			<slot />
		</div>
	</div>
</template>
