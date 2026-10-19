from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QDockWidget, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)


def browser_url(text: str) -> str:
    value = str(text or "").strip()
    if not value:
        return "https://www.google.com/"
    try:
        parts = urlsplit(value)
    except ValueError:
        return "https://www.google.com/search?q=" + quote_plus(value)
    if parts.scheme.lower() in {"http", "https"} and parts.netloc:
        return value
    if not parts.scheme and " " not in value and "." in value.split("/")[0]:
        return "https://" + value
    return "https://www.google.com/search?q=" + quote_plus(value)


class InternalBrowser(QDockWidget):
    """Web content has its own persistent profile and no access to the HUD bridge."""

    def __init__(self, parent=None, *, storage_dir: Path | None = None):
        super().__init__("Navegador do Axel", parent)
        self.setObjectName("axelInternalBrowser")
        self.setMinimumWidth(420)
        self.setStyleSheet("""
            QDockWidget { color: #edf2ff; font: 13px 'Segoe UI'; }
            QDockWidget::title { background: #101c2e; padding: 10px; }
            QWidget { background: #0b1320; color: #edf2ff; }
            QLineEdit { background: #162338; border: 1px solid #304760;
                        border-radius: 6px; padding: 7px; }
            QPushButton { background: #1a2c43; border: 1px solid #304760;
                          border-radius: 6px; padding: 7px; }
            QPushButton:hover { background: #264566; }
            QLabel { color: #a9bad2; padding: 3px; }
        """)
        root = storage_dir or (
            Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
            / "Axel" / "ResearchBrowserProfile"
        )
        self.profile = QWebEngineProfile("axel-research", self)
        self.profile.setPersistentStoragePath(str(root / "storage"))
        self.profile.setCachePath(str(root / "cache"))
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies)
        self.web = QWebEngineView(self)
        self.web.setPage(QWebEnginePage(self.profile, self.web))
        self.web.page().newWindowRequested.connect(
            lambda request: request.openIn(self.web.page())
        )
        self.address = QLineEdit(self)
        self.address.setPlaceholderText("Pesquise ou digite um endereço")
        self.address.returnPressed.connect(self.navigate)
        bar = QHBoxLayout()
        for label, action, tip in (
            ("←", self.web.back, "Voltar"),
            ("→", self.web.forward, "Avançar"),
            ("↻", self.web.reload, "Recarregar"),
        ):
            button = QPushButton(label, self)
            button.setToolTip(tip)
            button.setFixedWidth(34)
            button.clicked.connect(action)
            bar.addWidget(button)
        bar.addWidget(self.address, 1)
        go = QPushButton("Ir", self)
        go.clicked.connect(self.navigate)
        bar.addWidget(go)
        self.status = QLabel("Pesquise sem sair do Axel.", self)
        self.status.setWordWrap(True)
        self.web.urlChanged.connect(lambda url: self.address.setText(url.toString()))
        self.web.loadStarted.connect(lambda: self.status.setText("Carregando…"))
        self.web.loadFinished.connect(
            lambda ok: self.status.setText(
                self.web.title() if ok else "Não foi possível carregar a página. Confira o endereço e a conexão."
            )
        )
        body = QWidget(self)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addLayout(bar)
        layout.addWidget(self.web, 1)
        layout.addWidget(self.status)
        self.setWidget(body)

    def navigate(self):
        self.web.setUrl(QUrl(browser_url(self.address.text())))

    def open(self, text: str = ""):
        if text or self.web.url().isEmpty():
            self.web.setUrl(QUrl(browser_url(text)))
        self.show()
        self.raise_()
        self.address.setFocus()
        self.address.selectAll()
