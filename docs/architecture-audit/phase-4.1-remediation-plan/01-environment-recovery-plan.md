# Execution Environment Recovery Plan

**Status:** Python unavailable through configured executables; frontend typecheck fails; Vite build stalls after transforms start. Recovery is diagnostic only. Do not install packages or recreate environments until the cause is confirmed and approved.

## Python evidence and cause

- `where.exe python` resolves `C:\Users\dell\AppData\Local\Microsoft\WindowsApps\python.exe`.
- That alias target under `PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0\python.exe` reports length 0.
- `.venv\pyvenv.cfg` and `backend\.venv\pyvenv.cfg` both set `home`/`executable` to that same WindowsApps Python 3.12.10 path.
- `py -0p` cannot run because `py` is not installed or on PATH.
- `python.exe` process launch fails before pytest starts. This is consistent with stale/broken app execution alias and venv interpreter reference. There is not enough evidence to call it a Codex sandbox restriction; the file is a zero-byte WindowsApps alias and no functioning Python binary was found in the checked standard install locations. Registry install-path enumeration returned no usable executable path in the captured output; confirm interactively.
- The user registry path `HKCU\SOFTWARE\Python\PythonCore\3.12` is present, but the inspected InstallPath query returned no resolved `ExecutablePath`; a registered version alone does not prove an installed interpreter binary.
- `backend/requirements.txt` is the pinned backend dependency manifest; pytest config is `backend/pytest.ini` (`asyncio_mode=auto`, function fixture loop). Do not alter requirements to work around a missing runtime.

## Safe diagnostic commands (PowerShell)

Run in a normal user shell, with no database connection:

```powershell
where.exe python
where.exe py
Get-Command python, py -ErrorAction SilentlyContinue | Format-List Name,Source,CommandType
Get-Item "$env:LOCALAPPDATA\Microsoft\WindowsApps\python.exe" -ErrorAction SilentlyContinue | Select-Object FullName,Length,Attributes
Get-Content .venv\pyvenv.cfg
Get-Content backend\.venv\pyvenv.cfg
Get-ChildItem "$env:LOCALAPPDATA\Programs\Python" -Directory -ErrorAction SilentlyContinue
Get-ChildItem 'C:\Program Files\Python*' -Directory -ErrorAction SilentlyContinue
Get-ChildItem Registry::HKEY_CURRENT_USER\SOFTWARE\Python\PythonCore -ErrorAction SilentlyContinue
Get-ChildItem Registry::HKEY_LOCAL_MACHINE\SOFTWARE\Python\PythonCore -ErrorAction SilentlyContinue
```

If a candidate executable exists, verify without altering anything:

```powershell
& 'C:\path\to\python.exe' --version
& 'C:\path\to\python.exe' -m pip --version
```

### Recovery order

1. If a real supported Python is installed, call it by absolute path; inspect its version and architecture. Check `where.exe python` and Windows **Manage app execution aliases** for stale Store aliases. Do not change the machine alias policy without owner approval.
2. If the interpreter path in the venv differs from the valid installation, the venv is non-portable. Preserve it as evidence, then—with approval—create a fresh venv under `backend\.venv` using the valid interpreter and install exactly `backend/requirements.txt`; keep pytest test dependencies from the repository's documented environment instructions. Do not reuse installed packages from an incompatible interpreter.
3. If no approved interpreter is installed, request the approved Python 3.12 installer/source. Do not download or install one without authorization. After install, create the backend venv and verify package versions against requirements.
4. Run a no-DB smoke check (`python -c "import sys,pytest,motor; print(sys.executable)"`) and `python -m pytest backend/app/tests/test_phase4_reimbursement_workflow.py -q --tb=short` from repo root. Full suite only after focused command collects.

**Expected successful result:** `sys.executable` points inside the intended venv; `python -m pytest --version` and focused pytest start and return normal pytest counts/exit code. Do not alter Mongo transaction protection or weaken tests.

## Frontend evidence and diagnosis

- Node 24.16.0 and npm 11.13.0 execute; `node_modules` and `node_modules/.bin/vite.cmd`/`tsc.cmd` exist; package-lock is present.
- `package.json`: `build: vite build`, `typecheck: tsc --noEmit -p tsconfig.app.json`; Vite 8.1.5 and TypeScript 5.5.3 are declared. `vite.config.ts` only configures React plugin and server allowedHosts; it does not add build transforms beyond normal plugin behavior.
- `npm.cmd run typecheck -- --pretty false` completed with exit 1; filtered rerun counted 214 TypeScript diagnostic lines. Observed reimbursement errors include unused imports, `distanceKm` missing from `ReimbursementClaimResponse`, payroll-control adjustment type mismatch and unknown API response types. Other unrelated files/tests also fail. This is not caused by Browserslist.
- `npm.cmd run build -- --debug` logs Vite config loading, production config resolution and `transforming...`; it logs asset resolution, then stopped producing progress/output for about ten minutes and was interrupted with exit 1. No successful build completion was verified. Process-enumeration diagnostic was denied, so CPU/memory/resource cause is undetermined.

## Safe frontend recovery diagnostics

```powershell
node --version
npm --version
npm ls vite typescript @vitejs/plugin-react --depth=0
Get-Item node_modules\.bin\vite.cmd,node_modules\.bin\tsc.cmd
npm.cmd run typecheck -- --pretty false
```

To isolate build transform from tool-session timeout, run once in an interactive PowerShell terminal and capture its natural exit:

```powershell
$started = Get-Date
npm.cmd run build -- --debug
$buildExit = $LASTEXITCODE
"Started=$started Finished=$(Get-Date) Exit=$buildExit"
```

In a separate authorized diagnostic shell, inspect Node/Vite process resource use with Task Manager or `Get-Process node`; do not kill a live build until its owner approves or the timeout has elapsed. Check Windows Event Viewer/process crash records and available memory if Node exits. If it still stalls, isolate without changing dependencies: run local Vite with debug logging, then identify the last module/plugin being transformed. Compare only after capturing same environment. Avoid updating `caniuse-lite`, reinstalling node_modules, increasing workers, or modifying Vite config as an unsubstantiated fix.

After diagnosis, run `npm.cmd run typecheck -- --pretty false` and `npm.cmd run build` separately, capture start/end, warnings, full stderr and exit code. A production build does not prove typecheck; both are required. Current typecheck failure is real and must be triaged by Phase 4.1 frontend scope versus existing baseline.
