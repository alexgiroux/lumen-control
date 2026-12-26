"""Traduction de l'interface : fichiers i18n/<code>.txt alignés ligne à ligne sur i18n/fr.txt (le français est la source).
Un texte absent du catalogue reste en français. Réglage enregistré dans ~/.config/lumen-control/lang.json."""
import json
import locale
import os
import re
from pathlib import Path

import rc_common as rc

# (code, nom dans sa propre langue)
LANGS = [
    ("fr", "Français"), ("en", "English"), ("de", "Deutsch"), ("am", "አማርኛ"), ("ar", "العربية"), ("bn", "বাংলা"),
    ("bho", "भोजपुरी"), ("my", "မြန်မာ"), ("yue", "粵語"), ("ko", "한국어"), ("es", "Español"),
    ("gu", "ગુજરાતી"), ("hak", "客家話"), ("ha", "Hausa"), ("hi", "हिन्दी"), ("ig", "Igbo"),
    ("id", "Bahasa Indonesia"), ("it", "Italiano"), ("ja", "日本語"), ("jv", "Basa Jawa"), ("cjy", "晉語"),
    ("kn", "ಕನ್ನಡ"), ("ln", "Lingála"), ("ml", "മലയാളം"), ("zh", "中文 (普通话)"), ("mr", "मराठी"),
    ("nan", "閩南語"), ("or", "ଓଡ଼ିଆ"), ("om", "Afaan Oromoo"), ("ur", "اردو"), ("uz", "Oʻzbekcha"),
    ("pa", "ਪੰਜਾਬੀ"), ("fa", "فارسی"), ("ff", "Fulfulde"), ("pcm", "Naijá"), ("pl", "Polski"),
    ("pt", "Português"), ("ro", "Română"), ("ru", "Русский"), ("su", "Basa Sunda"), ("sw", "Kiswahili"),
    ("tl", "Tagalog"), ("ta", "தமிழ்"), ("te", "తెలుగు"), ("th", "ไทย"), ("tr", "Türkçe"),
    ("uk", "Українська"), ("vi", "Tiếng Việt"), ("wuu", "吳語"), ("hsn", "湘語"), ("yo", "Yorùbá"),
]
CODES = [c for c, _n in LANGS]
RTL = {"ar", "fa", "ur"}                      # écrites de droite à gauche
DIR = Path(__file__).resolve().parent / "i18n"
FILE = rc.CONFIG_DIR / "lang.json"

# langue du système (préfixe de la locale) -> code du catalogue
_ALIAS = {"fil": "tl", "nb": None, "nn": None, "no": None, "iw": None, "in": "id", "prs": "fa", "pes": "fa", "ory": "or",
          "orm": "om", "fuv": "ff", "fub": "ff", "wu": "wuu", "cmn": "zh", "cdo": None, "hakka": "hak", "yue": "yue"}

_active = "fr"
_cat = {}                                     # texte français (en minuscules) -> traduction
_tpl = []                                    # modèles « texte avec {} » -> (regex, traduction avec {})


def settings():
    """{'auto': bool, 'code': str} — par défaut : suivre le système."""
    try:
        d = json.loads(FILE.read_text())
        return {"auto": bool(d.get("auto", True)), "code": d.get("code", "fr") if d.get("code") in CODES else "fr"}
    except (OSError, ValueError, AttributeError):
        return {"auto": True, "code": "fr"}


def save_settings(auto, code):
    try:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps({"auto": bool(auto), "code": code}))
    except OSError:
        pass


def system_locale():
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        v = os.environ.get(var, "")
        if v and v not in ("C", "POSIX"):
            return v.split(":")[0]
    try:
        return locale.getlocale()[0] or ""
    except (ValueError, TypeError):
        return ""


def code_for_locale(loc):
    """Code de catalogue pour une locale comme « fr_CA.UTF-8 », « zh_HK », « pt_BR » ; « fr » si elle n'existe pas."""
    loc = (loc or "").replace("-", "_").split(".")[0].split("@")[0]
    if not loc:
        return "fr"
    lang, _, region = loc.partition("_")
    lang = lang.lower()
    region = region.upper()
    if lang == "zh":
        if region in ("HK", "MO"):
            return "yue"
        return "zh"
    lang = _ALIAS.get(lang, lang)
    return lang if lang in CODES and _has_catalog(lang) else "fr"


def _has_catalog(code):
    return code == "fr" or (DIR / (code + ".txt")).exists()


def effective_code():
    s = settings()
    return code_for_locale(system_locale()) if s["auto"] else (s["code"] if _has_catalog(s["code"]) else "fr")


def _lines(path):
    try:
        lines = path.read_text(encoding="utf-8").split("\n")
    except OSError:
        return []
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def load(code):
    """Charge le catalogue d'une langue ; renvoie le nombre de textes chargés."""
    global _active, _cat, _tpl
    _active, _cat, _tpl = "fr", {}, []
    if code == "fr" or code not in CODES:
        return 0
    src, dst = _lines(DIR / "fr.txt"), _lines(DIR / (code + ".txt"))
    if len(src) < 146 or len(dst) < 146:                # catalogue absent ou incomplet : on reste en français
        return 0
    # alignés ligne à ligne ; un catalogue plus court (langue pas encore étendue) traduit seulement ses premières lignes
    _cat = {s.casefold(): d for s, d in zip(src, dst) if d.strip() and d != s and "{}" not in s}
    # lignes avec « {} » : modèles pour les messages construits avec des valeurs (« Appliqué : {} »)
    _tpl = []
    for s, d in zip(src, dst):
        if "{}" in s and d.strip() and d != s and d.count("{}") == s.count("{}"):
            rx = "(.*?)".join(re.escape(x) for x in s.strip().split("{}"))
            _tpl.append((re.compile("^" + rx + "$", re.S | re.I), d))
    _tpl.sort(key=lambda t: -t[0].groups)                # les modèles à plusieurs trous d'abord (plus précis)
    _active = code
    return len(_cat)


def active():
    return _active


def is_rtl(code=None):
    return (code or _active) in RTL


_HEAD = re.compile(r"^Profil « (.*?) » — couche (Standard|Hypershift)\.$", re.S)


_SPAN = re.compile(r"^(<span[^>]*>)(.*)(</span>)$", re.S | re.I)
_BULLET = re.compile(r"^([•·▪►*\-–]\s+)(.+)$", re.S)
_PAREN = re.compile(r"^(.*?) \((.*)\)$", re.S)


def _tr_list(x):
    """« a, b, c » : chaque morceau est traduit séparément (sinon un modèle « il y a {} {} » avalerait la suite)."""
    parts = x.split(", ")
    if len(parts) > 1:
        res = [tr(p) for p in parts]
        return ", ".join(res)
    return tr(x)


def _structure(s):
    """Texte entouré de balises, de puces, de parenthèses ou fait de morceaux séparés par « , » / « <br> » :
    on traduit chaque partie ; renvoie None si rien ne change."""
    if re.search(r"<br\s*/?>", s, re.I):
        parts = re.split(r"(<br\s*/?>)", s, flags=re.I)
        res = [tr(p) if i % 2 == 0 else p for i, p in enumerate(parts)]
        return "".join(res) if res != parts else None
    m = _SPAN.match(s)
    if m:
        inner = tr(m.group(2))
        return m.group(1) + inner + m.group(3) if inner != m.group(2) else None
    m = _BULLET.match(s)
    if m:
        inner = tr(m.group(2))
        return m.group(1) + inner if inner != m.group(2) else None
    m = _PAREN.match(s)
    if m:
        a, b = tr(m.group(1)), _tr_list(m.group(2))
        return "%s (%s)" % (a, b) if (a, b) != (m.group(1), m.group(2)) else None
    if ", " in s and not re.search(r"[.!?…]\s", s):
        r = _tr_list(s)
        return r if r != s else None
    return None


def tr(text):
    """Traduction d'un texte français (insensible à la casse ; un texte tout en majuscules reste en majuscules)."""
    if not (_cat or _tpl) or not text or not isinstance(text, str):
        return text
    s = text.strip()
    if not s:
        return text
    d = _cat.get(s.casefold())
    if d is None and "\n" in s:                    # texte sur plusieurs lignes : chaque ligne séparément
        lines = s.split("\n")
        res = [tr(x) if x.strip() else x for x in lines]
        if res != lines:
            return text[: len(text) - len(text.lstrip())] + "\n".join(res) + text[len(text.rstrip()):]
    if d is None:
        for rx, tpl in _tpl:
            m = rx.match(s)
            if m:
                parts = tpl.split("{}")
                d = parts[0] + "".join(tr(g) + p for g, p in zip(m.groups(), parts[1:]))
                break
    if d is None:
        m = _HEAD.match(s)                          # « Profil « X » — couche Standard. » : phrase d'en-tête assemblée
        if m and tr("Couche") != "Couche":
            layer = m.group(2)
            d = "%s « %s » — %s %s." % (tr("Profil"), m.group(1), tr("Couche"),
                                        layer if layer == "Hypershift" else tr(layer))
    if d is None and re.search(r"[.!?…]\s", s):    # plusieurs phrases collées : on traduit morceau par morceau
        for mm in re.finditer(r"[.!?…]\s+", s):
            head, rest = s[: mm.end()].rstrip(), s[mm.end():]
            th, tt = tr(head), tr(rest)
            if th != head or tt != rest:
                d = th + " " + tt
                break
    if d is None:                                   # enveloppes : HTML, puces, parenthèses, virgules
        r = _structure(s)
        if r is not None:
            return text[: len(text) - len(text.lstrip())] + r + text[len(text.rstrip()):]
    if d is None and "\n" in s:                    # libellé sur deux lignes : on le cherche à plat
        flat = " ".join(s.split())
        r = tr(flat)
        if r != flat:
            return text[: len(text) - len(text.lstrip())] + r + text[len(text.rstrip()):]
    if d is None:
        return text
    if len(s) > 1 and s.isupper():
        d = d.upper()
    lead = text[: len(text) - len(text.lstrip())]
    tail = text[len(text.rstrip()):]
    return lead + d + tail


def native_name(code):
    return dict(LANGS).get(code, code)
