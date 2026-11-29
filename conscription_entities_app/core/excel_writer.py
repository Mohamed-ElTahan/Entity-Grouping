from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.summary_builder import SummaryBuilder, resolve_hex_color


MAIN_COLUMNS = [
    "م",
    "الاسم",
    "الرقم القومي",
    "الجهة القديمة",
    "الجهة الجديدة",
    "الملاحظات",
]


def _hex_to_fill(clean_hex: Optional[str]) -> Optional[PatternFill]:
    """تحويل كود لون سداسي نظيف (RRGGBB) إلى PatternFill."""
    if not clean_hex or len(clean_hex) != 6:
        return None
    return PatternFill(start_color=clean_hex, end_color=clean_hex, fill_type="solid")


class ExcelWriter:
    """كتابة وتنسيق ملف الإكسيل النهائي بناءً على البيانات المجهزة وملخص الجداول الجانبية."""

    def __init__(self, summary_builder: Optional[SummaryBuilder] = None):
        self.summary_builder = summary_builder or SummaryBuilder()

    def write_workbook(
        self,
        out_path: Path,
        sheet_names: List[str],
        processed_sheets: Dict[str, List[Dict[str, Any]]],
        sheet_colors_map: Dict[str, Dict[str, str]],
        global_colors: Dict[str, str],
        consolidated_records: List[Dict[str, Any]],
        sheet_old_rank_map: Dict[str, Dict[str, int]],
        sheet_new_rank_map: Dict[str, Dict[str, int]],
        sheet_prof_cols_map: Dict[str, List[str]],
    ) -> None:
        """إنشاء ملف الإكسيل وكتابة جميع الشيتات وشيت المجمع وحفظه."""
        out_path.parent.mkdir(parents=True, exist_ok=True)
        wb = openpyxl.Workbook()
        default_sheet = wb.active

        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        side_header_fill = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")
        total_row_fill = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")
        error_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
        body_font = Font(name="Calibri", size=11, bold=False, color="000000")
        bold_font = Font(name="Calibri", size=11, bold=True, color="000000")
        total_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")

        thin_side = Side(style="thin", color="BFBFBF")
        cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

        def write_sheet_table(
            ws,
            records: List[Dict[str, Any]],
            colors_lookup: Dict[str, str],
            old_rank_lookup: Dict[str, int],
            new_rank_lookup: Dict[str, int],
            prof_columns: List[str],
        ) -> None:
            ws.views.sheetView[0].rightToLeft = True

            # 1) الجدول الرئيسي (الأعمدة 1 إلى 6)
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
                hex_c = resolve_hex_color(rec["new_entity"], colors_lookup, global_colors)
                fill_obj = _hex_to_fill(hex_c)
                if fill_obj:
                    new_ent_cell.fill = fill_obj
                    new_ent_cell.font = bold_font
                elif rec["status"] == "error":
                    new_ent_cell.fill = error_fill

                ws.row_dimensions[row_offset].height = 20

            # 2) تجهيز بيانات الجداول الجانبية عبر SummaryBuilder
            summary = self.summary_builder.build_tables_summary(
                records=records,
                colors_lookup=colors_lookup,
                global_colors=global_colors,
                old_rank_lookup=old_rank_lookup,
                new_rank_lookup=new_rank_lookup,
                prof_columns=prof_columns,
            )

            active_prof_cols = summary["prof_columns"]
            right_rows = summary["right_rows"]
            right_totals = summary["right_totals"]
            left_rows = summary["left_rows"]
            left_grand_total = summary["left_grand_total"]

            # 3) الجدول الأيمن: [الجهة القديمة] + [أعمدة التشغيل] + [عدد الأفراد]
            right_start_col = 8
            right_headers = ["الجهة القديمة"] + active_prof_cols + ["عدد الأفراد"]
            right_total_col = right_start_col + len(right_headers) - 1

            for offset_idx, h_text in enumerate(right_headers):
                col_i = right_start_col + offset_idx
                c = ws.cell(row=1, column=col_i, value=h_text)
                c.font = header_font
                c.fill = side_header_fill
                c.alignment = Alignment(horizontal="center", vertical="center")
                c.border = cell_border

            curr_row = 2
            for r_row in right_rows:
                c_ent = ws.cell(row=curr_row, column=right_start_col, value=r_row["old_entity"])
                ent_fill = _hex_to_fill(r_row["old_entity_hex"])
                c_ent.font = bold_font if ent_fill else body_font
                c_ent.alignment = Alignment(horizontal="right", vertical="center")
                c_ent.border = cell_border
                if ent_fill:
                    c_ent.fill = ent_fill

                for p_idx, p_cell in enumerate(r_row["prof_cells"]):
                    col_i = right_start_col + 1 + p_idx
                    p_cnt = p_cell["count"]
                    c_p = ws.cell(row=curr_row, column=col_i, value=p_cnt)
                    c_p.font = bold_font if p_cnt else body_font
                    c_p.alignment = Alignment(horizontal="center", vertical="center")
                    c_p.border = cell_border
                    p_fill = _hex_to_fill(p_cell["hex_color"])
                    if p_fill:
                        c_p.fill = p_fill

                c_cnt = ws.cell(row=curr_row, column=right_total_col, value=r_row["total_count"])
                c_cnt.font = body_font
                c_cnt.alignment = Alignment(horizontal="center", vertical="center")
                c_cnt.border = cell_border

                curr_row += 1

            # صف المجموع في أسفل الجدول الأيمن
            c_right_tot_lbl = ws.cell(row=curr_row, column=right_start_col, value="المجموع")
            c_right_tot_lbl.font = total_font
            c_right_tot_lbl.fill = total_row_fill
            c_right_tot_lbl.alignment = Alignment(horizontal="center", vertical="center")
            c_right_tot_lbl.border = cell_border

            for p_idx, p_tot in enumerate(right_totals["prof_totals"]):
                col_i = right_start_col + 1 + p_idx
                c_p_tot = ws.cell(row=curr_row, column=col_i, value=p_tot)
                c_p_tot.font = total_font
                c_p_tot.fill = total_row_fill
                c_p_tot.alignment = Alignment(horizontal="center", vertical="center")
                c_p_tot.border = cell_border

            c_right_grand = ws.cell(
                row=curr_row, column=right_total_col, value=right_totals["grand_total"]
            )
            c_right_grand.font = total_font
            c_right_grand.fill = total_row_fill
            c_right_grand.alignment = Alignment(horizontal="center", vertical="center")
            c_right_grand.border = cell_border

            # 4) الجدول الأيسر: [الجهة الجديدة] + [عدد الأفراد]
            left_spacer_col = right_total_col + 1
            left_ent_col = left_spacer_col + 1
            left_cnt_col = left_spacer_col + 2

            for col_i, h_text in ((left_ent_col, "الجهة الجديدة"), (left_cnt_col, "عدد الأفراد")):
                c = ws.cell(row=1, column=col_i, value=h_text)
                c.font = header_font
                c.fill = side_header_fill
                c.alignment = Alignment(horizontal="center", vertical="center")
                c.border = cell_border

            curr_new_row = 2
            for l_row in left_rows:
                c_ent = ws.cell(row=curr_new_row, column=left_ent_col, value=l_row["new_entity"])
                c_cnt = ws.cell(row=curr_new_row, column=left_cnt_col, value=l_row["count"])
                c_ent.font = bold_font
                c_cnt.font = body_font
                c_ent.alignment = Alignment(horizontal="right", vertical="center")
                c_cnt.alignment = Alignment(horizontal="center", vertical="center")
                c_ent.border = cell_border
                c_cnt.border = cell_border

                fill_obj = _hex_to_fill(l_row["new_entity_hex"])
                if fill_obj:
                    c_ent.fill = fill_obj

                curr_new_row += 1

            # صف المجموع في أسفل الجدول الأيسر
            c_left_tot_lbl = ws.cell(row=curr_new_row, column=left_ent_col, value="المجموع")
            c_left_tot_lbl.font = total_font
            c_left_tot_lbl.fill = total_row_fill
            c_left_tot_lbl.alignment = Alignment(horizontal="center", vertical="center")
            c_left_tot_lbl.border = cell_border

            c_left_grand = ws.cell(row=curr_new_row, column=left_cnt_col, value=left_grand_total)
            c_left_grand.font = total_font
            c_left_grand.fill = total_row_fill
            c_left_grand.alignment = Alignment(horizontal="center", vertical="center")
            c_left_grand.border = cell_border

            # 5) ضبط عرض الأعمدة
            ws.column_dimensions[get_column_letter(1)].width = 8
            ws.column_dimensions[get_column_letter(2)].width = 28
            ws.column_dimensions[get_column_letter(3)].width = 20
            ws.column_dimensions[get_column_letter(4)].width = 26
            ws.column_dimensions[get_column_letter(5)].width = 26
            ws.column_dimensions[get_column_letter(6)].width = 42
            ws.column_dimensions[get_column_letter(7)].width = 4

            ws.column_dimensions[get_column_letter(right_start_col)].width = 26
            for p_idx in range(len(active_prof_cols)):
                ws.column_dimensions[get_column_letter(right_start_col + 1 + p_idx)].width = 14
            ws.column_dimensions[get_column_letter(right_total_col)].width = 15

            ws.column_dimensions[get_column_letter(left_spacer_col)].width = 4
            ws.column_dimensions[get_column_letter(left_ent_col)].width = 26
            ws.column_dimensions[get_column_letter(left_cnt_col)].width = 15

        for sheet_name in sheet_names:
            ws = wb.create_sheet(title=sheet_name[:31])
            write_sheet_table(
                ws=ws,
                records=processed_sheets.get(sheet_name, []),
                colors_lookup=sheet_colors_map.get(sheet_name, {}),
                old_rank_lookup=sheet_old_rank_map.get(sheet_name, {}),
                new_rank_lookup=sheet_new_rank_map.get(sheet_name, {}),
                prof_columns=sheet_prof_cols_map.get(sheet_name, []),
            )

        ws_summary = wb.create_sheet(title="المجمع")
        write_sheet_table(
            ws=ws_summary,
            records=consolidated_records,
            colors_lookup=global_colors,
            old_rank_lookup=sheet_old_rank_map.get("المجمع", {}),
            new_rank_lookup=sheet_new_rank_map.get("المجمع", {}),
            prof_columns=sheet_prof_cols_map.get("المجمع", []),
        )

        if default_sheet and default_sheet.title in wb.sheetnames and len(wb.sheetnames) > 1:
            wb.remove(default_sheet)

        wb.save(str(out_path))