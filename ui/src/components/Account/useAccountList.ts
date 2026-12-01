import { shallowReactive } from "vue";
import { frappeAccountListApi } from "./listApi";
import { AccountListSession } from "./listSession";
import type { AccountListApi } from "./types";

export function useAccountList({ api = frappeAccountListApi }: { api?: AccountListApi } = {}) {
  const list = shallowReactive(new AccountListSession(api)) as AccountListSession;
  list.load();
  return list;
}
