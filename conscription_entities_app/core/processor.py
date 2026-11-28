from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd

from core.db_manager import DatabaseManager
from core.normalizer import clean_text, normalize_arabic
from core.rule_engine import RuleEngine


MAIN_COLUMNS = [
    "م",
    "الاسم",
    "الرقم القومي",
    "الجهة القديمة",
    "الجهة الجديدة",
    "الملاحظات",
]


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


def _hex_to_openpyxl_fill(hex_color: Optional[str]) -> Optional[PatternFill]:
    """تحويل كود اللون (#RRGGBB) إلى PatternFill خاص بـ openpyxl."""
    if not hex_color:
        return None
    clean_hex = clean_text(hex_color).lstrip("#").upper()
    if len(clean_hex) == 6:
        try:
            int(clean_hex, 16)
            return PatternFill(start_color=clean_hex, end_color=clean_hex, fill_type="solid")
        except ValueError:
            return None
    return None


def _entity_priority_sort_key(ent_label: str, rank_lookup: Dict[str, int]) -> tuple:
    """مفتاح ترتيب الجهات حسب الأولوية (الأقل رقم أولوية أولًا)، ثم الجهات غير المدرجة في القواعد."""
    norm_label = normalize_arabic(ent_label)
    if norm_label in rank_lookup:
        return (0, rank_lookup[norm_label], ent_label)
    return (1, 999999, ent_label)


class WorkbookProcessor:
    """معالجة ورك بوك يحتوي على 6 أو 7 شيتات وإنتاج ملف الإخراج + شيت المجمع."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def process_workbook(
        self,
        input_path: str,
        output_path: str,
    ) -> Dict[str, Any]:
        """تنفيذ المعالجة الكاملة وإرجاع بيانات التقرير التفصيلي."""
        in_file = Path(input_path)
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)

        excel_file = pd.ExcelFile(str(in_file))
        sheet_names = list(excel_file.sheet_names)

        processed_sheets: Dict[str, List[Dict[str, Any]]] = {}
        sheet_colors_map: Dict[str, Dict[str, str]] = {}
        sheet_old_rank_map: Dict[str, Dict[str, int]] = {}
        sheet_new_rank_map: Dict[str, Dict[str, int]] = {}
        all_consolidated_records: List[Dict[str, Any]] = []

        for sheet_name in sheet_names:
            self.db.ensure_sheet_exists(sheet_name)
            settings = self.db.get_sheet_settings(sheet_name)
            rules = self.db.get_rules(sheet_name)
            colors = self.db.get_entity_colors(sheet_name)
            sheet_colors_map[sheet_name] = colors

            old_ranks: Dict[str, int] = {}
            new_ranks: Dict[str, int] = {}
            for r in rules:
                prio = int(r.get("priority", 999999))
                ent_norm = normalize_arabic(r.get("entity", ""))
                tgt_norm = normalize_arabic(r.get("target_entity", ""))
                if ent_norm and (ent_norm not in old_ranks or prio < old_ranks[ent_norm]):
                    old_ranks[ent_norm] = prio
                if tgt_norm and (tgt_norm not in new_ranks or prio < new_ranks[tgt_norm]):
                    new_ranks[tgt_norm] = prio

            sheet_old_rank_map[sheet_name] = old_ranks
            sheet_new_rank_map[sheet_name] = new_ranks

            df = pd.read_excel(excel_file, sheet_name=sheet_name, dtype=object)
            df_columns = [str(c) for c in df.columns]

            name_col = _find_matching_column(df_columns, settings.get("name_col", "الاسم"))
            nid_col = _find_matching_column(df_columns, settings.get("national_id_col", "الرقم القومي"))
            entity_col = _find_matching_column(df_columns, settings.get("entity_col", "الجهة"))
            prof_col = _find_matching_column(df_columns, settings.get("profession_col", "التشغيل"))

            engine = RuleEngine(
                rules=rules,
                fallback_mode=settings.get("fallback_mode", "error"),
                fallback_note=settings.get("fallback_note", ""),
            )

            records: List[Dict[str, Any]] = []
            serial = 0

            for _, row in df.iterrows():
                raw_name = _preserve_raw_value(row[name_col]) if name_col else ""
                raw_nid = _preserve_raw_value(row[nid_col]) if nid_col else ""
                raw_entity = _preserve_raw_value(row[entity_col]) if entity_col else ""
                raw_prof = _preserve_raw_value(row[prof_col]) if prof_col else ""

                if not any([raw_name.strip(), raw_nid.strip(), raw_entity.strip(), raw_prof.strip()]):
                    continue

                serial += 1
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

                # كتابة الملاحظات في شيت الإكسيل عند حدوث خطأ فقط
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
                    "source_sheet": sheet_name,
                }
                records.append(rec)

                consolidated_rec = dict(rec)
                consolidated_rec["serial"] = len(all_consolidated_records) + 1
                all_consolidated_records.append(consolidated_rec)

            processed_sheets[sheet_name] = records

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

        self._write_output_workbook(
            out_path=out_file,
            sheet_names=sheet_names,
            processed_sheets=processed_sheets,
            sheet_colors_map=sheet_colors_map,
            consolidated_records=all_consolidated_records,
            sheet_old_rank_map=sheet_old_rank_map,
            sheet_new_rank_map=sheet_new_rank_map,
        )

        return {
            "input_path": str(in_file),
            "output_path": str(out_file),
            "sheet_names": sheet_names,
            "processed_sheets": processed_sheets,
            "consolidated_records": all_consolidated_records,
            "sheet_colors_map": sheet_colors_map,
            "sheet_old_rank_map": sheet_old_rank_map,
            "sheet_new_rank_map": sheet_new_rank_map,
        }

    def _write_output_workbook(
        self,
        out_path: Path,
        sheet_names: List[str],
        processed_sheets: Dict[str, List[Dict[str, Any]]],
        sheet_colors_map: Dict[str, Dict[str, str]],
        consolidated_records: List[Dict[str, Any]],
        sheet_old_rank_map: Dict[str, Dict[str, int]],
        sheet_new_rank_map: Dict[str, Dict[str, int]],
    ) -> None:
        """كتابة كل الشيتات + شيت المجمع + الجداول الجانبية المرتبة بالأولوية + الألوان الموحدة."""
        wb = openpyxl.Workbook()
        default_sheet = wb.active

        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        side_header_fill = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")
        error_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
        body_font = Font(name="Calibri", size=11, bold=False, color="000000")
        bold_font = Font(name="Calibri", size=11, bold=True, color="000000")

        thin_side = Side(style="thin", color="BFBFBF")
        cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

        global_colors: Dict[str, str] = {}
        for _, c_map in sheet_colors_map.items():
            for ent, hex_c in c_map.items():
                global_colors[ent] = hex_c
                global_colors[normalize_arabic(ent)] = hex_c

        def write_sheet_table(
            ws,
            records: List[Dict[str, Any]],
            colors_lookup: Dict[str, str],
            old_rank_lookup: Dict[str, int],
            new_rank_lookup: Dict[str, int],
        ) -> None:
            ws.views.sheetView[0].rightToLeft = True

            for col_idx, col_title in enumerate(MAIN_COLUMNS, start=1):
                cell = ws.cell(row=1, column=col_idx, value=col_title)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                cell.border = cell_border

            ws.row_dimensions[1].height = 24

            for row_offset, rec in enumerate(records, start=2):
                row_vals = [
                    rec["serial"],
                    rec["name"],
                    rec["national_id"],
                    rec["old_entity"],
                    rec["new_entity"],
                    rec["note"],
                ]
                for col_idx, val in enumerate(row_vals, start=1):
                    cell = ws.cell(row=row_offset, column=col_idx, value=val)
                    cell.font = body_font
                    cell.border = cell_border

                    if col_idx == 1:
                        cell.alignment = Alignment(horizontal="center", vertical="center")
                    elif col_idx == 3:
                        cell.number_format = "@"
                        cell.alignment = Alignment(horizontal="center", vertical="center")
                    else:
                        cell.alignment = Alignment(horizontal="right", vertical="center", wrap_text=True)

                new_ent_cell = ws.cell(row=row_offset, column=5)
                new_ent_name = rec["new_entity"]
                matched_hex = colors_lookup.get(new_ent_name) or colors_lookup.get(normalize_arabic(new_ent_name))
                fill_obj = _hex_to_openpyxl_fill(matched_hex)

                if fill_obj:
                    new_ent_cell.fill = fill_obj
                    new_ent_cell.font = bold_font
                elif rec["status"] == "error":
                    new_ent_cell.fill = error_fill

                ws.row_dimensions[row_offset].height = 20

            old_counts: Dict[str, int] = {}
            new_counts: Dict[str, int] = {}
            for rec in records:
                o_ent = rec["old_entity"] or "غير محدد"
                n_ent = rec["new_entity"] or "غير محدد"
                old_counts[o_ent] = old_counts.get(o_ent, 0) + 1
                new_counts[n_ent] = new_counts.get(n_ent, 0) + 1

            old_side_headers = ["الجهة القديمة", "عدد الأفراد"]
            for idx, h_text in enumerate(old_side_headers, start=8):
                c = ws.cell(row=1, column=idx, value=h_text)
                c.font = header_font
                c.fill = side_header_fill
                c.alignment = Alignment(horizontal="center", vertical="center")
                c.border = cell_border

            curr_row = 2
            for o_ent, cnt in sorted(
                old_counts.items(),
                key=lambda x: _entity_priority_sort_key(x[0], old_rank_lookup),
            ):
                c_ent = ws.cell(row=curr_row, column=8, value=o_ent)
                c_cnt = ws.cell(row=curr_row, column=9, value=cnt)
                c_ent.font = body_font
                c_cnt.font = body_font
                c_ent.alignment = Alignment(horizontal="right", vertical="center")
                c_cnt.alignment = Alignment(horizontal="center", vertical="center")
                c_ent.border = cell_border
                c_cnt.border = cell_border
                curr_row += 1

            new_side_headers = ["الجهة الجديدة", "عدد الأفراد"]
            for idx, h_text in enumerate(new_side_headers, start=11):
                c = ws.cell(row=1, column=idx, value=h_text)
                c.font = header_font
                c.fill = side_header_fill
                c.alignment = Alignment(horizontal="center", vertical="center")
                c.border = cell_border

            curr_new_row = 2
            for n_ent, cnt in sorted(
                new_counts.items(),
                key=lambda x: _entity_priority_sort_key(x[0], new_rank_lookup),
            ):
                c_ent = ws.cell(row=curr_new_row, column=11, value=n_ent)
                c_cnt = ws.cell(row=curr_new_row, column=12, value=cnt)
                c_ent.font = bold_font
                c_cnt.font = body_font
                c_ent.alignment = Alignment(horizontal="right", vertical="center")
                c_cnt.alignment = Alignment(horizontal="center", vertical="center")
                c_ent.border = cell_border
                c_cnt.border = cell_border

                matched_hex = colors_lookup.get(n_ent) or colors_lookup.get(normalize_arabic(n_ent))
                fill_obj = _hex_to_openpyxl_fill(matched_hex)
                if fill_obj:
                    c_ent.fill = fill_obj

                curr_new_row += 1

            col_widths = {
                1: 8,
                2: 28,
                3: 20,
                4: 26,
                5: 26,
                6: 42,
                7: 4,
                8: 26,
                9: 15,
                10: 4,
                11: 26,
                12: 15,
            }
            for col_idx, width in col_widths.items():
                ws.column_dimensions[get_column_letter(col_idx)].width = width

        for sheet_name in sheet_names:
            ws = wb.create_sheet(title=sheet_name[:31])
            write_sheet_table(
                ws=ws,
                records=processed_sheets.get(sheet_name, []),
                colors_lookup=sheet_colors_map.get(sheet_name, {}),
                old_rank_lookup=sheet_old_rank_map.get(sheet_name, {}),
                new_rank_lookup=sheet_new_rank_map.get(sheet_name, {}),
            )

        ws_summary = wb.create_sheet(title="المجمع")
        write_sheet_table(
            ws=ws_summary,
            records=consolidated_records,
            colors_lookup=global_colors,
            old_rank_lookup=sheet_old_rank_map.get("المجمع", {}),
            new_rank_lookup=sheet_new_rank_map.get("المجمع", {}),
        )

        if default_sheet and default_sheet.title in wb.sheetnames and len(wb.sheetnames) > 1:
            wb.remove(default_sheet)

        wb.save(str(out_path))