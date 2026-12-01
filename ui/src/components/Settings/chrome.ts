import { translate } from "@framework/ui/utils/translate";

/** A chrome table with every string through the host's `__`; `{0}` stays for the part to fill. */
export function translateChrome<T extends Record<string, string>>(chrome: T): T {
  return Object.fromEntries(
    Object.entries(chrome).map(([key, text]) => [key, translate(text, ["{0}"])])
  ) as T;
}
