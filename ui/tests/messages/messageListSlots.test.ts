import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { compileTemplate, parse } from "@vue/compiler-sfc";
import { describe, expect, it } from "vitest";

const file = resolve(import.meta.dirname, "../../src/components/Messages/MessageList.vue");

// the render function MessageList's template compiles to
function compileMessageList() {
	const { descriptor } = parse(readFileSync(file, "utf8"), { filename: file });
	return compileTemplate({ source: descriptor.template!.content, filename: file, id: "message-list" }).code;
}

describe("MessageList slots", () => {
	// a `:name` binding on <slot> renames the slot itself, so its prop never reaches the host
	it("renders each slot under a fixed name", () => {
		const names = [...compileMessageList().matchAll(/_renderSlot\(_ctx\.\$slots, ([^,]+),/g)].map(
			(match) => match[1],
		);
		expect(names).toEqual(['"avatar"', '"sender"', '"actions"']);
	});
});
