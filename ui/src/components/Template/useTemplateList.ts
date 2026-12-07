import { shallowReactive, watch } from "vue";
import { frappeTemplateListApi } from "./listApi";
import { TemplateListSession } from "./listSession";
import type { TemplateListApi } from "./types";

/**
 * `accounts` scopes the list to those accounts' templates. While it returns null the list
 * waits, so another app's templates never show before the scope is known.
 */
export function useTemplateList({
  api = frappeTemplateListApi,
  accounts,
}: { api?: TemplateListApi; accounts?: () => string[] | null } = {}) {
  const list = shallowReactive(new TemplateListSession(api)) as TemplateListSession;
  if (!accounts) {
    list.load();
    return list;
  }
  watch(
    () => JSON.stringify(accounts()),
    () => {
      list.accounts = accounts();
      if (list.accounts) list.load();
    },
    { immediate: true }
  );
  return list;
}
