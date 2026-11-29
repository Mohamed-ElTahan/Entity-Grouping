from typing import Any, Dict, List, Optional

from core.normalizer import clean_text, normalize_arabic


def resolve_hex_color(
    ent_name: str,
    colors_lookup: Dict[str, str],
    global_colors: Optional[Dict[str, str]] = None,
) -> Optional[str]:
    """البحث عن كود اللون (#RRGGBB) للجهة مع دعم التطبيع والرجوع الاحتياطي للألوان الموحدة."""
    if not ent_name:
        return None

    for lookup in (colors_lookup, global_colors or {}):
        raw_hex = lookup.get(ent_name) or lookup.get(normalize_arabic(ent_name))
        if raw_hex:
            clean_hex = clean_text(raw_hex).lstrip("#").upper()
            if len(clean_hex) == 6:
                try:
                    int(clean_hex, 16)
                    return clean_hex
                except ValueError:
                    continue
    return None


def _entity_priority_sort_key(ent_label: str, rank_lookup: Dict[str, int]) -> tuple:
    """مفتاح ترتيب الجهات حسب الأولوية (الأقل رقم أولوية أولًا)، ثم الجهات غير المدرجة."""
    norm_label = normalize_arabic(ent_label)
    if norm_label in rank_lookup:
        return (0, rank_lookup[norm_label], ent_label)
    return (1, 999999, ent_label)


class SummaryBuilder:
    """بناء بيانات الجداول الجانبية (الجهة القديمة + التشغيل + الجهة الجديدة) والمجاميع والألوان."""

    def build_tables_summary(
        self,
        records: List[Dict[str, Any]],
        colors_lookup: Dict[str, str],
        global_colors: Dict[str, str],
        old_rank_lookup: Dict[str, int],
        new_rank_lookup: Dict[str, int],
        prof_columns: List[str],
    ) -> Dict[str, Any]:
        """تجهيز صفوف وألوان ومجاميع الجدول الأيمن (القديمة/التشغيل) والجدول الأيسر (الجديدة)."""
        old_totals: Dict[str, int] = {}
        old_prof_counts: Dict[str, Dict[str, int]] = {}
        old_prof_hex: Dict[str, Dict[str, Optional[str]]] = {}
        old_targets_seen: Dict[str, Dict[str, str]] = {}
        new_counts: Dict[str, int] = {}

        prof_norm_to_label = {normalize_arabic(p): p for p in prof_columns}

        for rec in records:
            o_ent = rec["old_entity"] or "غير محدد"
            n_ent = rec["new_entity"] or "غير محدد"

            old_totals[o_ent] = old_totals.get(o_ent, 0) + 1
            new_counts[n_ent] = new_counts.get(n_ent, 0) + 1

            n_norm = normalize_arabic(n_ent)
            old_targets_seen.setdefault(o_ent, {})
            if n_norm not in old_targets_seen[o_ent]:
                old_targets_seen[o_ent][n_norm] = n_ent

            if rec.get("matched_rule_type") == "entity_profession":
                p_norm = normalize_arabic(rec.get("matched_profession", ""))
                if p_norm in prof_norm_to_label:
                    p_label = prof_norm_to_label[p_norm]
                    old_prof_counts.setdefault(o_ent, {})
                    old_prof_counts[o_ent][p_label] = old_prof_counts[o_ent].get(p_label, 0) + 1
                    old_prof_hex.setdefault(o_ent, {})
                    if p_label not in old_prof_hex[o_ent]:
                        old_prof_hex[o_ent][p_label] = resolve_hex_color(
                            n_ent, colors_lookup, global_colors
                        )

        old_single_target_hex: Dict[str, Optional[str]] = {}
        for o_ent, tgt_dict in old_targets_seen.items():
            if len(tgt_dict) == 1:
                only_tgt_label = next(iter(tgt_dict.values()))
                old_single_target_hex[o_ent] = resolve_hex_color(
                    only_tgt_label, colors_lookup, global_colors
                )
            else:
                old_single_target_hex[o_ent] = None

        # بناء صفوف الجدول الأيمن المرتبة بالأولوية
        right_rows: List[Dict[str, Any]] = []
        prof_col_totals: Dict[str, int] = {p: 0 for p in prof_columns}
        grand_old_total = 0

        for o_ent, cnt in sorted(
            old_totals.items(),
            key=lambda x: _entity_priority_sort_key(x[0], old_rank_lookup),
        ):
            grand_old_total += cnt
            prof_cells: List[Dict[str, Any]] = []

            for p_label in prof_columns:
                p_cnt = old_prof_counts.get(o_ent, {}).get(p_label)
                if p_cnt:
                    prof_col_totals[p_label] += p_cnt
                prof_cells.append(
                    {
                        "prof_label": p_label,
                        "count": p_cnt if p_cnt else None,
                        "hex_color": old_prof_hex.get(o_ent, {}).get(p_label) if p_cnt else None,
                    }
                )

            right_rows.append(
                {
                    "old_entity": o_ent,
                    "old_entity_hex": old_single_target_hex.get(o_ent),
                    "prof_cells": prof_cells,
                    "total_count": cnt,
                }
            )

        # بناء صفوف الجدول الأيسر المرتبة بالأولوية
        left_rows: List[Dict[str, Any]] = []
        grand_new_total = 0

        for n_ent, cnt in sorted(
            new_counts.items(),
            key=lambda x: _entity_priority_sort_key(x[0], new_rank_lookup),
        ):
            grand_new_total += cnt
            left_rows.append(
                {
                    "new_entity": n_ent,
                    "new_entity_hex": resolve_hex_color(n_ent, colors_lookup, global_colors),
                    "count": cnt,
                }
            )

        return {
            "prof_columns": prof_columns,
            "right_rows": right_rows,
            "right_totals": {
                "prof_totals": [prof_col_totals[p] for p in prof_columns],
                "grand_total": grand_old_total,
            },
            "left_rows": left_rows,
            "left_grand_total": grand_new_total,
        }