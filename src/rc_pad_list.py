"""Liste latérale des boutons du Tartarus V2 (comme Synapse) : touches 01-20, croix directionnelle, molette."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget


KEYS = [("%02d" % n) for n in range(1, 21)]
DPAD = [("HAUT", "▲"), ("GAUCHE", "◀"), ("BAS", "▼"), ("DROITE", "▶")]
OTHER = [("WHEEL_UP", "Scroll\nUp", "SOURIS"), ("WHEEL_DOWN", "Scroll\nDown", "SOURIS"), ("WHEEL_CLICK", "Scroll\nClick", "SOURIS")]


class Row(QPushButton):
    def __init__(self, ident, source, text, bound, cb):
        super().__init__()
        self.setFlat(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        a = QLabel(ident)
        a.setFixedWidth(44)
        a.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(a)
        col = QVBoxLayout()
        col.setSpacing(0)
        s = QLabel(source)
        s.setStyleSheet("color:#7a7a7a;font-size:9px;")
        t = QLabel(text)
        t.setStyleSheet("color:%s;font-size:13px;" % ("#44d62c" if bound else "#e0e0e0"))
        col.addWidget(s)
        col.addWidget(t)
        lay.addLayout(col, 1)
        self.clicked.connect(lambda _c=False: cb())


class PadList(QFrame):
    slotClicked = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.labels, self.bound = {}, set()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        self.filter = QComboBox()
        self.filter.addItems(["Tous les boutons", "Personnalisé"])
        self.filter.currentIndexChanged.connect(lambda _i: self._build())
        lay.addWidget(self.filter)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        lay.addWidget(self.scroll, 1)
        self.setFixedWidth(430)
        self.setMinimumHeight(560)
        self._build()

    def set_labels(self, labels, bound):
        self.labels, self.bound = dict(labels), set(bound)
        self._build()

    def set_selected(self, _slot):
        pass

    def _row(self, sid, ident, source="CLAVIER"):
        bound = sid in self.bound
        if self.filter.currentIndex() == 1 and not bound:
            return None
        return Row(ident, source, self.labels.get(sid, "—"), bound, lambda s=sid: self.slotClicked.emit(s))

    def _build(self):
        body = QWidget()
        g = QGridLayout(body)
        g.setContentsMargins(0, 0, 0, 0)
        g.setVerticalSpacing(2)
        r = 0

        def title(text):
            nonlocal r
            t = QLabel(text)
            t.setStyleSheet("color:#7a7a7a;font-size:11px;padding:10px 4px 2px;")
            g.addWidget(t, r, 0, 1, 2)
            r += 1

        def place(items, ncols=2):
            nonlocal r
            half = (len(items) + 1) // 2
            for i, w in enumerate(items):
                if w is None:
                    continue
                g.addWidget(w, r + (i % half if ncols == 2 else i), i // half if ncols == 2 else 0)
            r += half

        title("KEYPAD")
        place([self._row(k, k) for k in KEYS])
        title("D-PAD")
        d = {k: g_ for k, g_ in DPAD}
        place([self._row(k, d[k]) for k in ("HAUT", "BAS", "GAUCHE", "DROITE")])
        title("OTHER")
        place([self._row(k, ident, src) for k, ident, src in OTHER])
        g.setRowStretch(r, 1)
        self.scroll.setWidget(body)


class BindList(QFrame):
    """Liste des assignations d'un clavier ou d'une souris (bouton à côté de Standard / Hypershift)."""
    slotClicked = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.items = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        t = QLabel("ASSIGNATIONS")
        t.setStyleSheet("color:#7a7a7a;font-size:11px;")
        lay.addWidget(t)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        lay.addWidget(self.scroll, 1)
        self.setFixedWidth(330)
        self.setMinimumHeight(420)
        self.set_items([])

    def set_items(self, items):
        """items : [(nom évdev, assignation courte)]"""
        self.items = list(items)
        body = QWidget()
        v = QVBoxLayout(body)
        v.setSpacing(2)
        if not self.items:
            e = QLabel("Aucune touche assignée.")
            e.setStyleSheet("color:#7a7a7a;padding:10px;")
            v.addWidget(e)
        for name, text in self.items:
            v.addWidget(Row(name.replace("KEY_", "").replace("BTN_", "").title(), "ASSIGNÉE", text, True,
                            lambda n=name: self.slotClicked.emit(n)))
        v.addStretch(1)
        self.scroll.setWidget(body)


class KbExtras(QFrame):
    """Roulette de volume et touche multimédia du clavier : trois actions chacune, comme dans Synapse."""
    slotClicked = pyqtSignal(str)
    GROUPS = [("ROULETTE", [("KEY_VOLUMEUP", "Volume +"), ("KEY_MUTE", "Volume Muet"), ("KEY_VOLUMEDOWN", "Volume -")]),
              ("TOUCHE MULTIMÉDIA", [("KEY_PLAYPAUSE", "Lecture/Pause"), ("KEY_NEXTSONG", "Titre Suivant"),
                                     ("KEY_PREVIOUSSONG", "Titre Précédent")])]

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.setFixedWidth(300)
        self.bound = {}
        self._build()

    def set_bound(self, binds):
        """binds : {nom évdev: assignation courte}"""
        self.bound = dict(binds)
        self._build()

    def _build(self):
        lay = self.layout()
        if lay is None:
            lay = QVBoxLayout(self)
            lay.setContentsMargins(14, 12, 14, 12)
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        for title, acts in self.GROUPS:
            t = QLabel(title)
            t.setStyleSheet("color:#7a7a7a;font-size:11px;padding-top:6px;")
            lay.addWidget(t)
            for name, label in acts:
                txt = self.bound.get(name)
                lay.addWidget(Row("●", "ACTION", txt if txt else label, bool(txt),
                                  lambda n=name: self.slotClicked.emit(n)))
