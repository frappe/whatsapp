import { describe, expect, it } from "vitest";
import { flowAccounts } from "../../src/components/Settings/flowAccounts";

const sales = { name: "Sales", account_name: "Sales Line", business_id: "B1" };
const support = { name: "Support", business_id: "B1" };
const events = { name: "Events", account_name: "Events Hotline", business_id: "B2" };

describe("flowAccounts", () => {
	it("offers no choice while it is not known which businesses have Flows", () => {
		expect(flowAccounts([sales, events], null)).toEqual({ options: [], first: "Sales" });
	});

	it("offers no choice when no account has a Flow", () => {
		expect(flowAccounts([sales, events], [])).toEqual({ options: [], first: "Sales" });
	});

	it("offers every business once when one of them has Flows, starting on it", () => {
		expect(flowAccounts([sales, support, events], ["B2"])).toEqual({
			options: [
				{ label: "Sales Line", value: "Sales" },
				{ label: "Events Hotline", value: "Events" },
			],
			first: "Events",
		});
	});

	it("offers no choice when every account shares one business", () => {
		expect(flowAccounts([sales, support], ["B1"])).toEqual({ options: [], first: "Sales" });
	});

	it("has no first account when there are none", () => {
		expect(flowAccounts([], ["B1"])).toEqual({ options: [], first: undefined });
	});
});
