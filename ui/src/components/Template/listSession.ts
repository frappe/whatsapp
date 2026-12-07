import type { TemplateFilters, TemplateListApi, TemplateListRow, TemplateSyncResult } from "./types";

/** The templates list, its filters and the calls that change it. `useTemplateList` makes it reactive. */
export class TemplateListSession {
  rows: TemplateListRow[] = [];
  filters: TemplateFilters = [];
  search = "";
  loading = false;
  loaded = false;
  error: unknown = null;
  syncing = false;
  /** Only these accounts' templates are listed and synced; null lists every account's. */
  accounts: string[] | null = null;
  /** From the last unfiltered load, so filtering or searching does not add or drop the Account column. */
  multipleAccounts = false;
  private latest = 0;

  constructor(private api: TemplateListApi) {}

  /** `empty` is a site with no templates; `noMatches` is a search or filters that find none. */
  get state(): "loading" | "error" | "empty" | "noMatches" | "rows" {
    if (!this.loaded) return this.error ? "error" : "loading";
    if (this.rows.length) return "rows";
    return this.filters.length || this.search ? "noMatches" : "empty";
  }

  setFilters(filters: TemplateFilters) {
    this.filters = filters;
    return this.load();
  }

  setSearch(query: string) {
    this.search = query.trim();
    return this.load();
  }

  async load() {
    const request = ++this.latest;
    this.loading = true;
    this.error = null;
    try {
      const scope: TemplateFilters = this.accounts ? [["whatsapp_account", "in", this.accounts]] : [];
      const rows = await this.api.list([...this.filters, ...scope], this.search);
      if (request !== this.latest) return;
      this.rows = rows;
      this.loaded = true;
      if (!this.filters.length && !this.search) this.multipleAccounts = new Set(rows.map((r) => r.whatsapp_account)).size > 1;
    } catch (e) {
      if (request === this.latest) this.error = e;
    } finally {
      if (request === this.latest) this.loading = false;
    }
  }

  async remove(name: string) {
    await this.api.remove(name);
    await this.load();
  }

  /** One account at a time: Meta's template list is per WhatsApp Business Account. */
  async sync(): Promise<TemplateSyncResult> {
    this.syncing = true;
    try {
      const accounts = (await this.api.accounts()).filter(
        (account) => !this.accounts || this.accounts.includes(account.name)
      );
      const result = { accounts: accounts.length, created: 0, updated: 0 };
      for (const account of accounts) {
        const counts = await this.api.sync(account.name);
        result.created += counts.total_synced;
        result.updated += counts.total_skipped;
      }
      if (accounts.length) await this.load();
      return result;
    } finally {
      this.syncing = false;
    }
  }
}
