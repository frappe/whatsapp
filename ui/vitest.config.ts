import { resolve } from "node:path";
import { defineConfig } from "vitest/config";

const here = import.meta.dirname;

// The host app links @framework/ui (frappe's ui/src) beside this package and brings vue and
// frappe-ui; tests take the first two from the frappe app and a stub for frappe-ui.
export default defineConfig({
  resolve: {
    alias: {
      "@framework/ui": resolve(here, "../../frappe/ui/src"),
      vue: resolve(here, "../../frappe/node_modules/vue"),
      "frappe-ui": resolve(here, "tests/stubs/frappe-ui.ts"),
    },
  },
  test: {
    include: ["tests/**/*.test.ts"],
    environment: "node",
  },
});
