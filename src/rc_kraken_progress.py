"""Fenêtre de progression « Affichage de l'écran d'accueil » (comme Synapse) : barre verte, pourcentage, TOUT ANNULER."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout


class ProgressDialog(QDialog):
    def __init__(self, parent=None, title="AFFICHAGE DE L'ÉCRAN D'ACCUEIL", step="1 de 1"):
        super().__init__(parent)
        self.setWindowTitle("Mise à jour de l'écran d'accueil")
        self.setModal(True)
        self.setMinimumWidth(460)
        self.cancelled = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 20)
        lay.setSpacing(12)
        t = QLabel(title)
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setStyleSheet("font-size:16px; font-weight:600;")
        lay.addWidget(t)
        for text in ("Veuillez patienter pendant la mise à jour de l'écran de votre appareil.",
                     "Laissez votre appareil connecté et Lumen Control en cours d'exécution pendant la mise à jour."):
            m = QLabel(text)
            m.setWordWrap(True)
            m.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(m)
        row = QHBoxLayout()
        self.state = QLabel("Mise à jour en cours...")
        self.pct = QLabel("0%")
        row.addWidget(self.state)
        row.addStretch(1)
        row.addWidget(self.pct)
        lay.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.setStyleSheet("QProgressBar{background:#2a2a2a;border:none;border-radius:3px;}"
                               "QProgressBar::chunk{background:#44d62c;border-radius:3px;}")
        lay.addWidget(self.bar)
        self.step = QLabel(step)
        self.step.setAlignment(Qt.AlignmentFlag.AlignRight)
        lay.addWidget(self.step)
        self.btn = QPushButton("TOUT ANNULER")
        self.btn.clicked.connect(self.cancel)
        lay.addWidget(self.btn, 0, Qt.AlignmentFlag.AlignHCenter)

    def set_progress(self, done, total):
        v = 0 if total <= 0 else min(1.0, done / total)
        self.bar.setValue(int(v * 1000))
        self.pct.setText("%d%%" % int(v * 100))

    def cancel(self):
        self.cancelled = True
        self.btn.setEnabled(False)
        self.state.setText("Annulation en cours...")

    def reject(self):          # Échap : même chose que le bouton
        self.cancel()

    def finish(self, ok, text=None):
        self.set_progress(1, 1) if ok else None
        self.done(1 if ok else 0)
