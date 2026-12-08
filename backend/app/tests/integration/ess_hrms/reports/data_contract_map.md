# ESS & HRMS Data Contract & Field Mapping Report

| Field | Frontend source | API field | Backend model | Database field | Processing consumer | API response field |
|---|---|---|---|---|---|---|
| Permanent Employee ID | Auth/Employee context | `employeeId` | `Employee.employeeId` | `employees.employeeId` | `AttendanceContextResolver` | `employeeId` |
| Employee Code | Employee/ESS form | `employeeCode` / `empId` | `Employee.employeeCode` | `employees.employeeCode`, `attendance.empId` | `AttendanceProcessor` | `employeeCode` / `empId` |
| Business Date | Date picker (`YYYY-MM-DD`) | `date` | `str` / `date` | `attendance.date` | `AttendanceProcessor`, `PolicyEngine` | `date` |
| Permission From Time | Time picker (12h/24h) | `fromTime` | `PermissionRequest.fromTime` | `permission_requests.fromTime` | `PolicyEngine` | `fromTime` |
| Permission To Time | Time picker (12h/24h) | `toTime` | `PermissionRequest.toTime` | `permission_requests.toTime` | `PolicyEngine` | `toTime` |
| Leave Type | Leave dropdown | `leaveType` | `LeaveRequest.leaveType` | `leave_requests.leaveType` | `LeaveLedgerService`, `PolicyEngine` | `leaveType` |
| Half-Day Flag | Checkbox | `isHalfDay` | `LeaveRequest.isHalfDay` | `leave_requests.isHalfDay` | `PolicyEngine` | `isHalfDay` |
| Shift ID | Admin assignment | `shiftId` | `EmploymentHistory.shiftId` | `employee_employment_histories.shiftId` | `AttendanceContextResolver` | `shiftId` |
| Attendance Status | Read-only badge | - | `Attendance.status` | `attendance.status` | `MonthlyAttendanceService` | `status` |
| Late Minutes | Read-only metric | - | `Attendance.lateMinutes` | `attendance.lateMinutes` | `PolicyEngine` | `lateMinutes` |
| LOP Days | Read-only metric | - | `Attendance.lopDays` | `attendance.lopDays` | `Payroll` | `lopDays` |

## Identified Contract Observations
- **Dual Identifier Usage**: `employees` uses both `employeeId` (UUID/string) and `employeeCode` (string), while `attendance` stores `empId` (mapped to `employeeCode`) alongside `employeeId`.
- **ObjectId vs String**: `employee_employment_histories.shiftId` is stored as a hex string, whereas `shifts._id` is a MongoDB `ObjectId`. Resolvers must handle both.
