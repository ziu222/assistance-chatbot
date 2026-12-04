import type { Conversation } from "./list";

export type LinkableCustomerOption = {
  customerId: string;
  displayName: string;
  provider: string;
};

/** Lọc danh sách khách khác trong Inbox có thể nối (bỏ chính mình, bỏ khách đã nối, bỏ trùng). */
export function linkableCustomers(
  conversations: Conversation[],
  currentCustomerId: string,
  linkedCustomerIds: Iterable<string>,
): LinkableCustomerOption[] {
  const excluded = new Set<string>([currentCustomerId, ...linkedCustomerIds]);
  const out: LinkableCustomerOption[] = [];
  for (const conv of conversations) {
    const cid = conv.customer.id;
    if (excluded.has(cid)) continue;
    excluded.add(cid);
    out.push({
      customerId: cid,
      displayName: conv.customer.display_name,
      provider: conv.connection.provider,
    });
  }
  return out;
}
