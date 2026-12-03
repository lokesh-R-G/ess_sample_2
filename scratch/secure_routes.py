import pathlib
import re


def secure_dir(directory: str, read_perm: str, write_perm: str, skip_files: set[str] | None = None):
    skip = skip_files or set()
    updated = []
    for p in sorted(pathlib.Path(directory).glob("*_routes.py")):
        if p.name in skip:
            continue
        text = p.read_text(encoding="utf-8")
        orig = text
        if "require_permission" not in text:
            text = text.replace(
                "from app.dependencies import get_current_user",
                "from app.dependencies import get_current_user, require_permission",
            )
        lines = text.splitlines()
        out = []
        method = None
        for line in lines:
            m = re.match(r"\s*@router\.(get|post|put|patch|delete)\(", line)
            if m:
                method = m.group(1)
            if "Depends(get_current_user)" in line and method:
                perm = read_perm if method == "get" else write_perm
                line = line.replace(
                    "Depends(get_current_user)",
                    f'Depends(require_permission("{perm}"))',
                )
            out.append(line)
        new_text = "\n".join(out) + "\n"
        if new_text != orig:
            p.write_text(new_text, encoding="utf-8")
            updated.append(p.name)
    return updated


if __name__ == "__main__":
    s = secure_dir("backend/app/salary/routes", "payroll.salary.read", "payroll.salary.manage")
    o = secure_dir(
        "backend/app/organization/routes",
        "organization.read",
        "organization.manage",
        skip_files={"company_routes.py", "branch_routes.py"},
    )
    e = secure_dir(
        "backend/app/employee/routes",
        "employee.read",
        "employee.manage",
        skip_files={"employee_routes.py"},
    )
    print(f"Salary ({len(s)}): {s}")
    print(f"Organization ({len(o)}): {o}")
    print(f"Employee ({len(e)}): {e}")
