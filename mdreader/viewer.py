"""Markdown viewer widget using Qt WebEngine."""

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QMenuBar, QMenu, QFileDialog,
    QToolBar, QMessageBox, QLineEdit, QPushButton, QLabel,
    QWidget, QHBoxLayout, QVBoxLayout
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtCore import (
    QEvent, QFileSystemWatcher, QSettings, QTimer, Qt, Slot
)
from PySide6.QtGui import QAction, QKeySequence

from . import __version__
from .renderer import MarkdownRenderer


class MarkdownViewer(QMainWindow):
    """Main window for viewing Markdown files."""

    def __init__(self) -> None:
        super().__init__()
        self._current_file: Optional[Path] = None
        self._dark_mode: bool = False
        self._renderer = MarkdownRenderer()
        self._watcher = QFileSystemWatcher()

        self._setup_ui()
        self._setup_menu()
        self._setup_toolbar()
        self._connect_signals()
        self._load_settings()

        self._find_timer = QTimer(self)
        self._find_timer.setSingleShot(True)
        self._find_timer.setInterval(250)
        self._find_timer.timeout.connect(self._do_find)

    def _setup_ui(self) -> None:
        """Set up the user interface."""
        self.setWindowTitle("mdreader")
        self.resize(900, 700)

        self._web_view = QWebEngineView()
        self._web_view.settings().setAttribute(
            QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True
        )

        self._central = QWidget()
        layout = QVBoxLayout(self._central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._setup_search_bar(layout)

        layout.addWidget(self._web_view, 1)
        self.setCentralWidget(self._central)

        # Show empty state
        self._show_welcome()

    def _setup_search_bar(self, layout: QVBoxLayout) -> None:
        """Build the search bar row shown above the document."""
        self._search_bar = QWidget()
        bar_layout = QHBoxLayout(self._search_bar)
        bar_layout.setContentsMargins(4, 2, 4, 2)
        bar_layout.setSpacing(4)

        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText("Find in document...")
        self._search_edit.setFixedWidth(260)
        self._search_edit.installEventFilter(self)
        self._search_edit.textChanged.connect(self._on_search_text_changed)
        bar_layout.addWidget(self._search_edit)

        self._close_button = QPushButton("×")
        self._close_button.setToolTip("Close search (Esc)")
        self._close_button.clicked.connect(self._hide_find_bar)
        bar_layout.addWidget(self._close_button)

        self._prev_button = QPushButton("Prev")
        self._prev_button.setToolTip("Previous match (Shift+Enter)")
        self._prev_button.clicked.connect(self._find_previous)
        bar_layout.addWidget(self._prev_button)

        self._next_button = QPushButton("Next")
        self._next_button.setToolTip("Next match (Enter)")
        self._next_button.clicked.connect(self._find_next)
        bar_layout.addWidget(self._next_button)

        self._case_button = QPushButton("Aa")
        self._case_button.setCheckable(True)
        self._case_button.setToolTip("Match case")
        self._case_button.toggled.connect(self._on_case_toggled)
        bar_layout.addWidget(self._case_button)

        bar_layout.addStretch(1)

        self._find_status = QLabel("")
        self._find_status.setMinimumWidth(80)
        bar_layout.addWidget(self._find_status)

        self._search_bar.setVisible(False)
        layout.addWidget(self._search_bar)

    def _setup_menu(self) -> None:
        """Set up the menu bar."""
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("&File")

        open_action = QAction("&Open...", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self._open_file_dialog)
        file_menu.addAction(open_action)

        file_menu.addSeparator()

        quit_action = QAction("&Quit", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        # View menu
        view_menu = menubar.addMenu("&View")

        self._dark_action = QAction("Dark Mode", self, checkable=True)
        self._dark_action.setShortcut("Ctrl+D")
        self._dark_action.triggered.connect(self._toggle_dark_mode)
        view_menu.addAction(self._dark_action)

        # Help menu
        help_menu = menubar.addMenu("&Help")

        about_action = QAction("&About", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _setup_toolbar(self) -> None:
        """Set up the toolbar."""
        toolbar = QToolBar("Main Toolbar")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        open_action = QAction("Open", self)
        open_action.triggered.connect(self._open_file_dialog)
        toolbar.addAction(open_action)

        toolbar.addSeparator()

        self._find_action = QAction("Find", self)
        self._find_action.setShortcut(QKeySequence("Ctrl+F"))
        self._find_action.setToolTip("Find in document (Ctrl+F)")
        self._find_action.triggered.connect(self._show_find_bar)
        toolbar.addAction(self._find_action)

    def _connect_signals(self) -> None:
        """Connect signals."""
        self._watcher.fileChanged.connect(self._on_file_changed)
        self._web_view.page().findTextFinished.connect(self._on_find_finished)

    def _load_settings(self) -> None:
        """Load saved settings."""
        settings = QSettings("mdreader", "mdreader")
        self._dark_mode = settings.value("dark_mode", False, type=bool)
        self._dark_action.setChecked(self._dark_mode)

    def _save_settings(self) -> None:
        """Save current settings."""
        settings = QSettings("mdreader", "mdreader")
        settings.setValue("dark_mode", self._dark_mode)

    def _show_welcome(self) -> None:
        """Show welcome message."""
        html = """
        <div style="text-align: center; padding: 50px;">
            <h1>mdreader</h1>
            <p>A lightweight Markdown viewer with LaTeX support</p>
            <p>Press <strong>Ctrl+O</strong> or click <strong>Open</strong> to open a file.</p>
        </div>
        """
        self._web_view.setHtml(html)

    def load_file(self, path: Path) -> None:
        """Load a Markdown file."""
        if not path.exists():
            QMessageBox.warning(
                self, "Error",
                f"File not found: {path}"
            )
            return

        self._current_file = path

        # Update watcher
        if self._watcher.files():
            self._watcher.removePaths(self._watcher.files())
        self._watcher.addPath(str(path))

        self._render_file()
        self.setWindowTitle(f"mdreader - {path.name}")

    def _render_file(self) -> None:
        """Render the current file."""
        if not self._current_file:
            return

        try:
            content = self._current_file.read_text(encoding="utf-8")
            base_path = self._current_file.parent.resolve()
            html = self._renderer.render(
                content,
                dark_mode=self._dark_mode,
                base_path=base_path
            )
            self._web_view.setHtml(
                html,
                baseUrl=base_path.as_uri() + "/"
            )
            QTimer.singleShot(400, self._refresh_find)
        except Exception as e:
            QMessageBox.warning(
                self, "Error",
                f"Failed to render file: {e}"
            )

    @Slot()
    def _open_file_dialog(self) -> None:
        """Open file dialog."""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Markdown File",
            "",
            "Markdown Files (*.md *.markdown);;All Files (*)"
        )
        if file_path:
            self.load_file(Path(file_path))

    @Slot()
    def _toggle_dark_mode(self) -> None:
        """Toggle dark mode."""
        self._dark_mode = self._dark_action.isChecked()
        self._save_settings()
        self._render_file()

    @Slot(str)
    def _on_file_changed(self, path: str) -> None:
        """Handle file changes for live reload."""
        if self._current_file and str(self._current_file) == path:
            self._render_file()

    def _show_about(self) -> None:
        """Show about dialog."""
        QMessageBox.about(
            self,
            "About mdreader",
            f"mdreader v{__version__}\n\n"
            "A lightweight Markdown viewer with LaTeX equation rendering.\n\n"
            "Licensed under MIT License."
        )

    @Slot()
    def _show_find_bar(self) -> None:
        """Show the search bar and focus it, pre-filled with the selection."""
        self._search_bar.setVisible(True)
        if not self._search_edit.text():
            selection = self._web_view.page().selectedText()
            if selection and len(selection) <= 200:
                self._search_edit.setText(selection)
        self._search_edit.setFocus()
        self._search_edit.selectAll()

    @Slot()
    def _hide_find_bar(self) -> None:
        """Hide the search bar and clear the search."""
        self._find_timer.stop()
        self._search_bar.setVisible(False)
        self._find_status.setText("")
        try:
            self._web_view.page().findText("")
            self._web_view.page().runJavaScript(
                "window.getSelection().removeAllRanges();"
            )
        except Exception:
            pass
        self._web_view.setFocus()

    @Slot(str)
    def _on_search_text_changed(self, text: str) -> None:
        """Restart the debounced search when the query changes."""
        if text:
            self._find_timer.start()
        else:
            self._find_timer.stop()
            self._find_status.setText("")

    @Slot()
    def _on_case_toggled(self, _checked: bool) -> None:
        """Restart the search with the new case sensitivity."""
        self._do_find()

    @Slot()
    def _find_next(self) -> None:
        """Jump to the next match."""
        self._do_find(backward=False)

    @Slot()
    def _find_previous(self) -> None:
        """Jump to the previous match."""
        self._do_find(backward=True)

    def _do_find(self, backward: bool = False) -> None:
        """Run the search in the web view."""
        text = self._search_edit.text()
        if not text:
            self._find_status.setText("")
            return
        flag = QWebEnginePage.FindFlag
        case = self._case_button.isChecked()
        page = self._web_view.page()
        if backward and case:
            page.findText(text, flag.FindBackward | flag.FindCaseSensitively)
        elif backward:
            page.findText(text, flag.FindBackward)
        elif case:
            page.findText(text, flag.FindCaseSensitively)
        else:
            page.findText(text)

    def _on_find_finished(self, result) -> None:
        """Update the match counter after each search pass."""
        total = result.numberOfMatches
        if callable(total):
            total = total()
        active = result.activeMatch
        if callable(active):
            active = active()
        if not self._search_edit.text():
            self._find_status.setText("")
        elif total <= 0:
            self._find_status.setText("No matches")
        else:
            self._find_status.setText(f"{active} of {total}")

    def _refresh_find(self) -> None:
        """Re-run the active search after the page content changed."""
        if self._search_bar.isVisible() and self._search_edit.text():
            self._do_find()

    def eventFilter(self, obj, event) -> bool:
        """Handle Enter/Shift+Enter/Escape inside the search box."""
        if obj is self._search_edit and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._do_find(backward=bool(
                    event.modifiers() & Qt.KeyboardModifier.ShiftModifier
                ))
                return True
            if event.key() == Qt.Key.Key_Escape:
                self._hide_find_bar()
                return True
        return super().eventFilter(obj, event)

    def closeEvent(self, event) -> None:  # type: ignore
        """Handle window close."""
        self._save_settings()
        event.accept()