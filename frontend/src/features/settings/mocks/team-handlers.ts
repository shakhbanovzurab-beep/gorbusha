import type { components } from "@/lib/api/generated/schema";

import { type MockRoute, mockRoute } from "@/mocks/routing";

type MemberView = components["schemas"]["MemberView"];
type InvitationView = components["schemas"]["InvitationView"];

const ACCOUNT_ID = "00000000-0000-4000-8000-000000000101";
const ME = "00000000-0000-4000-8000-000000000001";
const expires = "2026-12-06T10:00:00Z";

const members: MemberView[] = [
  { membership_id: "m-1", user_id: ME, full_name: "Arham Khan", email: "arham@lumen.so", job_title: "head", is_owner: true, is_you: true },
  { membership_id: "m-2", user_id: "u-2", full_name: "Анна Смирнова", email: "anna@lumen.so", job_title: "buyer", is_owner: false, is_you: false },
  { membership_id: "m-3", user_id: "u-3", full_name: "Тимур Каримов", email: "timur@lumen.so", job_title: "analyst", is_owner: false, is_you: false },
  { membership_id: "m-4", user_id: "u-4", full_name: "Мария Волкова", email: "maria@lumen.so", job_title: "assistant", is_owner: false, is_you: false },
];

let invitations: InvitationView[] = [
  { id: "i-1", email: "new@lumen.so", job_title: "buyer", sent_at: "2026-11-20T10:00:00Z", expires_at: expires },
];

const positions = [
  { job_title: "head", permissions: ["cabinet", "prices", "orders", "billing", "team"] },
  { job_title: "buyer", permissions: ["cabinet", "prices", "orders"] },
  { job_title: "analyst", permissions: ["cabinet", "prices"] },
  { job_title: "assistant", permissions: ["cabinet", "orders"] },
];

const refused = (code: string, status: number) =>
  Response.json({ error: { code, request_id: "mock-request" }, detail: code }, { status });

const account = {
  account_id: ACCOUNT_ID,
  kind: "supplier",
  status: "active",
  name: "Lumen",
  legal_name: "Lumen LLC",
  city: "Москва",
  address: "",
  contact_name: "Arham Khan",
  phone: "",
  email: "hello@lumen.so",
  since: "2025-01-01",
  plan_id: null,
  supplier: {
    specialization: "Электроника",
    description: "",
    rating: 4.8,
    delivery_days: 3,
    min_order: 10_000,
    tags: [],
    directory_status: "verified",
  },
  store: null,
};

type Params = { params: Promise<{ membership_id: string }> };
type InvitationParams = { params: Promise<{ invitation_id: string }> };

const teamRoute = {
  GET() {
    return Response.json({ account, items: members, positions });
  },
};

const memberRoute = {
  async PATCH(request: Request, { params }: Params) {
    const id = (await params).membership_id;
    const member = members.find((item) => item.membership_id === id);
    if (!member) return refused("member_not_found", 404);
    if (member.is_you) return refused("own_position_locked", 409);
    const body = (await request.json()) as { job_title?: string };
    if (body.job_title) member.job_title = body.job_title;
    return new Response(null, { status: 204 });
  },
  async DELETE(_request: Request, { params }: Params) {
    const id = (await params).membership_id;
    const member = members.find((item) => item.membership_id === id);
    if (!member) return refused("member_not_found", 404);
    if (member.is_you || member.is_owner) return refused("member_protected", 409);
    members.splice(members.indexOf(member), 1);
    return new Response(null, { status: 204 });
  },
};

const invitationsRoute = {
  GET() {
    return Response.json({ items: invitations });
  },
  async POST(request: Request) {
    const body = (await request.json()) as { email?: string; job_title?: string };
    if (!body.email?.includes("@")) return refused("email_invalid", 422);
    if (!body.job_title) return refused("job_title_invalid", 422);
    const invitation: InvitationView = {
      id: crypto.randomUUID(),
      email: body.email,
      job_title: body.job_title,
      sent_at: new Date().toISOString(),
      expires_at: expires,
    };
    invitations = [...invitations, invitation];
    return Response.json(invitation, { status: 201 });
  },
};

const invitationRoute = {
  async DELETE(_request: Request, { params }: InvitationParams) {
    const id = (await params).invitation_id;
    const before = invitations.length;
    invitations = invitations.filter((item) => item.id !== id);
    return invitations.length === before
      ? refused("invitation_not_found", 404)
      : new Response(null, { status: 204 });
  },
};

const transferRoute = {
  async POST(request: Request) {
    const body = (await request.json()) as { membership_id?: string };
    const target = members.find((item) => item.membership_id === body.membership_id);
    if (!target) return refused("member_not_found", 404);
    for (const member of members) {
      member.is_owner = member.membership_id === target.membership_id;
      if (member.is_owner) member.job_title = "head";
    }
    return new Response(null, { status: 204 });
  },
};

const acceptRoute = {
  POST() {
    return Response.json({ account_id: ACCOUNT_ID, membership_id: crypto.randomUUID(), job_title: "buyer" });
  },
};

export const teamHandlers: MockRoute[] = [
  mockRoute("/v1/account", { GET: () => Response.json(account) }, ["GET"]),
  mockRoute("/v1/account/team", teamRoute, ["GET"]),
  mockRoute("/v1/account/team/:membership_id", memberRoute, ["PATCH", "DELETE"]),
  mockRoute("/v1/account/ownership/transfer", transferRoute, ["POST"]),
  mockRoute("/v1/account/team/invitations", invitationsRoute, ["GET", "POST"]),
  mockRoute("/v1/account/team/invitations/:invitation_id", invitationRoute, ["DELETE"]),
  mockRoute("/v1/account/invitations/:token/accept", acceptRoute, ["POST"]),
];
