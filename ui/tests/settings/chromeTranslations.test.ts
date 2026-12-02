import { describe, expect, it } from "vitest";
import { FLOW_BUILDER_CHROME } from "../../src/components/FlowBuilder/chrome";
import { FLOW_BUTTON_CHROME } from "../../src/components/Template/flowChrome";
import { builderChrome, buttonChrome } from "../../src/components/Settings/chromeTranslations";

// Without a host `__`, translate() returns the English text, so these must equal the defaults.
describe("chromeTranslations", () => {
  it("covers every Flow builder string, word for word", () => {
    expect(builderChrome()).toEqual(FLOW_BUILDER_CHROME);
  });

  it("names the create button New, with no noun", () => {
    expect(FLOW_BUILDER_CHROME.newFlow).toBe("New");
  });

  it("covers every Flow button string, word for word", () => {
    expect(buttonChrome()).toEqual(FLOW_BUTTON_CHROME);
  });
});
