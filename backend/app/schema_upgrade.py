"""Idempotent, additive column upgrades applied at startup.

``Base.metadata.create_all`` creates new tables (e.g. invoice_events) but
never adds columns to existing ones. These nullable columns are added here
if missing, so a deploy cannot fail on an un-migrated database. Nothing is
dropped, renamed or rewritten. migrations/002_collection_history.sql does the
same with foreign keys for databases migrated by hand.
"""

import logging

from sqlalchemy import inspect, text

log = logging.getLogger(__name__)

_ADDITIVE_COLUMNS = {
    "month_clearances": {
        "shown_at": "TIMESTAMP",
        "cleared_by": "INTEGER",
        "notified_at": "TIMESTAMP",
    },
    "payments": {
        "recorded_by": "INTEGER",
        "reversal_of_id": "INTEGER",
        "reason": "TEXT",
        "batch_id": "VARCHAR(36)",
    },
    "users": {
        "tokens_valid_after": "TIMESTAMP",
        "notifications_seen_payment_id": "INTEGER",
        "notifications_seen_month_id": "INTEGER",
        "notifications_seen_audit_id": "INTEGER",
        "notifications_cleared_payment_id": "INTEGER",
        "must_change_password": "BOOLEAN",
        "notifications_cleared_audit_id": "INTEGER",
        "title": "VARCHAR(8)",
        "left_at": "TIMESTAMP",
    },
    "customers": {
        "area": "VARCHAR(80)",
        "alternate_phone": "VARCHAR",
        "whatsapp_on": "VARCHAR(12)",
    },
}


def ensure_additive_columns(engine) -> None:
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        with engine.begin() as conn:
            for table, columns in _ADDITIVE_COLUMNS.items():
                if table not in tables:
                    continue
                existing = {col["name"] for col in inspector.get_columns(table)}
                for name, ddl in columns.items():
                    if name not in existing:
                        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                        log.info("Added column %s.%s", table, name)
    except Exception:
        log.exception("Additive schema upgrade failed; run migrations/002_collection_history.sql")
