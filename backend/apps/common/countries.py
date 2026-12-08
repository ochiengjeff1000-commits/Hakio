import pycountry

COUNTRIES = sorted(((c.alpha_2, c.name) for c in pycountry.countries), key=lambda x: x[1])
COUNTRY_CODES = {code for code, _ in COUNTRIES}

# (code, native name, right-to-left). Used for the account preference and the UI language picker.
LANGUAGE_TABLE = [
    ("en", "English", False), ("sw", "Kiswahili", False), ("fr", "Français", False), ("es", "Español", False), ("pt", "Português", False),
    ("ar", "العربية", True), ("de", "Deutsch", False), ("zh", "中文（简体）", False), ("hi", "हिन्दी", False),
    ("am", "አማርኛ", False), ("ha", "Hausa", False), ("yo", "Yorùbá", False), ("ig", "Igbo", False), ("zu", "isiZulu", False), ("af", "Afrikaans", False),
    ("so", "Soomaali", False), ("rw", "Kinyarwanda", False), ("lg", "Luganda", False), ("om", "Afaan Oromoo", False),
    ("it", "Italiano", False), ("nl", "Nederlands", False), ("pl", "Polski", False), ("ru", "Русский", False), ("uk", "Українська", False), ("tr", "Türkçe", False),
    ("fa", "فارسی", True), ("ur", "اردو", True), ("he", "עברית", True), ("bn", "বাংলা", False), ("ta", "தமிழ்", False), ("te", "తెలుగు", False),
    ("mr", "मराठी", False), ("gu", "ગુજરાતી", False), ("pa", "ਪੰਜਾਬੀ", False), ("ne", "नेपाली", False), ("si", "සිංහල", False),
    ("id", "Bahasa Indonesia", False), ("ms", "Bahasa Melayu", False), ("vi", "Tiếng Việt", False), ("th", "ไทย", False), ("ja", "日本語", False),
    ("ko", "한국어", False), ("tl", "Filipino", False), ("zh-TW", "中文（繁體）", False), ("el", "Ελληνικά", False), ("sv", "Svenska", False),
    ("ro", "Română", False), ("cs", "Čeština", False), ("hu", "Magyar", False), ("my", "မြန်မာ", False), ("km", "ខ្មែរ", False),
]
LANGUAGES = [(c, n) for c, n, _ in LANGUAGE_TABLE]
LANGUAGE_CODES = {c for c, _ in LANGUAGES}
RTL_LANGUAGES = {c for c, _, rtl in LANGUAGE_TABLE if rtl}
