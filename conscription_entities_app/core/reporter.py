from pathlib import Path
from typing import Any, Dict, List

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.normalizer import normalize_arabic


def _entity_report_sort_key(
    ent_key: str,
    info: Dict[str, Any],
    rank_lookup: Dict[str, int],
) -> tuple:
    """ترتيب الجهات في التقرير حسب الأولوية أولًا، ثم الجهات الأخرى بعدد الأفراد ثم الاسم."""
    norm_key = normalize_arabic(ent_key)
    if norm_key in rank_lookup:
        return (0, rank_lookup[norm_key], -info["total"], ent_key)
    return (1, 999999, -info["total"], ent_key)


class ReportGenerator:
    """توليد التقرير التفصيلي لكل شيت ولكل جهة وتصديره إلى ملف إكسيل للمراجعة."""

    @staticmethod
    def _summarize_records(
        sheet_label: str,
        records: List[Dict[str, Any]],
        rank_lookup: Dict[str, int] | None = None,
    ) -> Dict[str, Any]:
        ranks = rank_lookup or {}
        total = len(records)
        old_entities = {r["old_entity"] for r in records if r.get("old_entity")}
        new_entities = {r["new_entity"] for r in records if r.get("new_entity")}

        changed_count = sum(1 for r in records if r.get("status") == "changed")
        unchanged_count = sum(1 for r in records if r.get("status") == "unchanged")
        error_count = sum(1 for r in records if r.get("status") == "error")

        by_entity: Dict[str, Dict[str, Any]] = {}
        for r in records:
            ent_key = r.get("new_entity") or r.get("old_entity") or "غير محدد"
            if ent_key not in by_entity:
                by_entity[ent_key] = {
                    "sheet_name": sheet_label,
                    "entity_name": ent_key,
                    "total": 0,
                    "changed": 0,
                    "unchanged": 0,
                    "error": 0,
                    "error_types": set(),
                }

            st = r.get("status", "unchanged")
            by_entity[ent_key]["total"] += 1
            if st == "changed":
                by_entity[ent_key]["changed"] += 1
            elif st == "unchanged":
                by_entity[ent_key]["unchanged"] += 1
            elif st == "error":
                by_entity[ent_key]["error"] += 1
                err_reason = (r.get("note") or "خطأ غير محدد").strip()
                by_entity[ent_key]["error_types"].add(err_reason)

        entity_rows: List[Dict[str, Any]] = []
        for ent_key, info in sorted(
            by_entity.items(),
            key=lambda x: _entity_report_sort_key(x[0], x[1], ranks),
        ):
            errors_list = sorted(info["error_types"])
            entity_rows.append(
                {
                    "sheet_name": info["sheet_name"],
                    "entity_name": info["entity_name"],
                    "total": info["total"],
                    "changed": info["changed"],
                    "unchanged": info["unchanged"],
                    "error": info["error"],
                    "error_type": " | ".join(errors_list) if errors_list else "-",
                }
            )

        return {
            "sheet_name": sheet_label,
            "total": total,
            "old_entities_count": len(old_entities),
            "new_entities_count": len(new_entities),
            "changed": changed_count,
            "unchanged": unchanged_count,
            "error": error_count,
            "by_entity": entity_rows,
        }

    def build_report(self, processing_result: Dict[str, Any]) -> Dict[str, Any]:
        """بناء التقرير الكامل على مستوى كل شيت (بما في ذلك المجمع) وعلى مستوى كل جهة مرتب بالأولوية."""
        sheet_names: List[str] = processing_result.get("sheet_names", [])
        processed_sheets: Dict[str, List[Dict[str, Any]]] = processing_result.get("processed_sheets", {})
        consolidated_records: List[Dict[str, Any]] = processing_result.get("consolidated_records", [])
        sheet_new_rank_map: Dict[str, Dict[str, int]] = processing_result.get("sheet_new_rank_map", {})

        sheets_summary: List[Dict[str, Any]] = []
        for s_name in sheet_names:
            sheets_summary.append(
                self._summarize_records(
                    s_name,
                    processed_sheets.get(s_name, []),
                    rank_lookup=sheet_new_rank_map.get(s_name, {}),
                )
            )

        consolidated_summary = self._summarize_records(
            "المجمع",
            consolidated_records,
            rank_lookup=sheet_new_rank_map.get("المجمع", {}),
        )

        return {
            "output_path": processing_result.get("output_path", ""),
            "sheets_summary": sheets_summary,
            "consolidated_summary": consolidated_summary,
        }

    def export_audit_excel(self, report: Dict[str, Any], audit_path: str) -> str:
        """تصدير التقرير التفصيلي إلى ملف إكسيل للمراجعة والأرشفة."""
        out_file = Path(audit_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)

        wb = openpyxl.Workbook()
        ws_sheets = wb.active
        ws_sheets.title = "ملخص_الشيتات"
        ws_sheets.views.sheetView[0].rightToLeft = True

        ws_entities = wb.create_sheet(title="تفاصيل_الجهات")
        ws_entities.views.sheetView[0].rightToLeft = True

        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        summary_fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        body_font = Font(name="Calibri", size=11, bold=False, color="000000")
        bold_font = Font(name="Calibri", size=11, bold=True, color="000000")
        thin = Side(style="thin", color="BFBFBF")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        sheet_headers = [
            "اسم الشيت",
            "إجمالي الأفراد",
            "عدد الجهات القديمة",
            "عدد الجهات الجديدة",
            "تم تغيير الجهة",
            "لم تتغير الجهة",
            "أخطاء",
        ]
        for col_idx, text in enumerate(sheet_headers, start=1):
            c = ws_sheets.cell(row=1, column=col_idx, value=text)
            c.font = header_font
            c.fill = header_fill
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border = border

        all_sheet_rows = list(report.get("sheets_summary", []))
        if report.get("consolidated_summary"):
            all_sheet_rows.append(report["consolidated_summary"])

        for r_idx, s_row in enumerate(all_sheet_rows, start=2):
            vals = [
                s_row["sheet_name"],
                s_row["total"],
                s_row["old_entities_count"],
                s_row["new_entities_count"],
                s_row["changed"],
                s_row["unchanged"],
                s_row["error"],
            ]
            is_consolidated = s_row["sheet_name"] == "المجمع"
            for c_idx, val in enumerate(vals, start=1):
                cell = ws_sheets.cell(row=r_idx, column=c_idx, value=val)
                cell.font = bold_font if is_consolidated else body_font
                if is_consolidated:
                    cell.fill = summary_fill
                cell.alignment = Alignment(horizontal="right" if c_idx == 1 else "center", vertical="center")
                cell.border = border

        ent_headers = [
            "اسم الشيت",
            "الجهة",
            "العدد الكلي",
            "تم تغيير الجهة",
            "لم تتغير الجهة",
            "أخطاء",
            "نوع / سبب الخطأ",
        ]
        for col_idx, text in enumerate(ent_headers, start=1):
            c = ws_entities.cell(row=1, column=col_idx, value=text)
            c.font = header_font
            c.fill = header_fill
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border = border

        e_row_num = 2
        for s_row in all_sheet_rows:
            for e_item in s_row.get("by_entity", []):
                vals = [
                    e_item["sheet_name"],
                    e_item["entity_name"],
                    e_item["total"],
                    e_item["changed"],
                    e_item["unchanged"],
                    e_item["error"],
                    e_item["error_type"],
                ]
                for c_idx, val in enumerate(vals, start=1):
                    cell = ws_entities.cell(row=e_row_num, column=c_idx, value=val)
                    cell.font = body_font
                    cell.alignment = Alignment(
                        horizontal="right" if c_idx in (1, 2, 7) else "center",
                        vertical="center",
                        wrap_text=(c_idx == 7),
                    )
                    cell.border = border
                e_row_num += 1

        for ws in (ws_sheets, ws_entities):
            for col_idx in range(1, 8):
                ws.column_dimensions[get_column_letter(col_idx)].width = 28 if col_idx in (1, 2, 7) else 18

        wb.save(str(out_file))
        return str(out_file)