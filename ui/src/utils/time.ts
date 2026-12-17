type SystemDefaults = { time_format?: string };

declare global {
  interface Window {
    /** set by hosts that boot outside desk, such as CRM */
    sysdefaults?: SystemDefaults;
    frappe?: { boot?: { sysdefaults?: SystemDefaults } };
  }
}

/**
 * The site's System Settings time format without seconds, as dayjs reads it: "HH:mm" or
 * "hh:mm a". Read from the host's boot, desk's or a standalone app's; "hh:mm a" without one.
 */
export function getTimeFormat(): string {
  const format =
    globalThis.window?.sysdefaults?.time_format ||
    globalThis.window?.frappe?.boot?.sysdefaults?.time_format;
  if (!format) return "hh:mm a";
  return format.replace(":ss", "");
}
