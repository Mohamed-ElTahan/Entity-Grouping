import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List

from core.reporter import ReportGenerator


class ReportWindow(tk.Toplevel):
    """شاشة عرض التقرير التفصيلي بالعربية بعد انتهاء المعالجة."""

    def __init__(self, parent: tk.Misc, report_data: Dict[str, Any]):
        super().__init__(parent)
        self.report_data = report_data
        self.reporter = ReportGenerator()

        self.title("التقرير التفصيلي للمعالجة")
        self.geometry("1120x680")
        self.minsize(950, 580)
        self.configure(bg="#F4F6F9")

        self._all_sheet_summaries: List[Dict[str, Any]] = list(report_data.get("sheets_summary", []))
        if report_data.get("consolidated_summary"):
            self._all_sheet_summaries.append(report_data["consolidated_summary"])

        self._build_ui()
        self._populate_sheets_table()
        self._populate_entities_table()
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
        style.configure("TButton", font=("Tahoma", 10), padding=5)
        style.configure("Treeview", font=("Tahoma", 10), rowheight=25)
        style.configure("Treeview.Heading", font=("Tahoma", 10, "bold"))

        top_bar = tk.Frame(self, bg="#F4F6F9")
        top_bar.pack(fill="x", padx=12, pady=(10, 4))

        out_path = self.report_data.get("output_path", "")
        tk.Label(
            top_bar,
            text=f"ملف الإخراج: {out_path}",
            font=("Tahoma", 10, "bold"),
            bg="#F4F6F9",
            fg="#1F4E78",
        ).pack(side="right")

        ttk.Button(top_bar, text="حفظ تقرير المراجعة (.xlsx)", command=self._save_audit_report).pack(side="left")

        # القسم الأول: ملخص مستوى كل شيت + المجمع
        sheets_frame = ttk.LabelFrame(self, text="ملخص على مستوى كل شيت (شامل المجمع)", padding=8)
        sheets_frame.pack(fill="both", expand=True, padx=12, pady=6)

        s_cols = ("sheet", "total", "old_ents", "new_ents", "changed", "unchanged", "error")
        self.sheets_tree = ttk.Treeview(sheets_frame, columns=s_cols, show="headings", height=8)
        self.sheets_tree.heading("sheet", text="اسم الشيت")
        self.sheets_tree.heading("total", text="إجمالي الأفراد")
        self.sheets_tree.heading("old_ents", text="الجهات القديمة")
        self.sheets_tree.heading("new_ents", text="الجهات الجديدة")
        self.sheets_tree.heading("changed", text="تم تغيير الجهة")
        self.sheets_tree.heading("unchanged", text="لم تتغير الجهة")
        self.sheets_tree.heading("error", text="أخطاء")

        self.sheets_tree.column("sheet", width=220, anchor="e")
        for col in ("total", "old_ents", "new_ents", "changed", "unchanged", "error"):
            self.sheets_tree.column(col, width=130, anchor="center")

        self.sheets_tree.pack(fill="both", expand=True)
        self.sheets_tree.bind("<<TreeviewSelect>>", lambda _e: self._populate_entities_table())

        # القسم الثاني: تفاصيل مستوى كل جهة داخل الشيت المحدد
        entities_frame = ttk.LabelFrame(self, text="تفاصيل كل جهة داخل الشيت المحدد", padding=8)
        entities_frame.pack(fill="both", expand=True, padx=12, pady=(4, 12))

        e_cols = ("entity", "total", "changed", "unchanged", "error", "error_type")
        self.entities_tree = ttk.Treeview(entities_frame, columns=e_cols, show="headings", height=9)
        self.entities_tree.heading("entity", text="الجهة")
        self.entities_tree.heading("total", text="العدد الكلي")
        self.entities_tree.heading("changed", text="تم تغيير الجهة")
        self.entities_tree.heading("unchanged", text="لم تتغير الجهة")
        self.entities_tree.heading("error", text="أخطاء")
        self.entities_tree.heading("error_type", text="نوع / سبب الخطأ")

        self.entities_tree.column("entity", width=240, anchor="e")
        for col in ("total", "changed", "unchanged", "error"):
            self.entities_tree.column(col, width=120, anchor="center")
        self.entities_tree.column("error_type", width=340, anchor="e")

        self.entities_tree.pack(fill="both", expand=True)

    def _populate_sheets_table(self) -> None:
        for item in self.sheets_tree.get_children():
            self.sheets_tree.delete(item)

        for idx, s in enumerate(self._all_sheet_summaries):
            iid = str(idx)
            self.sheets_tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    s["sheet_name"],
                    s["total"],
                    s["old_entities_count"],
                    s["new_entities_count"],
                    s["changed"],
                    s["unchanged"],
                    s["error"],
                ),
            )

        children = self.sheets_tree.get_children()
        if children:
            self.sheets_tree.selection_set(children[0])

    def _populate_entities_table(self) -> None:
        for item in self.entities_tree.get_children():
            self.entities_tree.delete(item)

        sel = self.sheets_tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        if idx < 0 or idx >= len(self._all_sheet_summaries):
            return

        by_entity = self._all_sheet_summaries[idx].get("by_entity", [])
        for e_idx, item_data in enumerate(by_entity):
            self.entities_tree.insert(
                "",
                "end",
                iid=str(e_idx),
                values=(
                    item_data["entity_name"],
                    item_data["total"],
                    item_data["changed"],
                    item_data["unchanged"],
                    item_data["error"],
                    item_data["error_type"],
                ),
            )

    def _save_audit_report(self) -> None:
        default_name = "تقرير_المراجعة.xlsx"
        file_path = filedialog.asksaveasfilename(
            parent=self,
            title="حفظ تقرير المراجعة التفصيلي",
            initialfile=default_name,
            defaultextension=".xlsx",
            filetypes=[("ملفات إكسيل", "*.xlsx")],
        )
        if not file_path:
            return
        try:
            saved = self.reporter.export_audit_excel(self.report_data, file_path)
            messagebox.showinfo("تم الحفظ", f"تم حفظ التقرير التفصيلي بنجاح في:\n{saved}", parent=self)
        except Exception as exc:
            messagebox.showerror("خطأ في الحفظ", f"تعذر حفظ تقرير المراجعة:\n{exc}", parent=self)