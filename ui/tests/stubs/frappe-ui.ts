import { vi } from "vitest";

/** Stands in for frappe-ui, which needs a browser. A test sets what `call` answers. */
export const call = vi.fn();
