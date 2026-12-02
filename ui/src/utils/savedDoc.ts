/**
 * `frappe.client.save` and `insert` answer with a null for every empty field, where
 * `frappe.client.get` leaves the field out. Makes a saved document read like a loaded one.
 */
export function withoutNulls<T>(doc: T): T {
  return JSON.parse(JSON.stringify(doc), (_key, value) => (value === null ? undefined : value));
}
