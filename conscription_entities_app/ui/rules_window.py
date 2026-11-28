import tkinter as tk
from tkinter import colorchooser, messagebox, ttk
from typing import Dict, List, Optional

from core.db_manager import DatabaseManager
from core.normalizer import clean_text, normalize_arabic

DEFAULT_OPERATION_CHOICES = ["سواق", "مكتب", "بوفية"]


def _maximize_window(win: tk.Misc) -> None:
    """فتح النافذة بكامل الشاشة على ويندوز مع بديل آمن."""
    try:
        win.state("zoomed")
    except tk.TclError:
        try:
            w = win.winfo_screenwidth()
            h = win.winfo_screenheight()
            win.geometry(f"{w}x{h}+0+0")
        except tk.TclError:
            pass


def _contrasting_text_color(hex_color: str) -> str:
    """اختيار لون نص (أسود أو أبيض) واضح فوق لون الخلفية."""
    c = clean_text(hex_color).lstrip("#")
    if len(c) != 6:
        return "#000000"
    try:
        r = int(c[0:2], 16)
        g = int(c[2:4], 16)
        b = int(c[4:6], 16)
        luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
        return "#000000" if luminance > 0.55 else "#FFFFFF"
    except ValueError:
        return "#000000"


class RulesWindow(tk.Toplevel):
    """واجهة تفاعلية عربية (RTL) لإدارة وتعديل القواعد والترتيب والألوان وتسجيلها فوريًا في SQLite."""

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
        self.geometry("1320x780")
        self.minsize(1060, 660)
        self.configure(bg="#F4F6F9")

        self.selected_rule_id: Optional[int] = None
        self.current_color_hex: str = "#D9E1F2"
        self._color_tags_registered: set[str] = set()

        self._build_ui()
        _maximize_window(self)
        self._load_sheets_list()

    def _build_ui(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TLabel", font=("Tahoma", 10), background="#F4F6F9")
        style.configure("TButton", font=("Tahoma", 10), padding=6)
        style.configure("Treeview", font=("Tahoma", 10), rowheight=30)
        style.configure("Treeview.Heading", font=("Tahoma", 10, "bold"))

        # ستايل بارز ومميز لزر حفظ إعدادات الأعمدة المهم
        style.configure(
            "SaveImportant.TButton",
            font=("Tahoma", 10, "bold"),
            padding=(12, 7),
            background="#1F4E78",
            foreground="#FFFFFF",
        )
        style.map(
            "SaveImportant.TButton",
            background=[("active", "#163856"), ("pressed", "#102940")],
            foreground=[("active", "#FFFFFF"), ("pressed", "#FFFFFF")],
        )

        # 1) جزء اختيار الشيت وإعدادات الأعمدة
        top_frame = ttk.LabelFrame(self, text="اختيار الشيت وإعدادات الأعمدة (حفظ فوري)", padding=12)
        top_frame.pack(fill="x", padx=12, pady=(10, 6))

        # الصف الأول: اختيار الشيت في اليمين + زر حفظ إعدادات الأعمدة المهم في أقصى اليسار
        row1 = tk.Frame(top_frame, bg="#F4F6F9")
        row1.pack(fill="x", pady=(0, 10))

        sheet_group = tk.Frame(row1, bg="#F4F6F9")
        sheet_group.pack(side="right")

        tk.Label(sheet_group, text="اسم الشيت", font=("Tahoma", 10, "bold"), bg="#F4F6F9").pack(
            side="right", padx=(0, 6)
        )
        self.sheet_var = tk.StringVar()
        self.sheet_combo = ttk.Combobox(
            sheet_group, textvariable=self.sheet_var, width=24, font=("Tahoma", 10), justify="center"
        )
        self.sheet_combo.pack(side="right", padx=(0, 10))
        self.sheet_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_sheet_changed())

        ttk.Button(sheet_group, text="تحديد / إضافة شيت", command=self._on_add_or_select_sheet).pack(side="right")

        # زر حفظ الإعدادات في أقصى اليسار مع إبراز واضح
        ttk.Button(
            row1,
            text="💾 حفظ إعدادات الأعمدة والعودة للرئيسية",
            style="SaveImportant.TButton",
            command=self._save_sheet_columns_and_return,
        ).pack(side="left", padx=(10, 0))

        # الصف الثاني: كل حقل ملاصق لتسميته مع مسافات متساوية بين المجموعات
        row2 = tk.Frame(top_frame, bg="#F4F6F9")
        row2.pack(fill="x")

        cols_spec = [
            ("عمود الاسم", "name_col_var", "الاسم", 14),
            ("عمود الرقم القومي", "nid_col_var", "الرقم القومي", 16),
            ("عمود الجهة", "entity_col_var", "الجهة", 14),
            ("عمود التشغيل", "prof_col_var", "التشغيل", 14),
        ]

        for idx, (label_text, attr_name, default_val, width) in enumerate(cols_spec):
            grp = tk.Frame(row2, bg="#F4F6F9")
            grp.pack(side="right", padx=(0, 28 if idx < len(cols_spec) - 1 else 0))

            tk.Label(grp, text=label_text, font=("Tahoma", 10, "bold"), bg="#F4F6F9").pack(
                side="right", padx=(0, 6)
            )
            var = tk.StringVar(value=default_val)
            setattr(self, attr_name, var)
            ttk.Entry(grp, textvariable=var, width=width, justify="center").pack(side="right")

        # 2) المنتصف: بحث سريع + جدول القواعد + أزرار الترتيب (مع عدد القواعد أسفل الترتيب)
        mid_frame = ttk.LabelFrame(
            self,
            text="قواعد الشيت المرتبة حسب الأولوية (الجهة المستهدفة = الجهة الجديدة التي يتحول إليها السجل)",
            padding=10,
        )
        mid_frame.pack(fill="both", expand=True, padx=12, pady=6)

        search_bar = tk.Frame(mid_frame, bg="#F4F6F9")
        search_bar.pack(fill="x", pady=(0, 8))
        tk.Label(search_bar, text="بحث سريع في القواعد", font=("Tahoma", 9, "bold"), bg="#F4F6F9").pack(
            side="right", padx=(0, 6)
        )
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_args: self._refresh_rules_table())
        ttk.Entry(search_bar, textvariable=self.search_var, width=32, justify="center").pack(side="right", padx=6)
        ttk.Button(search_bar, text="مسح البحث", command=lambda: self.search_var.set("")).pack(side="right", padx=4)

        body_row = tk.Frame(mid_frame, bg="#F4F6F9")
        body_row.pack(fill="both", expand=True)

        # لوحة أزرار الترتيب في اليمين + عدد القواعد في الأسفل تمامًا
        order_panel = tk.Frame(body_row, bg="#F4F6F9")
        order_panel.pack(side="right", fill="y", padx=(0, 12))

        tk.Label(order_panel, text="ترتيب الأولوية", font=("Tahoma", 10, "bold"), bg="#F4F6F9").pack(pady=(0, 8))
        ttk.Button(
            order_panel,
            text="▲ نقل لأعلى (أولوية أعلى)",
            width=22,
            command=lambda: self._move_selected_rule("up"),
        ).pack(pady=4)
        ttk.Button(
            order_panel,
            text="▼ نقل لأسفل (أولوية أقل)",
            width=22,
            command=lambda: self._move_selected_rule("down"),
        ).pack(pady=4)
        ttk.Button(order_panel, text="↺ تفريغ الحقول", width=22, command=self._clear_form).pack(pady=(20, 4))
        ttk.Button(order_panel, text="🗑 حذف القاعدة المحددة", width=22, command=self._delete_selected_rule).pack(
            pady=4
        )

        # وضع عدد القواعد في أسفل لوحة ترتيب الأولوية
        tk.Frame(order_panel, bg="#F4F6F9").pack(expand=True, fill="y")
        self.rules_count_var = tk.StringVar(value="عدد القواعد: 0")
        tk.Label(
            order_panel,
            textvariable=self.rules_count_var,
            font=("Tahoma", 10, "bold"),
            fg="#1F4E78",
            bg="#E9EEF5",
            relief="groove",
            borderwidth=1,
            padx=10,
            pady=6,
        ).pack(side="bottom", fill="x", pady=(10, 0))

        # جدول القواعد: الترتيب أول عمود على اليمين
        table_container = tk.Frame(body_row, bg="#F4F6F9")
        table_container.pack(side="left", fill="both", expand=True)

        columns = ("target_entity", "profession", "entity", "rule_type", "priority")
        self.tree = ttk.Treeview(table_container, columns=columns, show="headings", selectmode="browse")

        self.tree.heading("priority", text="الترتيب", anchor="center")
        self.tree.heading("rule_type", text="نوع القاعدة", anchor="center")
        self.tree.heading("entity", text="الجهة الأصلية", anchor="center")
        self.tree.heading("profession", text="التشغيل", anchor="center")
        self.tree.heading("target_entity", text="الجهة المستهدفة (الجديدة)", anchor="center")

        self.tree.column("priority", width=90, anchor="center")
        self.tree.column("rule_type", width=140, anchor="center")
        self.tree.column("entity", width=260, anchor="center")
        self.tree.column("profession", width=190, anchor="center")
        self.tree.column("target_entity", width=310, anchor="center")

        scrollbar = ttk.Scrollbar(table_container, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="right", fill="both", expand=True)
        scrollbar.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_rule_selected)

        # 3) الأسفل: جزء إضافة / تعديل قاعدة ولون الجهة الجديدة (تنسيق متوازن ومسافات واضحة)
        form_frame = ttk.LabelFrame(
            self,
            text="إضافة / تعديل قاعدة ولون الجهة المستهدفة / الجديدة (تسجيل فوري)",
            padding=12,
        )
        form_frame.pack(fill="x", padx=12, pady=(6, 12))

        form_row1 = tk.Frame(form_frame, bg="#F4F6F9")
        form_row1.pack(fill="x", pady=(0, 10))

        # مجموعة 1: نوع القاعدة
        g_type = tk.Frame(form_row1, bg="#F4F6F9")
        g_type.pack(side="right", padx=(0, 28))
        tk.Label(g_type, text="نوع القاعدة", font=("Tahoma", 10, "bold"), bg="#F4F6F9").pack(
            side="right", padx=(0, 6)
        )
        self.rule_type_var = tk.StringVar(value="جهة فقط")
        self.rule_type_combo = ttk.Combobox(
            g_type,
            textvariable=self.rule_type_var,
            values=["جهة فقط", "جهة + تشغيل"],
            state="readonly",
            width=16,
            font=("Tahoma", 10),
            justify="center",
        )
        self.rule_type_combo.pack(side="right")
        self.rule_type_combo.bind("<<ComboboxSelected>>", lambda _e: self._toggle_profession_field())

        # مجموعة 2: الجهة الأصلية
        g_entity = tk.Frame(form_row1, bg="#F4F6F9")
        g_entity.pack(side="right", padx=(0, 28))
        tk.Label(g_entity, text="الجهة الأصلية", font=("Tahoma", 10, "bold"), bg="#F4F6F9").pack(
            side="right", padx=(0, 6)
        )
        self.entity_var = tk.StringVar()
        ttk.Entry(g_entity, textvariable=self.entity_var, width=28, justify="center").pack(side="right")

        # مجموعة 3: التشغيل (اختيارات جاهزة + إمكانية الكتابة)
        g_prof = tk.Frame(form_row1, bg="#F4F6F9")
        g_prof.pack(side="right")
        tk.Label(g_prof, text="التشغيل", font=("Tahoma", 10, "bold"), bg="#F4F6F9").pack(
            side="right", padx=(0, 6)
        )
        self.profession_var = tk.StringVar()
        self.profession_combo = ttk.Combobox(
            g_prof,
            textvariable=self.profession_var,
            values=DEFAULT_OPERATION_CHOICES,
            state="normal",
            width=22,
            font=("Tahoma", 10),
            justify="center",
        )
        self.profession_combo.pack(side="right")

        form_row2 = tk.Frame(form_frame, bg="#F4F6F9")
        form_row2.pack(fill="x")

        # مجموعة 4: الجهة المستهدفة (الجديدة)
        g_target = tk.Frame(form_row2, bg="#F4F6F9")
        g_target.pack(side="right", padx=(0, 28))
        tk.Label(g_target, text="الجهة المستهدفة (الجديدة)", font=("Tahoma", 10, "bold"), bg="#F4F6F9").pack(
            side="right", padx=(0, 6)
        )
        self.target_var = tk.StringVar()
        ttk.Entry(g_target, textvariable=self.target_var, width=30, justify="center").pack(side="right")

        # مجموعة 5: لون الجهة الجديدة
        g_color = tk.Frame(form_row2, bg="#F4F6F9")
        g_color.pack(side="right", padx=(0, 28))
        tk.Label(g_color, text="لون الجهة الجديدة", font=("Tahoma", 10, "bold"), bg="#F4F6F9").pack(
            side="right", padx=(0, 6)
        )
        self.color_preview = tk.Label(
            g_color,
            text="        ",
            bg=self.current_color_hex,
            fg="#000000",
            width=12,
            relief="solid",
            borderwidth=1,
            font=("Tahoma", 10, "bold"),
        )
        self.color_preview.pack(side="right", padx=(0, 8))
        ttk.Button(g_color, text="🎨 اختيار لون", command=self._pick_color).pack(side="right")

        # مجموعة 6: أزرار الإضافة والتعديل في اليسار
        g_btns = tk.Frame(form_row2, bg="#F4F6F9")
        g_btns.pack(side="left")
        ttk.Button(g_btns, text="💾 حفظ تعديل القاعدة", command=self._update_rule).pack(side="left", padx=(6, 0))
        ttk.Button(g_btns, text="+ إضافة كقاعدة جديدة", command=self._add_rule).pack(side="left", padx=(6, 0))

        self._toggle_profession_field()

    def _is_operation_rule(self) -> bool:
        return self.rule_type_var.get() in ("جهة + تشغيل", "جهة + مهنة")

    def _toggle_profession_field(self) -> None:
        if self._is_operation_rule():
            self.profession_combo.configure(state="normal")
        else:
            self.profession_var.set("")
            self.profession_combo.configure(state="disabled")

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
        prof_saved = settings.get("profession_col", "التشغيل")
        self.prof_col_var.set("التشغيل" if prof_saved == "المهنة" else prof_saved)
        self._refresh_rules_table()
        self._clear_form()

    def _save_sheet_columns_and_return(self) -> None:
        sheet_name = clean_text(self.sheet_var.get())
        if not sheet_name:
            messagebox.showwarning("تنبيه", "من فضلك اختر اسم الشيت أولًا.", parent=self)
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
        messagebox.showinfo("تم الحفظ", "تم حفظ إعدادات الأعمدة والعودة للواجهة الرئيسية.", parent=self)
        self.destroy()

    def _apply_row_color_tag(self, hex_color: str) -> str:
        c = clean_text(hex_color).upper()
        if not c.startswith("#"):
            c = f"#{c}"
        tag_name = f"color_{c.lstrip('#')}"
        if tag_name not in self._color_tags_registered:
            try:
                self.tree.tag_configure(tag_name, background=c, foreground=_contrasting_text_color(c))
                self._color_tags_registered.add(tag_name)
            except tk.TclError:
                return ""
        return tag_name

    def _refresh_rules_table(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

        sheet_name = clean_text(self.sheet_var.get())
        if not sheet_name:
            return

        rules = self.db.get_rules(sheet_name)
        colors: Dict[str, str] = self.db.get_entity_colors(sheet_name)
        self.rules_count_var.set(f"عدد القواعد: {len(rules)}")

        query = normalize_arabic(self.search_var.get())

        for r in rules:
            r_type_ar = "جهة + تشغيل" if r["rule_type"] == "entity_profession" else "جهة فقط"
            c_hex = colors.get(r["target_entity"], "#D9E1F2")

            if query:
                haystack = normalize_arabic(
                    f"{r['priority']} {r_type_ar} {r['entity']} {r['profession']} {r['target_entity']}"
                )
                if query not in haystack:
                    continue

            tag_name = self._apply_row_color_tag(c_hex)
            tags = (tag_name,) if tag_name else ()

            self.tree.insert(
                "",
                "end",
                iid=str(r["id"]),
                values=(
                    r["target_entity"],
                    r["profession"] or "-",
                    r["entity"],
                    r_type_ar,
                    r["priority"],
                ),
                tags=tags,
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
                self.rule_type_var.set("جهة + تشغيل" if r["rule_type"] == "entity_profession" else "جهة فقط")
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
            self.color_preview.configure(bg=c, fg=_contrasting_text_color(c), text="        ")
        except tk.TclError:
            self.current_color_hex = "#D9E1F2"
            self.color_preview.configure(bg="#D9E1F2", fg="#000000", text="        ")

    def _pick_color(self) -> None:
        chosen = colorchooser.askcolor(color=self.current_color_hex, title="اختيار لون الجهة الجديدة", parent=self)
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
        is_op = self._is_operation_rule()
        r_type = "entity_profession" if is_op else "entity_only"
        profession = clean_text(self.profession_var.get()) if is_op else ""

        if not sheet_name or not entity or not target:
            messagebox.showwarning(
                "بيانات ناقصة",
                "من فضلك أدخل اسم الشيت والجهة الأصلية والجهة المستهدفة (الجديدة).",
                parent=self,
            )
            return
        if is_op and not profession:
            messagebox.showwarning(
                "بيانات ناقصة",
                "من فضلك اختر أو اكتب التشغيل عند اختيار قاعدة (جهة + تشغيل).",
                parent=self,
            )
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
        is_op = self._is_operation_rule()
        r_type = "entity_profession" if is_op else "entity_only"
        profession = clean_text(self.profession_var.get()) if is_op else ""

        if not entity or not target:
            messagebox.showwarning(
                "بيانات ناقصة",
                "من فضلك أدخل الجهة الأصلية والجهة المستهدفة (الجديدة).",
                parent=self,
            )
            return
        if is_op and not profession:
            messagebox.showwarning(
                "بيانات ناقصة",
                "من فضلك اختر أو اكتب التشغيل عند اختيار قاعدة (جهة + تشغيل).",
                parent=self,
            )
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