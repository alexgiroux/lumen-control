"""Partie Qt de la traduction : traduit les textes des widgets (au moment où ils s'affichent et quand la langue change),
sans toucher au code des pages. Le texte français d'origine est conservé dans la propriété « _i18n » de chaque objet."""
from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QGroupBox, QLabel, QLineEdit, QMenu, QTabBar, QWidget)

import rc_i18n as i18n

_PROP = "_i18n"


def _swap(obj, kind, current, setter):
    """Traduit `current` ; mémorise (texte d'origine, texte affiché) pour pouvoir retraduire ou revenir au français."""
    key = _PROP + kind
    mem = obj.property(key)
    if isinstance(mem, (list, tuple)) and len(mem) == 2 and mem[1] == current:
        orig = mem[0]                                       # le texte n'a pas changé depuis notre traduction
    else:
        orig = current                                      # le code a mis un autre texte : c'est la nouvelle source
    new = i18n.tr(orig)
    if new != current:
        setter(new)
    obj.setProperty(key, [orig, new])


def translate_widget(w):
    try:
        if isinstance(w, QLabel):
            _swap(w, "t", w.text(), w.setText)
        elif isinstance(w, QAbstractButton):
            _swap(w, "t", w.text(), w.setText)
        elif isinstance(w, QGroupBox):
            _swap(w, "t", w.title(), w.setTitle)
        elif isinstance(w, QLineEdit):
            _swap(w, "p", w.placeholderText(), w.setPlaceholderText)
        elif isinstance(w, QTabBar):
            for i in range(w.count()):
                _swap_tab(w, i)
        elif isinstance(w, QMenu):
            for a in w.actions():
                if a.text():
                    _swap(a, "t", a.text(), a.setText)
        tip = w.toolTip()
        if tip:
            _swap(w, "tip", tip, w.setToolTip)
        if w.isWindow() and w.windowTitle():
            _swap(w, "w", w.windowTitle(), w.setWindowTitle)
    except RuntimeError:                                    # widget détruit entre-temps
        pass


def _swap_tab(bar, i):
    orig = bar.tabData(i)
    cur = bar.tabText(i)
    if not (isinstance(orig, str) and i18n.tr(orig) == cur):
        orig = cur
    bar.setTabData(i, orig)
    new = i18n.tr(orig)
    if new != cur:
        bar.setTabText(i, new)


def translate_tree(root):
    translate_widget(root)
    for ch in root.findChildren(QWidget):
        translate_widget(ch)
    for m in root.findChildren(QMenu):
        translate_widget(m)


def _retranslate_combos():
    for cb in QApplication.allWidgets():
        if isinstance(cb, QComboBox) and not cb.isEditable():
            for i in range(cb.count()):
                v = cb.itemData(i, _ROLE)
                if not isinstance(v, str):
                    v = cb.itemText(i)
                    cb.setItemData(i, v, _ROLE)
                cb.setItemText(i, v)          # setItemText patché : traduit selon la langue active


def retranslate_all():
    for w in QApplication.topLevelWidgets():
        translate_tree(w)
    _retranslate_combos()
    for w in QApplication.allWidgets():
        if isinstance(w, QMenu):
            translate_widget(w)


class _Filter(QObject):
    """Traduit tout widget qui s'affiche (pages créées plus tard, dialogues, menus)."""

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.Type.Show and isinstance(obj, QWidget):
            if obj.isWindow() or isinstance(obj, QMenu):
                translate_tree(obj)
            else:
                translate_widget(obj)
        return False


_filter = None
_patched = False


_ROLE = Qt.ItemDataRole.UserRole.value + 4242       # rôle caché : texte français d'origine d'un élément de liste


def _patch_combo():
    """Listes déroulantes : le texte AFFICHÉ est traduit, mais currentText()/itemText()/findText() rendent
    toujours le français d'origine, pour que la logique du programme (comparaisons de noms) ne change pas."""
    if getattr(QComboBox, "_rc_patched", False):
        return
    QComboBox._rc_patched = True
    o_add, o_ins = QComboBox.addItem, QComboBox.insertItem
    o_cur, o_item, o_find = QComboBox.currentText, QComboBox.itemText, QComboBox.findText
    o_settext, o_setcur = QComboBox.setItemText, QComboBox.setCurrentText

    def orig(self, i):
        v = self.itemData(i, _ROLE)
        return v if isinstance(v, str) else o_item(self, i)

    def add_item(self, *a):
        a = list(a)
        k = 1 if a and not isinstance(a[0], str) else 0          # (icône, texte[, donnée]) ou (texte[, donnée])
        fr_text = a[k] if len(a) > k and isinstance(a[k], str) else None
        if fr_text is not None:
            a[k] = i18n.tr(fr_text)
        o_add(self, *a)
        if fr_text is not None:
            self.setItemData(self.count() - 1, fr_text, _ROLE)

    def add_items(self, texts):
        for t in list(texts):
            add_item(self, t)

    def insert_item(self, index, *a):
        a = list(a)
        k = 1 if a and not isinstance(a[0], str) else 0
        fr_text = a[k] if len(a) > k and isinstance(a[k], str) else None
        if fr_text is not None:
            a[k] = i18n.tr(fr_text)
        o_ins(self, index, *a)
        if fr_text is not None:
            self.setItemData(index, fr_text, _ROLE)

    def set_item_text(self, i, text):
        o_settext(self, i, i18n.tr(text) if isinstance(text, str) else text)
        if isinstance(text, str):
            self.setItemData(i, text, _ROLE)

    def current_text(self):
        i = self.currentIndex()
        return orig(self, i) if (i >= 0 and not self.isEditable()) else o_cur(self)

    def item_text(self, i):
        return orig(self, i)

    def find_text(self, text, *a):
        if isinstance(text, str) and not self.isEditable():
            for i in range(self.count()):
                if orig(self, i) == text or o_item(self, i) == text:
                    return i
            return -1
        return o_find(self, text, *a)

    def set_current_text(self, text):
        if not self.isEditable():
            i = find_text(self, text)
            if i >= 0:
                self.setCurrentIndex(i)
            return
        o_setcur(self, text)

    for name, fn in (("addItem", add_item), ("addItems", add_items), ("insertItem", insert_item),
                     ("setItemText", set_item_text), ("currentText", current_text), ("itemText", item_text),
                     ("findText", find_text), ("setCurrentText", set_current_text)):
        try:
            setattr(QComboBox, name, fn)
        except (TypeError, AttributeError):
            pass


def _patch_setters():
    """Les textes posés plus tard par le code (setText) sont traduits au moment où ils sont posés."""
    global _patched
    if _patched:
        return
    _patched = True
    try:
        _patch_combo()
    except Exception:                      # jamais bloquer le démarrage pour une traduction
        pass
    for cls in (QLabel, QAbstractButton):
        orig = cls.setText

        def set_text(self, text, _o=orig):
            if isinstance(text, str):
                shown = i18n.tr(text)
                _o(self, shown)
                self.setProperty(_PROP + "t", [text, shown])
            else:
                _o(self, text)
        try:
            cls.setText = set_text
        except (TypeError, AttributeError):
            pass
    # textes dessinés à la main (QPainter.drawText) : libellés de la molette, du pouce, des touches…
    try:
        from PyQt6.QtGui import QPainter
        orig_draw = QPainter.drawText

        def draw_text(self, *args, _o=orig_draw):
            return _o(self, *[i18n.tr(a) if isinstance(a, str) else a for a in args])
        QPainter.drawText = draw_text
    except (ImportError, TypeError, AttributeError):
        pass


def apply(app=None):
    """Applique la langue effective (réglage ou langue du système) : catalogue, sens d'écriture, widgets existants."""
    global _filter
    app = app or QApplication.instance()
    code = i18n.effective_code()
    i18n.load(code)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if i18n.is_rtl() else Qt.LayoutDirection.LeftToRight)
    _patch_setters()
    if _filter is None:
        _filter = _Filter(app)
        app.installEventFilter(_filter)
    retranslate_all()
    return code
