from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import List

import pandas as pd

from core.db_manager import DatabaseManager
from core.processor import WorkbookProcessor
from core.reporter import ReportGenerator
from ui.report_window import ReportWindow
from ui.rules_window import RulesWindow


class MainWindow(tk.Tk):
    """الشاشة الرئيسية لتطبيق تجميع وتصنيف جهات التجنيد."""

    def __init__(self, db_manager: DatabaseManager):
        super().__init__()
        self.db = db_manager
        self.processor = WorkbookProcessor(self.db)
        self.reporter = ReportGenerator()

        self.title("تجميعة الجهات")
        self.geometry("760x420")
        self.minsize(680, 380)
        self.configure(bg="#F4F6F9")

        self.input_path_var = tk.StringVar()
        self.output_path_var = tk.StringVar()
        self.status_var = tk.StringVar(value="جاهز — اختر ملف الإدخال ومكان الحفظ للبدء.")
        self.detected_sheets: List[str] = []

        self._build_ui()
        try:
            self.state("zoomed")
        except tk.TclError:
            try:
                self.geometry(f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}+0+0")
            except tk.TclError:
                pass

    def _build_ui(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TLabel", font=("Tahoma", 10), background="#F4F6F9")
        style.configure("TButton", font=("Tahoma", 10), padding=7)
        style.configure(
            "Primary.TButton",
            font=("Tahoma", 10, "bold"),
            padding=8,
            background="#1F4E78",
            foreground="#FFFFFF",
        )
        style.map(
            "Primary.TButton",
            background=[("active", "#163856"), ("pressed", "#102940")],
            foreground=[("active", "#FFFFFF"), ("pressed", "#FFFFFF")],
        )

        title_lbl = tk.Label(
            self,
            text="تجميع الجهات",
            font=("Tahoma", 15, "bold"),
            bg="#F4F6F9",
            fg="#1F4E78",
        )
        title_lbl.pack(pady=(20, 14))

        card = ttk.LabelFrame(self, text="إعداد ملفات الإدخال والإخراج", padding=16)
        card.pack(fill="x", padx=24, pady=8)
        card.columnconfigure(1, weight=1)

        # ملف الإدخال (من اليمين لليسار: تسمية -> خانة -> زر)
        tk.Label(card, text="ملف الإكسيل المدخل", font=("Tahoma", 10, "bold"), bg="#F4F6F9").grid(
            row=0, column=2, padx=(10, 0), pady=8, sticky="e"
        )
        ttk.Entry(card, textvariable=self.input_path_var, font=("Tahoma", 10)).grid(
            row=0, column=1, padx=8, pady=8, sticky="ew"
        )
        ttk.Button(card, text="📂 اختيار ملف الإكسيل", width=22, command=self._browse_input).grid(
            row=0, column=0, padx=(0, 4), pady=8
        )

        # ملف الإخراج (من اليمين لليسار: تسمية -> خانة -> زر)
        tk.Label(card, text="مكان حفظ ملف الإخراج", font=("Tahoma", 10, "bold"), bg="#F4F6F9").grid(
            row=1, column=2, padx=(10, 0), pady=8, sticky="e"
        )
        ttk.Entry(card, textvariable=self.output_path_var, font=("Tahoma", 10)).grid(
            row=1, column=1, padx=8, pady=8, sticky="ew"
        )
        ttk.Button(card, text="💾 اختيار مكان الحفظ", width=22, command=self._browse_output).grid(
            row=1, column=0, padx=(0, 4), pady=8
        )

        # أزرار الإجراءات الرئيسية
        actions_frame = tk.Frame(self, bg="#F4F6F9")
        actions_frame.pack(pady=18)

        ttk.Button(
            actions_frame,
            text="⚙️ إدارة وتعديل القواعد والألوان",
            command=self._open_rules_window,
        ).pack(side="right", padx=10)

        ttk.Button(
            actions_frame,
            text="▶️ بدء المعالجة وعرض التقرير",
            style="Primary.TButton",
            command=self._run_processing,
        ).pack(side="right", padx=10)

        # شريط الحالة
        status_bar = tk.Label(
            self,
            textvariable=self.status_var,
            font=("Tahoma", 9, "bold"),
            bg="#E9EEF5",
            fg="#1F4E78",
            anchor="e",
            padx=14,
            pady=8,
            relief="groove",
            borderwidth=1,
        )
        status_bar.pack(side="bottom", fill="x")

    def _browse_input(self) -> None:
        file_path = filedialog.askopenfilename(
            parent=self,
            title="اختر ملف الإكسيل المدخل",
            filetypes=[("ملفات إكسيل", "*.xlsx *.xls")],
        )
        if not file_path:
            return

        self.input_path_var.set(file_path)
        in_p = Path(file_path)

        # اقتراح اسم تلقائي لملف الإخراج في نفس المجلد إذا لم يُحدد مسبقًا
        if not self.output_path_var.get().strip():
            suggested_out = in_p.parent / f"{in_p.stem}_المجمع_والمصنف.xlsx"
            self.output_path_var.set(str(suggested_out))

        try:
            xl = pd.ExcelFile(str(in_p))
            self.detected_sheets = list(xl.sheet_names)
            for s in self.detected_sheets:
                self.db.ensure_sheet_exists(s)
            self.status_var.set(f"تم تحميل الملف بنجاح — عدد الشيتات المكتشفة: {len(self.detected_sheets)}")
        except Exception as exc:
            messagebox.showerror("خطأ في قراءة الملف", f"تعذر قراءة شيتات ملف الإكسيل:\n{exc}", parent=self)

    def _browse_output(self) -> None:
        initial_name = "النتيجة_النهائية.xlsx"
        if self.input_path_var.get().strip():
            in_p = Path(self.input_path_var.get().strip())
            initial_name = f"{in_p.stem}_المجمع_والمصنف.xlsx"

        file_path = filedialog.asksaveasfilename(
            parent=self,
            title="اختر مكان وحفظ ملف الإكسيل الخارج",
            defaultextension=".xlsx",
            initialfile=initial_name,
            filetypes=[("ملفات إكسيل", "*.xlsx")],
        )
        if file_path:
            self.output_path_var.set(file_path)
            self.status_var.set("تم تحديد مكان حفظ ملف الإخراج.")

    def _open_rules_window(self) -> None:
        win = RulesWindow(self, db_manager=self.db, detected_sheets=self.detected_sheets)
        win.grab_set()

    def _run_processing(self) -> None:
        in_path = self.input_path_var.get().strip()
        out_path = self.output_path_var.get().strip()

        if not in_path or not Path(in_path).exists():
            messagebox.showwarning("ملف الإدخال مطلوب", "من فضلك اختر ملف إكسيل صحيح للإدخال أولًا.", parent=self)
            return

        if not out_path:
            messagebox.showwarning("مكان الحفظ مطلوب", "من فضلك حدد مسار حفظ ملف الإكسيل الخارج.", parent=self)
            return

        try:
            self.status_var.set("جاري قراءة الشيتات وتطبيق القواعد وبناء شيت المجمع...")
            self.update_idletasks()

            result = self.processor.process_workbook(input_path=in_path, output_path=out_path)
            report = self.reporter.build_report(result)

            # حفظ نسخة تلقائية لتقرير المراجعة بجانب ملف الإخراج
            auto_audit_path = str(Path(out_path).parent / "تقرير_المراجعة.xlsx")
            self.reporter.export_audit_excel(report, auto_audit_path)

            self.status_var.set("تمت المعالجة وحفظ الملف وتقرير المراجعة بنجاح.")
            ReportWindow(self, report_data=report)
        except Exception as exc:
            self.status_var.set("حدث خطأ أثناء المعالجة.")
            messagebox.showerror("خطأ أثناء المعالجة", f"تعذر إتمام المعالجة:\n{exc}", parent=self)