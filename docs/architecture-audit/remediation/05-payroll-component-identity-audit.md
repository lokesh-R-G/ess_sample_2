# 05 — Payroll Component Identity Audit

**Audit Type:** Read-Only Schema & Domain Identity Audit  
**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-08  

---

## Executive Summary

Payroll component identities are fragmented across `id`/`_id`, `componentId`, `salaryComponentId`, `componentCode`, `code`, `componentName`, and hardcoded synthetic IDs (`"pf"`, `"esi"`, `"pt"`, `f"reimb_{id}"`, `f"manual_deduct_{id}"`). Legacy aliases (`percentageDerivedFrom`, `pfApplicability`, `esiApplicability`) also coexist with canonical fields.

---

## Findings

### PAY-ID-001: Fragmented Component IDs & Legacy Aliases Across Models and Services
- **Issue ID:** `PAY-ID-001`
- **Severity:** HIGH
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/domain_models.py:177-196` (`SalaryComponent`: `_id`/`id`, `code`, `name`, `percentageDerivedFromComponentId`, deprecated `percentageDerivedFrom`, legacy `pfApplicability`/`esiApplicability` alongside `pfApplicable`/`esiApplicable`)
  - `backend/app/domain_models.py:230,239` (`SalaryStructure.componentIds`, `SalaryStructureComponent.componentId`)
  - `backend/app/domain_models.py:251-260` (`EmployeeSalaryComponent.salaryComponentId`, `componentCode`, `componentName`)
  - `backend/app/domain_models.py:468-471` (`PayrollLineItem.componentId`)
  - `backend/app/payroll/models/salary_component.py:4` & `backend/app/salary/models/salary_component.py:5-14` (duplicate/stub models)
  - `backend/app/payroll/services/salary_assignment_service.py:120-126` (maps `_id`/`id` -> `salaryComponentId`)
  - `backend/app/payroll/services/salary_calculation_engine.py:44,60-70,112-119` (reads `_id`/`id`, `percentageDerivedFromComponentId` with fallback to `percentageDerivedFrom`)
  - `backend/app/payroll/services/payroll_input_builder.py:214-232,251` (outputs `componentId` and `componentCode`)
  - `backend/app/payroll/services/payroll_processor.py:289,297-301,306,315` (uses `comp["_id"]`, hardcoded `"pf"`, `"esi"`, `"pt"`, `f"reimb_{r['_id']}"`, `f"manual_deduct_{d['_id']}"`)
  - `backend/app/payroll/services/payslip_data_builder.py:182,191` (reads `salaryComponentId`)
- **Recommended Canonical Identity:**
  - Standardize on **`salaryComponentId`** (immutable `SalaryComponent._id` string) for all DB references, calculation engines, and API payloads, paired with **`componentCode`** (e.g., `BASIC`, `HRA`, `PF_EE`, `ESI_EE`, `PT`) for human-readable/reporting keys.
  - Eliminate synthetic string IDs in `PayrollLineItem` by adding explicit `itemCategory` + `sourceId` fields.

