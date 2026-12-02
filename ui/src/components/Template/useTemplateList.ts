import { shallowReactive } from "vue";
import { frappeTemplateListApi } from "./listApi";
import { TemplateListSession } from "./listSession";
import type { TemplateListApi } from "./types";

export function useTemplateList({ api = frappeTemplateListApi }: { api?: TemplateListApi } = {}) {
  const list = shallowReactive(new TemplateListSession(api)) as TemplateListSession;
  list.load();
  return list;
}
