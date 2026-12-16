"""Static inventory of Desktop UI literals and dynamic messages needing review."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CYRILLIC = re.compile(r"[А-Яа-яЁё]")
UI_CALLS = {
    "QLabel", "QPushButton", "QCheckBox", "QRadioButton", "setText", "setWindowTitle",
    "setPlaceholderText", "setToolTip", "setAccessibleName", "addTab", "addItem",
    "showMessage", "setTitle", "_card", "_row", "page_shell", "section", "text_block",
    "QToolButton", "QAction", "addAction", "setInformativeText", "setDetailedText",
    "tr", "_ui_tr",
}


def catalog_keys():
    keys = set()
    for filename, variable in (("ui/i18n.py", "LABELS"), ("ui/desktop_catalog.py", "CATALOG")):
        tree = ast.parse((ROOT / filename).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == variable for t in node.targets):
                keys.update(ast.literal_eval(node.value))
            if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                    and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == "update"
                    and isinstance(node.value.func.value, ast.Name) and node.value.func.value.id == variable
                    and isinstance(node.value.args[0], ast.Dict)):
                keys.update(ast.literal_eval(node.value.args[0]))
    return keys


def inventory():
    keys = catalog_keys()
    missing, dynamic = [], []
    for path in sorted((ROOT / "ui").glob("*.py")):
        if path.name in {"i18n.py", "desktop_catalog.py"}:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
            is_dialog = (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                         and node.func.value.id == "QMessageBox" and name in {"information", "warning", "critical", "question"})
            if name not in UI_CALLS and not is_dialog:
                continue
            args = node.args[1:3] if is_dialog else node.args
            for arg in args:
                location = f"{path.relative_to(ROOT)}:{node.lineno}"
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and CYRILLIC.search(arg.value):
                    value = arg.value
                    numbered = re.fullmatch(r"\d+\. (.+)", value)
                    if value not in keys and not (numbered and numbered[1] in keys):
                        missing.append((location, value))
                elif isinstance(arg, (ast.JoinedStr, ast.BinOp)):
                    if any(isinstance(part, ast.Constant) and isinstance(part.value, str)
                           and CYRILLIC.search(part.value) for part in ast.walk(arg)):
                        dynamic.append((location, ast.unparse(arg)[:180]))
    return missing, dynamic


def report(details=False):
    missing, dynamic = inventory()
    print(f"Desktop UI: {len(missing)} unregistered literals, {len(dynamic)} dynamic expressions to review")
    if details:
        for label, entries in (("MISSING", missing), ("REVIEW", dynamic)):
            for location, value in entries:
                print(f"  {label} {location}: {value}")
    return bool(missing)


if __name__ == "__main__":
    raise SystemExit(int(report(details=True)))
