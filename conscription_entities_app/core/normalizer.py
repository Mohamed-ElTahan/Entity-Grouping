import re

# أنماط التشكيل العربي لإزالتها
_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670]")
# مسافات متعددة
_MULTI_SPACE_RE = re.compile(r"\s+")
# تطويل (كشيدة)
_TATWEEL_RE = re.compile(r"\u0640")


def clean_text(value) -> str:
    """تنظيف نص بسيط وإزالة الفراغات الزائدة مع الحفاظ على محتواه."""
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in ("nan", "none", "nat"):
        return ""
    return _MULTI_SPACE_RE.sub(" ", text)


def normalize_arabic(value) -> str:
    """
    توحيد النصوص العربية للجهة والمهنة أثناء المقارنة والمطابقة:
    - إزالة التشكيل والتطويل
    - توحيد الهمزات (أ، إ، آ -> ا)
    - توحيد الألف المقصورة (ى -> ي)
    - توحيد التاء المربوطة والهاء (ة -> ه)
    - إزالة المسافات الزائدة وتوحيد الأحرف الكبيرة/الصغيرة
    """
    text = clean_text(value)
    if not text:
        return ""

    text = _DIACRITICS_RE.sub("", text)
    text = _TATWEEL_RE.sub("", text)

    # توحيد الهمزات والألفات
    text = re.sub(r"[إأآا]", "ا", text)
    # توحيد الألف المقصورة والياء
    text = text.replace("ى", "ي")
    # توحيد التاء المربوطة والهاء في نهاية الكلمات أو عمومًا للمطابقة
    text = text.replace("ة", "ه")

    text = _MULTI_SPACE_RE.sub(" ", text).strip()
    return text.lower()