"""Audit lesson-file coverage and validation for every catalog topic."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.lesson_loader import LessonLoader


def main():
    audit = LessonLoader(ROOT).audit_catalog()
    rows = audit["rows"]
    counts = {status: sum(row["status"] == status for row in rows)
              for status in ("complete", "partial", "missing", "error")}
    print(f"Материалы: {counts['complete']} готовы, {counts['partial']} частично, "
          f"{counts['missing']} отсутствуют, {counts['error']} с ошибками; тем: {len(rows)}")
    for row in rows:
        print(f"[{row['status'].upper():8}] {row['subject']} / {row['topic']}"
              + (f" — {row['path']}" if row["path"] else ""))
    if audit["issues"]:
        print("\nОшибки проверки:")
        for issue in audit["issues"]:
            print(f"- {issue['severity'].upper()} {issue['code']} ({issue['location']}): {issue['message']}")
    else:
        print("\nОшибок структуры и ссылок нет.")
    return 1 if any(issue["severity"] == "error" for issue in audit["issues"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
