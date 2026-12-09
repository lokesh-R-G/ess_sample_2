# 09 — CTC and Salary Engine Integration Audit

**Audit Type:** Read-Only Architecture & Calculation Engine Audit  
**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-08  

---

## Executive Summary

CTC recalculation is implemented **entirely on the frontend** (`src/utils/ctcCalculatorEngine.ts`, 742 lines), duplicating salary structure dependency resolution and statutory logic. Meanwhile, the backend `SalaryCalculationEngine` (`backend/app/payroll/services/salary_calculation_engine.py`) has **zero callers** in `backend/app/` and only computes forward from `basic_salary` (monthly), lacking reverse-solving from `targetCTC` / `incrementPercentage`.

---

## Findings

### CTC-001: Frontend Standalone CTC Engine Duplicates Backend Logic & Backend Engine Is Unused
- **Issue ID:** `CTC-001`
- **Severity:** MEDIUM
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `src/utils/ctcCalculatorEngine.ts` (742 lines; `PERCENTAGE` | `TARGET_CTC`, 6 component categories)
  - `src/pages/admin/payroll/CTCRevisionCalculator.tsx` (consumer)
  - `backend/app/payroll/services/salary_calculation_engine.py:21-276` (`SalaryCalculationEngine.calculate(basic_salary: float, ...)` — 0 imports/usages in `backend/app/`)
  - `backend/app/ctc/` (`models/ctc_template.py`, `models/employee_ctc.py`, `repositories/`, `schemas/` — CRUD scaffolding only, no calculation service or routes)
- **Recommended Correction:**
  1. Add a `CTCService` wrapper in `backend/app/ctc/services/` that invokes `SalaryCalculationEngine` for forward component resolution and adds `targetCTC` / `incrementPercentage` solving + Annual Benefit / Additional Component support.
  2. Expose `POST /api/v2/ctc/calculate` and migrate `CTCRevisionCalculator.tsx` to call the backend API as the authoritative source.

