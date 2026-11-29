from pathlib import Path
from typing import Any, Dict, Optional

from core.data_processor import DataProcessor
from core.db_manager import DatabaseManager
from core.excel_writer import ExcelWriter
from core.summary_builder import SummaryBuilder


class WorkbookProcessor:
    """واجهة تنسيق متوافقة تربط معالجة البيانات وتجميع الجداول وتصدير الإكسيل."""

    def __init__(
        self,
        db_manager: DatabaseManager,
        data_processor: Optional[DataProcessor] = None,
        summary_builder: Optional[SummaryBuilder] = None,
        excel_writer: Optional[ExcelWriter] = None,
    ):
        self.db = db_manager
        self.data_processor = data_processor or DataProcessor(self.db)
        self.summary_builder = summary_builder or SummaryBuilder()
        self.excel_writer = excel_writer or ExcelWriter(self.summary_builder)

    def process_workbook(
        self,
        input_path: str,
        output_path: str,
    ) -> Dict[str, Any]:
        """تنفيذ المعالجة الكاملة وإنتاج ملف الإخراج وإرجاع بيانات التقرير."""
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)

        prepared = self.data_processor.prepare_workbook_data(input_path=input_path)

        self.excel_writer.write_workbook(
            out_path=out_file,
            sheet_names=prepared["sheet_names"],
            processed_sheets=prepared["processed_sheets"],
            sheet_colors_map=prepared["sheet_colors_map"],
            global_colors=prepared["global_colors"],
            consolidated_records=prepared["consolidated_records"],
            sheet_old_rank_map=prepared["sheet_old_rank_map"],
            sheet_new_rank_map=prepared["sheet_new_rank_map"],
            sheet_prof_cols_map=prepared["sheet_prof_cols_map"],
        )

        return {
            "input_path": prepared["input_path"],
            "output_path": str(out_file),
            "output_folder": str(out_file.parent),
            "sheet_names": prepared["sheet_names"],
            "processed_sheets": prepared["processed_sheets"],
            "consolidated_records": prepared["consolidated_records"],
            "sheet_colors_map": prepared["sheet_colors_map"],
            "sheet_old_rank_map": prepared["sheet_old_rank_map"],
            "sheet_new_rank_map": prepared["sheet_new_rank_map"],
        }