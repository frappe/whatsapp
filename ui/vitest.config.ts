import { resolve } from "node:path";
import { defineConfig } from "vitest/config";

// The host app links @framework/ui (frappe's ui/src) beside this package; tests do the same.
export default defineConfig({
  resolve: {
    alias: { "@framework/ui": resolve(import.meta.dirname, "../../frappe/ui/src") },
  },
  test: {
    include: ["tests/**/*.test.ts"],
    environment: "node",
  },
});
