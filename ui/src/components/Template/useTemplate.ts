import { computed, reactive, ref, toValue, watch } from "vue";
import { call } from "frappe-ui";
import { variableNames } from "./variables";
import { useFlowOptions } from "./useFlowOptions";
import { TEMPLATE_STATUS_THEME } from "./status";
import { withoutNulls } from "../../utils/savedDoc";
import type {
  TemplateController,
  TemplateIndicator,
  TemplateStatus,
  UseTemplateOptions,
  VariableItem,
  WhatsAppTemplateDoc,
} from "./types";

const DOCTYPE = "WA Template";
const FIELDS_API =
  "whatsapp.whatsapp.doctype.wa_template.wa_template.get_variable_fields";

// Meta edits only approved or rejected templates.
export const LOCK_REASON: Partial<Record<TemplateStatus, string>> = {
  Pending: "Meta is reviewing this template. It can be edited once approved or rejected.",
  Deleted: "This template was deleted on Meta and can no longer be edited.",
};

export function emptyTemplate(): WhatsAppTemplateDoc {
  return {
    doctype: DOCTYPE,
    template_type: "Marketing",
    language: "en_US",
    header_type: "Text",
    status: "Pending",
    template_variables: [],
    buttons: [],
  };
}

export function useTemplate(options: UseTemplateOptions = {}): TemplateController {
  const docName = ref(toValue(options.name) || "");
  const doc = ref<WhatsAppTemplateDoc>(emptyTemplate());
  // Starts equal to the blank document, so a template is not dirty while it loads.
  const loadedJson = ref(JSON.stringify(doc.value));
  const loading = ref(false);
  const saving = ref(false);
  const error = ref<unknown>(null);
  const fieldOptions = ref<VariableItem[]>([]);
  const flowOptions = useFlowOptions();
  const flows = computed(() => flowOptions.flowsFor(doc.value.whatsapp_account));

  const isNew = computed(() => !docName.value);
  const isDirty = computed(() => JSON.stringify(doc.value) !== loadedJson.value);

  const indicator = computed<TemplateIndicator | null>(() => {
    if (isNew.value || isDirty.value) return { label: "Not Saved", theme: "amber" };
    if (loading.value) return null;
    const status = doc.value.status;
    return status ? { label: status, theme: TEMPLATE_STATUS_THEME[status] } : null;
  });

  const lockReason = computed(() => {
    if (isNew.value || !doc.value.whatsapp_template_id) return null;
    return LOCK_REASON[doc.value.status ?? "Pending"] ?? null;
  });
  const editable = computed(() => !lockReason.value);

  function adopt(template: WhatsAppTemplateDoc) {
    doc.value = template;
    loadedJson.value = JSON.stringify(template);
  }

  async function reload() {
    flowOptions.clear();
    if (!docName.value) {
      adopt(emptyTemplate());
      return;
    }
    const name = docName.value;
    loading.value = true;
    error.value = null;
    try {
      const template = await call<WhatsAppTemplateDoc>("frappe.client.get", {
        doctype: DOCTYPE,
        name,
      });
      // A slower load for a name the host has since moved on from must not win.
      if (docName.value === name) adopt(template);
    } catch (e) {
      if (docName.value === name) error.value = e;
    } finally {
      if (docName.value === name) loading.value = false;
    }
  }

  async function save(): Promise<string | null> {
    if (saving.value) return null;
    if (lockReason.value) {
      error.value = lockReason.value;
      return null;
    }
    const name = docName.value;
    saving.value = true;
    error.value = null;
    mapVariablesToFields();
    try {
      const method = isNew.value ? "frappe.client.insert" : "frappe.client.save";
      const saved = await call<WhatsAppTemplateDoc>(method, { doc: doc.value });
      // The host may have moved on to another document while the save was in flight.
      if (docName.value !== name) return saved.name!;
      docName.value = saved.name!;
      // Adopted in place of a reload, so the form stays on screen and only Save shows the wait.
      adopt(withoutNulls(saved));
      return docName.value;
    } catch (e) {
      if (docName.value === name) error.value = e;
      return null;
    } finally {
      saving.value = false;
    }
  }

  // Done at save rather than in a watcher so a loaded document is not dirtied by it.
  function mapVariablesToFields() {
    const isField = (name?: string) =>
      !!name && fieldOptions.value.some((field) => field.value === name);
    for (const row of doc.value.template_variables) {
      if (isField(row.variable_field)) continue;
      row.variable_field = isField(row.variable_name) ? row.variable_name : "";
    }
  }

  async function loadFieldOptions(doctype: string | undefined) {
    if (!doctype) {
      fieldOptions.value = [];
      return;
    }
    try {
      const fields = await call<VariableItem[]>(FIELDS_API, { doctype });
      if (doc.value.reference_doctype === doctype) fieldOptions.value = fields;
    } catch (e) {
      error.value = e;
    }
  }

  // Unchanged names leave the rows untouched so a loaded document stays clean.
  function syncVariables() {
    const header = doc.value.header_type === "Text" ? doc.value.header_text : "";
    const names = variableNames(header, doc.value.message);
    const rows = doc.value.template_variables;
    if (names.length === rows.length && names.every((name, i) => rows[i].variable_name === name)) {
      return;
    }
    const existing = new Map(rows.map((row) => [row.variable_name, row]));
    doc.value.template_variables = names.map(
      (name) => existing.get(name) ?? { variable_name: name, variable_example: "" }
    );
  }

  watch(
    () => [doc.value.message, doc.value.header_text, doc.value.header_type],
    syncVariables
  );

  watch(() => doc.value.reference_doctype, loadFieldOptions, { immediate: true });

  watch(
    () => toValue(options.name) || "",
    (name) => {
      docName.value = name;
      reload();
    },
    { immediate: true }
  );

  return reactive({
    doc,
    loading,
    saving,
    isDirty,
    isNew,
    indicator,
    editable,
    lockReason,
    error,
    fieldOptions,
    save,
    reload,
    flows,
    refreshFlows: flowOptions.refreshFlows,
    outline: flowOptions.outline,
    inputSourceFields: flowOptions.inputSourceFields,
    mappableFields: flowOptions.mappableFields,
  }) as TemplateController;
}
