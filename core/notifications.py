"""Account-scoped, idempotent Desktop notification storage."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

ALLOWED_TYPES = {
    "xp", "level_up", "achievement", "topic_complete", "practice_complete",
    "exam_complete", "result_saved", "sync_success", "system",
}
MAX_ITEMS = 200


class NotificationStore:
    def __init__(self, database):
        self.db = database

    @property
    def owner_id(self) -> str:
        value = self.db.get_json_setting("online:active_user_id")
        return str(value) if value else "local"

    @property
    def setting_key(self) -> str:
        return f"desktop:notifications:v1:{self.owner_id}"

    def list(self) -> list[dict[str, Any]]:
        value = self.db.get_json_setting(self.setting_key, [])
        if not isinstance(value, list):
            return []
        return [item for item in value if isinstance(item, dict) and item.get("id")]

    def add(self, event_id: str, kind: str, title: str, body: str, *, details: str = "",
            created_at: str | None = None) -> tuple[dict[str, Any], bool]:
        if kind not in ALLOWED_TYPES:
            raise ValueError("Неизвестный тип уведомления")
        notification_id = str(event_id).strip()[:180]
        if not notification_id:
            raise ValueError("Для уведомления требуется уникальный ID события")
        items = self.list()
        for item in items:
            if item.get("id") == notification_id:
                return item, False
        stamp = created_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
        item = {
            "id": notification_id,
            "type": kind,
            "title": str(title).strip()[:120],
            "body": str(body).strip()[:500],
            "details": str(details).strip()[:3000],
            "created_at": stamp[:40],
            "read": False,
        }
        items.insert(0, item)
        self.db.set_json_setting(self.setting_key, items[:MAX_ITEMS])
        return item, True

    def import_activity(self, activities) -> int:
        """Import only notification envelopes from this account's authenticated sync feed."""
        if not isinstance(activities, list):
            return 0
        imported = 0
        for activity in activities:
            if not isinstance(activity, dict) or activity.get("type") != "activity":
                continue
            payload = activity.get("payload")
            if isinstance(payload, dict):
                read_id=payload.get("notification_read")
                if isinstance(read_id,str):self.mark_read(read_id)
                read_ids=payload.get("notification_read_ids")
                if isinstance(read_ids,list):
                    for event_id in read_ids[:MAX_ITEMS]:
                        if isinstance(event_id,str):self.mark_read(event_id)
            remote = payload.get("notification") if isinstance(payload, dict) else None
            if not isinstance(remote, dict) or remote.get("type") not in ALLOWED_TYPES:
                continue
            event_id = str(remote.get("id") or activity.get("id") or "")
            if not event_id:
                continue
            _item, created = self.add(event_id, remote["type"], remote.get("title", "Уведомление"),
                remote.get("body", ""), details=remote.get("details", ""),
                created_at=remote.get("created_at") or activity.get("occurred_at"))
            imported += int(created)
        return imported

    def mark_read(self, event_id: str) -> bool:
        items = self.list()
        changed = False
        for item in items:
            if item.get("id") == event_id and not item.get("read"):
                item["read"] = True
                changed = True
        if changed:
            self.db.set_json_setting(self.setting_key, items)
        return changed

    def mark_all_read(self) -> int:
        items = self.list()
        changed = 0
        for item in items:
            if not item.get("read"):
                item["read"] = True
                changed += 1
        if changed:
            self.db.set_json_setting(self.setting_key, items)
        return changed

    def unread_count(self) -> int:
        return sum(not item.get("read", False) for item in self.list())
