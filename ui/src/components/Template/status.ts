import type { TemplateIndicator, TemplateStatus } from "./types";

export const TEMPLATE_STATUS_THEME: Record<TemplateStatus, TemplateIndicator["theme"]> = {
  Pending: "amber",
  Approved: "green",
  Rejected: "red",
  Deleted: "gray",
};
