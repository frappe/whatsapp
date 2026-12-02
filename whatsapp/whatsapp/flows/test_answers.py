# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# See license.txt

from frappe.tests import UnitTestCase

from whatsapp.whatsapp.flows.answers import FlowAnswers
from whatsapp.whatsapp.flows.outline import FlowOutline

OUTLINE = FlowOutline(
	screens=["PICK"],
	entry_screens={},
	answers=[
		{
			"key": "priority",
			"label": "Priority",
			"component": "RadioButtonsGroup",
			"type": "string",
			"options": {"option_1": "Low", "option_2": "High"},
		},
		{
			"key": "apps",
			"label": "Apps",
			"component": "CheckboxGroup",
			"type": "array",
			"options": {"crm": "CRM", "hd": "Helpdesk"},
		},
		{"key": "site", "label": "Site", "component": "TextInput", "type": "string"},
	],
	sensitive=[],
)


class TestFlowAnswers(UnitTestCase):
	def test_choice_values_show_their_option_titles(self):
		rows = FlowAnswers(
			{"priority": "option_2", "apps": ["crm", "hd"], "site": "abc.com"}, OUTLINE, []
		).rows()

		self.assertEqual([row["value"] for row in rows], ["High", ["CRM", "Helpdesk"], "abc.com"])

	def test_an_id_the_options_do_not_know_is_shown_as_sent(self):
		rows = FlowAnswers({"priority": "option_9", "apps": ["crm", "gone"]}, OUTLINE, []).rows()

		self.assertEqual([row["value"] for row in rows], ["option_9", ["CRM", "gone"]])

	def test_the_summary_uses_option_titles(self):
		summary = FlowAnswers({"priority": "option_1", "site": "abc.com"}, OUTLINE, []).summary()

		self.assertEqual(summary, "Priority: Low · Site: abc.com")

	def test_a_masked_choice_stays_masked(self):
		rows = FlowAnswers({"priority": "option_1"}, OUTLINE, ["priority"]).rows()

		self.assertEqual((rows[0]["value"], rows[0]["masked"]), (None, True))
