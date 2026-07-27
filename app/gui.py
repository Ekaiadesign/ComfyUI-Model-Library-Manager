from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QColor, QBrush, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QSpinBox,
    QStyle,
    QStyleFactory,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .backup_manager import backup_cache_model
from .cache_manager import CacheModel, cache_summary, compare_cache_with_library, scan_comfyui_cache
from .config import AppConfig, load_config, save_config, save_profile
from .copy_manager import CopyCancelled, safe_copy_model
from .delete_manager import delete_cache_model
from .download_manager import DownloadCancelled, safe_download_model
from .model_finder import destination_for_model, resolve_required_models
from .model_index import ModelIndex
from .model_inspector import inspect_model
from .online_search import search_online_model
from .report_manager import export_cache_report, export_workflow_report, workflow_summary
from .sync_manager import SyncModel, compare_comfyui_and_libraries, scan_models_root
from .updater import UpdateInfo, check_latest_release, download_update, safe_update_filename, write_update_launcher
from .utils import BASE_DIR, LOGS_DIR, REPORTS_DIR, create_comfyui_model_dirs, human_size, setup_logging
from .workflow_parser import RequiredModel, load_workflow_from_file, load_workflow_from_text, parse_required_models

log = logging.getLogger(__name__)


STATUS_STYLE = {
    "ONLY_LIBRARY": {
        "label": "In library",
        "background": "#4A3D1F",
        "foreground": "#FFE8A3",
        "icon": QStyle.SP_DriveHDIcon,
    },
    "ONLY_COMFYUI": {
        "label": "In ComfyUI",
        "background": "#193B4D",
        "foreground": "#AEE7FF",
        "icon": QStyle.SP_ComputerIcon,
    },
    "IN_BOTH": {
        "label": "In both",
        "background": "#1D4830",
        "foreground": "#AFF4C6",
        "icon": QStyle.SP_DialogApplyButton,
    },
    "CONFLICT": {
        "label": "Conflict",
        "background": "#552323",
        "foreground": "#FFC4C4",
        "icon": QStyle.SP_MessageBoxWarning,
    },
}

WORKFLOW_STATUS_STYLE = {
    "ready": {
        "label": "Ready",
        "background": "#1D4830",
        "foreground": "#AFF4C6",
        "icon": QStyle.SP_DialogApplyButton,
    },
    "to_copy": {
        "label": "In library",
        "background": "#4A3D1F",
        "foreground": "#FFE8A3",
        "icon": QStyle.SP_DriveHDIcon,
    },
    "downloadable": {
        "label": "Downloadable",
        "background": "#193B4D",
        "foreground": "#AEE7FF",
        "icon": QStyle.SP_ArrowDown,
    },
    "downloading": {
        "label": "Downloading",
        "background": "#193B4D",
        "foreground": "#AEE7FF",
        "icon": QStyle.SP_ArrowDown,
    },
    "missing_in_library": {
        "label": "Missing",
        "background": "#552323",
        "foreground": "#FFC4C4",
        "icon": QStyle.SP_MessageBoxWarning,
    },
    "missing_in_ssd": {
        "label": "Missing in ComfyUI",
        "background": "#552323",
        "foreground": "#FFC4C4",
        "icon": QStyle.SP_MessageBoxWarning,
    },
    "wrong_folder": {
        "label": "Wrong folder",
        "background": "#4A3D1F",
        "foreground": "#FFE8A3",
        "icon": QStyle.SP_MessageBoxWarning,
    },
    "unknown_type": {
        "label": "Unknown type",
        "background": "#4B3557",
        "foreground": "#E9C8FF",
        "icon": QStyle.SP_MessageBoxQuestion,
    },
    "ambiguous": {
        "label": "Ambiguous",
        "background": "#4A3D1F",
        "foreground": "#FFE8A3",
        "icon": QStyle.SP_MessageBoxWarning,
    },
}

WORKFLOW_DOWNLOAD_COL = 7

TYPE_STYLE = {
    "checkpoint": ("#43342A", "#FFD2A8"),
    "diffusion_model": ("#263B5A", "#BBD8FF"),
    "unet": ("#263B5A", "#BBD8FF"),
    "controlnet": ("#4A2E3B", "#FFC2D8"),
    "lora": ("#3E315A", "#D8C7FF"),
    "vae": ("#2D4939", "#BDF4D3"),
    "upscale_model": ("#3D4024", "#EEF2A8"),
    "text_encoder": ("#1F4553", "#B7F0FF"),
    "clip": ("#1F4553", "#B7F0FF"),
    "clip_vision": ("#25415D", "#B9DDFF"),
    "embedding": ("#4A3B24", "#FFE1A8"),
    "ipadapter": ("#4A2F55", "#F0C4FF"),
    "animatediff": ("#23484D", "#B9F4F8"),
    "audio_encoder": ("#2F3D58", "#CBDCFF"),
    "model_patch": ("#463A4C", "#E5CEEF"),
    "unknown": ("#374151", "#D1D5DB"),
}


APP_STYLESHEET = """
* {
    color: #e5edf7;
    font-size: 10pt;
}
QMainWindow {
    background: #151b23;
}
QWidget {
    background: #151b23;
}
QLabel {
    color: #e5edf7;
    background: transparent;
}
QTabWidget::pane {
    border: 1px solid #303a48;
    border-radius: 8px;
    top: -1px;
    background: #1b2330;
}
QTabBar::tab {
    color: #b8c4d6;
    background: #202a38;
    border: 1px solid #303a48;
    padding: 9px 16px;
    margin-right: 3px;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
}
QTabBar::tab:selected {
    background: #1b2330;
    border-bottom-color: #1b2330;
    color: #f8fbff;
    font-weight: 600;
}
QTabBar::tab:hover {
    background: #263347;
    color: #ffffff;
}
QGroupBox {
    background: #1b2330;
    border: 1px solid #303a48;
    border-radius: 10px;
    margin-top: 18px;
    padding: 16px 14px 14px 14px;
    font-weight: 600;
    color: #f8fbff;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    padding: 0 6px;
    background: #1b2330;
    color: #f8fbff;
}
QLineEdit, QTextEdit, QListWidget, QTableWidget, QComboBox, QSpinBox {
    border: 1px solid #384657;
    border-radius: 7px;
    background: #111821;
    color: #e8eef7;
    padding: 6px;
    selection-background-color: #2f80c9;
    selection-color: #ffffff;
}
QComboBox QAbstractItemView {
    background: #111821;
    color: #e8eef7;
    border: 1px solid #384657;
    selection-background-color: #2f80c9;
    selection-color: #ffffff;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #6eb6ff;
}
QPushButton {
    color: #edf5ff;
    border: 1px solid #405064;
    border-radius: 7px;
    background: #253246;
    padding: 7px 12px;
    min-height: 24px;
}
QPushButton:hover {
    background: #31425a;
    border-color: #6eb6ff;
}
QPushButton:pressed {
    background: #1f8bd1;
}
QHeaderView::section {
    background: #202a38;
    color: #dbe7f6;
    border: 0;
    border-right: 1px solid #303a48;
    border-bottom: 1px solid #303a48;
    padding: 7px;
    font-weight: 600;
}
QTableWidget {
    background: #111821;
    color: #e8eef7;
    gridline-color: #263241;
    alternate-background-color: #151e29;
    selection-background-color: #2f80c9;
    selection-color: #ffffff;
}
QStatusBar {
    background: #111821;
    color: #b8c4d6;
}
QMessageBox, QDialog {
    background: #1b2330;
}
QMessageBox QLabel, QDialog QLabel {
    color: #e5edf7;
}
QToolTip {
    color: #f8fbff;
    background-color: #253246;
    border: 1px solid #6eb6ff;
    border-radius: 6px;
    padding: 6px;
}
QScrollBar:vertical {
    background: #101720;
    width: 14px;
    margin: 2px;
    border-radius: 7px;
}
QScrollBar::handle:vertical {
    background: #53657a;
    min-height: 36px;
    border-radius: 6px;
}
QScrollBar::handle:vertical:hover {
    background: #6eb6ff;
}
QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {
    height: 0;
    background: transparent;
}
QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {
    background: transparent;
}
QScrollBar:horizontal {
    background: #101720;
    height: 14px;
    margin: 2px;
    border-radius: 7px;
}
QScrollBar::handle:horizontal {
    background: #53657a;
    min-width: 36px;
    border-radius: 6px;
}
QScrollBar::handle:horizontal:hover {
    background: #6eb6ff;
}
QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal {
    width: 0;
    background: transparent;
}
QScrollBar::add-page:horizontal,
QScrollBar::sub-page:horizontal {
    background: transparent;
}
"""


class Worker(QThread):
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[[], Any]):
        super().__init__()
        self.fn = fn

    def run(self) -> None:
        try:
            self.finished_ok.emit(self.fn())
        except Exception as exc:
            log.exception("Worker failed")
            self.failed.emit(str(exc))


class FileOperationWorker(QThread):
    progress = Signal(str, object, object)
    finished_ok = Signal(object)
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, fn: Callable[[Callable[[str, int, int], None], Callable[[], bool]], Any]):
        super().__init__()
        self.fn = fn
        self.cancel_requested = False

    def cancel(self) -> None:
        self.cancel_requested = True

    def should_cancel(self) -> bool:
        return self.cancel_requested

    def run(self) -> None:
        try:
            self.finished_ok.emit(self.fn(lambda label, done, total: self.progress.emit(label, done, total), self.should_cancel))
        except CopyCancelled:
            log.info("File operation cancelled")
            self.cancelled.emit()
        except Exception as exc:
            log.exception("File operation failed")
            self.failed.emit(str(exc))


class NumericTableItem(QTableWidgetItem):
    def __init__(self, text: str, value: int | float = 0):
        super().__init__(text)
        self.setData(Qt.UserRole, value)

    def __lt__(self, other) -> bool:
        left = self.data(Qt.UserRole)
        right = other.data(Qt.UserRole) if other is not None else None
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            return left < right
        return super().__lt__(other)


class DownloadWorker(QThread):
    progress = Signal(int, object, object)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, models: list[RequiredModel], config: AppConfig):
        super().__init__()
        self.models = models
        self.config = config
        self.cancelled_model_ids: set[int] = set()

    def cancel_model(self, model: RequiredModel) -> None:
        self.cancelled_model_ids.add(id(model))

    def cancel_all(self) -> None:
        self.cancelled_model_ids.update(id(model) for model in self.models)

    def run(self) -> None:
        try:
            downloaded = []
            cancelled = []
            for index, model in enumerate(self.models):
                if not model.download_url:
                    continue
                if id(model) in self.cancelled_model_ids:
                    cancelled.append(model.name)
                    continue
                model.destination_path = destination_for_model(self.config.comfyui_root, model, self.config.preserve_subfolders)

                def report(done: int, total: int, row_index=index) -> None:
                    self.progress.emit(row_index, done, total)

                try:
                    safe_download_model(
                        model.download_url,
                        model.destination_path,
                        expected_sha256=model.download_sha256,
                        expected_size=model.download_size_bytes,
                        progress=report,
                        should_cancel=lambda m=model: id(m) in self.cancelled_model_ids,
                    )
                    downloaded.append(model.name)
                except DownloadCancelled:
                    cancelled.append(model.name)
            self.finished_ok.emit({"downloaded": downloaded, "cancelled": cancelled})
        except Exception as exc:
            log.exception("Download failed")
            self.failed.emit(str(exc))


class OnlineSearchWorker(QThread):
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, models: list[RequiredModel]):
        super().__init__()
        self.models = models

    def run(self) -> None:
        try:
            results = {}
            for model in self.models:
                candidates = search_online_model(model.name)
                if candidates:
                    results[id(model)] = candidates[0]
            self.finished_ok.emit(results)
        except Exception as exc:
            log.exception("Online search failed")
            self.failed.emit(str(exc))


class DropLineEdit(QLineEdit):
    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if urls:
            self.setText(urls[0].toLocalFile())
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        setup_logging()
        self.config = load_config()
        self.index = ModelIndex()
        self.required_models: list[RequiredModel] = []
        self.cache_models: list[CacheModel] = []
        self.sync_models: list[SyncModel] = []
        self.worker: QThread | None = None

        self.setWindowTitle(f"ComfyUI Model Library Manager v{__version__}")
        self.setWindowIcon(QIcon(str(BASE_DIR / "data" / "assets" / "ekaiadesign_logo.ico")))
        self.resize(1200, 780)
        self.setStyleSheet(APP_STYLESHEET)

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.tabs.addTab(self._setup_tab(), "Setup")
        self.tabs.addTab(self._models_sync_tab(), "Models")
        self.tabs.addTab(self._prepare_tab(), "Prepare Workflow")
        self.tabs.addTab(self._tools_tab(), "Tools")
        self.tabs.addTab(self._about_tab(), "About")
        self._setup_operation_progress()
        self._refresh_log_view()

    def _setup_operation_progress(self) -> None:
        self.operation_progress_label = QLabel("")
        self.operation_progress_label.setStyleSheet("color: #dbe7f6;")
        self.operation_progress_label.setVisible(False)
        self.operation_cancel_button = QPushButton("X")
        self.operation_cancel_button.setFixedWidth(26)
        self.operation_cancel_button.setMinimumHeight(20)
        self.operation_cancel_button.setVisible(False)
        self.operation_cancel_button.setToolTip("Stop the current copy/delete operation. Partial copy files are removed.")
        self.operation_cancel_button.setStyleSheet("QPushButton { padding: 0; min-height: 20px; }")
        self.operation_cancel_button.clicked.connect(self._cancel_file_operation)
        self.operation_progress = QProgressBar()
        self.operation_progress.setRange(0, 100)
        self.operation_progress.setValue(0)
        self.operation_progress.setTextVisible(True)
        self.operation_progress.setFixedWidth(260)
        self.operation_progress.setVisible(False)
        self.operation_progress.setToolTip("Shows progress for copy and delete operations.")
        self.statusBar().addPermanentWidget(self.operation_progress_label)
        self.statusBar().addPermanentWidget(self.operation_cancel_button)
        self.statusBar().addPermanentWidget(self.operation_progress)

    def _setup_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)

        heading = QLabel("Choose the two models folders")
        heading_font = QFont(heading.font())
        heading_font.setPointSize(15)
        heading_font.setBold(True)
        heading.setFont(heading_font)
        layout.addWidget(heading)

        subtitle = QLabel("ComfyUI/models is the fast working cache. The library models folder is the safe master copy.")
        subtitle.setStyleSheet("color: #9aa8b9;")
        layout.addWidget(subtitle)

        paths_box = QGroupBox("Folders")
        paths_layout = QGridLayout(paths_box)
        paths_layout.setHorizontalSpacing(12)
        paths_layout.setVerticalSpacing(12)

        comfy_label = QLabel("ComfyUI models")
        self.comfy_path = QLineEdit(self.config.comfyui_path)
        self.comfy_path.setToolTip("Choose the ComfyUI models folder, for example C:/AI/ComfyUI/models.")
        browse = QPushButton("Browse")
        browse.setIcon(self.style().standardIcon(QStyle.SP_DirOpenIcon))
        browse.setToolTip("Select the single ComfyUI models folder used as the SSD working cache.")
        browse.clicked.connect(self._browse_comfyui)
        paths_layout.addWidget(comfy_label, 0, 0)
        paths_layout.addWidget(self.comfy_path, 0, 1)
        paths_layout.addWidget(browse, 0, 2)

        library_label = QLabel("Library models")
        first_library = self.config.model_library_paths[0] if self.config.model_library_paths else ""
        self.library_path = QLineEdit(first_library)
        self.library_path.setToolTip("Choose one library models folder, for example D:/AI_MODELS_LIBRARY/models.")
        browse_library = QPushButton("Browse")
        browse_library.setIcon(self.style().standardIcon(QStyle.SP_DirOpenIcon))
        browse_library.setToolTip("Select the single HDD/external models folder used as the master library.")
        browse_library.clicked.connect(self._browse_library)
        paths_layout.addWidget(library_label, 1, 0)
        paths_layout.addWidget(self.library_path, 1, 1)
        paths_layout.addWidget(browse_library, 1, 2)
        paths_layout.setColumnStretch(1, 1)
        layout.addWidget(paths_box)

        actions_box = QGroupBox("Actions")
        actions_layout = QVBoxLayout(actions_box)
        db_label = QLabel(f"Database: {self.index.db_path}")
        db_label.setStyleSheet("color: #9aa8b9;")
        actions_layout.addWidget(db_label)

        actions = QHBoxLayout()
        save = QPushButton("Save configuration")
        test = QPushButton("Test paths")
        reindex = QPushButton("Reindex library")
        open_app = QPushButton("Open app folder")
        open_logs = QPushButton("Open logs folder")
        save.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        test.setIcon(self.style().standardIcon(QStyle.SP_DialogApplyButton))
        reindex.setIcon(self.style().standardIcon(QStyle.SP_BrowserReload))
        open_app.setIcon(self.style().standardIcon(QStyle.SP_DirOpenIcon))
        open_logs.setIcon(self.style().standardIcon(QStyle.SP_FileIcon))
        save.setToolTip("Save both selected models folders and current settings next to the app.")
        test.setToolTip("Check that both folders exist and create standard ComfyUI model subfolders if needed.")
        reindex.setToolTip("Scan the library models folder and rebuild the SQLite model index.")
        open_app.setToolTip("Open the portable application folder.")
        open_logs.setToolTip("Open the logs folder.")
        save.clicked.connect(self._save_from_setup)
        test.clicked.connect(self._test_paths)
        reindex.clicked.connect(self._reindex_libraries)
        open_app.clicked.connect(lambda: self._open_folder(BASE_DIR))
        open_logs.clicked.connect(lambda: self._open_folder(LOGS_DIR))
        for button in (save, test, reindex, open_app, open_logs):
            actions.addWidget(button)
        actions.addStretch(1)
        actions_layout.addLayout(actions)
        layout.addWidget(actions_box)

        self.setup_status = QLabel("")
        self.setup_status.setStyleSheet("color: #7dd3fc;")
        layout.addWidget(self.setup_status)
        layout.addStretch(1)
        return tab

    def _models_sync_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        heading = QLabel("Models comparison")
        heading_font = QFont(heading.font())
        heading_font.setPointSize(15)
        heading_font.setBold(True)
        heading.setFont(heading_font)
        layout.addWidget(heading)

        subtitle = QLabel("Compare the two configured models folders, copy models in either direction, and safely clear ComfyUI copies.")
        subtitle.setStyleSheet("color: #9aa8b9;")
        layout.addWidget(subtitle)

        controls_box = QGroupBox("Controls")
        controls_layout = QVBoxLayout(controls_box)

        buttons = QHBoxLayout()
        compare = QPushButton("Compare Models folders")
        copy_to_library = QPushButton("Copy selected ComfyUI -> Library")
        copy_to_comfyui = QPushButton("Copy selected Library -> ComfyUI")
        delete_from_comfyui = QPushButton("Delete selected from ComfyUI")
        compare.setIcon(self.style().standardIcon(QStyle.SP_BrowserReload))
        copy_to_library.setIcon(self.style().standardIcon(QStyle.SP_ArrowUp))
        copy_to_comfyui.setIcon(self.style().standardIcon(QStyle.SP_ArrowDown))
        delete_from_comfyui.setIcon(self.style().standardIcon(QStyle.SP_TrashIcon))
        compare.setToolTip("Scan both models folders and show where each model exists.")
        copy_to_library.setToolTip("Copy selected models from ComfyUI/models to the library models folder.")
        copy_to_comfyui.setToolTip("Copy selected models from the library models folder to ComfyUI/models.")
        delete_from_comfyui.setToolTip("Delete selected ComfyUI copies only when a matching library copy exists.")
        compare.clicked.connect(self._compare_models_folders)
        copy_to_library.clicked.connect(self._copy_selected_to_library)
        copy_to_comfyui.clicked.connect(self._copy_selected_to_comfyui)
        delete_from_comfyui.clicked.connect(self._delete_selected_sync_from_comfyui)
        buttons.addWidget(compare)
        buttons.addWidget(copy_to_library)
        buttons.addWidget(copy_to_comfyui)
        buttons.addWidget(delete_from_comfyui)
        buttons.addStretch(1)
        controls_layout.addLayout(buttons)

        filters = QHBoxLayout()
        self.sync_filter = QComboBox()
        self.sync_filter.addItems(["Show all", "Only in ComfyUI", "Only in library", "In both", "Conflicts"])
        self.sync_filter.setToolTip("Filter the comparison table by model location or conflict state.")
        self.sync_filter.currentIndexChanged.connect(self._populate_sync_table)
        self.sync_search = QLineEdit()
        self.sync_search.setPlaceholderText("Search model name or path...")
        self.sync_search.setToolTip("Type part of a model filename or path to find it quickly.")
        self.sync_search.setMinimumWidth(520)
        self.sync_search.textChanged.connect(self._populate_sync_table)
        filters.addWidget(QLabel("Filter:"))
        filters.addWidget(self.sync_filter)
        filters.addWidget(QLabel("Search:"))
        filters.addWidget(self.sync_search, 1)
        filters.addStretch(1)
        controls_layout.addLayout(filters)
        layout.addWidget(controls_box)

        self.sync_summary = QLabel("Models summary: not compared")
        self.sync_summary.setStyleSheet("color: #dbe7f6; font-weight: 600;")
        layout.addWidget(self.sync_summary)
        self.sync_table = QTableWidget(0, 13)
        self.sync_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.sync_table.setAlternatingRowColors(True)
        self.sync_table.setHorizontalHeaderLabels(
            [
                "Status",
                "Model",
                "Type",
                "ComfyUI size",
                "Library size",
                "Action",
                "Confidence",
                "Source",
                "Suggested folder",
                "Folder check",
                "Relative path",
                "ComfyUI path",
                "Library path",
            ]
        )
        self.sync_table.horizontalHeader().setStretchLastSection(True)
        self.sync_table.setSortingEnabled(True)
        layout.addWidget(self.sync_table)
        return tab

    def _prepare_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        self.workflow_path = DropLineEdit()
        self.workflow_path.setToolTip("Choose or drop a ComfyUI workflow JSON, PNG, or WebP with embedded workflow metadata.")
        browse = QPushButton("Workflow / image")
        browse.setIcon(self.style().standardIcon(QStyle.SP_FileDialogContentsView))
        browse.setToolTip("Select a workflow JSON or an image containing ComfyUI metadata.")
        browse.clicked.connect(self._browse_workflow)
        row.addWidget(self.workflow_path)
        row.addWidget(browse)
        layout.addLayout(row)

        self.workflow_text = QTextEdit()
        self.workflow_text.setPlaceholderText("Paste ComfyUI JSON here, or choose a workflow/image file above.")
        self.workflow_text.setMaximumHeight(120)
        layout.addWidget(self.workflow_text)

        buttons = QHBoxLayout()
        analyze = QPushButton("Analyze workflow")
        search_online = QPushButton("Search missing models online")
        add_url = QPushButton("Add URL to selected")
        copy_missing = QPushButton("Copy missing models")
        download_missing = QPushButton("Download downloadable models")
        export = QPushButton("Export workflow model report")
        analyze.setIcon(self.style().standardIcon(QStyle.SP_BrowserReload))
        search_online.setIcon(self.style().standardIcon(QStyle.SP_FileDialogDetailedView))
        add_url.setIcon(self.style().standardIcon(QStyle.SP_FileDialogContentsView))
        copy_missing.setIcon(self.style().standardIcon(QStyle.SP_ArrowDown))
        download_missing.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        export.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        analyze.setToolTip("Detect which model files this workflow requires.")
        search_online.setToolTip("Search Hugging Face and GitHub for workflow models missing from both ComfyUI and the library.")
        add_url.setToolTip("Paste a direct download URL for the selected workflow model when online search cannot find it.")
        copy_missing.setToolTip("Copy required models found in the library into ComfyUI/models.")
        download_missing.setToolTip("Download every missing workflow model that has an available online URL.")
        export.setToolTip("Export the workflow model analysis as a JSON report.")
        analyze.clicked.connect(self._analyze_workflow)
        search_online.clicked.connect(self._search_missing_models_online)
        add_url.clicked.connect(self._add_manual_download_url)
        copy_missing.clicked.connect(self._copy_missing_models)
        download_missing.clicked.connect(self._download_workflow_models)
        export.clicked.connect(self._export_workflow_report)
        buttons.addWidget(analyze)
        buttons.addWidget(search_online)
        buttons.addWidget(add_url)
        buttons.addWidget(copy_missing)
        buttons.addWidget(download_missing)
        buttons.addWidget(export)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.workflow_summary = QLabel("Workflow summary: no workflow analyzed")
        layout.addWidget(self.workflow_summary)
        self.required_table = QTableWidget(0, 15)
        self.required_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.required_table.setAlternatingRowColors(True)
        self.required_table.setHorizontalHeaderLabels(
            [
                "Status",
                "Model",
                "Type",
                "Workflow node",
                "Suggested folder",
                "In ComfyUI",
                "In library",
                "Download",
                "Download size",
                "Library source",
                "Destination",
                "Online source",
                "Confidence",
                "Download URL",
                "Field",
            ]
        )
        self.required_table.horizontalHeader().setStretchLastSection(True)
        self.required_table.setSortingEnabled(True)
        layout.addWidget(self.required_table)
        return tab

    def _cache_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        buttons = QHBoxLayout()
        scan = QPushButton("Scan ComfyUI models")
        compare = QPushButton("Compare with library")
        backup = QPushButton("Backup selected to library")
        delete = QPushButton("Delete selected from ComfyUI cache")
        export = QPushButton("Export cache report")
        scan.setIcon(self.style().standardIcon(QStyle.SP_BrowserReload))
        compare.setIcon(self.style().standardIcon(QStyle.SP_DialogApplyButton))
        backup.setIcon(self.style().standardIcon(QStyle.SP_ArrowUp))
        delete.setIcon(self.style().standardIcon(QStyle.SP_TrashIcon))
        export.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        scan.clicked.connect(self._scan_cache)
        compare.clicked.connect(self._compare_cache)
        backup.clicked.connect(self._backup_selected_cache)
        delete.clicked.connect(self._delete_selected_cache)
        export.clicked.connect(self._export_cache_report)
        for button in (scan, compare, backup, delete, export):
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        filters = QHBoxLayout()
        self.cache_filter = QComboBox()
        self.cache_filter.addItems(["Show all", "Only backed up", "Only not backed up", "Only safe to delete", "Only conflicts"])
        self.cache_filter.currentIndexChanged.connect(self._populate_cache_table)
        filters.addWidget(QLabel("Filter:"))
        filters.addWidget(self.cache_filter)
        filters.addStretch(1)
        layout.addLayout(filters)

        self.cache_summary = QLabel("ComfyUI cache summary: not scanned")
        layout.addWidget(self.cache_summary)
        self.cache_table = QTableWidget(0, 9)
        self.cache_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.cache_table.setAlternatingRowColors(True)
        self.cache_table.setHorizontalHeaderLabels(
            ["Status", "Model", "Type", "Path", "Size", "In library", "Size match", "Safe", "Action"]
        )
        self.cache_table.horizontalHeader().setStretchLastSection(True)
        self.cache_table.setSortingEnabled(True)
        layout.addWidget(self.cache_table)
        return tab

    def _tools_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)

        heading = QLabel("Tools")
        heading_font = QFont(heading.font())
        heading_font.setPointSize(15)
        heading_font.setBold(True)
        heading.setFont(heading_font)
        layout.addWidget(heading)

        subtitle = QLabel("Reports, app settings, and logs in one maintenance panel.")
        subtitle.setStyleSheet("color: #9aa8b9;")
        layout.addWidget(subtitle)

        storage_box = QGroupBox("Storage overview")
        storage_layout = QVBoxLayout(storage_box)
        storage_header = QHBoxLayout()
        self.storage_summary = QLabel("Storage summary: not scanned")
        self.storage_summary.setStyleSheet("color: #dbe7f6; font-weight: 600;")
        refresh_storage = QPushButton("Refresh storage")
        refresh_storage.setIcon(self.style().standardIcon(QStyle.SP_BrowserReload))
        refresh_storage.setToolTip("Scan the configured ComfyUI/models and library models folders and calculate model disk usage.")
        refresh_storage.clicked.connect(self._refresh_storage_overview)
        storage_header.addWidget(self.storage_summary, 1)
        storage_header.addWidget(refresh_storage)
        storage_layout.addLayout(storage_header)

        storage_bars = QGridLayout()
        self.comfy_storage_label = QLabel("ComfyUI: -")
        self.library_storage_label = QLabel("Library: -")
        self.comfy_storage_bar = QProgressBar()
        self.library_storage_bar = QProgressBar()
        for bar in (self.comfy_storage_bar, self.library_storage_bar):
            bar.setRange(0, 100)
            bar.setValue(0)
            bar.setTextVisible(True)
            bar.setFormat("")
        self.comfy_storage_bar.setStyleSheet("QProgressBar::chunk { background: #3FA7D6; border-radius: 5px; }")
        self.library_storage_bar.setStyleSheet("QProgressBar::chunk { background: #79C99E; border-radius: 5px; }")
        self.comfy_storage_bar.setToolTip("ComfyUI/models total size relative to the larger configured folder.")
        self.library_storage_bar.setToolTip("Library models total size relative to the larger configured folder.")
        storage_bars.addWidget(self.comfy_storage_label, 0, 0)
        storage_bars.addWidget(self.comfy_storage_bar, 0, 1)
        storage_bars.addWidget(self.library_storage_label, 1, 0)
        storage_bars.addWidget(self.library_storage_bar, 1, 1)
        storage_bars.setColumnStretch(1, 1)
        storage_layout.addLayout(storage_bars)

        self.storage_type_table = QTableWidget(0, 5)
        self.storage_type_table.setAlternatingRowColors(True)
        self.storage_type_table.setSortingEnabled(True)
        self.storage_type_table.setHorizontalHeaderLabels(["Type", "ComfyUI", "Library", "Difference", "Models"])
        self.storage_type_table.horizontalHeader().setStretchLastSection(True)
        self.storage_type_table.setMaximumHeight(190)
        self.storage_type_table.setToolTip("Model size grouped by detected type. Difference is Library minus ComfyUI.")
        storage_layout.addWidget(self.storage_type_table)
        layout.addWidget(storage_box)

        top_row = QHBoxLayout()
        top_row.setSpacing(14)

        reports_box = QGroupBox("Reports")
        reports_layout = QVBoxLayout(reports_box)
        reports_label = QLabel(f"Reports folder: {REPORTS_DIR}")
        reports_label.setWordWrap(True)
        reports_label.setStyleSheet("color: #9aa8b9;")
        open_reports = QPushButton("Open reports folder")
        open_reports.setIcon(self.style().standardIcon(QStyle.SP_DirOpenIcon))
        open_reports.setToolTip("Open the folder where JSON workflow and cache reports are saved.")
        open_reports.clicked.connect(lambda: self._open_folder(REPORTS_DIR))
        reports_layout.addWidget(reports_label)
        reports_layout.addWidget(open_reports)
        reports_layout.addStretch(1)

        updates_box = QGroupBox("Updates")
        updates_layout = QVBoxLayout(updates_box)
        self.update_status_label = QLabel(f"Current version: {__version__}")
        self.update_status_label.setWordWrap(True)
        self.update_status_label.setStyleSheet("color: #9aa8b9;")
        check_updates = QPushButton("Check for updates")
        check_updates.setIcon(self.style().standardIcon(QStyle.SP_BrowserReload))
        check_updates.setToolTip("Check GitHub Releases for a newer version and install it after confirmation.")
        check_updates.clicked.connect(self._check_for_updates)
        updates_layout.addWidget(self.update_status_label)
        updates_layout.addWidget(check_updates)
        updates_layout.addStretch(1)

        settings_box = QGroupBox("Settings / Advanced")
        form = QFormLayout(settings_box)
        self.cache_limit = QSpinBox()
        self.cache_limit.setRange(1, 100000)
        self.cache_limit.setValue(self.config.cache_limit_gb)
        self.cache_limit.setToolTip("Target SSD cache size in GB. This is informational for now.")
        self.hash_mode = QComboBox()
        self.hash_mode.addItems(["size_mtime_first", "full_hash"])
        self.hash_mode.setCurrentText(self.config.hash_mode)
        self.hash_mode.setToolTip("Use quick size checks, or full SHA256 verification for slower but stronger checks.")
        self.preserve_subfolders = QCheckBox()
        self.preserve_subfolders.setChecked(self.config.preserve_subfolders)
        self.preserve_subfolders.setToolTip("Keep subfolders like checkpoints, loras, and vae when copying models.")
        self.use_recycle_bin = QCheckBox()
        self.use_recycle_bin.setChecked(self.config.use_recycle_bin)
        self.use_recycle_bin.setToolTip("Send deleted ComfyUI models to the Windows Recycle Bin when possible.")
        self.force_delete = QCheckBox("Allow deleting SSD models without verified backup")
        self.force_delete.setChecked(self.config.allow_force_delete_without_backup)
        self.force_delete.setToolTip("Advanced safety override. Leave disabled unless you are completely sure.")
        save = QPushButton("Save settings")
        save.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        save.setToolTip("Save the current folders and advanced options.")
        save.clicked.connect(self._save_from_setup)
        profile = QPushButton("Save current paths as profile")
        profile.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        profile.setToolTip("Save the current folder setup as a named profile.")
        profile.clicked.connect(self._save_profile_dialog)
        form.addRow("Cache limit GB", self.cache_limit)
        form.addRow("Hash mode", self.hash_mode)
        form.addRow("Preserve subfolders", self.preserve_subfolders)
        form.addRow("Use recycle bin", self.use_recycle_bin)
        form.addRow("Advanced", self.force_delete)
        form.addRow(save, profile)

        top_row.addWidget(reports_box, 1)
        top_row.addWidget(updates_box, 1)
        top_row.addWidget(settings_box, 2)
        layout.addLayout(top_row)

        logs_box = QGroupBox("Logs")
        logs_layout = QVBoxLayout(logs_box)
        refresh = QPushButton("Refresh logs")
        refresh.setIcon(self.style().standardIcon(QStyle.SP_BrowserReload))
        refresh.setToolTip("Reload the latest app log messages.")
        refresh.clicked.connect(self._refresh_log_view)
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(260)
        logs_layout.addWidget(refresh)
        logs_layout.addWidget(self.log_view, 1)
        layout.addWidget(logs_box, 1)
        return tab

    def _about_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(16)
        layout.setAlignment(Qt.AlignCenter)

        panel = QGroupBox("")
        panel.setMaximumWidth(720)
        panel.setStyleSheet(
            """
            QGroupBox {
                background: #1b2330;
                border: 1px solid #3a4658;
                border-radius: 16px;
                margin-top: 0;
                padding: 30px;
            }
            """
        )
        panel_layout = QVBoxLayout(panel)
        panel_layout.setAlignment(Qt.AlignCenter)
        panel_layout.setSpacing(12)

        logo = QLabel()
        logo.setAlignment(Qt.AlignCenter)
        logo_path = BASE_DIR / "data" / "assets" / "ekaiadesign_logo.png"
        pixmap = QPixmap(str(logo_path))
        if not pixmap.isNull():
            logo.setPixmap(pixmap.scaled(112, 112, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            logo.setText("Ekaiadesign")
        logo.setToolTip("Ekaiadesign logo")

        app_name = QLabel(f"ComfyUI Model Library Manager v{__version__}")
        app_name.setAlignment(Qt.AlignCenter)
        app_font = QFont(app_name.font())
        app_font.setPointSize(20)
        app_font.setBold(True)
        app_name.setFont(app_font)

        tagline = QLabel("Portable model library and SSD cache manager for ComfyUI")
        tagline.setAlignment(Qt.AlignCenter)
        tagline.setWordWrap(True)
        tagline.setStyleSheet("color: #9fb0c4;")

        title = QLabel("Created by Edu León")
        title.setAlignment(Qt.AlignCenter)
        title_font = QFont(title.font())
        title_font.setPointSize(13)
        title_font.setBold(True)
        title.setFont(title_font)

        website = QLabel('<a href="https://ekaiadesign.com">Ekaiadesign.com</a>')
        website.setAlignment(Qt.AlignCenter)
        website.setOpenExternalLinks(True)
        website.setToolTip("Open Ekaiadesign.com")
        website.setStyleSheet(
            """
            QLabel {
                color: #7dd3fc;
                padding: 4px;
            }
            QLabel:hover {
                color: #bae6fd;
            }
            """
        )

        description = QLabel(
            "Designed to keep your ComfyUI SSD folder lean while preserving a clean master library. "
            "Analyze workflows, compare model locations, copy safely, and avoid accidental data loss."
        )
        description.setAlignment(Qt.AlignCenter)
        description.setWordWrap(True)
        description.setMaximumWidth(560)
        description.setStyleSheet("color: #cbd5e1; line-height: 145%;")

        year = QLabel("2026")
        year.setAlignment(Qt.AlignCenter)
        year_font = QFont(year.font())
        year_font.setPointSize(11)
        year.setFont(year_font)
        year.setStyleSheet("color: #9fb0c4;")

        layout.addStretch(1)
        panel_layout.addWidget(logo)
        panel_layout.addSpacing(10)
        panel_layout.addWidget(app_name)
        panel_layout.addWidget(tagline)
        panel_layout.addSpacing(12)
        panel_layout.addWidget(description)
        panel_layout.addSpacing(18)
        panel_layout.addWidget(title)
        panel_layout.addWidget(website)
        panel_layout.addWidget(year)
        layout.addWidget(panel, alignment=Qt.AlignCenter)
        layout.addStretch(1)
        return tab

    def _browse_comfyui(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Choose ComfyUI models folder")
        if path:
            self.comfy_path.setText(path)

    def _browse_library(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Choose library models folder")
        if path:
            self.library_path.setText(path)

    def _browse_workflow(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose workflow", "", "ComfyUI workflows (*.json *.png *.webp);;All files (*.*)")
        if path:
            self.workflow_path.setText(path)

    def _save_from_setup(self) -> None:
        self.config.comfyui_path = self.comfy_path.text().strip()
        library_path = self.library_path.text().strip()
        self.config.model_library_paths = [library_path] if library_path else []
        self.config.cache_limit_gb = self.cache_limit.value()
        self.config.hash_mode = self.hash_mode.currentText()
        self.config.preserve_subfolders = self.preserve_subfolders.isChecked()
        self.config.use_recycle_bin = self.use_recycle_bin.isChecked()
        self.config.allow_force_delete_without_backup = self.force_delete.isChecked()
        save_config(self.config)
        self.setup_status.setText("Configuration saved.")

    def _save_profile_dialog(self) -> None:
        name, ok = QInputDialog.getText(self, "Profile name", "Profile name:")
        if ok and name.strip():
            self._save_from_setup()
            path = save_profile(name.strip(), self.config)
            QMessageBox.information(self, "Profile saved", f"Saved profile:\n{path}")

    def _check_for_updates(self) -> None:
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "Busy", "An operation is already running.")
            return
        self.update_status_label.setText(f"Current version: {__version__}\nChecking GitHub Releases...")
        self.statusBar().showMessage("Checking for updates...")
        self.worker = Worker(lambda: check_latest_release(__version__))
        self.worker.finished_ok.connect(self._update_check_done)
        self.worker.failed.connect(self._worker_failed)
        self.worker.start()

    def _update_check_done(self, info: UpdateInfo) -> None:
        self.statusBar().showMessage("Ready", 3000)
        self._refresh_log_view()
        latest_text = info.latest_version.lstrip("vV")
        self.update_status_label.setText(f"Current version: {__version__}\nLatest version: {latest_text}")
        if not info.is_newer:
            QMessageBox.information(self, "Updates", "You are already using the latest version.")
            return
        if not info.download_url:
            QMessageBox.warning(
                self,
                "Update unavailable",
                f"A newer version exists ({info.latest_version}), but no downloadable update archive was found.",
            )
            return
        if getattr(sys, "frozen", False) and info.is_source_archive:
            QMessageBox.warning(
                self,
                "Portable update unavailable",
                (
                    f"A newer version exists ({info.latest_version}), but the GitHub release does not include "
                    "a portable .zip asset. Upload a portable release zip to GitHub Releases before updating "
                    "the EXE build from inside the app."
                ),
            )
            return

        size_text = human_size(info.asset_size) if info.asset_size else "unknown size"
        answer = QMessageBox.question(
            self,
            "Update available",
            (
                f"Version {info.latest_version} is available.\n\n"
                f"Release: {info.release_name}\n"
                f"Download: {info.asset_name} ({size_text})\n\n"
                "Download this update now?"
            ),
        )
        if answer != QMessageBox.Yes:
            return
        self._download_update(info)

    def _download_update(self, info: UpdateInfo) -> None:
        updates_dir = BASE_DIR / "updates"
        destination = updates_dir / safe_update_filename(info.asset_name)
        self._run_file_operation(
            "Downloading update...",
            lambda report, should_cancel: download_update(
                info,
                destination,
                progress=lambda done, total: report(f"Downloading update: {info.asset_name}", done, total),
                should_cancel=should_cancel,
            ),
            lambda update_zip: self._update_download_done(update_zip, info),
        )

    def _update_download_done(self, update_zip: Path, info: UpdateInfo) -> None:
        launcher = write_update_launcher(update_zip, BASE_DIR, os.getpid())
        answer = QMessageBox.question(
            self,
            "Install update",
            (
                f"Version {info.latest_version} has been downloaded.\n\n"
                "The app will close, apply the update, and reopen automatically.\n\n"
                "Install now?"
            ),
        )
        if answer != QMessageBox.Yes:
            QMessageBox.information(self, "Update downloaded", f"The update was downloaded here:\n{update_zip}")
            return
        popen_kwargs = {"cwd": str(BASE_DIR)}
        if sys.platform.startswith("win"):
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE
        subprocess.Popen(["cmd", "/c", str(launcher)], **popen_kwargs)
        app = QApplication.instance()
        if app:
            app.quit()

    def _test_paths(self) -> None:
        self._save_from_setup()
        messages = []
        if not self.config.comfyui_path:
            messages.append("Choose the ComfyUI models folder first.")
            QMessageBox.information(self, "Path test", "\n".join(messages))
            return
        comfy = self.config.comfyui_models_dir
        if not comfy.exists():
            answer = QMessageBox.question(
                self,
                "Create ComfyUI models folder?",
                "I cannot find this ComfyUI models folder. Create the standard model folders now?",
            )
            if answer == QMessageBox.Yes:
                create_comfyui_model_dirs(Path(self.config.comfyui_path))
                messages.append("Created ComfyUI model folders.")
            else:
                messages.append("Choose another ComfyUI models folder or create it manually.")
        else:
            messages.append("ComfyUI models folder looks OK.")
        for lib in self.config.library_roots:
            messages.append(f"{lib}: {'available' if lib.exists() else 'not available'}")
        QMessageBox.information(self, "Path test", "\n".join(messages))

    def _refresh_storage_overview(self) -> None:
        self._save_from_setup()
        if not self.config.comfyui_path and not self.config.library_roots:
            QMessageBox.information(self, "Storage overview", "Choose the ComfyUI and library models folders first.")
            return
        self._run_worker(self._collect_storage_overview, self._storage_overview_done)

    def _collect_storage_overview(self) -> dict[str, object]:
        comfy_models = scan_models_root(self.config.comfyui_models_dir)
        library_models = []
        for root in self.config.library_roots:
            library_models.extend(scan_models_root(root))
        return {
            "comfy": self._summarize_storage_models(comfy_models),
            "library": self._summarize_storage_models(library_models),
        }

    def _summarize_storage_models(self, models) -> dict[str, object]:
        by_type: dict[str, dict[str, int]] = {}
        total = 0
        for model in models:
            total += model.size_bytes
            entry = by_type.setdefault(model.model_type, {"size": 0, "count": 0})
            entry["size"] += model.size_bytes
            entry["count"] += 1
        return {"total": total, "count": len(models), "by_type": by_type}

    def _storage_overview_done(self, stats: dict[str, object]) -> None:
        comfy = stats["comfy"]
        library = stats["library"]
        comfy_total = int(comfy["total"])
        library_total = int(library["total"])
        comfy_count = int(comfy["count"])
        library_count = int(library["count"])
        self.storage_summary.setText(
            f"Storage summary: ComfyUI {self._storage_size_text(comfy_total)} in {comfy_count} model(s) | "
            f"Library {self._storage_size_text(library_total)} in {library_count} model(s)"
        )
        self.comfy_storage_label.setText(f"ComfyUI: {self._storage_size_text(comfy_total)}")
        self.library_storage_label.setText(f"Library: {self._storage_size_text(library_total)}")
        max_total = max(comfy_total, library_total, 1)
        self._set_storage_bar(self.comfy_storage_bar, comfy_total, max_total)
        self._set_storage_bar(self.library_storage_bar, library_total, max_total)
        self._populate_storage_type_table(comfy["by_type"], library["by_type"])

    def _set_storage_bar(self, bar: QProgressBar, value: int, maximum: int) -> None:
        percent = int(value * 100 / maximum) if maximum else 0
        bar.setRange(0, 100)
        bar.setValue(max(0, min(100, percent)))
        bar.setFormat(f"{self._storage_size_text(value)}")

    def _populate_storage_type_table(self, comfy_by_type: dict[str, dict[str, int]], library_by_type: dict[str, dict[str, int]]) -> None:
        self.storage_type_table.setSortingEnabled(False)
        types = sorted(
            set(comfy_by_type) | set(library_by_type),
            key=lambda key: (comfy_by_type.get(key, {}).get("size", 0) + library_by_type.get(key, {}).get("size", 0)),
            reverse=True,
        )
        self.storage_type_table.setRowCount(len(types))
        for row, model_type in enumerate(types):
            comfy_size = comfy_by_type.get(model_type, {}).get("size", 0)
            library_size = library_by_type.get(model_type, {}).get("size", 0)
            comfy_count = comfy_by_type.get(model_type, {}).get("count", 0)
            library_count = library_by_type.get(model_type, {}).get("count", 0)
            diff = library_size - comfy_size
            type_item = QTableWidgetItem(model_type)
            self._style_type_item(type_item, model_type)
            self.storage_type_table.setItem(row, 0, type_item)
            self.storage_type_table.setItem(row, 1, NumericTableItem(self._storage_size_text(comfy_size), comfy_size))
            self.storage_type_table.setItem(row, 2, NumericTableItem(self._storage_size_text(library_size), library_size))
            diff_text = self._storage_size_text(abs(diff))
            if diff > 0:
                diff_text = f"+{diff_text} in library"
            elif diff < 0:
                diff_text = f"+{diff_text} in ComfyUI"
            else:
                diff_text = "Balanced"
            diff_item = NumericTableItem(diff_text, diff)
            if diff > 0:
                diff_item.setForeground(QBrush(QColor("#AFF4C6")))
            elif diff < 0:
                diff_item.setForeground(QBrush(QColor("#AEE7FF")))
            self.storage_type_table.setItem(row, 3, diff_item)
            self.storage_type_table.setItem(row, 4, NumericTableItem(f"{comfy_count} / {library_count}", comfy_count + library_count))
        self.storage_type_table.resizeColumnsToContents()
        self.storage_type_table.setSortingEnabled(True)

    def _storage_size_text(self, size: int) -> str:
        return human_size(size) or "0 B"

    def _reindex_libraries(self) -> None:
        self._save_from_setup()
        self._run_worker(lambda: self.index.rebuild_index(self.config.library_roots), lambda count: self.setup_status.setText(f"Indexed {count} models."))

    def _compare_models_folders(self) -> None:
        self._save_from_setup()
        self._run_worker(
            lambda: compare_comfyui_and_libraries(self.config, verify_hash=self.config.hash_mode == "full_hash"),
            self._sync_done,
        )

    def _sync_done(self, models: list[SyncModel]) -> None:
        self.sync_models = models
        self._populate_sync_table()

    def _copy_paths_with_progress(
        self,
        operations: list[tuple[Path, Path, str]],
        verify_hash: bool,
        report: Callable[[str, int, int], None],
        should_cancel: Callable[[], bool],
    ) -> list[Path]:
        total_bytes = sum(source.stat().st_size for source, _destination, _label in operations if source.exists())
        progress_total = max(total_bytes, 1)
        copied: list[Path] = []
        completed_bytes = 0
        report("Preparing copy...", 0, progress_total)
        for index, (source, destination, label) in enumerate(operations, start=1):
            if should_cancel():
                raise CopyCancelled("Copy cancelled by user.")
            size = source.stat().st_size
            prefix = f"Copying {index}/{len(operations)}: {label}"

            def copy_progress(done: int, _total: int, base=completed_bytes, source_size=size, name=prefix) -> None:
                report(name, base + min(done, source_size), progress_total)

            copied.append(
                safe_copy_model(
                    source,
                    destination,
                    verify_hash=verify_hash,
                    progress=copy_progress,
                    should_cancel=should_cancel,
                )
            )
            completed_bytes += size
            report(f"Copied {index}/{len(operations)}: {label}", completed_bytes, progress_total)
        return copied

    def _delete_cache_models_with_progress(
        self,
        models: list[CacheModel],
        report: Callable[[str, int, int], None],
        should_cancel: Callable[[], bool],
    ) -> int:
        total = max(len(models), 1)
        report("Preparing delete...", 0, total)
        for index, model in enumerate(models, start=1):
            if should_cancel():
                raise CopyCancelled("Delete cancelled by user.")
            report(f"Deleting {index}/{len(models)}: {model.filename}", index - 1, total)
            delete_cache_model(model, self.config)
            report(f"Deleted {index}/{len(models)}: {model.filename}", index, total)
        return len(models)

    def _backup_cache_models_with_progress(
        self,
        models: list[CacheModel],
        library: Path,
        verify_hash: bool,
        report: Callable[[str, int, int], None],
        should_cancel: Callable[[], bool],
    ) -> list[Path]:
        total_bytes = sum(model.size_bytes for model in models)
        progress_total = max(total_bytes, 1)
        copied: list[Path] = []
        completed_bytes = 0
        report("Preparing backup...", 0, progress_total)
        for index, model in enumerate(models, start=1):
            if should_cancel():
                raise CopyCancelled("Backup cancelled by user.")
            size = model.size_bytes
            prefix = f"Backing up {index}/{len(models)}: {model.filename}"

            def copy_progress(done: int, _total: int, base=completed_bytes, source_size=size, name=prefix) -> None:
                report(name, base + min(done, source_size), progress_total)

            copied.append(
                backup_cache_model(
                    model,
                    library,
                    verify_hash=verify_hash,
                    progress=copy_progress,
                    should_cancel=should_cancel,
                )
            )
            completed_bytes += size
            report(f"Backed up {index}/{len(models)}: {model.filename}", completed_bytes, progress_total)
        return copied

    def _copy_selected_to_library(self) -> None:
        selected = [model for model in self._selected_sync_models() if model.comfyui_path]
        if not selected:
            QMessageBox.information(self, "Copy to library", "Select models that exist in ComfyUI.")
            return
        if not self.config.library_roots:
            QMessageBox.warning(self, "No library", "Choose the library models folder first.")
            return
        library = self.config.library_roots[0]
        operations = [(model.comfyui_path, library / model.relative_path, model.filename) for model in selected if model.comfyui_path]
        self._run_file_operation(
            "Copying to library...",
            lambda report, should_cancel: self._copy_paths_with_progress(operations, self.config.hash_mode == "full_hash", report, should_cancel),
            lambda paths: self._copy_sync_done(paths, "library"),
        )

    def _copy_selected_to_comfyui(self) -> None:
        selected = [model for model in self._selected_sync_models() if model.library_path]
        if not selected:
            QMessageBox.information(self, "Copy to ComfyUI", "Select models that exist in the library.")
            return
        operations = [
            (model.library_path, self.config.comfyui_models_dir / model.relative_path, model.filename)
            for model in selected
            if model.library_path
        ]
        self._run_file_operation(
            "Copying to ComfyUI...",
            lambda report, should_cancel: self._copy_paths_with_progress(operations, self.config.hash_mode == "full_hash", report, should_cancel),
            lambda paths: self._copy_sync_done(paths, "ComfyUI"),
        )

    def _copy_sync_done(self, paths: list[Path], destination_name: str) -> None:
        QMessageBox.information(self, "Copy complete", f"Copied {len(paths)} models to {destination_name}.")
        self._compare_models_folders()

    def _delete_selected_sync_from_comfyui(self) -> None:
        selected = self._selected_sync_models()
        if not selected:
            QMessageBox.information(self, "Delete from ComfyUI", "Select one or more models first.")
            return

        safe_models = [model for model in selected if model.comfyui_path and (model.status == "IN_BOTH" or self.config.allow_force_delete_without_backup)]
        blocked = [model for model in selected if model not in safe_models]
        if blocked:
            QMessageBox.warning(
                self,
                "Not safe to delete",
                "Some selected models are not safely backed up in the library. Only models marked 'In both' can be deleted by default.",
            )
            if not safe_models:
                return

        cache_models = [
            CacheModel(
                filename=model.filename,
                model_type=model.model_type,
                comfyui_path=model.comfyui_path,
                relative_path=model.relative_path,
                size_bytes=model.comfyui_size or 0,
                modified_time=model.comfyui_path.stat().st_mtime if model.comfyui_path and model.comfyui_path.exists() else 0,
                exists_in_library=model.library_path is not None,
                library_match_path=model.library_path,
                size_matches=model.size_matches,
                backup_status="READY_BACKED_UP" if model.status == "IN_BOTH" else "UNKNOWN",
                safe_to_delete=model.status == "IN_BOTH",
                recommended_action="Delete from ComfyUI",
            )
            for model in safe_models
            if model.comfyui_path
        ]
        if not self._confirm_delete(cache_models):
            return

        self._run_file_operation(
            "Deleting from ComfyUI...",
            lambda report, should_cancel: self._delete_cache_models_with_progress(cache_models, report, should_cancel),
            lambda count: self._delete_sync_done(count),
        )

    def _delete_sync_done(self, count: int) -> None:
        QMessageBox.information(self, "Deleted", f"Sent/deleted {count} ComfyUI models.")
        self._compare_models_folders()

    def _analyze_workflow(self) -> None:
        self._save_from_setup()

        def job():
            path_text = self.workflow_path.text().strip()
            if path_text:
                workflow = load_workflow_from_file(Path(path_text))
                name = Path(path_text).name
            else:
                workflow = load_workflow_from_text(self.workflow_text.toPlainText())
                name = "pasted-workflow"
            models = resolve_required_models(parse_required_models(workflow), self.config, self.index)
            return name, models

        self._run_worker(job, self._analysis_done)

    def _analysis_done(self, result) -> None:
        _name, self.required_models = result
        self._populate_required_table()

    def _copy_missing_models(self) -> None:
        models = [m for m in self.required_models if m.status == "to_copy" and m.library_path and m.destination_path]
        if not models:
            QMessageBox.information(self, "Copy missing models", "No missing models are ready to copy.")
            return

        operations = [
            (model.library_path, model.destination_path, model.name)
            for model in models
            if model.library_path and model.destination_path
        ]
        self._run_file_operation(
            "Copying workflow models...",
            lambda report, should_cancel: self._copy_paths_with_progress(operations, self.config.hash_mode == "full_hash", report, should_cancel),
            lambda copied: QMessageBox.information(self, "Copied", f"Copied {len(copied)} models."),
        )

    def _search_missing_models_online(self) -> None:
        models = [
            model
            for model in self.required_models
            if model.status in {"missing_in_library", "unknown_type"} and not model.download_url
        ]
        if not models:
            QMessageBox.information(self, "Online search", "There are no missing workflow models to search online.")
            return
        answer = QMessageBox.question(
            self,
            "Search online",
            f"Search Hugging Face and GitHub for {len(models)} missing model(s)?\n\nOnly filenames are sent in the search query.",
        )
        if answer != QMessageBox.Yes:
            return
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "Busy", "An operation is already running.")
            return
        self.statusBar().showMessage("Searching Hugging Face and GitHub...")
        self.worker = OnlineSearchWorker(models)
        self.worker.finished_ok.connect(self._online_search_done)
        self.worker.failed.connect(self._worker_failed)
        self.worker.start()

    def _online_search_done(self, results: dict[int, object]) -> None:
        found = 0
        for model in self.required_models:
            candidate = results.get(id(model))
            if not candidate:
                continue
            model.download_url = candidate.url
            model.online_source = f"{candidate.source}: {candidate.repo_id}"
            model.online_confidence = candidate.confidence
            model.online_repo = candidate.repo_id
            model.online_model_type = candidate.model_type
            model.suggested_folder = candidate.suggested_folder
            model.download_size_bytes = candidate.size_bytes if candidate.size_bytes and candidate.size_bytes > 0 else None
            if model.download_size_bytes:
                model.size_bytes = candidate.size_bytes
            if candidate.model_type and candidate.model_type != "unknown" and model.model_type == "unknown":
                model.model_type = candidate.model_type
                model.destination_path = destination_for_model(self.config.comfyui_root, model, self.config.preserve_subfolders)
            model.status = "downloadable"
            found += 1
        self.statusBar().showMessage("Ready", 3000)
        self._populate_required_table()
        QMessageBox.information(self, "Online search complete", f"Found downloadable candidates for {found} model(s).")

    def _add_manual_download_url(self) -> None:
        model = self._selected_required_model()
        if not model:
            QMessageBox.information(self, "Add download URL", "Select one workflow model row first.")
            return
        url, ok = QInputDialog.getText(
            self,
            "Add download URL",
            f"Direct download URL for:\n{model.name}",
        )
        url = url.strip()
        if not ok or not url:
            return
        if not url.lower().startswith(("http://", "https://")):
            QMessageBox.warning(self, "Add download URL", "Paste a valid http:// or https:// URL.")
            return
        if model.model_type == "unknown":
            inspection = inspect_model(Path(model.name))
            if inspection.model_type != "unknown":
                model.model_type = inspection.model_type
                model.suggested_folder = inspection.suggested_folder
        model.download_url = url
        model.online_source = "Manual URL"
        model.online_confidence = "manual"
        model.online_model_type = model.model_type
        model.destination_path = destination_for_model(self.config.comfyui_root, model, self.config.preserve_subfolders)
        model.status = "downloadable"
        self._populate_required_table()

    def _download_workflow_models(self) -> None:
        models = [m for m in self.required_models if m.status == "downloadable" and m.download_url and m.destination_path]
        if not models:
            QMessageBox.information(self, "Download models", "No workflow models have a known download URL.")
            return
        answer = QMessageBox.question(
            self,
            "Download from Internet",
            f"Download {len(models)} model(s) from Internet into ComfyUI/models?\n\nFiles are written as .partial first and renamed only after verification.",
        )
        if answer != QMessageBox.Yes:
            return
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "Busy", "An operation is already running.")
            return
        self.statusBar().showMessage("Downloading...")
        self.worker = DownloadWorker(models, self.config)
        self.worker.progress.connect(lambda idx, done, total: self._update_download_progress(models[idx], done, total))
        self.worker.finished_ok.connect(lambda downloaded: self._download_done(downloaded))
        self.worker.failed.connect(self._worker_failed)
        for model in models:
            model.status = "downloading"
        self._populate_required_table()
        self.worker.start()

    def _download_single_workflow_model(self, model: RequiredModel) -> None:
        if not model.download_url or not model.destination_path:
            QMessageBox.information(self, "Download model", "This row does not have a downloadable URL.")
            return
        answer = QMessageBox.question(
            self,
            "Download model",
            f"Download this model from Internet?\n\n{model.name}\n\n{model.download_url}",
        )
        if answer != QMessageBox.Yes:
            return
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "Busy", "An operation is already running.")
            return
        self.statusBar().showMessage("Downloading...")
        model.destination_path = destination_for_model(self.config.comfyui_root, model, self.config.preserve_subfolders)
        self.worker = DownloadWorker([model], self.config)
        self.worker.progress.connect(lambda idx, done, total: self._update_download_progress(model, done, total))
        self.worker.finished_ok.connect(lambda downloaded: self._download_done(downloaded))
        self.worker.failed.connect(self._worker_failed)
        model.status = "downloading"
        self._populate_required_table()
        self.worker.start()

    def _download_done(self, result) -> None:
        downloaded = result.get("downloaded", result) if isinstance(result, dict) else result
        cancelled = result.get("cancelled", []) if isinstance(result, dict) else []
        self.statusBar().showMessage("Ready", 3000)
        message = f"Downloaded {len(downloaded)} model(s)."
        if cancelled:
            message += f"\nCancelled {len(cancelled)} model(s)."
        QMessageBox.information(self, "Download complete", message)
        for model in self.required_models:
            if model.name in downloaded:
                model.destination_path = destination_for_model(self.config.comfyui_root, model, self.config.preserve_subfolders)
                if model.destination_path.exists():
                    model.status = "ready"
                    model.found_in_ssd = True
                    model.ssd_path = model.destination_path
                    model.size_bytes = model.destination_path.stat().st_size
                else:
                    model.status = "missing_in_ssd"
            elif model.name in cancelled and model.download_url:
                model.status = "downloadable"
        self._populate_required_table()

    def _scan_cache(self) -> None:
        self._save_from_setup()
        self._run_worker(lambda: scan_comfyui_cache(self.config), self._cache_scan_done)

    def _compare_cache(self) -> None:
        if not self.cache_models:
            self._scan_cache()
            return
        self._run_worker(
            lambda: compare_cache_with_library(self.cache_models, self.index, verify_hash=self.config.hash_mode == "full_hash"),
            self._cache_scan_done,
        )

    def _cache_scan_done(self, models: list[CacheModel]) -> None:
        self.cache_models = models
        self._populate_cache_table()

    def _backup_selected_cache(self) -> None:
        selected = self._selected_cache_models()
        if not selected:
            return
        if not self.config.library_roots:
            QMessageBox.warning(self, "No library", "Add at least one model library first.")
            return
        labels = [str(path) for path in self.config.library_roots]
        choice, ok = QInputDialog.getItem(self, "Choose library", "Backup destination:", labels, 0, False)
        if not ok:
            return
        library = Path(choice)

        self._run_file_operation(
            "Backing up to library...",
            lambda report, should_cancel: self._backup_cache_models_with_progress(selected, library, self.config.hash_mode == "full_hash", report, should_cancel),
            lambda paths: QMessageBox.information(self, "Backup complete", f"Backed up {len(paths)} models. Reindex the library next."),
        )

    def _delete_selected_cache(self) -> None:
        selected = self._selected_cache_models()
        if not selected:
            return
        if not self._confirm_delete(selected):
            return

        self._run_file_operation(
            "Deleting SSD cache models...",
            lambda report, should_cancel: self._delete_cache_models_with_progress(selected, report, should_cancel),
            lambda count: QMessageBox.information(self, "Deleted", f"Sent/deleted {count} SSD cache models."),
        )

    def _export_workflow_report(self) -> None:
        if not self.required_models:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export workflow report", str(REPORTS_DIR / "workflow_report.json"), "JSON (*.json)")
        if path:
            export_workflow_report(self.workflow_path.text().strip() or "pasted-workflow", self.required_models, Path(path))

    def _export_cache_report(self) -> None:
        if not self.cache_models:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export cache report", str(REPORTS_DIR / "cache_report.json"), "JSON (*.json)")
        if path:
            export_cache_report(self.cache_models, Path(path))

    def _populate_required_table(self) -> None:
        self.required_table.setSortingEnabled(False)
        summary = workflow_summary(self.required_models)
        total_copy = sum(m.size_bytes or 0 for m in self.required_models if m.status == "to_copy")
        self.workflow_summary.setText(
            f"Workflow summary: total {summary['total']} | ready {summary['ready']} | to copy {summary['to_copy']} | "
            f"downloadable {summary['downloadable']} | missing {summary['missing']} | ambiguous {summary['ambiguous']} | "
            f"wrong folder {summary['wrong_folder']} | unknown {summary['unknown']} | size to copy {human_size(total_copy)}"
        )
        self.required_table.setRowCount(len(self.required_models))
        for row, model in enumerate(self.required_models):
            values = [
                self._workflow_status_label(model.status),
                model.name,
                model.model_type,
                model.source_node_type or "",
                model.suggested_folder or "",
                "yes" if model.found_in_ssd else "no",
                "yes" if model.found_in_library else "no",
                "",
                human_size(model.download_size_bytes or model.size_bytes),
                str(model.library_path or ""),
                str(model.destination_path or ""),
                model.online_source or "",
                model.online_confidence or "",
                model.download_url or "",
                model.source_field or "",
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, id(model))
                if col == 0:
                    self._style_workflow_status_item(item, model.status)
                elif col == 2:
                    self._style_type_item(item, model.model_type)
                self.required_table.setItem(row, col, item)
            self.required_table.setCellWidget(row, WORKFLOW_DOWNLOAD_COL, self._download_cell_widget(model))
            self.required_table.setRowHeight(row, 34)
        self.required_table.resizeColumnsToContents()
        self.required_table.setSortingEnabled(True)

    def _update_download_progress(self, model: RequiredModel, done: int, total: int) -> None:
        for row in range(self.required_table.rowCount()):
            item = self.required_table.item(row, 0)
            if not item or int(item.data(Qt.UserRole)) != id(model):
                continue
            cell_widget = self.required_table.cellWidget(row, WORKFLOW_DOWNLOAD_COL)
            progress_bars = cell_widget.findChildren(QProgressBar) if cell_widget else []
            widget = progress_bars[0] if progress_bars else cell_widget
            if isinstance(widget, QProgressBar):
                if total > 0:
                    percent = int(done * 100 / total)
                    percent = max(0, min(100, percent))
                    widget.setRange(0, 100)
                    widget.setValue(percent)
                    widget.setFormat(f"{percent}%")
                else:
                    widget.setRange(0, 0)
                    widget.setFormat("Downloading")
            break

    def _download_cell_widget(self, model: RequiredModel) -> QWidget:
        if model.status == "downloading":
            container = QWidget()
            layout = QHBoxLayout(container)
            layout.setContentsMargins(2, 2, 2, 2)
            layout.setSpacing(4)

            cancel = QPushButton("X")
            cancel.setMaximumWidth(24)
            cancel.setMinimumWidth(24)
            cancel.setMinimumHeight(20)
            cancel.setToolTip("Cancel this download and remove the partial file.")
            cancel.setStyleSheet("QPushButton { padding: 0; min-height: 20px; }")
            cancel.clicked.connect(lambda _checked=False, m=model: self._cancel_workflow_download(m))

            progress = QProgressBar()
            progress.setRange(0, 100)
            progress.setValue(0)
            progress.setTextVisible(True)
            progress.setFormat("0%")

            layout.addWidget(cancel)
            layout.addWidget(progress, 1)
            return container

        if model.download_url and model.status not in {"ready", "wrong_folder"}:
            button = QPushButton("Download")
            button.setIcon(self.style().standardIcon(QStyle.SP_ArrowDown))
            button.setMaximumWidth(92)
            button.setMinimumHeight(22)
            button.setStyleSheet("QPushButton { padding: 2px 6px; min-height: 20px; }")
            button.setToolTip("Download only this model from the selected online candidate.")
            button.clicked.connect(lambda _checked=False, m=model: self._download_single_workflow_model(m))
            return button

        label = QLabel("Not available")
        label.setAlignment(Qt.AlignCenter)
        label.setStyleSheet("color: #9aa8b9;")
        return label

    def _cancel_workflow_download(self, model: RequiredModel) -> None:
        if isinstance(self.worker, DownloadWorker):
            self.worker.cancel_model(model)
            widget = self._find_download_widget(model)
            if widget:
                progress_bars = widget.findChildren(QProgressBar)
                if progress_bars:
                    progress_bars[0].setFormat("Canceling")

    def _find_download_widget(self, model: RequiredModel) -> QWidget | None:
        for row in range(self.required_table.rowCount()):
            item = self.required_table.item(row, 0)
            if item and int(item.data(Qt.UserRole)) == id(model):
                return self.required_table.cellWidget(row, WORKFLOW_DOWNLOAD_COL)
        return None

    def _workflow_status_label(self, status: str) -> str:
        return WORKFLOW_STATUS_STYLE.get(status, {}).get("label", status.upper())

    def _style_workflow_status_item(self, item: QTableWidgetItem, status: str) -> None:
        style = WORKFLOW_STATUS_STYLE.get(status)
        if not style:
            return
        item.setBackground(QBrush(QColor(style["background"])))
        item.setForeground(QBrush(QColor(style["foreground"])))
        font = QFont(item.font())
        font.setBold(True)
        item.setFont(font)
        item.setIcon(self.style().standardIcon(style["icon"]))

    def _populate_sync_table(self) -> None:
        self.sync_table.setSortingEnabled(False)
        models = self._filtered_sync_models()
        only_comfy = sum(1 for model in self.sync_models if model.status == "ONLY_COMFYUI")
        only_library = sum(1 for model in self.sync_models if model.status == "ONLY_LIBRARY")
        both = sum(1 for model in self.sync_models if model.status == "IN_BOTH")
        conflicts = sum(1 for model in self.sync_models if model.status == "CONFLICT")
        self.sync_summary.setText(
            f"Models summary: total {len(self.sync_models)} | only ComfyUI {only_comfy} | only library {only_library} | in both {both} | conflicts {conflicts}"
        )
        self.sync_table.setRowCount(len(models))
        for row, model in enumerate(models):
            values = [
                self._sync_status_label(model.status),
                model.filename,
                model.model_type,
                human_size(model.comfyui_size),
                human_size(model.library_size),
                model.action,
                model.type_confidence,
                model.type_source,
                model.suggested_folder,
                model.folder_check,
                model.relative_path,
                str(model.comfyui_path or ""),
                str(model.library_path or ""),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, self.sync_models.index(model))
                if col == 0:
                    self._style_status_item(item, model.status)
                elif col == 2:
                    self._style_type_item(item, model.model_type)
                self.sync_table.setItem(row, col, item)
        self.sync_table.resizeColumnsToContents()
        self.sync_table.setSortingEnabled(True)

    def _populate_cache_table(self) -> None:
        self.cache_table.setSortingEnabled(False)
        models = self._filtered_cache_models()
        summary = cache_summary(self.cache_models)
        self.cache_summary.setText(
            f"ComfyUI cache summary: total {summary['total_models']} | size {human_size(summary['total_size_bytes'])} | "
            f"backed up {summary['backed_up']} | need backup {summary['needs_backup']} | conflicts {summary['conflicts']} | "
            f"safe {summary['safe_to_delete']} | recoverable {human_size(summary['recoverable_size_bytes'])}"
        )
        self.cache_table.setRowCount(len(models))
        for row, model in enumerate(models):
            self.cache_table.setVerticalHeaderItem(row, QTableWidgetItem(str(self.cache_models.index(model))))
            values = [
                model.backup_status,
                model.filename,
                model.model_type,
                str(model.comfyui_path),
                human_size(model.size_bytes),
                "yes" if model.exists_in_library else "no",
                "yes" if model.size_matches else "no",
                "yes" if model.safe_to_delete else "no",
                model.recommended_action,
            ]
            for col, value in enumerate(values):
                self.cache_table.setItem(row, col, QTableWidgetItem(value))
        self.cache_table.resizeColumnsToContents()
        self.cache_table.setSortingEnabled(True)

    def _filtered_sync_models(self) -> list[SyncModel]:
        text = self.sync_filter.currentText()
        query = self.sync_search.text().strip().lower() if hasattr(self, "sync_search") else ""
        if text == "Only in ComfyUI":
            models = [m for m in self.sync_models if m.status == "ONLY_COMFYUI"]
        elif text == "Only in library":
            models = [m for m in self.sync_models if m.status == "ONLY_LIBRARY"]
        elif text == "In both":
            models = [m for m in self.sync_models if m.status == "IN_BOTH"]
        elif text == "Conflicts":
            models = [m for m in self.sync_models if m.status == "CONFLICT"]
        else:
            models = list(self.sync_models)
        if not query:
            return models
        return [
            model
            for model in models
            if query in model.filename.lower()
            or query in model.relative_path.lower()
            or query in str(model.comfyui_path or "").lower()
            or query in str(model.library_path or "").lower()
        ]

    def _sync_status_label(self, status: str) -> str:
        return STATUS_STYLE.get(status, {}).get("label", status)

    def _style_status_item(self, item: QTableWidgetItem, status: str) -> None:
        style = STATUS_STYLE.get(status)
        if not style:
            return
        item.setBackground(QBrush(QColor(style["background"])))
        item.setForeground(QBrush(QColor(style["foreground"])))
        font = QFont(item.font())
        font.setBold(True)
        item.setFont(font)
        item.setIcon(self.style().standardIcon(style["icon"]))

    def _style_type_item(self, item: QTableWidgetItem, model_type: str) -> None:
        background, foreground = TYPE_STYLE.get(model_type, TYPE_STYLE["unknown"])
        item.setBackground(QBrush(QColor(background)))
        item.setForeground(QBrush(QColor(foreground)))
        font = QFont(item.font())
        font.setBold(True)
        item.setFont(font)

    def _filtered_cache_models(self) -> list[CacheModel]:
        text = self.cache_filter.currentText()
        if text == "Only backed up":
            return [m for m in self.cache_models if m.backup_status == "READY_BACKED_UP"]
        if text == "Only not backed up":
            return [m for m in self.cache_models if m.backup_status == "NEEDS_BACKUP"]
        if text == "Only safe to delete":
            return [m for m in self.cache_models if m.safe_to_delete]
        if text == "Only conflicts":
            return [m for m in self.cache_models if m.backup_status == "CONFLICT"]
        return list(self.cache_models)

    def _selected_cache_models(self) -> list[CacheModel]:
        selected = []
        for item in self.cache_table.selectionModel().selectedRows():
            header = self.cache_table.verticalHeaderItem(item.row())
            if header:
                selected.append(self.cache_models[int(header.text())])
        return selected

    def _selected_sync_models(self) -> list[SyncModel]:
        selected = []
        for item in self.sync_table.selectionModel().selectedRows():
            table_item = self.sync_table.item(item.row(), 0)
            if table_item is not None:
                selected.append(self.sync_models[int(table_item.data(Qt.UserRole))])
        return selected

    def _selected_required_model(self) -> RequiredModel | None:
        selected_rows = self.required_table.selectionModel().selectedRows()
        if not selected_rows:
            return None
        table_item = self.required_table.item(selected_rows[0].row(), 0)
        if table_item is None:
            return None
        model_id = int(table_item.data(Qt.UserRole))
        return next((model for model in self.required_models if id(model) == model_id), None)

    def _confirm_delete(self, models: list[CacheModel]) -> bool:
        dialog = QDialog(self)
        dialog.setWindowTitle("Confirm SSD cache deletion")
        layout = QVBoxLayout(dialog)
        total = sum(model.size_bytes for model in models)
        layout.addWidget(QLabel("These files will be deleted only from ComfyUI on the SSD. Nothing in the HDD library will be deleted."))
        preview = QTextEdit()
        preview.setReadOnly(True)
        preview.setPlainText("\n".join(f"{m.filename} - {m.comfyui_path} - {human_size(m.size_bytes)}" for m in models) + f"\n\nTotal: {human_size(total)}")
        layout.addWidget(preview)
        checkbox = QCheckBox("I understand these files will be removed from ComfyUI/SSD but remain in the library.")
        layout.addWidget(checkbox)
        buttons = QHBoxLayout()
        cancel = QPushButton("Cancel")
        delete = QPushButton("Delete from SSD cache")
        delete.setEnabled(False)
        checkbox.toggled.connect(delete.setEnabled)
        cancel.clicked.connect(dialog.reject)
        delete.clicked.connect(dialog.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(delete)
        layout.addLayout(buttons)
        return dialog.exec() == QDialog.Accepted

    def _run_worker(self, fn: Callable[[], Any], on_done: Callable[[Any], None]) -> None:
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "Busy", "An operation is already running.")
            return
        self.statusBar().showMessage("Working...")
        self.worker = Worker(fn)
        self.worker.finished_ok.connect(lambda result: self._worker_done(result, on_done))
        self.worker.failed.connect(self._worker_failed)
        self.worker.start()

    def _run_file_operation(
        self,
        message: str,
        fn: Callable[[Callable[[str, int, int], None], Callable[[], bool]], Any],
        on_done: Callable[[Any], None],
    ) -> None:
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "Busy", "An operation is already running.")
            return
        self.statusBar().clearMessage()
        self.operation_progress_label.setText(message)
        self.operation_progress_label.setVisible(True)
        self.operation_cancel_button.setEnabled(True)
        self.operation_cancel_button.setVisible(True)
        self.operation_progress.setRange(0, 100)
        self.operation_progress.setValue(0)
        self.operation_progress.setFormat("0%")
        self.operation_progress.setVisible(True)
        self.worker = FileOperationWorker(fn)
        self.worker.progress.connect(self._update_file_operation_progress)
        self.worker.finished_ok.connect(lambda result: self._file_operation_done(result, on_done))
        self.worker.cancelled.connect(self._file_operation_cancelled)
        self.worker.failed.connect(self._worker_failed)
        self.worker.start()

    def _cancel_file_operation(self) -> None:
        if isinstance(self.worker, FileOperationWorker) and self.worker.isRunning():
            self.worker.cancel()
            self.operation_cancel_button.setEnabled(False)
            self.operation_progress_label.setText("Canceling after the current safe step...")
            self.operation_progress.setFormat("Canceling")

    def _update_file_operation_progress(self, label: str, done: int, total: int) -> None:
        if total > 0:
            percent = int(done * 100 / total)
            percent = max(0, min(100, percent))
            self.operation_progress.setRange(0, 100)
            self.operation_progress.setValue(percent)
            self.operation_progress.setFormat(f"{percent}%")
        else:
            self.operation_progress.setRange(0, 0)
            self.operation_progress.setFormat("Working")
        self.operation_progress_label.setText(label)

    def _file_operation_done(self, result: Any, on_done: Callable[[Any], None]) -> None:
        self._hide_operation_progress()
        self._worker_done(result, on_done)

    def _file_operation_cancelled(self) -> None:
        self._hide_operation_progress()
        self.statusBar().showMessage("Operation cancelled", 3000)
        QMessageBox.information(self, "Cancelled", "The operation was cancelled. Partial files were removed.")
        self._refresh_log_view()

    def _hide_operation_progress(self) -> None:
        if not hasattr(self, "operation_progress"):
            return
        self.operation_progress.setVisible(False)
        self.operation_cancel_button.setVisible(False)
        self.operation_cancel_button.setEnabled(True)
        self.operation_progress_label.setVisible(False)
        self.operation_progress_label.setText("")

    def _worker_done(self, result: Any, on_done: Callable[[Any], None]) -> None:
        self.statusBar().showMessage("Ready", 3000)
        on_done(result)
        self._refresh_log_view()

    def _worker_failed(self, message: str) -> None:
        self._hide_operation_progress()
        if isinstance(self.worker, DownloadWorker):
            for model in self.required_models:
                if model.status == "downloading":
                    model.status = "downloadable" if model.download_url else "missing_in_ssd"
            self._populate_required_table()
        self.statusBar().showMessage("Error", 3000)
        QMessageBox.critical(self, "Error", message)
        self._refresh_log_view()

    def _refresh_log_view(self) -> None:
        if not hasattr(self, "log_view"):
            return
        path = LOGS_DIR / "app.log"
        if path.exists():
            self.log_view.setPlainText(path.read_text(encoding="utf-8", errors="replace")[-20000:])
        else:
            self.log_view.setPlainText("")

    def _open_folder(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])


def main() -> int:
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Ekaiadesign.ComfyUIModelLibraryManager")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setStyle(QStyleFactory.create("Fusion"))
    window = MainWindow()
    window.show()
    return app.exec()
