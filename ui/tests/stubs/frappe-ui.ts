import { reactive } from "vue";
import { vi } from "vitest";

/** Stands in for frappe-ui, which needs a browser. A test sets what `call` answers. */
export const call = vi.fn();

/** A resource whose requests go through `call`, so a test answers them the same way. */
export function createResource(options: { url: string; makeParams?: () => Record<string, unknown> }) {
  const resource = reactive({
    data: null as unknown,
    loading: false,
    error: null as unknown,
    async fetch(params: Record<string, unknown> = {}) {
      resource.loading = true;
      resource.error = null;
      try {
        resource.data = await call(options.url, params);
        return resource.data;
      } catch (e) {
        resource.error = e;
        throw e;
      } finally {
        resource.loading = false;
      }
    },
    reload: () => resource.fetch(options.makeParams?.() ?? {}),
    submit: (params: Record<string, unknown>) => resource.fetch(params),
  });
  return resource;
}

const moment = {
  format: () => "2026-12-04 10:00:00",
  tz: () => moment,
  add: () => moment,
  valueOf: () => 0,
  toDate: () => new Date(0),
};
export const dayjs = () => moment;
export const dayjsLocal = () => moment;
export const getConfig = () => undefined;
