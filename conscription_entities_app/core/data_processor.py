from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl

from core.db_manager import DatabaseManager
from core.normalizer import clean_text, normalize_arabic
from core.rule_engine import RuleEngine


def _preserve_raw_value(val: Any) -> str:
    """إرجاع قيمة الخلية (مثل الاسم أو الرقم القومي) كما هي كنص دون تغيير محتواها."""
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    text = str(val)
    if text.strip().lower() in ("nan", "none", "nat"):
        return ""
    return text


def _find_matching_column(columns: List[str], desired_name: str) -> Optional[str]:
    """البحث عن اسم العمود في الشيت بدقة مع مراعاة التطبيع العربي البسيط."""
    clean_desired = clean_text(desired_name)
    norm_desired = normalize_arabic(desired_name)

    for col in columns:
        if clean_text(col) == clean_desired:
            return col

    for col in columns:
        if normalize_arabic(col) == norm_desired:
            return col

    return None


def _read_sheet_rows(ws: Any) -> tuple[List[str], List[Dict[str, Any]]]:
    """قراءة عناوين الصف الأول وصفوف البيانات من شيت openpyxl في وضع القراءة فقط."""
    rows_iter = ws.iter_rows(values_only=True)
    header_row = next(rows_iter, None)
    if not header_row:
        return [], []

    columns: List[str] = []
    for idx, h_val in enumerate(header_row):
        col_name = _preserve_raw_value(h_val).strip()
        columns.append(col_name if col_name else f"__col_{idx}")

    num_cols = len(columns)
    records: List[Dict[str, Any]] = []

    for raw_row in rows_iter:
        if not raw_row:
            continue
        padded = list(raw_row[:num_cols])
        if len(padded) < num_cols:
            padded.extend([None] * (num_cols - len(padded)))

        row_dict = {columns[i]: padded[i] for i in range(num_cols)}
        records.append(row_dict)

    return columns, records


class DataProcessor:
    """قراءة شيتات الإكسيل، تطبيق محرك القواعد، وتجهيز البيانات والأولويات وأعمدة التشغيل."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def prepare_workbook_data(self, input_path: str) -> Dict[str, Any]:
        """قراءة ملف الإدخال ومعالجة كل شيت وتجهيز بيانات شيت المجمع."""
        in_file = Path(input_path)
        wb = openpyxl.load_workbook(str(in_file), read_only=True, data_only=True)

        try:
            sheet_names = list(wb.sheetnames)

            processed_sheets: Dict[str, List[Dict[str, Any]]] = {}
            sheet_colors_map: Dict[str, Dict[str, str]] = {}
            sheet_old_rank_map: Dict[str, Dict[str, int]] = {}
            sheet_new_rank_map: Dict[str, Dict[str, int]] = {}
            sheet_prof_cols_map: Dict[str, List[str]] = {}
            all_consolidated_records: List[Dict[str, Any]] = []

            for sheet_name in sheet_names:
                self.db.ensure_sheet_exists(sheet_name)
                settings = self.db.get_sheet_settings(sheet_name)
                rules = self.db.get_rules(sheet_name)
                colors = self.db.get_entity_colors(sheet_name)
                sheet_colors_map[sheet_name] = colors

                old_ranks: Dict[str, int] = {}
                new_ranks: Dict[str, int] = {}
                prof_cols_order: List[str] = []
                seen_prof_norm: set[str] = set()

                sorted_rules = sorted(
                    [r for r in rules if r.get("enabled", 1)],
                    key=lambda r: (int(r.get("priority", 999999)), int(r.get("id", 0))),
                )

                for r in sorted_rules:
                    prio = int(r.get("priority", 999999))
                    ent_norm = normalize_arabic(r.get("entity", ""))
                    tgt_norm = normalize_arabic(r.get("target_entity", ""))
                    if ent_norm and (ent_norm not in old_ranks or prio < old_ranks[ent_norm]):
                        old_ranks[ent_norm] = prio
                    if tgt_norm and (tgt_norm not in new_ranks or prio < new_ranks[tgt_norm]):
                        new_ranks[tgt_norm] = prio

                    if r.get("rule_type") == "entity_profession":
                        p_clean = clean_text(r.get("profession", ""))
                        p_norm = normalize_arabic(p_clean)
                        if p_clean and p_norm not in seen_prof_norm:
                            seen_prof_norm.add(p_norm)
                            prof_cols_order.append(p_clean)

                sheet_old_rank_map[sheet_name] = old_ranks
                sheet_new_rank_map[sheet_name] = new_ranks
                sheet_prof_cols_map[sheet_name] = prof_cols_order

                ws = wb[sheet_name]
                sheet_columns, raw_rows = _read_sheet_rows(ws)

                name_col = _find_matching_column(sheet_columns, settings.get("name_col", "الاسم"))
                nid_col = _find_matching_column(sheet_columns, settings.get("national_id_col", "الرقم القومي"))
                entity_col = _find_matching_column(sheet_columns, settings.get("entity_col", "الجهة"))
                prof_col = _find_matching_column(sheet_columns, settings.get("profession_col", "التشغيل"))

                engine = RuleEngine(
                    rules=rules,
                    fallback_mode=settings.get("fallback_mode", "error"),
                    fallback_note=settings.get("fallback_note", ""),
                )

                records: List[Dict[str, Any]] = []
                serial = 0

                for row in raw_rows:
                    raw_name = _preserve_raw_value(row.get(name_col)) if name_col else ""
                    raw_nid = _preserve_raw_value(row.get(nid_col)) if nid_col else ""
                    raw_entity = _preserve_raw_value(row.get(entity_col)) if entity_col else ""
                    raw_prof = _preserve_raw_value(row.get(prof_col)) if prof_col else ""

                    if not any([raw_name.strip(), raw_nid.strip(), raw_entity.strip(), raw_prof.strip()]):
                        continue

                    serial += 1
                    raw_note: str = ""
                    matched_rule_type: Optional[str] = None
                    matched_prof: str = ""

                    if not entity_col:
                        res_entity = clean_text(raw_entity)
                        status = "error"
                        raw_note = f"خطأ: لم يتم العثور على عمود الجهة ({settings.get('entity_col', 'الجهة')}) في الشيت"
                        locked = False
                    else:
                        eval_res = engine.evaluate_record(raw_entity=raw_entity, raw_profession=raw_prof)
                        res_entity = eval_res.new_entity
                        status = eval_res.status
                        raw_note = eval_res.note
                        locked = eval_res.locked
                        matched_rule_type = eval_res.matched_rule_type
                        matched_prof = eval_res.matched_profession

                    sheet_note = raw_note if status == "error" else ""

                    rec = {
                        "serial": serial,
                        "name": raw_name,
                        "national_id": raw_nid,
                        "old_entity": clean_text(raw_entity),
                        "new_entity": res_entity,
                        "note": sheet_note,
                        "raw_note": raw_note,
                        "status": status,
                        "locked": locked,
                        "matched_rule_type": matched_rule_type,
                        "matched_profession": matched_prof,
                        "source_sheet": sheet_name,
                    }
                    records.append(rec)

                    consolidated_rec = dict(rec)
                    consolidated_rec["serial"] = len(all_consolidated_records) + 1
                    all_consolidated_records.append(consolidated_rec)

                processed_sheets[sheet_name] = records
        finally:
            wb.close()

        # تجميع أعمدة التشغيل المدمجة لشيت "المجمع"
        consolidated_prof_cols: List[str] = []
        seen_cons_prof: set[str] = set()
        for s_name in sheet_names:
            for p_col in sheet_prof_cols_map.get(s_name, []):
                p_norm = normalize_arabic(p_col)
                if p_norm not in seen_cons_prof:
                    seen_cons_prof.add(p_norm)
                    consolidated_prof_cols.append(p_col)
        sheet_prof_cols_map["المجمع"] = consolidated_prof_cols

        # دمج أولويات الجهات القديمة والجديدة لشيت "المجمع"
        consolidated_old_ranks: Dict[str, int] = {}
        consolidated_new_ranks: Dict[str, int] = {}
        base_offset = 0
        for s_name in sheet_names:
            for k, v in sheet_old_rank_map.get(s_name, {}).items():
                score = base_offset + v
                if k not in consolidated_old_ranks or score < consolidated_old_ranks[k]:
                    consolidated_old_ranks[k] = score
            for k, v in sheet_new_rank_map.get(s_name, {}).items():
                score = base_offset + v
                if k not in consolidated_new_ranks or score < consolidated_new_ranks[k]:
                    consolidated_new_ranks[k] = score
            base_offset += 10000

        sheet_old_rank_map["المجمع"] = consolidated_old_ranks
        sheet_new_rank_map["المجمع"] = consolidated_new_ranks

        # قاموس الألوان الموحد عبر كل الشيتات
        global_colors: Dict[str, str] = {}
        for _, c_map in sheet_colors_map.items():
            for ent, hex_c in c_map.items():
                global_colors[ent] = hex_c
                global_colors[normalize_arabic(ent)] = hex_c

        return {
            "input_path": str(in_file),
            "sheet_names": sheet_names,
            "processed_sheets": processed_sheets,
            "consolidated_records": all_consolidated_records,
            "sheet_colors_map": sheet_colors_map,
            "global_colors": global_colors,
            "sheet_old_rank_map": sheet_old_rank_map,
            "sheet_new_rank_map": sheet_new_rank_map,
            "sheet_prof_cols_map": sheet_prof_cols_map,
        }