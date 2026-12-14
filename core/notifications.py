"""Account-scoped Desktop notification history and server read receipts."""
from datetime import datetime, timezone


def _key(owner):
    return f"notifications:{owner or 'local'}"


def items(database, owner):
    value = database.get_json_setting(_key(owner), [])
    return sorted(value, key=lambda row: str(row.get("created_at") or ""), reverse=True) if isinstance(value, list) else []


def add(database, owner, notification):
    if not isinstance(notification, dict) or not notification.get("id"):
        return False
    current = items(database, owner)
    if any(row.get("id") == notification["id"] for row in current):
        return False
    row = {"id": str(notification["id"]), "title": str(notification.get("title") or "Уведомление"),
           "body": str(notification.get("body") or ""), "icon": str(notification.get("icon") or "bell"),
           "created_at": notification.get("created_at") or datetime.now(timezone.utc).isoformat(),
           "read_at": notification.get("read_at"), "server_id": notification.get("server_id"),
           "pending_read": False}
    database.set_json_setting(_key(owner), [row, *current][:200])
    return True


def merge_server(database, owner, remote):
    added = []
    for entry in remote if isinstance(remote, list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), int):
            continue
        notification_id = f"admin:{entry['id']}"
        if entry.get("dismissed_at"):
            current=items(database,owner)
            kept=[row for row in current if row.get("id")!=notification_id]
            if len(kept)!=len(current):database.set_json_setting(_key(owner),kept)
            continue
        if add(database, owner, {"id": notification_id, "server_id": entry["id"],
            "title": entry.get("title"), "body": entry.get("body"), "icon": "bell",
            "created_at": entry.get("created_at"), "read_at": entry.get("read_at")}):
            added.append({"title": entry.get("title") or "Уведомление", "body": entry.get("body") or ""})
            continue
        current = items(database, owner)
        changed = False
        for row in current:
            if row.get("id") == notification_id and entry.get("read_at") and not row.get("pending_read") and row.get("read_at") != entry["read_at"]:
                row["read_at"] = entry["read_at"]
                changed = True
        if changed:
            database.set_json_setting(_key(owner), current)
    return added


def mark_read(database, owner, notification_id=None):
    current = items(database, owner)
    stamp = datetime.now(timezone.utc).isoformat()
    for row in current:
        if notification_id is None or row.get("id") == notification_id:
            if not row.get("read_at"):
                row["read_at"] = stamp
                row["pending_read"] = bool(row.get("server_id"))
    database.set_json_setting(_key(owner), current)


def pending_reads(database, owner):
    return [row["server_id"] for row in items(database, owner)
            if row.get("pending_read") and isinstance(row.get("server_id"), int)]


def confirm_read(database, owner, server_id):
    current = items(database, owner)
    for row in current:
        if row.get("server_id") == server_id:
            row["pending_read"] = False
    database.set_json_setting(_key(owner), current)
