/**
 * ERP RBAC capability matrix for Frontend UI guards.
 * Mirrors `backend/src/app/shared/domain/rbac.py`.
 */

export type Role = "owner" | "admin" | "staff";

export type Capability =
  | "conversation:read"
  | "conversation:reply"
  | "conversation:manage_handoff"
  | "customer:link"
  | "customer:erase_pii"
  | "order:read"
  | "order:fulfill"
  | "order:configure_flow"
  | "knowledge:read"
  | "knowledge:manage"
  | "learning:review"
  | "policy:read"
  | "policy:manage"
  | "channel:manage"
  | "agent:read"
  | "agent:manage"
  | "shadow:review"
  | "autopilot:emergency_pause"
  | "autopilot:promote";

const STAFF_CAPABILITIES: readonly Capability[] = [
  "conversation:read",
  "conversation:reply",
  "conversation:manage_handoff",
  "customer:link",
  "order:read",
  "order:fulfill",
  "knowledge:read",
  "policy:read",
  "agent:read",
];

const ADMIN_ONLY_CAPABILITIES: readonly Capability[] = [
  "customer:erase_pii",
  "order:configure_flow",
  "knowledge:manage",
  "learning:review",
  "policy:manage",
  "channel:manage",
  "agent:manage",
  "shadow:review",
  "autopilot:emergency_pause",
];

const OWNER_ONLY_CAPABILITIES: readonly Capability[] = ["autopilot:promote"];

const ROLE_SETS: Record<Role, ReadonlySet<Capability>> = {
  staff: new Set(STAFF_CAPABILITIES),
  admin: new Set([...STAFF_CAPABILITIES, ...ADMIN_ONLY_CAPABILITIES]),
  owner: new Set([...STAFF_CAPABILITIES, ...ADMIN_ONLY_CAPABILITIES, ...OWNER_ONLY_CAPABILITIES]),
};

export function canRole(role: string | undefined | null, capability: Capability): boolean {
  if (!role) return false;
  const raw = role.trim().toLowerCase();
  const normalized = (raw === "agent" ? "staff" : raw) as Role;
  const set = ROLE_SETS[normalized];
  return set ? set.has(capability) : false;
}

export function canManageRole(role: string | undefined | null): boolean {
  return role === "owner" || role === "admin";
}
