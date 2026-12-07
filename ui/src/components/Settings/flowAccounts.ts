type FlowAccount = { name: string; account_name?: string; business_id?: string };

/**
 * The Flows tab's account choice. Flows belong to a business, so accounts of one business
 * are offered once, and the choice is offered only when some business has a Flow to show.
 * `first` is the account the tab opens on: one with Flows when there is one.
 */
export function flowAccounts(accounts: FlowAccount[], businessesWithFlows: string[] | null) {
	const perBusiness = accounts.filter(
		(account, i) => accounts.findIndex((other) => other.business_id === account.business_id) === i
	);
	const withFlows = perBusiness.find((account) =>
		businessesWithFlows?.includes(account.business_id ?? "")
	);
	const options =
		withFlows && perBusiness.length > 1
			? perBusiness.map((account) => ({
					label: account.account_name || account.name,
					value: account.name,
				}))
			: [];
	return { options, first: (withFlows ?? accounts[0])?.name };
}
