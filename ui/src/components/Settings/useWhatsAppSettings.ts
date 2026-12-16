import { computed, reactive, ref } from "vue";
import { call } from "frappe-ui";
import type { WhatsAppSettingsDoc } from "./types";

const DOCTYPE = "WA Settings";

/** Where Meta sends this site's webhooks, for the Callback URL in the Meta app. */
export const WEBHOOK_URL = `${window.location.origin}/api/method/whatsapp.whatsapp.webhook.handler`;

export function useWhatsAppSettings() {
  const doc = ref<WhatsAppSettingsDoc>({ doctype: DOCTYPE });
  const loadedJson = ref("");
  const loading = ref(false);
  const saving = ref(false);
  const error = ref<unknown>(null);

  const isDirty = computed(() => Boolean(loadedJson.value) && JSON.stringify(doc.value) !== loadedJson.value);

  function adopt(settings: WhatsAppSettingsDoc) {
    doc.value = settings;
    loadedJson.value = JSON.stringify(settings);
  }

  async function reload() {
    loading.value = true;
    error.value = null;
    try {
      adopt(await call<WhatsAppSettingsDoc>("frappe.client.get", { doctype: DOCTYPE, name: DOCTYPE }));
    } catch (e) {
      error.value = e;
    } finally {
      loading.value = false;
    }
  }

  async function save(): Promise<boolean> {
    if (saving.value) return false;
    saving.value = true;
    error.value = null;
    try {
      adopt(await call<WhatsAppSettingsDoc>("frappe.client.save", { doc: doc.value }));
      return true;
    } catch (e) {
      error.value = e;
      return false;
    } finally {
      saving.value = false;
    }
  }

  reload();
  return reactive({ doc, loading, saving, isDirty, error, reload, save });
}

export type WhatsAppSettingsController = ReturnType<typeof useWhatsAppSettings>;
