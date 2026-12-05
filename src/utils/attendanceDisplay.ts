export interface PermissionDisplayInfo {
  status: string | null;
  isApplied: boolean;
  isOutsideShift: boolean;
  requestedMinutes: number;
  appliedMinutes: number;
  outsideShiftMinutes: number;
}

export function normalizeAttendanceStatus(rawStatus?: string | null): string {
  if (!rawStatus) return "Absent";
  const upper = rawStatus.trim().toUpperCase();
  if (upper === "PRESENT") return "Present";
  if (upper === "HALF DAY" || upper === "HALF_DAY") return "Half Day";
  if (upper === "ABSENT") return "Absent";
  if (upper === "WEEK OFF" || upper === "WEEKOFF" || upper === "WEEK_OFF") return "Week Off";
  if (upper === "HOLIDAY") return "Holiday";
  if (upper === "LEAVE") return "Leave";
  if (upper === "LOP") return "LOP";
  return rawStatus.trim();
}

export function extractPermissionDisplay(record: any): PermissionDisplayInfo {
  if (record?.permission && typeof record.permission === "object") {
    const p = record.permission;
    return {
      status: p.status ?? null,
      isApplied: Boolean(p.isApplied),
      isOutsideShift: Boolean(p.outsideShiftMinutes > 0 && !p.isApplied),
      requestedMinutes: Number(p.requestedMinutes ?? 0),
      appliedMinutes: Number(p.appliedMinutes ?? 0),
      outsideShiftMinutes: Number(p.outsideShiftMinutes ?? 0),
    };
  }

  const snaps: any[] = Array.isArray(record?.approvalSnapshot) ? record.approvalSnapshot : [];
  const permSnaps = snaps.filter((s) => s?.approvalType === "Permission");
  if (permSnaps.length === 0) {
    return {
      status: null,
      isApplied: false,
      isOutsideShift: false,
      requestedMinutes: 0,
      appliedMinutes: 0,
      outsideShiftMinutes: 0,
    };
  }

  const requestedMinutes = permSnaps.reduce((acc, s) => acc + Number(s.requestedMinutes ?? 0), 0);
  const appliedMinutes = permSnaps.reduce((acc, s) => acc + Number(s.appliedMinutes ?? 0), 0);
  const outsideShiftMinutes = permSnaps.reduce((acc, s) => acc + Number(s.outsideShiftMinutes ?? 0), 0);
  const status = permSnaps.find((s) => s.status === "APPROVED")?.status ?? permSnaps[0]?.status ?? null;
  const isApplied = status === "APPROVED" && appliedMinutes > 0;
  const isOutsideShift = status === "APPROVED" && appliedMinutes === 0 && (outsideShiftMinutes > 0 || requestedMinutes > 0);

  return {
    status,
    isApplied,
    isOutsideShift,
    requestedMinutes,
    appliedMinutes,
    outsideShiftMinutes,
  };
}
