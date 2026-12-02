import type { AccountListSession } from "../Account/listSession";

export type HomeScreen = "loading" | "setup" | "tabs";

/**
 * What the panel draws when no page is open. `previous` is what it drew last, so that a Retry
 * in the Accounts tab loads inside the tabs.
 */
export function homeScreen(
  { permissionsKnown, accounts }: { permissionsKnown: boolean; accounts: AccountListSession["state"] },
  previous?: HomeScreen
): HomeScreen {
  if (!permissionsKnown) return "loading";
  if (accounts === "empty") return "setup";
  if (accounts === "loading") return previous === "tabs" ? "tabs" : "loading";
  return "tabs";
}
