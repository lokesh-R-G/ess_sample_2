# 07 — Payroll Calculation and Rounding Audit

**Audit Type:** Read-Only Financial Calculation & Rounding Audit  
**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-08  

---

## Executive Summary

1. **Employee + Employer PF/ESI Combined in `Payroll` Document (HIGH — CONFIRMED):** `payroll_processor.py` stores `pfAmount = employeePf + employerPf` and `esiAmount = employeeEsi + employerEsi`. While `netPay` in `payroll_calculation_service.py` only deducts `employeePf` and `employeeEsi`, any report reading `payroll.pfAmount` or `payroll.esiAmount` overstates employee deductions.
2. **Float Arithmetic & Inconsistent Rounding (MEDIUM — CONFIRMED):** `payroll_calculation_service.py` uses Python `float` and `round()` (banker's rounding) / `math.ceil()`, whereas `payslip_pdf_compiler.py` uses `Decimal(...).quantize(Decimal("1"), rounding=ROUND_HALF_UP)`.

---

## Findings

### PAY-CALC-001: `payroll.pfAmount` and `payroll.esiAmount` Combine Employee + Employer Contributions
- **Issue ID:** `PAY-CALC-001`
- **Severity:** HIGH
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/payroll/services/payroll_processor.py:266-267` (`pfAmount = employeePf + employerPf`, `esiAmount = employeeEsi + employerEsi`)
  - `backend/app/payroll/services/payroll_calculation_service.py:276-288` (`grossDeductions` and `netPay` only deduct `employeePf` and `employeeEsi`)
  - `backend/app/payroll/services/payslip_data_builder.py:230-260` (separates `Employee PF`/`Employee ESI` from `Employer PF`/`EPS`/`Admin`/`Employer ESI`)
- **Recommended Correction:** Store `employeePfAmount`, `employerPfAmount`, `employeeEsiAmount`, `employerEsiAmount` separately on `Payroll` documents and update reports to read the separated fields.

### PAY-CALC-002: `float` Arithmetic & Rounding Mismatch Between Engine and Payslip PDF
- **Issue ID:** `PAY-CALC-002`
- **Severity:** MEDIUM
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/payroll/services/payroll_calculation_service.py:26-30, 212-216, 240-247` (uses `float`, `round()`, `math.ceil()`)
  - `backend/app/payroll/services/payslip_pdf_compiler.py:2, 62, 75-77` (uses `Decimal.quantize(Decimal("1"), rounding=ROUND_HALF_UP)`)
- **Recommended Correction:** Document and standardize a single `Decimal`-based rounding policy (`ROUND_HALF_UP` for statutory/currency) across `payroll_calculation_service.py` and `payslip_pdf_compiler.py`.

