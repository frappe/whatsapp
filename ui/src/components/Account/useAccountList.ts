import { shallowReactive } from "vue";
import { frappeAccountListApi } from "./listApi";
import { AccountListSession } from "./listSession";
import type { AccountListApi } from "./types";

export function useAccountList({
  api = frappeAccountListApi,
  app,
}: { api?: AccountListApi; app?: string } = {}) {
  const list = shallowReactive(new AccountListSession(api, app)) as AccountListSession;
  list.load();
  return list;
}
