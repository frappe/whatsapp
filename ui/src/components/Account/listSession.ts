import type { AccountListApi, AccountListRow, AccountUsage } from "./types";

/** The accounts list and the default account. `useAccountList` makes it reactive. */
export class AccountListSession {
  rows: AccountListRow[] = [];
  defaultAccount = "";
  loading = false;
  loaded = false;
  error: unknown = null;
  /** Accounts whose Enabled switch is saving. */
  toggling: string[] = [];

  constructor(private api: AccountListApi) {}

  async load() {
    this.loading = true;
    this.error = null;
    try {
      [this.rows, this.defaultAccount] = await Promise.all([this.api.list(), this.api.defaultAccount()]);
      this.loaded = true;
    } catch (e) {
      this.error = e;
      // No rows and no answer is not an empty list.
      if (!this.rows.length) this.loaded = false;
    } finally {
      this.loading = false;
    }
  }

  get state(): "loading" | "error" | "empty" | "rows" {
    if (!this.loaded) return this.error ? "error" : "loading";
    return this.rows.length ? "rows" : "empty";
  }

  /** Something has to stay the default, so it goes last. The server refuses it too. */
  deleteBlocked(name: string) {
    return this.rows.length > 1 && name === this.defaultAccount;
  }

  async setDefault(name: string) {
    await this.api.setDefault(name);
    this.defaultAccount = name;
  }

  /**
   * Deletes the account when nothing links to it. Otherwise returns what does, since Frappe
   * would refuse with a link error; the caller offers to disable it instead.
   */
  async remove(name: string): Promise<AccountUsage[]> {
    const usage = await this.api.usage(name);
    const linked = Object.entries(usage)
      .filter(([, count]) => count > 0)
      .map(([doctype, count]) => ({ doctype, count }));
    if (linked.length) return linked;
    await this.api.remove(name);
    await this.load();
    return [];
  }

  async disable(name: string) {
    await this.api.disable(name);
    await this.load();
  }

  isToggling(name: string) {
    return this.toggling.includes(name);
  }

  /** The row changes at once and goes back if the server refuses; the refusal is thrown. */
  async setEnabled(name: string, enabled: boolean) {
    if (this.isToggling(name)) return;
    this.setDisabled(name, enabled ? 0 : 1);
    this.toggling = [...this.toggling, name];
    try {
      await (enabled ? this.api.enable(name) : this.api.disable(name));
    } catch (e) {
      this.setDisabled(name, enabled ? 1 : 0);
      throw e;
    } finally {
      this.toggling = this.toggling.filter((other) => other !== name);
    }
  }

  // Rows are replaced, not changed in place, because `useAccountList` is shallowly reactive.
  private setDisabled(name: string, disabled: 0 | 1) {
    this.rows = this.rows.map((row) => (row.name === name ? { ...row, disabled } : row));
  }
}
