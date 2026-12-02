import type { AccountListApi, AccountListRow, AccountUsage } from "./types";

/** The accounts list and the default account. `useAccountList` makes it reactive. */
export class AccountListSession {
  rows: AccountListRow[] = [];
  defaultAccount = "";
  loading = false;
  loaded = false;
  error: unknown = null;

  constructor(private api: AccountListApi) {}

  async load() {
    this.loading = true;
    this.error = null;
    try {
      [this.rows, this.defaultAccount] = await Promise.all([this.api.list(), this.api.defaultAccount()]);
      this.loaded = true;
    } catch (e) {
      this.error = e;
    } finally {
      this.loading = false;
    }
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
}
