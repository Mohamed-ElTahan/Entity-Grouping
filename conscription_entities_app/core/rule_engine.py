from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from core.normalizer import clean_text, normalize_arabic


@dataclass
class RuleEvaluationResult:
    """نتيجة تطبيق محرك القواعد على سجل واحد."""
    new_entity: str
    status: str          # "changed" | "unchanged" | "error"
    note: str
    locked: bool
    matched_rule_id: Optional[int] = None
    matched_rule_type: Optional[str] = None
    matched_profession: str = ""


class RuleEngine:
    """محرك تطبيق القواعد بالترتيب مع قفل السطر بعد أول تغيير."""

    def __init__(self, rules: List[Dict[str, Any]], fallback_mode: str = "error", fallback_note: str = ""):
        active_rules = [r for r in rules if r.get("enabled", 1)]
        self.rules = sorted(active_rules, key=lambda r: (int(r.get("priority", 999999)), int(r.get("id", 0))))
        self.fallback_mode = (fallback_mode or "error").strip().lower()
        self.fallback_note = clean_text(fallback_note) or "لم تنطبق أي قاعدة على هذا السجل"

    def _matches_rule(
        self,
        rule: Dict[str, Any],
        norm_entity: str,
        norm_profession: str,
    ) -> bool:
        """التحقق من انطباق قاعدة واحدة على الجهة (والتشغيل إذا كانت القاعدة مركبة)."""
        rule_type = rule.get("rule_type", "entity_only")
        norm_rule_entity = normalize_arabic(rule.get("entity", ""))
        norm_rule_profession = normalize_arabic(rule.get("profession", ""))

        if not norm_rule_entity:
            return False

        if norm_entity != norm_rule_entity:
            return False

        if rule_type == "entity_profession":
            if not norm_rule_profession:
                return False
            return norm_profession == norm_rule_profession

        return True

    def evaluate_record(
        self,
        raw_entity: Any,
        raw_profession: Any = "",
    ) -> RuleEvaluationResult:
        """
        تقييم سجل واحد وفق القواعد المرتبة:
        - إذا طابقت قاعدة، يتم تحديث الجهة الجديدة وقفل السطر (locked=True).
        - إذا لم تطابق أي قاعدة، يتم تسجيله كـ error أو unchanged حسب إعداد الشيت.
        """
        old_entity_clean = clean_text(raw_entity)
        profession_clean = clean_text(raw_profession)

        if not old_entity_clean:
            return RuleEvaluationResult(
                new_entity="",
                status="error",
                note="خطأ: الجهة القديمة فارغة أو غير محددة",
                locked=False,
                matched_rule_id=None,
            )

        norm_entity = normalize_arabic(old_entity_clean)
        norm_profession = normalize_arabic(profession_clean)

        for rule in self.rules:
            if self._matches_rule(rule, norm_entity, norm_profession):
                target_entity = clean_text(rule.get("target_entity", ""))
                if not target_entity:
                    return RuleEvaluationResult(
                        new_entity=old_entity_clean,
                        status="error",
                        note="خطأ: القاعدة المطابقة لا تحتوي على جهة مستهدفة",
                        locked=False,
                        matched_rule_id=rule.get("id"),
                    )

                rule_type = rule.get("rule_type", "entity_only")
                rule_prof = clean_text(rule.get("profession", "")) or profession_clean
                rule_desc = (
                    f"قاعدة (جهة + تشغيل): {old_entity_clean} / {rule_prof}"
                    if rule_type == "entity_profession"
                    else f"قاعدة (جهة): {old_entity_clean}"
                )

                return RuleEvaluationResult(
                    new_entity=target_entity,
                    status="changed",
                    note=f"تم التحويل إلى ({target_entity}) عبر {rule_desc}",
                    locked=True,
                    matched_rule_id=rule.get("id"),
                    matched_rule_type=rule_type,
                    matched_profession=rule_prof if rule_type == "entity_profession" else "",
                )

        if self.fallback_mode == "unchanged":
            return RuleEvaluationResult(
                new_entity=old_entity_clean,
                status="unchanged",
                note=f"لم تتغير الجهة ({self.fallback_note})",
                locked=False,
                matched_rule_id=None,
            )

        return RuleEvaluationResult(
            new_entity=old_entity_clean,
            status="error",
            note=f"خطأ: {self.fallback_note}",
            locked=False,
            matched_rule_id=None,
        )