import { api } from "../lib/api";

export interface RevocationSubmitResponse {
  status: "REVOKED" | "REVOCATION_PENDING";
  approvalRequired: boolean;
}

export interface RevocationDecideResponse {
  status: string;
  decision: "APPROVED" | "REJECTED";
}

export async function submitRevocation(approvalId: string, reason: string): Promise<RevocationSubmitResponse> {
  const res = await api.post(`/v2/approval/${approvalId}/revoke`, { reason });
  return res.data;
}

export async function decideRevocation(
  approvalId: string,
  decision: "APPROVED" | "REJECTED",
  remarks = ""
): Promise<RevocationDecideResponse> {
  const res = await api.post(`/v2/approval/${approvalId}/revoke/decide`, { decision, remarks });
  return res.data;
}

export function formatApprovalStatusLabel(status?: string | null): string {
  const s = (status || "").toUpperCase();
  if (s === "PENDING") return "Pending";
  if (s === "APPROVED") return "Approved";
  if (s === "REJECTED") return "Rejected";
  if (s === "REVOCATION_PENDING") return "Revocation Pending Approval";
  if (s === "REVOKED") return "Revoked";
  return status || "Unknown";
}
