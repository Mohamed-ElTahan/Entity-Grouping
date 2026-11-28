import tkinter as tk
from tkinter import colorchooser, messagebox, ttk
from typing import List, Optional

from core.db_manager import DatabaseManager
from core.normalizer import clean_text


class RulesWindow(tk.Toplevel):
    """واجهة تفاعلية لإدارة وتعديل القواعد والترتيب والألوان وتسجيلها فوريًا في SQLite."""

    def __init__(
        self,
        parent: tk.Misc,
        db_manager: DatabaseManager,
        detected_sheets: Optional[List[str]] = None,
    ):
        super().__init__(parent)
        self.db = db_manager
        self.detected_sheets = [clean_text(s) for s in (detected_sheets or []) if clean_text(s)]

        self.title("إدارة وتعديل القواعد والألوان والترتيب")
        self.geometry("1120x700")
        self.minsize(980, 620)
        self.configure(bg="#F4F6F9")

        self.selected_rule_id: Optional[int] = None
        self.current_color_hex: str = "#D9E1F2"

        self._build_ui()
        self._load_sheets_list()

    def _build_ui(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TLabel", font=("Tahoma", 10), background="#F4F6F9")
        style.configure("TButton", font=("Tahoma", 10), padding=5)
        style.configure("Treeview", font=("Tahoma", 10), rowheight=26)
        style.configure("Treeview.Heading", font=("Tahoma", 10, "bold"))

        # شريط اختيار الشيت وإعدادات الأعمدة
        top_frame = ttk.LabelFrame(self, text="اختيار الشيت وإعدادات الأعمدة (حفظ فوري)", padding=10)
        top_frame.pack(fill="x", padx=12, pady=(10, 6))

        tk.Label(top_frame, text="اسم الشيت:", font=("Tahoma", 10, "bold"), bg="#F4F6F9").grid(
            row=0, column=0, padx=5, pady=4, sticky="e"
        )
        self.sheet_var = tk.StringVar()
        self.sheet_combo = ttk.Combobox(top_frame, textvariable=self.sheet_var, width=26, font=("Tahoma", 10))
        self.sheet_combo.grid(row=0, column=1, padx=5, pady=4)
        self.sheet_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_sheet_changed())

        ttk.Button(top_frame, text="تحديد / إضافة شيت", command=self._on_add_or_select_sheet).grid(
            row=0, column=2, padx=5, pady=4
        )

        tk.Label(top_frame, text="عمود الاسم:", bg="#F4F6F9").grid(row=0, column=3, padx=(15, 3), pady=4, sticky="e")
        self.name_col_var = tk.StringVar(value="الاسم")
        ttk.Entry(top_frame, textvariable=self.name_col_var, width=14).grid(row=0, column=4, padx=3, pady=4)

        tk.Label(top_frame, text="عمود الرقم القومي:", bg="#F4F6F9").grid(row=0, column=5, padx=(10, 3), pady=4, sticky="e")
        self.nid_col_var = tk.StringVar(value="الرقم القومي")
        ttk.Entry(top_frame, textvariable=self.nid_col_var, width=15).grid(row=0, column=6, padx=3, pady=4)

        tk.Label(top_frame, text="عمود الجهة:", bg="#F4F6F9").grid(row=1, column=3, padx=(15, 3), pady=4, sticky="e")
        self.entity_col_var = tk.StringVar(value="الجهة")
        ttk.Entry(top_frame, textvariable=self.entity_col_var, width=14).grid(row=1, column=4, padx=3, pady=4)

        tk.Label(top_frame, text="عمود المهنة:", bg="#F4F6F9").grid(row=1, column=5, padx=(10, 3), pady=4, sticky="e")
        self.prof_col_var = tk.StringVar(value="المهنة")
        ttk.Entry(top_frame, textvariable=self.prof_col_var, width=15).grid(row=1, column=6, padx=3, pady=4)

        ttk.Button(top_frame, text="حفظ إعدادات الأعمدة", command=self._save_sheet_columns).grid(
            row=1, column=1, padx=5, pady=4, sticky="w"
        )

        # المنتصف: جدول القواعد المرتبة + أزرار التحكم بالترتيب
        mid_frame = ttk.LabelFrame(self, text="قواعد الشيت المرتبة حسب الأولوية", padding=10)
        mid_frame.pack(fill="both", expand=True, padx=12, pady=6)

        table_container = tk.Frame(mid_frame, bg="#F4F6F9")
        table_container.pack(side="right", fill="both", expand=True)

        columns = ("priority", "rule_type", "entity", "profession", "target_entity", "color")
        self.tree = ttk.Treeview(table_container, columns=columns, show="headings", selectmode="browse")
        self.tree.heading("priority", text="الترتيب")
        self.tree.heading("rule_type", text="نوع القاعدة")
        self.tree.heading("entity", text="الجهة")
        self.tree.heading("profession", text="المهنة")
        self.tree.heading("target_entity", text="الجهة المستهدفة")
        self.tree.heading("color", text="اللون")

        self.tree.column("priority", width=75, anchor="center")
        self.tree.column("rule_type", width=140, anchor="center")
        self.tree.column("entity", width=220, anchor="e")
        self.tree.column("profession", width=180, anchor="e")
        self.tree.column("target_entity", width=220, anchor="e")
        self.tree.column("color", width=110, anchor="center")

        scrollbar = ttk.Scrollbar(table_container, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="right", fill="both", expand=True)
        scrollbar.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_rule_selected)

        order_panel = tk.Frame(mid_frame, bg="#F4F6F9")
        order_panel.pack(side="left", fill="y", padx=(0, 10))

        tk.Label(order_panel, text="ترتيب الأولوية", font=("Tahoma", 10, "bold"), bg="#F4F6F9").pack(pady=(0, 8))
        ttk.Button(order_panel, text="▲ نقل لأعلى", width=16, command=lambda: self._move_selected_rule("up")).pack(pady=4)
        ttk.Button(order_panel, text="▼ نقل لأسفل", width=16, command=lambda: self._move_selected_rule("down")).pack(pady=4)
        ttk.Button(order_panel, text="تفريغ الحقول", width=16, command=self._clear_form).pack(pady=(20, 4))
        ttk.Button(order_panel, text="حذف القاعدة", width=16, command=self._delete_selected_rule).pack(pady=4)

        # الأسفل: نموذج إضافة/تعديل قاعدة + اختيار لون الجهة المستهدفة
        form_frame = ttk.LabelFrame(self, text="إضافة / تعديل قاعدة ولون الجهة المستهدفة (تسجيل فوري)", padding=10)
        form_frame.pack(fill="x", padx=12, pady=(6, 12))

        tk.Label(form_frame, text="نوع القاعدة:", bg="#F4F6F9").grid(row=0, column=0, padx=5, pady=5, sticky="e")
        self.rule_type_var = tk.StringVar(value="جهة فقط")
        self.rule_type_combo = ttk.Combobox(
            form_frame,
            textvariable=self.rule_type_var,
            values=["جهة فقط", "جهة + مهنة"],
            state="readonly",
            width=16,
            font=("Tahoma", 10),
        )
        self.rule_type_combo.grid(row=0, column=1, padx=5, pady=5)
        self.rule_type_combo.bind("<<ComboboxSelected>>", lambda _e: self._toggle_profession_field())

        tk.Label(form_frame, text="الجهة الأصلية:", bg="#F4F6F9").grid(row=0, column=2, padx=5, pady=5, sticky="e")
        self.entity_var = tk.StringVar()
        ttk.Entry(form_frame, textvariable=self.entity_var, width=24).grid(row=0, column=3, padx=5, pady=5)

        tk.Label(form_frame, text="المهنة:", bg="#F4F6F9").grid(row=0, column=4, padx=5, pady=5, sticky="e")
        self.profession_var = tk.StringVar()
        self.profession_entry = ttk.Entry(form_frame, textvariable=self.profession_var, width=22)
        self.profession_entry.grid(row=0, column=5, padx=5, pady=5)

        tk.Label(form_frame, text="الجهة المستهدفة:", bg="#F4F6F9").grid(row=1, column=0, padx=5, pady=5, sticky="e")
        self.target_var = tk.StringVar()
        ttk.Entry(form_frame, textvariable=self.target_var, width=24).grid(row=1, column=1, columnspan=2, padx=5, pady=5, sticky="ew")

        tk.Label(form_frame, text="لون الجهة:", bg="#F4F6F9").grid(row=1, column=3, padx=5, pady=5, sticky="e")
        color_box = tk.Frame(form_frame, bg="#F4F6F9")
        color_box.grid(row=1, column=4, padx=5, pady=5, sticky="w")

        self.color_preview = tk.Label(
            color_box,
            text=self.current_color_hex,
            bg=self.current_color_hex,
            width=10,
            relief="solid",
            borderwidth=1,
            font=("Tahoma", 9, "bold"),
        )
        self.color_preview.pack(side="right", padx=(0, 6))
        ttk.Button(color_box, text="اختيار لون", command=self._pick_color).pack(side="right")

        btn_actions = tk.Frame(form_frame, bg="#F4F6F9")
        btn_actions.grid(row=1, column=5, padx=5, pady=5, sticky="e")
        ttk.Button(btn_actions, text="إضافة قاعدة جديدة", command=self._add_rule).pack(side="right", padx=4)
        ttk.Button(btn_actions, text="حفظ التعديل", command=self._update_rule).pack(side="right", padx=4)

        self._toggle_profession_field()

    def _toggle_profession_field(self) -> None:
        if self.rule_type_var.get() == "جهة + مهنة":
            self.profession_entry.configure(state="normal")
        else:
            self.profession_var.set("")
            self.profession_entry.configure(state="disabled")

    def _load_sheets_list(self) -> None:
        db_sheets = self.db.get_all_sheet_names()
        merged: List[str] = []
        for s in self.detected_sheets + db_sheets:
            if s and s not in merged:
                merged.append(s)
        if not merged:
            merged = ["شيت_1"]
            self.db.ensure_sheet_exists("شيت_1")

        self.sheet_combo["values"] = merged
        if not self.sheet_var.get() or self.sheet_var.get() not in merged:
            self.sheet_var.set(merged[0])
        self._on_sheet_changed()

    def _on_add_or_select_sheet(self) -> None:
        sheet_name = clean_text(self.sheet_var.get())
        if not sheet_name:
            messagebox.showwarning("تنبيه", "من فضلك اكتب أو اختر اسم الشيت أولًا.", parent=self)
            return
        self.db.ensure_sheet_exists(sheet_name)
        self._load_sheets_list()
        self.sheet_var.set(sheet_name)
        self._on_sheet_changed()

    def _on_sheet_changed(self) -> None:
        sheet_name = clean_text(self.sheet_var.get())
        if not sheet_name:
            return
        settings = self.db.get_sheet_settings(sheet_name)
        self.name_col_var.set(settings.get("name_col", "الاسم"))
        self.nid_col_var.set(settings.get("national_id_col", "الرقم القومي"))
        self.entity_col_var.set(settings.get("entity_col", "الجهة"))
        self.prof_col_var.set(settings.get("profession_col", "المهنة"))
        self._refresh_rules_table()
        self._clear_form()

    def _save_sheet_columns(self) -> None:
        sheet_name = clean_text(self.sheet_var.get())
        if not sheet_name:
            return
        current_settings = self.db.get_sheet_settings(sheet_name)
        self.db.update_sheet_settings(
            sheet_name=sheet_name,
            name_col=self.name_col_var.get(),
            national_id_col=self.nid_col_var.get(),
            entity_col=self.entity_col_var.get(),
            profession_col=self.prof_col_var.get(),
            fallback_mode=current_settings.get("fallback_mode", "error"),
            fallback_note=current_settings.get("fallback_note", "لم تنطبق أي قاعدة على هذا السجل"),
        )
        messagebox.showinfo("تم الحفظ", "تم حفظ إعدادات الأعمدة للشيت فورًا.", parent=self)

    def _refresh_rules_table(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

        sheet_name = clean_text(self.sheet_var.get())
        if not sheet_name:
            return

        rules = self.db.get_rules(sheet_name)
        colors = self.db.get_entity_colors(sheet_name)

        for r in rules:
            r_type_ar = "جهة + مهنة" if r["rule_type"] == "entity_profession" else "جهة فقط"
            c_hex = colors.get(r["target_entity"], "#D9E1F2")
            self.tree.insert(
                "",
                "end",
                iid=str(r["id"]),
                values=(
                    r["priority"],
                    r_type_ar,
                    r["entity"],
                    r["profession"] or "-",
                    r["target_entity"],
                    c_hex,
                ),
            )

    def _on_rule_selected(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        rule_id = int(sel[0])
        sheet_name = clean_text(self.sheet_var.get())
        rules = self.db.get_rules(sheet_name)
        colors = self.db.get_entity_colors(sheet_name)

        for r in rules:
            if int(r["id"]) == rule_id:
                self.selected_rule_id = rule_id
                self.rule_type_var.set("جهة + مهنة" if r["rule_type"] == "entity_profession" else "جهة فقط")
                self._toggle_profession_field()
                self.entity_var.set(r["entity"])
                self.profession_var.set(r["profession"] or "")
                self.target_var.set(r["target_entity"])
                picked = colors.get(r["target_entity"], "#D9E1F2")
                self._set_color_preview(picked)
                break

    def _set_color_preview(self, hex_color: str) -> None:
        c = clean_text(hex_color).upper()
        if not c.startswith("#"):
            c = f"#{c}"
        self.current_color_hex = c
        try:
            self.color_preview.configure(text=c, bg=c)
        except tk.TclError:
            self.current_color_hex = "#D9E1F2"
            self.color_preview.configure(text="#D9E1F2", bg="#D9E1F2")

    def _pick_color(self) -> None:
        chosen = colorchooser.askcolor(color=self.current_color_hex, title="اختيار لون الجهة المستهدفة", parent=self)
        if chosen and chosen[1]:
            self._set_color_preview(chosen[1])
            target = clean_text(self.target_var.get())
            sheet_name = clean_text(self.sheet_var.get())
            if sheet_name and target:
                self.db.set_entity_color(sheet_name, target, self.current_color_hex)
                self._refresh_rules_table()

    def _clear_form(self) -> None:
        self.selected_rule_id = None
        self.rule_type_var.set("جهة فقط")
        self._toggle_profession_field()
        self.entity_var.set("")
        self.profession_var.set("")
        self.target_var.set("")
        self._set_color_preview("#D9E1F2")
        self.tree.selection_remove(self.tree.selection())

    def _add_rule(self) -> None:
        sheet_name = clean_text(self.sheet_var.get())
        entity = clean_text(self.entity_var.get())
        target = clean_text(self.target_var.get())
        r_type = "entity_profession" if self.rule_type_var.get() == "جهة + مهنة" else "entity_only"
        profession = clean_text(self.profession_var.get()) if r_type == "entity_profession" else ""

        if not sheet_name or not entity or not target:
            messagebox.showwarning("بيانات ناقصة", "من فضلك أدخل اسم الشيت والجهة الأصلية والجهة المستهدفة.", parent=self)
            return
        if r_type == "entity_profession" and not profession:
            messagebox.showwarning("بيانات ناقصة", "من فضلك أدخل المهنة عند اختيار قاعدة (جهة + مهنة).", parent=self)
            return

        new_id = self.db.add_rule(
            sheet_name=sheet_name,
            rule_type=r_type,
            entity=entity,
            profession=profession,
            target_entity=target,
            color_hex=self.current_color_hex,
        )
        self._refresh_rules_table()
        if str(new_id) in self.tree.get_children():
            self.tree.selection_set(str(new_id))
            self.tree.see(str(new_id))

    def _update_rule(self) -> None:
        if self.selected_rule_id is None:
            messagebox.showwarning("تنبيه", "اختر قاعدة من الجدول أولًا لتعديلها.", parent=self)
            return

        entity = clean_text(self.entity_var.get())
        target = clean_text(self.target_var.get())
        r_type = "entity_profession" if self.rule_type_var.get() == "جهة + مهنة" else "entity_only"
        profession = clean_text(self.profession_var.get()) if r_type == "entity_profession" else ""

        if not entity or not target:
            messagebox.showwarning("بيانات ناقصة", "من فضلك أدخل الجهة الأصلية والجهة المستهدفة.", parent=self)
            return
        if r_type == "entity_profession" and not profession:
            messagebox.showwarning("بيانات ناقصة", "من فضلك أدخل المهنة عند اختيار قاعدة (جهة + مهنة).", parent=self)
            return

        self.db.update_rule(
            rule_id=self.selected_rule_id,
            rule_type=r_type,
            entity=entity,
            profession=profession,
            target_entity=target,
            color_hex=self.current_color_hex,
        )
        saved_id = self.selected_rule_id
        self._refresh_rules_table()
        if str(saved_id) in self.tree.get_children():
            self.tree.selection_set(str(saved_id))

    def _delete_selected_rule(self) -> None:
        if self.selected_rule_id is None:
            messagebox.showwarning("تنبيه", "اختر قاعدة من الجدول لحذفها.", parent=self)
            return
        confirm = messagebox.askyesno("تأكيد الحذف", "هل أنت متأكد من حذف هذه القاعدة؟", parent=self)
        if not confirm:
            return
        self.db.delete_rule(self.selected_rule_id)
        self._clear_form()
        self._refresh_rules_table()

    def _move_selected_rule(self, direction: str) -> None:
        if self.selected_rule_id is None:
            messagebox.showwarning("تنبيه", "اختر قاعدة من الجدول لتحريكها.", parent=self)
            return
        rule_id = self.selected_rule_id
        self.db.move_rule(rule_id, direction)
        self._refresh_rules_table()
        if str(rule_id) in self.tree.get_children():
            self.tree.selection_set(str(rule_id))
            self.tree.see(str(rule_id))