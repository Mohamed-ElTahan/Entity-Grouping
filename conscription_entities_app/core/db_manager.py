import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.normalizer import clean_text, normalize_arabic


DEFAULT_COLUMNS = {
    "name_col": "الاسم",
    "national_id_col": "الرقم القومي",
    "entity_col": "الجهة",
    "profession_col": "التشغيل",
    "fallback_mode": "error",
    "fallback_note": "لم تنطبق أي قاعدة على هذا السجل",
}


class DatabaseManager:
    """إدارة قاعدة بيانات SQLite لحفظ القواعد والترتيب والألوان وإعدادات الشيتات فوريًا."""

    def __init__(self, db_path: str = "data/rules.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        """إنشاء الجداول الأساسية وتحديث القيم الافتراضية القديمة إن وجدت."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sheet_rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sheet_name TEXT NOT NULL,
                    priority INTEGER NOT NULL DEFAULT 1,
                    rule_type TEXT NOT NULL CHECK(rule_type IN ('entity_only', 'entity_profession')),
                    entity TEXT NOT NULL,
                    profession TEXT NOT NULL DEFAULT '',
                    target_entity TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1
                );

                CREATE INDEX IF NOT EXISTS idx_sheet_rules_order
                ON sheet_rules (sheet_name, priority ASC, id ASC);

                CREATE TABLE IF NOT EXISTS entity_colors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sheet_name TEXT NOT NULL,
                    target_entity TEXT NOT NULL,
                    color_hex TEXT NOT NULL DEFAULT '#D9E1F2',
                    UNIQUE(sheet_name, target_entity)
                );

                CREATE TABLE IF NOT EXISTS sheet_settings (
                    sheet_name TEXT PRIMARY KEY,
                    name_col TEXT NOT NULL DEFAULT 'الاسم',
                    national_id_col TEXT NOT NULL DEFAULT 'الرقم القومي',
                    entity_col TEXT NOT NULL DEFAULT 'الجهة',
                    profession_col TEXT NOT NULL DEFAULT 'التشغيل',
                    fallback_mode TEXT NOT NULL DEFAULT 'error',
                    fallback_note TEXT NOT NULL DEFAULT 'لم تنطبق أي قاعدة على هذا السجل'
                );
                """
            )
            # تحديث القيمة القديمة 'المهنة' إلى 'التشغيل' للشيتات غير المعدّلة يدويًا
            conn.execute(
                """
                UPDATE sheet_settings
                SET profession_col = 'التشغيل'
                WHERE profession_col = 'المهنة'
                """
            )
            conn.commit()

    # -------------------- إعدادات الشيتات --------------------

    def ensure_sheet_exists(self, sheet_name: str) -> None:
        """تأكيد وجود سجل إعدادات افتراضي للشيت."""
        clean_sheet = clean_text(sheet_name)
        if not clean_sheet:
            return
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO sheet_settings (
                    sheet_name, name_col, national_id_col, entity_col,
                    profession_col, fallback_mode, fallback_note
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_sheet,
                    DEFAULT_COLUMNS["name_col"],
                    DEFAULT_COLUMNS["national_id_col"],
                    DEFAULT_COLUMNS["entity_col"],
                    DEFAULT_COLUMNS["profession_col"],
                    DEFAULT_COLUMNS["fallback_mode"],
                    DEFAULT_COLUMNS["fallback_note"],
                ),
            )
            conn.commit()

    def get_all_sheet_names(self) -> List[str]:
        """إرجاع جميع أسماء الشيتات المسجلة في قاعدة البيانات."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT sheet_name FROM sheet_settings
                UNION
                SELECT DISTINCT sheet_name FROM sheet_rules
                UNION
                SELECT DISTINCT sheet_name FROM entity_colors
                ORDER BY sheet_name ASC
                """
            ).fetchall()
        return [r["sheet_name"] for r in rows]

    def get_sheet_settings(self, sheet_name: str) -> Dict[str, str]:
        """جلب إعدادات الأعمدة والقاعدة الاحتياطية لشيت معين."""
        clean_sheet = clean_text(sheet_name)
        self.ensure_sheet_exists(clean_sheet)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sheet_settings WHERE sheet_name = ?",
                (clean_sheet,),
            ).fetchone()
        if not row:
            return {"sheet_name": clean_sheet, **DEFAULT_COLUMNS}
        return dict(row)

    def update_sheet_settings(
        self,
        sheet_name: str,
        name_col: str,
        national_id_col: str,
        entity_col: str,
        profession_col: str,
        fallback_mode: str = "error",
        fallback_note: str = "لم تنطبق أي قاعدة على هذا السجل",
    ) -> None:
        """تحديث وحفظ إعدادات الأعمدة والقاعدة الاحتياطية فورًا."""
        clean_sheet = clean_text(sheet_name)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sheet_settings (
                    sheet_name, name_col, national_id_col, entity_col,
                    profession_col, fallback_mode, fallback_note
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(sheet_name) DO UPDATE SET
                    name_col = excluded.name_col,
                    national_id_col = excluded.national_id_col,
                    entity_col = excluded.entity_col,
                    profession_col = excluded.profession_col,
                    fallback_mode = excluded.fallback_mode,
                    fallback_note = excluded.fallback_note
                """,
                (
                    clean_sheet,
                    clean_text(name_col) or DEFAULT_COLUMNS["name_col"],
                    clean_text(national_id_col) or DEFAULT_COLUMNS["national_id_col"],
                    clean_text(entity_col) or DEFAULT_COLUMNS["entity_col"],
                    clean_text(profession_col) or DEFAULT_COLUMNS["profession_col"],
                    clean_text(fallback_mode) or "error",
                    clean_text(fallback_note) or DEFAULT_COLUMNS["fallback_note"],
                ),
            )
            conn.commit()

    # -------------------- إدارة القواعد والترتيب --------------------

    def get_rules(self, sheet_name: str) -> List[Dict[str, Any]]:
        """جلب قواعد شيت معين مرتبة حسب الأولوية (priority) تصاعديًا."""
        clean_sheet = clean_text(sheet_name)
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, sheet_name, priority, rule_type, entity,
                       profession, target_entity, enabled
                FROM sheet_rules
                WHERE sheet_name = ?
                ORDER BY priority ASC, id ASC
                """,
                (clean_sheet,),
            ).fetchall()
        return [dict(r) for r in rows]

    def _normalize_priorities(self, conn: sqlite3.Connection, sheet_name: str) -> None:
        """إعادة ترقيم أولويات قواعد الشيت لتكون متسلسلة (1, 2, 3, ...)."""
        rows = conn.execute(
            """
            SELECT id FROM sheet_rules
            WHERE sheet_name = ?
            ORDER BY priority ASC, id ASC
            """,
            (sheet_name,),
        ).fetchall()
        for idx, row in enumerate(rows, start=1):
            conn.execute(
                "UPDATE sheet_rules SET priority = ? WHERE id = ?",
                (idx, row["id"]),
            )

    def add_rule(
        self,
        sheet_name: str,
        rule_type: str,
        entity: str,
        target_entity: str,
        profession: str = "",
        color_hex: Optional[str] = None,
        enabled: bool = True,
    ) -> int:
        """إضافة قاعدة جديدة وحفظها فورًا في SQLite."""
        clean_sheet = clean_text(sheet_name)
        clean_entity = clean_text(entity)
        clean_profession = clean_text(profession) if rule_type == "entity_profession" else ""
        clean_target = clean_text(target_entity)
        r_type = "entity_profession" if rule_type == "entity_profession" else "entity_only"

        self.ensure_sheet_exists(clean_sheet)

        with self._connect() as conn:
            max_prio = conn.execute(
                "SELECT COALESCE(MAX(priority), 0) AS max_p FROM sheet_rules WHERE sheet_name = ?",
                (clean_sheet,),
            ).fetchone()["max_p"]

            cur = conn.execute(
                """
                INSERT INTO sheet_rules (
                    sheet_name, priority, rule_type, entity,
                    profession, target_entity, enabled
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_sheet,
                    int(max_prio) + 1,
                    r_type,
                    clean_entity,
                    clean_profession,
                    clean_target,
                    1 if enabled else 0,
                ),
            )
            rule_id = int(cur.lastrowid)
            self._normalize_priorities(conn, clean_sheet)

            if color_hex:
                self._upsert_color(conn, clean_sheet, clean_target, color_hex)
            else:
                self._ensure_default_color(conn, clean_sheet, clean_target)

            conn.commit()
        return rule_id

    def update_rule(
        self,
        rule_id: int,
        rule_type: str,
        entity: str,
        target_entity: str,
        profession: str = "",
        color_hex: Optional[str] = None,
        enabled: bool = True,
    ) -> None:
        """تعديل قاعدة قائمة وحفظ التغيير فورًا في SQLite."""
        clean_entity = clean_text(entity)
        clean_profession = clean_text(profession) if rule_type == "entity_profession" else ""
        clean_target = clean_text(target_entity)
        r_type = "entity_profession" if rule_type == "entity_profession" else "entity_only"

        with self._connect() as conn:
            row = conn.execute(
                "SELECT sheet_name FROM sheet_rules WHERE id = ?",
                (rule_id,),
            ).fetchone()
            if not row:
                return
            sheet_name = row["sheet_name"]

            conn.execute(
                """
                UPDATE sheet_rules
                SET rule_type = ?, entity = ?, profession = ?,
                    target_entity = ?, enabled = ?
                WHERE id = ?
                """,
                (
                    r_type,
                    clean_entity,
                    clean_profession,
                    clean_target,
                    1 if enabled else 0,
                    rule_id,
                ),
            )

            if color_hex:
                self._upsert_color(conn, sheet_name, clean_target, color_hex)
            else:
                self._ensure_default_color(conn, sheet_name, clean_target)

            conn.commit()

    def delete_rule(self, rule_id: int) -> None:
        """حذف قاعدة وإعادة ضبط الأولويات فورًا في SQLite."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT sheet_name FROM sheet_rules WHERE id = ?",
                (rule_id,),
            ).fetchone()
            if not row:
                return
            sheet_name = row["sheet_name"]
            conn.execute("DELETE FROM sheet_rules WHERE id = ?", (rule_id,))
            self._normalize_priorities(conn, sheet_name)
            conn.commit()

    def move_rule(self, rule_id: int, direction: str) -> None:
        """تحريك قاعدة لأعلى ('up') أو لأسفل ('down') وحفظ الترتيب فورًا."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, sheet_name, priority FROM sheet_rules WHERE id = ?",
                (rule_id,),
            ).fetchone()
            if not row:
                return

            sheet_name = row["sheet_name"]
            self._normalize_priorities(conn, sheet_name)

            rules = conn.execute(
                """
                SELECT id, priority FROM sheet_rules
                WHERE sheet_name = ?
                ORDER BY priority ASC, id ASC
                """,
                (sheet_name,),
            ).fetchall()

            ids = [r["id"] for r in rules]
            if rule_id not in ids:
                return

            idx = ids.index(rule_id)
            if direction == "up" and idx > 0:
                ids[idx], ids[idx - 1] = ids[idx - 1], ids[idx]
            elif direction == "down" and idx < len(ids) - 1:
                ids[idx], ids[idx + 1] = ids[idx + 1], ids[idx]
            else:
                return

            for new_prio, rid in enumerate(ids, start=1):
                conn.execute(
                    "UPDATE sheet_rules SET priority = ? WHERE id = ?",
                    (new_prio, rid),
                )
            conn.commit()

    # -------------------- إدارة ألوان الجهات --------------------

    def _upsert_color(
        self,
        conn: sqlite3.Connection,
        sheet_name: str,
        target_entity: str,
        color_hex: str,
    ) -> None:
        clean_target = clean_text(target_entity)
        clean_color = clean_text(color_hex).upper()
        if not clean_target:
            return
        if not clean_color.startswith("#"):
            clean_color = f"#{clean_color}"
        conn.execute(
            """
            INSERT INTO entity_colors (sheet_name, target_entity, color_hex)
            VALUES (?, ?, ?)
            ON CONFLICT(sheet_name, target_entity) DO UPDATE SET
                color_hex = excluded.color_hex
            """,
            (clean_text(sheet_name), clean_target, clean_color),
        )

    def _ensure_default_color(
        self,
        conn: sqlite3.Connection,
        sheet_name: str,
        target_entity: str,
    ) -> None:
        clean_sheet = clean_text(sheet_name)
        clean_target = clean_text(target_entity)
        if not clean_target:
            return
        existing = conn.execute(
            """
            SELECT color_hex FROM entity_colors
            WHERE sheet_name = ? AND target_entity = ?
            """,
            (clean_sheet, clean_target),
        ).fetchone()
        if not existing:
            palette = [
                "#D9E1F2", "#E2EFDA", "#FFF2CC", "#FCE4D6",
                "#EDEDED", "#DDEBF7", "#F2DCDB", "#EBF1DE",
            ]
            count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM entity_colors WHERE sheet_name = ?",
                (clean_sheet,),
            ).fetchone()["cnt"]
            default_hex = palette[count % len(palette)]
            conn.execute(
                """
                INSERT INTO entity_colors (sheet_name, target_entity, color_hex)
                VALUES (?, ?, ?)
                """,
                (clean_sheet, clean_target, default_hex),
            )

    def set_entity_color(self, sheet_name: str, target_entity: str, color_hex: str) -> None:
        """حفظ أو تحديث لون الخلفية الموحد لجهة مستهدفة داخل شيت معين."""
        with self._connect() as conn:
            self._upsert_color(conn, sheet_name, target_entity, color_hex)
            conn.commit()

    def get_entity_colors(self, sheet_name: str) -> Dict[str, str]:
        """إرجاع قاموس الألوان {الجهة_المستهدفة: #HEX} لشيت معين."""
        clean_sheet = clean_text(sheet_name)
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT target_entity, color_hex FROM entity_colors
                WHERE sheet_name = ?
                ORDER BY target_entity ASC
                """,
                (clean_sheet,),
            ).fetchall()
        return {r["target_entity"]: r["color_hex"] for r in rows}

    def get_all_entity_colors(self) -> Dict[str, str]:
        """إرجاع لون موحد على مستوى كل الجهات (أحدث لون مسجل لكل جهة)."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT target_entity, color_hex FROM entity_colors
                ORDER BY id ASC
                """
            ).fetchall()
        merged: Dict[str, str] = {}
        for r in rows:
            merged[normalize_arabic(r["target_entity"])] = r["color_hex"]
            merged[r["target_entity"]] = r["color_hex"]
        return merged