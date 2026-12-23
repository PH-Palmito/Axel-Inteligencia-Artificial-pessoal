from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineCore import QWebEngineSettings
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
        self.setMinimumWidth(520)
        self.setStyleSheet("""
            QDockWidget { color: #edf2ff; font: 13px 'Segoe UI'; }
            QDockWidget::title { background: #0d1728; border-bottom: 1px solid #263b55;
                                 padding: 11px 14px; font-weight: 600; }
            QWidget { background: #08111f; color: #edf2ff; }
            QLineEdit { background: #111f33; border: 1px solid #38516e;
                        border-radius: 9px; padding: 9px 12px; selection-background-color: #2563a6; }
            QLineEdit:focus { border: 1px solid #38bdf8; }
            QPushButton { background: #142a43; border: 1px solid #38516e;
                          border-radius: 8px; padding: 8px 11px; color: #dbeafe; }
            QPushButton:hover { background: #1d4266; border-color: #55c7f5; }
            QPushButton:pressed { background: #0e2238; }
            QLabel { color: #9fb4cc; padding: 4px 2px; }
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
        settings = self.web.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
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
        self.status = QLabel("Pesquisa protegida no navegador do Axel.", self)
        self.status.setWordWrap(True)
        self.web.urlChanged.connect(lambda url: self.address.setText(url.toString()))
        self.web.loadStarted.connect(lambda: self.status.setText("Carregando…"))
        self.web.loadFinished.connect(
            lambda ok: self.status.setText(
                self.web.title() if ok else "Não foi possível carregar a página. Confira o endereço e a conexão."
            )
        )
        self._pending_click_index: int | None = None
        self._pending_click_attempts = 0
        self.web.loadFinished.connect(self._run_pending_click)
        body = QWidget(self)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(12, 12, 12, 10)
        layout.setSpacing(9)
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

    def click_item(self, index: int = 1):
        self._pending_click_index = max(1, int(index or 1))
        self._pending_click_attempts = 0
        QTimer.singleShot(250, self._run_pending_click)

    def _run_pending_click(self, _ok: bool | None = None):
        if self._pending_click_index is None:
            return
        # A search request and the follow-up click can arrive in the same
        # polling cycle. Keep the click queued until the new document exists.
        if self.web.page().isLoading():
            return
        index = self._pending_click_index - 1
        self._pending_click_attempts += 1
        script = f"""
(() => {{
  const selectors = [
    'ytd-video-renderer a#thumbnail',
    'ytd-video-renderer a#video-title',
    'ytd-rich-item-renderer a#thumbnail',
    '#search a:has(h3)'
  ];
  let links = [];
  for (const selector of selectors) {{
    links = Array.from(document.querySelectorAll(selector));
    if (links.length) break;
  }}
  if (!links.length) {{
    links = Array.from(document.querySelectorAll('main a[href]'))
      .filter((item) => item.offsetParent !== null);
  }}
  const target = links[{index}] || links[0];
  if (target) {{
    (target.closest('a') || target).click();
    return true;
  }}
  return false;
}})()
"""
        def after_click(found):
            if found:
                self._pending_click_index = None
                self._pending_click_attempts = 0
                return
            if self._pending_click_attempts < 8:
                QTimer.singleShot(450, self._run_pending_click)
            else:
                self._pending_click_index = None
                self._pending_click_attempts = 0

        self.web.page().runJavaScript(script, after_click)
