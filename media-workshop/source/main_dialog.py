import json
import os
import re
import shlex
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QEvent, QProcess, QProcessEnvironment, Qt, QUrl, QTimer
from PyQt6.QtGui import QAction, QActionGroup, QColor, QDesktopServices, QIcon, QTextCursor
from PyQt6 import uic
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMenuBar,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QStyle,
)

from source.media_drop_handler import MediaDropHandler
from source.media_files import find_media_files
from source.post_processor import PostProcessingOptions, post_process_srt
from source.settings import (
    APP_SETTINGS_VERSION,
    DEFAULTS,
    DEVICES,
    INPUT_EXTENSIONS,
    MODELS,
    OUTPUT_FORMATS,
    TASKS,
    TIMING_QUALITY_PRESETS,
    POST_PROCESSING_PRESETS,
    POST_PROCESSING_PRESET_NAMES,
    RIP_SUBTITLE_SIZE_PRESETS,
    RIP_SUBTITLE_SIZE_PRESET_NAMES,
    settings_file_path,
)



class EpisodeRenameDialog(QDialog):
    def __init__(self, parent: QWidget, file_count: int):
        super().__init__(parent)
        self.setWindowTitle("Rename Episodes")
        self.setModal(True)
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        info_label = QLabel(
            f"Rename {file_count} queued file(s) in table order. "
            "Original file extensions will be preserved."
        )
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        form_box = QGroupBox("Episode Naming")
        form_layout = QFormLayout(form_box)
        self.showNameLineEdit = QLineEdit()
        self.showNameLineEdit.setPlaceholderText("Example: Perry Mason")
        self.seasonSpinBox = QSpinBox()
        self.seasonSpinBox.setRange(1, 99)
        self.seasonSpinBox.setValue(1)
        self.startEpisodeSpinBox = QSpinBox()
        self.startEpisodeSpinBox.setRange(1, 999)
        self.startEpisodeSpinBox.setValue(1)
        form_layout.addRow("Show Name", self.showNameLineEdit)
        form_layout.addRow("Season Number", self.seasonSpinBox)
        form_layout.addRow("Starting Episode", self.startEpisodeSpinBox)
        layout.addWidget(form_box)

        preview_label = QLabel("Example output: Perry Mason S01E01.mkv")
        preview_label.setStyleSheet("color: #777;")
        layout.addWidget(preview_label)
        self.previewLabel = preview_label

        button_layout = QHBoxLayout()
        button_layout.addStretch(1)
        self.cancelButton = QPushButton("Cancel")
        self.renameButton = QPushButton("Rename")
        self.renameButton.setDefault(True)
        button_layout.addWidget(self.cancelButton)
        button_layout.addWidget(self.renameButton)
        layout.addLayout(button_layout)

        self.showNameLineEdit.textChanged.connect(self._update_preview)
        self.seasonSpinBox.valueChanged.connect(self._update_preview)
        self.startEpisodeSpinBox.valueChanged.connect(self._update_preview)
        self.cancelButton.clicked.connect(self.reject)
        self.renameButton.clicked.connect(self._accept_if_valid)
        self._update_preview()

    def _update_preview(self):
        show_name = self.show_name or "Perry Mason"
        season = self.season_number
        episode = self.start_episode
        self.previewLabel.setText(f"Example output: {show_name} S{season:02d}E{episode:02d}.mkv")

    def _accept_if_valid(self):
        if not self.show_name:
            QMessageBox.warning(self, "Show Name Required", "Enter a show name before renaming.")
            self.showNameLineEdit.setFocus()
            return
        self.accept()

    @property
    def show_name(self) -> str:
        return " ".join(self.showNameLineEdit.text().strip().split())

    @property
    def season_number(self) -> int:
        return self.seasonSpinBox.value()

    @property
    def start_episode(self) -> int:
        return self.startEpisodeSpinBox.value()


class AdvancedSettingsDialog(QDialog):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setWindowTitle("Advanced Settings")
        self.setModal(True)
        self.setMinimumWidth(680)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        stable_group_box = QGroupBox("Stable-TS")
        stable_grid = QGridLayout(stable_group_box)
        stable_grid.setHorizontalSpacing(12)
        stable_grid.setVerticalSpacing(8)
        stable_grid.setColumnStretch(1, 1)
        stable_grid.setColumnStretch(3, 1)

        self.taskComboBox = QComboBox()
        self.deviceComboBox = QComboBox()
        self.temperatureDoubleSpinBox = QDoubleSpinBox()
        self.useBeamSearchCheckBox = QCheckBox("Use Beam Search (Higher Accuracy, Slower)")
        self.beamSizeLabel = QLabel("Beam Size")
        self.beamSizeSpinBox = QSpinBox()
        self.bestOfLabel = QLabel("Best Of")
        self.bestOfSpinBox = QSpinBox()
        self.beamWarningLabel = QLabel("⚠ Beam search may significantly increase processing time. Higher values can increase runtime by several times.")
        self.beamWarningLabel.setWordWrap(True)
        self.beamWarningLabel.setStyleSheet("color: #9a6b00;")
        self.conditionPreviousTextCheckBox = QCheckBox("Condition previous text")
        self.verboseCheckBox = QCheckBox("Verbose")
        self.refineCheckBox = QCheckBox("Refine timestamps")
        self.fp16CheckBox = QCheckBox("FP16")
        self.initialPromptLineEdit = QLineEdit()

        stable_grid.addWidget(QLabel("Task"), 0, 0)
        stable_grid.addWidget(self.taskComboBox, 0, 1)
        stable_grid.addWidget(QLabel("Device"), 0, 2)
        stable_grid.addWidget(self.deviceComboBox, 0, 3)
        stable_grid.addWidget(QLabel("Temperature"), 1, 0)
        stable_grid.addWidget(self.temperatureDoubleSpinBox, 1, 1)
        stable_grid.addWidget(self.useBeamSearchCheckBox, 1, 2, 1, 2)
        stable_grid.addWidget(self.beamSizeLabel, 2, 0)
        stable_grid.addWidget(self.beamSizeSpinBox, 2, 1)
        stable_grid.addWidget(self.bestOfLabel, 2, 2)
        stable_grid.addWidget(self.bestOfSpinBox, 2, 3)
        stable_grid.addWidget(self.beamWarningLabel, 3, 0, 1, 4)
        stable_grid.addWidget(self.conditionPreviousTextCheckBox, 4, 0, 1, 2)
        stable_grid.addWidget(self.verboseCheckBox, 4, 2)
        stable_grid.addWidget(self.refineCheckBox, 5, 0, 1, 2)
        stable_grid.addWidget(self.fp16CheckBox, 5, 2)
        stable_grid.addWidget(QLabel("Initial Prompt"), 6, 0)
        stable_grid.addWidget(self.initialPromptLineEdit, 6, 1, 1, 3)
        layout.addWidget(stable_group_box)

        button_layout = QHBoxLayout()
        button_layout.addStretch(1)
        self.closeButton = QPushButton("Close")
        button_layout.addWidget(self.closeButton)
        layout.addLayout(button_layout)
        self.closeButton.clicked.connect(self.accept)


class MediaWorkshopDialog(QDialog):
    PATH_ROLE = Qt.ItemDataRole.UserRole
    OUTPUT_PATH_ROLE = Qt.ItemDataRole.UserRole + 1

    STATUS_COLORS = {
        "Pending": QColor(245, 245, 245),
        "Processing": QColor(220, 235, 255),
        "Completed": QColor(220, 245, 220),
        "Failed": QColor(255, 220, 220),
        "Skipped": QColor(255, 245, 205),
        "Cancelled": QColor(235, 235, 235),
    }

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Media Workshop")
        self.setMinimumSize(1120, 840)
        self.resize(1120, 900)

        self._known_files: set[str] = set()
        self._current_row: Optional[int] = None
        self._process: Optional[QProcess] = None
        self._active_processes: dict[QProcess, int] = {}
        self._threads_per_job_user_modified = False
        self._cancel_requested = False
        self._script_start_time = None
        self._row_start_times: dict[int, float] = {}
        self._rows_attempted_this_run: set[int] = set()
        self._last_progress_percent: dict[int, int] = {}
        self._process_output_buffers: dict[QProcess, str] = {}
        self._duration_timer = QTimer(self)
        self._duration_timer.setInterval(1000)
        self._duration_timer.timeout.connect(self._update_active_duration)
        self._log_file_path = self._create_log_file_path()
        self._queue_mode = "rename"
        self._pending_tab_index: Optional[int] = None
        self._icon_style = "color"
        self._loading_settings = False

        self._build_ui()
        self._apply_icons()
        self._normalize_control_heights()
        self._configure_controls()
        self._configure_table()
        self._connect_signals()
        settings_existed = self._settings_path().exists()
        self.reset_to_defaults()
        if settings_existed:
            self._load_app_settings()
        else:
            # First launch: persist the same defaults used by Reset All Settings.
            self._save_app_settings()
        self.update_status_bar()

        self._drop_handler = MediaDropHandler(self.add_dropped_paths, self.tableWidget)
        self.tableWidget.installEventFilter(self._drop_handler)
        self.tableWidget.viewport().installEventFilter(self._drop_handler)
        self.tableWidget.installEventFilter(self)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self):
        """Load the main window layout from main.ui.

        This keeps Qt Designer as the source of truth for the main layout. If
        main.ui is edited in Qt Designer, those layout changes are used the next
        time the application starts. Runtime-only dialogs/actions are still
        wired up here.
        """
        ui_path = Path(__file__).resolve().parent.parent / "main.ui"
        if not ui_path.exists():
            raise FileNotFoundError(f"Could not find Qt Designer UI file: {ui_path}")
        uic.loadUi(str(ui_path), self)
        self._fix_tab_area_stretch()
        self._tighten_process_subtitle_pairs()
        self._ensure_parallel_rip_widgets()
        self._ensure_rip_subtitle_size_preset_widgets()
        self._ensure_consolidate_tab()

        # Keep the attribute names expected by the existing application logic.
        # These aliases map Designer object names to the names used elsewhere in
        # the codebase.
        self.systemIconsAction = self.actionIconStyleSystemTheme
        self.colorIconsAction = self.actionIconStyleColor
        self.outlineIconsAction = self.actionIconStyleOutline
        self.openSettingsFolderAction = self.actionOpenSettingsFolder
        self.resetAllSettingsAction = self.actionResetAllSettings
        self.openHelpAction = self.actionOpenUserGuide
        self.aboutAction = self.actionAboutMediaWorkshop

        # Keep a visual divider above the destructive reset action.
        # The separator is added in code instead of main.ui because PyQt's
        # runtime UI loader is less tolerant of custom-named separator actions.
        try:
            self.settingsMenu.insertSeparator(self.resetAllSettingsAction)
        except Exception:
            pass

        self.iconStyleActionGroup = QActionGroup(self)
        self.iconStyleActionGroup.setExclusive(True)
        for action in (self.systemIconsAction, self.colorIconsAction, self.outlineIconsAction):
            self.iconStyleActionGroup.addAction(action)

        # Advanced settings are intentionally created as a small runtime dialog;
        # the main application window itself now comes from main.ui.
        self.advancedDialog = AdvancedSettingsDialog(self)
        self.taskComboBox = self.advancedDialog.taskComboBox
        self.deviceComboBox = self.advancedDialog.deviceComboBox
        self.temperatureDoubleSpinBox = self.advancedDialog.temperatureDoubleSpinBox
        self.useBeamSearchCheckBox = self.advancedDialog.useBeamSearchCheckBox
        self.beamSizeLabel = self.advancedDialog.beamSizeLabel
        self.beamSizeSpinBox = self.advancedDialog.beamSizeSpinBox
        self.bestOfLabel = self.advancedDialog.bestOfLabel
        self.bestOfSpinBox = self.advancedDialog.bestOfSpinBox
        self.beamWarningLabel = self.advancedDialog.beamWarningLabel
        self.conditionPreviousTextCheckBox = self.advancedDialog.conditionPreviousTextCheckBox
        self.verboseCheckBox = self.advancedDialog.verboseCheckBox
        self.refineCheckBox = self.advancedDialog.refineCheckBox
        self.fp16CheckBox = self.advancedDialog.fp16CheckBox
        self.initialPromptLineEdit = self.advancedDialog.initialPromptLineEdit
        return

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        self.menuBar = QMenuBar(self)

        settings_menu = self.menuBar.addMenu("Settings")
        self.iconStyleMenu = settings_menu.addMenu("Icon Style")
        self.iconStyleActionGroup = QActionGroup(self)
        self.iconStyleActionGroup.setExclusive(True)
        self.systemIconsAction = QAction("System Theme", self, checkable=True)
        self.colorIconsAction = QAction("Color", self, checkable=True)
        self.outlineIconsAction = QAction("Outline", self, checkable=True)
        self.colorIconsAction.setChecked(True)
        for action in (self.systemIconsAction, self.colorIconsAction, self.outlineIconsAction):
            self.iconStyleActionGroup.addAction(action)
            self.iconStyleMenu.addAction(action)
        self.openSettingsFolderAction = QAction("Open Settings Folder", self)
        settings_menu.addAction(self.openSettingsFolderAction)
        settings_menu.addSeparator()
        self.resetAllSettingsAction = QAction("Reset All Settings...", self)
        settings_menu.addAction(self.resetAllSettingsAction)

        help_menu = self.menuBar.addMenu("Help")
        self.openHelpAction = QAction("Open User Guide", self)
        self.aboutAction = QAction("About Media Workshop", self)
        help_menu.addAction(self.openHelpAction)
        help_menu.addSeparator()
        help_menu.addAction(self.aboutAction)
        main_layout.setMenuBar(self.menuBar)

        title = QLabel("Media Workshop")
        title.setStyleSheet("font-size: 18px; font-weight: 600;")
        main_layout.addWidget(title)

        self.mainSplitter = QSplitter(Qt.Orientation.Vertical)
        self.mainSplitter.setChildrenCollapsible(False)
        main_layout.addWidget(self.mainSplitter, stretch=1)

        self.topPanelWidget = QWidget()
        self.topPanelWidget.setMinimumHeight(520)
        top_layout = QVBoxLayout(self.topPanelWidget)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(8)

        self.workflowTabs = QTabWidget()
        self.workflowTabs.setDocumentMode(False)
        top_layout.addWidget(self.workflowTabs)

        # -------------------------
        # Rename Episodes tab
        # -------------------------
        self.renameTab = QWidget()
        rename_layout = QVBoxLayout(self.renameTab)
        rename_layout.setContentsMargins(8, 8, 8, 8)
        rename_layout.setSpacing(8)


        self.renameSettingsGroupBox = QGroupBox("Episode Naming")
        rename_grid = QGridLayout(self.renameSettingsGroupBox)
        rename_grid.setHorizontalSpacing(12)
        rename_grid.setVerticalSpacing(8)
        rename_grid.setColumnStretch(1, 1)

        self.renameShowNameLineEdit = QLineEdit()
        self.renameShowNameLineEdit.setPlaceholderText("Example: Perry Mason")
        self.renameSeasonSpinBox = QSpinBox()
        self.renameSeasonSpinBox.setRange(1, 99)
        self.renameSeasonSpinBox.setValue(1)
        self.renameStartEpisodeSpinBox = QSpinBox()
        self.renameStartEpisodeSpinBox.setRange(1, 999)
        self.renameStartEpisodeSpinBox.setValue(1)
        self.renamePreviewLabel = QLabel("Example output: Perry Mason S01E01.mkv")
        self.renamePreviewLabel.setStyleSheet("color: #777;")

        rename_grid.addWidget(QLabel("Show Name"), 0, 0)
        rename_grid.addWidget(self.renameShowNameLineEdit, 0, 1, 1, 3)
        rename_grid.addWidget(QLabel("Season"), 1, 0)
        rename_grid.addWidget(self.renameSeasonSpinBox, 1, 1)
        rename_grid.addWidget(QLabel("Starting Episode"), 1, 2)
        rename_grid.addWidget(self.renameStartEpisodeSpinBox, 1, 3)
        rename_grid.addWidget(self.renamePreviewLabel, 2, 0, 1, 4)
        rename_layout.addWidget(self.renameSettingsGroupBox)

        rename_buttons = QHBoxLayout()
        self.renameAddFilesButton = QPushButton("Add Files")
        self.renameAddFolderButton = QPushButton("Add Folder")
        self.renameEpisodesButton = QPushButton("Rename Episodes")
        rename_buttons.addWidget(self.renameAddFilesButton)
        rename_buttons.addWidget(self.renameAddFolderButton)
        rename_buttons.addStretch(1)
        rename_buttons.addWidget(self.renameEpisodesButton)
        rename_layout.addLayout(rename_buttons)
        rename_layout.addStretch(1)
        self.workflowTabs.addTab(self.renameTab, "Rename Episodes")

        # -------------------------
        # Rip Subtitles tab
        # -------------------------
        self.ripTab = QWidget()
        rip_layout = QVBoxLayout(self.ripTab)
        rip_layout.setContentsMargins(8, 8, 8, 8)
        rip_layout.setSpacing(8)

        self.generalSettingsGroupBox = QGroupBox("General")
        general_layout = QGridLayout(self.generalSettingsGroupBox)
        general_layout.setHorizontalSpacing(12)
        general_layout.setVerticalSpacing(8)
        general_layout.setColumnStretch(1, 1)
        general_layout.setColumnStretch(3, 1)

        self.modelComboBox = QComboBox()
        self.inputExtensionComboBox = QComboBox()
        self.outputFormatComboBox = QComboBox()
        self.threadsSpinBox = QSpinBox()
        self.fixedLanguageValueLabel = QLabel("en (always used)")
        self.fixedLanguageValueLabel.setStyleSheet("color: #777;")

        general_layout.addWidget(QLabel("Model"), 0, 0)
        general_layout.addWidget(self.modelComboBox, 0, 1)
        general_layout.addWidget(QLabel("Input Extension"), 0, 2)
        general_layout.addWidget(self.inputExtensionComboBox, 0, 3)
        general_layout.addWidget(QLabel("Output Format"), 1, 0)
        general_layout.addWidget(self.outputFormatComboBox, 1, 1)
        general_layout.addWidget(QLabel("Threads"), 1, 2)
        general_layout.addWidget(self.threadsSpinBox, 1, 3)
        general_layout.addWidget(QLabel("Language"), 2, 0)
        general_layout.addWidget(self.fixedLanguageValueLabel, 2, 1, 1, 3)
        self.generalSettingsGroupBox.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.generalSettingsGroupBox.setMinimumHeight(132)

        self.subtitleFormattingGroupBox = QGroupBox("Subtitle Formatting")
        formatting_layout = QGridLayout(self.subtitleFormattingGroupBox)
        formatting_layout.setHorizontalSpacing(12)
        formatting_layout.setVerticalSpacing(8)
        formatting_layout.setColumnStretch(1, 1)
        formatting_layout.setColumnStretch(3, 1)

        self.maxCharsSpinBox = QSpinBox()
        self.maxWordsSpinBox = QSpinBox()
        self.wordLevelCheckBox = QCheckBox("Word level")
        self.regroupCheckBox = QCheckBox("Regroup subtitles")
        self.suppressSilenceCheckBox = QCheckBox("Suppress silence")
        self.skipExistingCheckBox = QCheckBox("Skip if subtitle already exists")
        self.postProcessEnabledCheckBox = QCheckBox("Post-process generated subtitles")
        self.timingQualityComboBox = QComboBox()

        formatting_layout.addWidget(QLabel("Max Chars"), 0, 0)
        formatting_layout.addWidget(self.maxCharsSpinBox, 0, 1)
        formatting_layout.addWidget(QLabel("Max Words"), 0, 2)
        formatting_layout.addWidget(self.maxWordsSpinBox, 0, 3)
        formatting_layout.addWidget(QLabel("Timing Quality"), 1, 0)
        formatting_layout.addWidget(self.timingQualityComboBox, 1, 1)
        formatting_layout.addWidget(self.wordLevelCheckBox, 2, 0)
        formatting_layout.addWidget(self.regroupCheckBox, 2, 1)
        formatting_layout.addWidget(self.suppressSilenceCheckBox, 2, 2)
        formatting_layout.addWidget(self.skipExistingCheckBox, 2, 3)
        formatting_layout.addWidget(self.postProcessEnabledCheckBox, 3, 0, 1, 4)
        self.subtitleFormattingGroupBox.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.subtitleFormattingGroupBox.setMinimumHeight(132)

        self.advancedDialog = AdvancedSettingsDialog(self)
        self.taskComboBox = self.advancedDialog.taskComboBox
        self.deviceComboBox = self.advancedDialog.deviceComboBox
        self.temperatureDoubleSpinBox = self.advancedDialog.temperatureDoubleSpinBox
        self.useBeamSearchCheckBox = self.advancedDialog.useBeamSearchCheckBox
        self.beamSizeLabel = self.advancedDialog.beamSizeLabel
        self.beamSizeSpinBox = self.advancedDialog.beamSizeSpinBox
        self.bestOfLabel = self.advancedDialog.bestOfLabel
        self.bestOfSpinBox = self.advancedDialog.bestOfSpinBox
        self.beamWarningLabel = self.advancedDialog.beamWarningLabel
        self.conditionPreviousTextCheckBox = self.advancedDialog.conditionPreviousTextCheckBox
        self.verboseCheckBox = self.advancedDialog.verboseCheckBox
        self.refineCheckBox = self.advancedDialog.refineCheckBox
        self.fp16CheckBox = self.advancedDialog.fp16CheckBox
        self.initialPromptLineEdit = self.advancedDialog.initialPromptLineEdit

        # Keep the two Rip Subtitles setting blocks visually balanced.
        # Each column owns its settings group and its related action buttons,
        # so the processing buttons line up directly beneath Subtitle Formatting.
        rip_columns_layout = QHBoxLayout()
        rip_columns_layout.setContentsMargins(0, 0, 0, 0)
        rip_columns_layout.setSpacing(10)

        general_column = QVBoxLayout()
        general_column.setContentsMargins(0, 0, 0, 0)
        general_column.setSpacing(8)
        general_column.addWidget(self.generalSettingsGroupBox, alignment=Qt.AlignmentFlag.AlignTop)
        general_buttons = QHBoxLayout()
        self.addFilesButton = QPushButton("Add Files")
        self.addFolderButton = QPushButton("Add Folder")
        general_buttons.addWidget(self.addFilesButton)
        general_buttons.addWidget(self.addFolderButton)
        general_buttons.addStretch(1)
        general_column.addLayout(general_buttons)
        general_column.addStretch(1)

        formatting_column = QVBoxLayout()
        # Inset the right column so the Subtitle Formatting box starts at the
        # same x-position as the Start Subtitle Rip button row. This creates a
        # cleaner visual gap between General and Subtitle Formatting.
        formatting_column.setContentsMargins(44, 0, 0, 0)
        formatting_column.setSpacing(8)
        formatting_column.addWidget(self.subtitleFormattingGroupBox, alignment=Qt.AlignmentFlag.AlignTop)
        rip_buttons = QHBoxLayout()
        self.startButton = QPushButton("Start Subtitle Rip")
        self.cancelProcessingButton = QPushButton("Cancel Processing")
        self.cancelProcessingButton.setEnabled(False)
        self.advancedSettingsButton = QPushButton("Advanced Settings...")
        self.resetDefaultsButton = QPushButton("Reset Defaults")
        rip_buttons.addWidget(self.startButton)
        rip_buttons.addWidget(self.cancelProcessingButton)
        rip_buttons.addWidget(self.advancedSettingsButton)
        rip_buttons.addWidget(self.resetDefaultsButton)
        formatting_column.addLayout(rip_buttons)
        formatting_column.addStretch(1)

        rip_columns_layout.addLayout(general_column, stretch=1)
        rip_columns_layout.addLayout(formatting_column, stretch=1)
        rip_layout.addLayout(rip_columns_layout)
        rip_layout.addStretch(1)
        self.workflowTabs.addTab(self.ripTab, "Rip Subtitles")

        # -------------------------
        # Process Subtitles tab
        # -------------------------
        self.processTab = QWidget()
        process_layout = QVBoxLayout(self.processTab)
        process_layout.setContentsMargins(8, 8, 8, 8)
        process_layout.setSpacing(8)

        self.postProcessingGroupBox = QGroupBox("Post Processing")
        post_layout = QVBoxLayout(self.postProcessingGroupBox)
        post_layout.setContentsMargins(10, 10, 10, 10)
        post_layout.setSpacing(10)

        self.postProcessPresetComboBox = QComboBox()
        self.postProcessMinDurationDoubleSpinBox = QDoubleSpinBox()
        self.postProcessMaxGapDoubleSpinBox = QDoubleSpinBox()
        self.postProcessMaxCombinedCharsSpinBox = QSpinBox()
        self.postProcessShortSubMaxCharsSpinBox = QSpinBox()
        self.postProcessWrapWidthSpinBox = QSpinBox()
        self.postProcessBackupDirLineEdit = QLineEdit()
        self.postProcessDetectSuspiciousCheckBox = QCheckBox("Detect suspicious long short subtitles")
        self.postProcessSuspiciousMaxDurationDoubleSpinBox = QDoubleSpinBox()
        self.postProcessSuspiciousShortMaxCharsSpinBox = QSpinBox()

        # Compact three-row layout with no separator lines. Each label/control
        # pair lives in its own small container so the label stays next to its
        # widget, while row 2 is distributed evenly across the available width.
        def make_pair(label_text: str, control: QWidget, stretch: bool = False) -> QWidget:
            pair_widget = QWidget()
            pair_layout = QHBoxLayout(pair_widget)
            pair_layout.setContentsMargins(0, 0, 0, 0)
            pair_layout.setSpacing(4)
            pair_layout.addWidget(QLabel(label_text))
            pair_layout.addWidget(control)
            if stretch:
                pair_layout.addStretch(1)
            return pair_widget

        top_row = QHBoxLayout()
        top_row.setSpacing(18)
        top_row.addWidget(make_pair("Preset:", self.postProcessPresetComboBox))
        top_row.addWidget(make_pair("Backup Folder:", self.postProcessBackupDirLineEdit, stretch=True), stretch=1)
        post_layout.addLayout(top_row)

        cleanup_row = QHBoxLayout()
        cleanup_row.setSpacing(12)
        for label_text, control in (
            ("Min Duration:", self.postProcessMinDurationDoubleSpinBox),
            ("Max Gap:", self.postProcessMaxGapDoubleSpinBox),
            ("Wrap Width:", self.postProcessWrapWidthSpinBox),
            ("Max Chars:", self.postProcessMaxCombinedCharsSpinBox),
            ("Short Max:", self.postProcessShortSubMaxCharsSpinBox),
        ):
            cleanup_row.addWidget(make_pair(label_text, control), stretch=1)
        post_layout.addLayout(cleanup_row)

        diagnostics_row = QHBoxLayout()
        diagnostics_row.setSpacing(18)
        diagnostics_row.addWidget(self.postProcessDetectSuspiciousCheckBox, stretch=1)
        diagnostics_row.addWidget(make_pair("Duration Threshold:", self.postProcessSuspiciousMaxDurationDoubleSpinBox))
        diagnostics_row.addWidget(make_pair("Character Threshold:", self.postProcessSuspiciousShortMaxCharsSpinBox))
        post_layout.addLayout(diagnostics_row)

        process_layout.addWidget(self.postProcessingGroupBox)

        process_buttons = QHBoxLayout()
        self.addSubtitleFilesButton = QPushButton("Add Subtitle Files")
        self.addSubtitleFolderButton = QPushButton("Add Subtitle Folder")
        self.processSubtitlesButton = QPushButton("Process Subtitles")
        process_buttons.addWidget(self.addSubtitleFilesButton)
        process_buttons.addWidget(self.addSubtitleFolderButton)
        process_buttons.addStretch(1)
        process_buttons.addWidget(self.processSubtitlesButton)
        process_layout.addLayout(process_buttons)
        process_layout.addStretch(1)
        self.workflowTabs.addTab(self.processTab, "Process Subtitles")

        shared_buttons = QHBoxLayout()
        self.clearListButton = QPushButton("Clear List")
        self.removeSelectedButton = QPushButton("Remove Selected")
        shared_buttons.addWidget(self.clearListButton)
        shared_buttons.addWidget(self.removeSelectedButton)
        shared_buttons.addStretch(1)
        top_layout.addLayout(shared_buttons)

        self.dropHintLabel = QLabel("Drag/drop behavior follows the selected tab. Rename/Rip accept media files; Process Subtitles accepts .srt files only. Full paths are shown in the File column.")
        self.dropHintLabel.setStyleSheet("color: #888;")
        top_layout.addWidget(self.dropHintLabel)

        self.tableWidget = QTableWidget()
        self.tableWidget.setMinimumHeight(170)
        self.tableWidget.setAlternatingRowColors(True)
        self.tableWidget.setShowGrid(True)
        self.tableWidget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        top_layout.addWidget(self.tableWidget, stretch=1)

        self.statusFrame = QFrame()
        self.statusFrame.setFrameShape(QFrame.Shape.StyledPanel)
        status_layout = QHBoxLayout(self.statusFrame)
        status_layout.setContentsMargins(8, 4, 8, 4)
        self.statusSummaryLabel = QLabel()
        self.logToggleButton = QPushButton("Show Log")
        self.logToggleButton.setCheckable(True)
        status_layout.addWidget(self.statusSummaryLabel)
        status_layout.addStretch(1)
        status_layout.addWidget(self.logToggleButton)
        top_layout.addWidget(self.statusFrame)

        self.logPanelWidget = QWidget()
        log_panel_layout = QVBoxLayout(self.logPanelWidget)
        log_panel_layout.setContentsMargins(0, 0, 0, 0)
        log_panel_layout.setSpacing(6)

        self.logControlsWidget = QWidget()
        log_controls_layout = QHBoxLayout(self.logControlsWidget)
        log_controls_layout.setContentsMargins(0, 0, 0, 0)
        self.clearLogButton = QPushButton("Clear Log")
        self.selectAllLogButton = QPushButton("Select All")
        self.saveLogButton = QPushButton("Save Log")
        log_controls_layout.addWidget(self.clearLogButton)
        log_controls_layout.addWidget(self.selectAllLogButton)
        log_controls_layout.addWidget(self.saveLogButton)
        log_controls_layout.addStretch(1)
        log_panel_layout.addWidget(self.logControlsWidget)

        self.logTextEdit = QTextEdit()
        self.logTextEdit.setReadOnly(True)
        self.logTextEdit.setMinimumHeight(170)
        self.logTextEdit.setPlaceholderText("Processing log output will appear here.")
        log_panel_layout.addWidget(self.logTextEdit, stretch=1)
        self.logPanelWidget.setMinimumHeight(190)
        self.logPanelWidget.setVisible(False)

        self.mainSplitter.addWidget(self.topPanelWidget)
        self.mainSplitter.addWidget(self.logPanelWidget)
        self.mainSplitter.setStretchFactor(0, 1)
        self.mainSplitter.setStretchFactor(1, 0)

        close_layout = QHBoxLayout()
        close_layout.addStretch(1)
        self.closeButton = QPushButton("Close")
        close_layout.addWidget(self.closeButton)
        main_layout.addLayout(close_layout)


    def _icon_file_path(self, style_name: str, icon_name: str) -> Path:
        return Path(__file__).resolve().parent.parent / "resources" / "icons" / style_name / f"{icon_name}.svg"

    def _std_icon(self, standard_pixmap):
        """Return a desktop/theme-aware Qt standard icon."""
        return self.style().standardIcon(standard_pixmap)

    def _named_icon(self, icon_name: str, fallback_standard_pixmap):
        """Return the selected bundled icon, falling back to the Qt/KDE system icon."""
        if self._icon_style in {"color", "outline"}:
            icon_path = self._icon_file_path(self._icon_style, icon_name)
            if icon_path.exists():
                return QIcon(str(icon_path))
        return self._std_icon(fallback_standard_pixmap)

    def _set_icon_style(self, style_name: str):
        self._icon_style = style_name
        if style_name == "system":
            self.systemIconsAction.setChecked(True)
        elif style_name == "outline":
            self.outlineIconsAction.setChecked(True)
        else:
            self.colorIconsAction.setChecked(True)
        self._apply_icons()
        self._save_app_settings()




    def _ensure_rip_subtitle_size_preset_widgets(self) -> None:
        """Add the Rip Subtitles size preset combo if main.ui does not have it."""
        if hasattr(self, "ripSubtitleSizePresetComboBox"):
            return

        self.ripSubtitleSizePresetLabel = QLabel("Size Preset")
        self.ripSubtitleSizePresetComboBox = QComboBox()

        grid = getattr(self, "subtitleFormattingGridLayout", None)
        if grid is not None:
            # Move existing formatting rows down one row to make room.
            widgets_to_move = [
                ("maxCharsLabel", 1, 0), ("maxCharsSpinBox", 1, 1),
                ("maxWordsLabel", 1, 2), ("maxWordsSpinBox", 1, 3),
                ("timingQualityLabel", 2, 0), ("timingQualityComboBox", 2, 1),
                ("wordLevelCheckBox", 3, 0), ("regroupCheckBox", 3, 1),
                ("suppressSilenceCheckBox", 3, 2), ("skipExistingCheckBox", 3, 3),
                ("postProcessEnabledCheckBox", 4, 0),
            ]
            for name, row, col in widgets_to_move:
                widget = getattr(self, name, None)
                if widget is not None:
                    grid.removeWidget(widget)
                    if name == "postProcessEnabledCheckBox":
                        grid.addWidget(widget, row, col, 1, 2)
                    else:
                        grid.addWidget(widget, row, col)

            grid.addWidget(self.ripSubtitleSizePresetLabel, 0, 0)
            grid.addWidget(self.ripSubtitleSizePresetComboBox, 0, 1)
            self.ripSubtitleSizePresetComboBox.setMinimumWidth(160)

    def _tighten_process_subtitle_pairs(self) -> None:
        """Keep Process Subtitles label/control pairs tight and aligned."""
        pair_names = (
            "postProcessMinDurationPair",
            "postProcessMaxGapPair",
            "postProcessWrapWidthPair",
            "postProcessMaxCombinedCharsPair",
            "postProcessShortSubMaxCharsPair",
            "postProcessSuspiciousMaxDurationPair",
            "postProcessSuspiciousShortMaxCharsPair",
        )
        for name in pair_names:
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        # Keep the numeric widgets compact and consistent.
        for control in (
            self.postProcessMinDurationDoubleSpinBox,
            self.postProcessMaxGapDoubleSpinBox,
            self.postProcessWrapWidthSpinBox,
            self.postProcessMaxCombinedCharsSpinBox,
            self.postProcessShortSubMaxCharsSpinBox,
            self.postProcessSuspiciousMaxDurationDoubleSpinBox,
            self.postProcessSuspiciousShortMaxCharsSpinBox,
        ):
            control.setFixedWidth(120)


    def _ensure_parallel_rip_widgets(self) -> None:
        """Add parallel-rip controls if an older main.ui is opened."""
        if hasattr(self, "concurrentRipsSpinBox") and hasattr(self, "threadsPerJobSpinBox"):
            return

        self.concurrentRipsLabel = QLabel("Concurrent Rips")
        self.concurrentRipsSpinBox = QSpinBox()
        self.concurrentRipsSpinBox.setRange(1, 3)
        self.concurrentRipsSpinBox.setValue(1)

        self.threadsPerJobLabel = QLabel("Threads per Job")
        self.threadsPerJobSpinBox = QSpinBox()
        self.threadsPerJobSpinBox.setRange(1, 1)
        self.threadsPerJobSpinBox.setValue(1)

        grid = getattr(self, "generalSettingsGridLayout", None)
        if grid is not None:
            grid.addWidget(self.concurrentRipsLabel, 2, 0)
            grid.addWidget(self.concurrentRipsSpinBox, 2, 1)
            grid.addWidget(self.threadsPerJobLabel, 2, 2)
            grid.addWidget(self.threadsPerJobSpinBox, 2, 3)

            # Move the Language row down if it is present.
            for widget_name, row, col, colspan in (
                ("fixedLanguageLabel", 3, 0, 1),
                ("fixedLanguageValueLabel", 3, 1, 3),
            ):
                widget = getattr(self, widget_name, None)
                if widget is not None:
                    grid.removeWidget(widget)
                    grid.addWidget(widget, row, col, 1, colspan)


    def _ensure_consolidate_tab(self) -> None:
        """Add the Consolidate Files workflow tab.

        This tab uses the shared media queue and moves or copies the queued
        media files, plus optional matching .srt files, into one destination
        folder after episodes have been renamed.
        """
        if hasattr(self, "consolidateTab"):
            return

        self.consolidateTab = QWidget()
        self.consolidateTab.setObjectName("consolidateTab")
        layout = QVBoxLayout(self.consolidateTab)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        destination_group = QGroupBox("Destination")
        destination_layout = QGridLayout(destination_group)
        destination_layout.setHorizontalSpacing(8)
        destination_layout.setVerticalSpacing(8)
        destination_layout.setColumnStretch(1, 1)

        self.consolidateDestinationLineEdit = QLineEdit()
        self.consolidateDestinationLineEdit.setPlaceholderText("Select final season folder, for example: Season 03")
        self.consolidateBrowseButton = QPushButton("Browse...")

        destination_layout.addWidget(QLabel("Destination Folder"), 0, 0)
        destination_layout.addWidget(self.consolidateDestinationLineEdit, 0, 1)
        destination_layout.addWidget(self.consolidateBrowseButton, 0, 2)
        layout.addWidget(destination_group)

        options_group = QGroupBox("Options")
        options_layout = QGridLayout(options_group)
        options_layout.setHorizontalSpacing(18)
        options_layout.setVerticalSpacing(8)

        self.consolidateMoveRadioButton = QRadioButton("Move Files")
        self.consolidateCopyRadioButton = QRadioButton("Copy Files")
        self.consolidateIncludeSubtitlesCheckBox = QCheckBox("Include Matching Subtitles")
        self.consolidateCreateFolderCheckBox = QCheckBox("Create Destination Folder If Missing")
        self.consolidateMoveRadioButton.setChecked(True)
        self.consolidateIncludeSubtitlesCheckBox.setChecked(True)
        self.consolidateCreateFolderCheckBox.setChecked(True)

        options_layout.addWidget(self.consolidateMoveRadioButton, 0, 0)
        options_layout.addWidget(self.consolidateCopyRadioButton, 0, 1)
        options_layout.addWidget(self.consolidateIncludeSubtitlesCheckBox, 1, 0)
        options_layout.addWidget(self.consolidateCreateFolderCheckBox, 1, 1)
        layout.addWidget(options_group)

        hint_label = QLabel(
            "Uses the current media queue. Matching subtitles are files with the same name and a .srt extension."
        )
        hint_label.setWordWrap(True)
        hint_label.setStyleSheet("color: #888;")
        layout.addWidget(hint_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.consolidateFilesButton = QPushButton("Consolidate Files")
        buttons.addWidget(self.consolidateFilesButton)
        layout.addLayout(buttons)
        layout.addStretch(1)

        # Insert between Rename Episodes and Rip Subtitles.
        self.workflowTabs.insertTab(1, self.consolidateTab, "Consolidate Files")

    def _fix_tab_area_stretch(self) -> None:
        """Keep tab pages compact and send extra vertical space to the queue table."""
        try:
            # Top panel is: tabs, shared buttons, hint, table, status.
            # Only the queue table should stretch vertically.
            if hasattr(self, "topPanelLayout"):
                for i in range(self.topPanelLayout.count()):
                    self.topPanelLayout.setStretch(i, 0)
                if hasattr(self, "tableWidget"):
                    table_index = self.topPanelLayout.indexOf(self.tableWidget)
                    if table_index >= 0:
                        self.topPanelLayout.setStretch(table_index, 1)

            # The tab widget should size to its contents instead of greedily
            # taking vertical space from the queue table.
            if hasattr(self, "workflowTabs"):
                self.workflowTabs.setSizePolicy(
                    QSizePolicy.Policy.Expanding,
                    QSizePolicy.Policy.Maximum,
                )

            # Group boxes inside the tabs should also stay content-sized.
            for name in (
                "renameSettingsGroupBox",
                "generalSettingsGroupBox",
                "formattingGroupBox",
                "postProcessingGroupBox",
            ):
                widget = getattr(self, name, None)
                if widget is not None:
                    widget.setSizePolicy(
                        QSizePolicy.Policy.Expanding,
                        QSizePolicy.Policy.Maximum,
                    )

            # If the tab layouts have leftover vertical stretch, put it at the
            # bottom with a zero-sized stretch instead of letting controls spread.
            for layout_name in ("renameTabLayout", "ripTabLayout", "processTabLayout"):
                layout = getattr(self, layout_name, None)
                if layout is not None:
                    for i in range(layout.count()):
                        layout.setStretch(i, 0)

            if hasattr(self, "tableWidget"):
                self.tableWidget.setSizePolicy(
                    QSizePolicy.Policy.Expanding,
                    QSizePolicy.Policy.Expanding,
                )
        except Exception:
            # Layout polish should never prevent the app from launching.
            pass


    def _apply_icons(self):
        """Apply the selected icon style to common actions and buttons.

        Available styles:
        - System Theme: native Qt/KDE theme icons
        - Color: bundled high-contrast color SVG icons
        - Outline: bundled monochrome outline SVG icons
        """
        sp = QStyle.StandardPixmap

        file_icon = self._named_icon("add_file", sp.SP_FileIcon)
        folder_icon = self._named_icon("add_folder", sp.SP_DirOpenIcon)
        rename_icon = self._named_icon("rename", sp.SP_FileDialogDetailedView)
        play_icon = self._named_icon("play", sp.SP_MediaPlay)
        stop_icon = self._named_icon("stop", sp.SP_MediaStop)
        gear_icon = self._named_icon("settings", sp.SP_FileDialogContentsView)
        reset_icon = self._named_icon("reset", sp.SP_BrowserReload)
        trash_icon = self._named_icon("trash", sp.SP_TrashIcon)
        save_icon = self._named_icon("save", sp.SP_DialogSaveButton)
        help_icon = self._named_icon("help", sp.SP_DialogHelpButton)
        info_icon = self._named_icon("info", sp.SP_MessageBoxInformation)
        process_icon = self._named_icon("process", sp.SP_DialogApplyButton)
        close_icon = self._named_icon("close", sp.SP_DialogCloseButton)
        log_icon = self._named_icon("log", sp.SP_FileDialogInfoView)
        select_icon = self._named_icon("select_all", sp.SP_FileDialogListView)

        # Menu actions
        self.openHelpAction.setIcon(help_icon)
        self.aboutAction.setIcon(info_icon)
        if hasattr(self, "iconStyleMenu") and self.iconStyleMenu is not None:
            self.iconStyleMenu.setIcon(gear_icon)
        self.systemIconsAction.setIcon(self._std_icon(sp.SP_DesktopIcon))
        self.colorIconsAction.setIcon(self._named_icon("palette", sp.SP_DialogApplyButton))
        self.outlineIconsAction.setIcon(self._named_icon("outline", sp.SP_FileDialogDetailedView))
        self.openSettingsFolderAction.setIcon(folder_icon)
        self.resetAllSettingsAction.setIcon(reset_icon)

        # Workflow tabs
        self.workflowTabs.setTabIcon(0, rename_icon)
        self.workflowTabs.setTabIcon(1, self._named_icon("copy", sp.SP_FileDialogNewFolder))
        self.workflowTabs.setTabIcon(2, play_icon)
        self.workflowTabs.setTabIcon(3, process_icon)

        # Rename tab
        self.renameAddFilesButton.setIcon(file_icon)
        self.renameAddFolderButton.setIcon(folder_icon)
        self.renameEpisodesButton.setIcon(rename_icon)

        # Consolidate Files tab
        if hasattr(self, "consolidateBrowseButton"):
            self.consolidateBrowseButton.setIcon(folder_icon)
        if hasattr(self, "consolidateFilesButton"):
            self.consolidateFilesButton.setIcon(self._named_icon("copy", sp.SP_FileDialogNewFolder))

        # Rip subtitles tab
        self.addFilesButton.setIcon(file_icon)
        self.addFolderButton.setIcon(folder_icon)
        self.startButton.setIcon(play_icon)
        self.cancelProcessingButton.setIcon(stop_icon)
        self.advancedSettingsButton.setIcon(gear_icon)
        self.resetDefaultsButton.setIcon(reset_icon)

        # Process subtitles tab
        self.addSubtitleFilesButton.setIcon(file_icon)
        self.addSubtitleFolderButton.setIcon(folder_icon)
        self.processSubtitlesButton.setIcon(process_icon)

        # Shared queue/log controls
        self.clearListButton.setIcon(trash_icon)
        self.removeSelectedButton.setIcon(trash_icon)
        self.logToggleButton.setIcon(log_icon)
        self.clearLogButton.setIcon(trash_icon)
        self.selectAllLogButton.setIcon(select_icon)
        self.saveLogButton.setIcon(save_icon)
        self.closeButton.setIcon(close_icon)

    def _normalize_control_heights(self):
        """Keep controls at their native/default Qt height instead of allowing
        layout compression to shave a few pixels off combo/spin boxes.
        """
        controls = [
            self.modelComboBox,
            self.inputExtensionComboBox,
            self.outputFormatComboBox,
            self.threadsSpinBox,
            self.concurrentRipsSpinBox,
            self.threadsPerJobSpinBox,
            self.maxCharsSpinBox,
            self.maxWordsSpinBox,
            self.taskComboBox,
            self.deviceComboBox,
            self.temperatureDoubleSpinBox,
            self.beamSizeSpinBox,
            self.bestOfSpinBox,
            self.initialPromptLineEdit,
            self.consolidateDestinationLineEdit,
            self.renameShowNameLineEdit,
            self.renameSeasonSpinBox,
            self.renameStartEpisodeSpinBox,
            self.postProcessPresetComboBox,
            self.postProcessMinDurationDoubleSpinBox,
            self.postProcessMaxGapDoubleSpinBox,
            self.postProcessMaxCombinedCharsSpinBox,
            self.postProcessShortSubMaxCharsSpinBox,
            self.postProcessWrapWidthSpinBox,
            self.postProcessBackupDirLineEdit,
            self.timingQualityComboBox,
            self.ripSubtitleSizePresetComboBox,
            self.postProcessSuspiciousMaxDurationDoubleSpinBox,
            self.postProcessSuspiciousShortMaxCharsSpinBox,
        ]
        for control in controls:
            control.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            control.setMinimumHeight(max(control.minimumSizeHint().height(), 30))

        # Keep the Process Subtitles tab compact. These controls are short
        # numeric/text values, so full-width fields waste space.
        for control in (
            self.postProcessMinDurationDoubleSpinBox,
            self.postProcessMaxGapDoubleSpinBox,
            self.postProcessMaxCombinedCharsSpinBox,
            self.postProcessShortSubMaxCharsSpinBox,
            self.postProcessWrapWidthSpinBox,
            self.postProcessSuspiciousMaxDurationDoubleSpinBox,
            self.postProcessSuspiciousShortMaxCharsSpinBox,
        ):
            control.setFixedWidth(120)
        self.postProcessPresetComboBox.setMinimumWidth(180)
        self.postProcessPresetComboBox.setMaximumWidth(260)

    def _configure_controls(self):
        self.modelComboBox.addItems(MODELS)
        self.outputFormatComboBox.addItems(OUTPUT_FORMATS)
        self.inputExtensionComboBox.addItems(INPUT_EXTENSIONS)
        self.timingQualityComboBox.addItems(TIMING_QUALITY_PRESETS)
        self.ripSubtitleSizePresetComboBox.addItems(RIP_SUBTITLE_SIZE_PRESET_NAMES)
        self.postProcessPresetComboBox.addItems(POST_PROCESSING_PRESET_NAMES)
        self.taskComboBox.addItems(TASKS)
        self.deviceComboBox.addItems(DEVICES)

        self.cpu_thread_count = os.cpu_count() or 1
        self.threadsSpinBox.setRange(1, self.cpu_thread_count)
        self.threadsSpinBox.setToolTip(f"Detected logical CPU threads: {self.cpu_thread_count}")
        self.concurrentRipsSpinBox.setRange(1, 3)
        self.concurrentRipsSpinBox.setToolTip("Number of Stable-TS jobs to run at the same time.")
        self.threadsPerJobSpinBox.setRange(1, max(1, self.threadsSpinBox.value()))
        self.threadsPerJobSpinBox.setToolTip("Threads assigned to each Stable-TS job. Auto-calculates from Threads / Concurrent Rips, but can be lowered manually.")
        self._update_threads_per_job_limit()
        self.maxCharsSpinBox.setRange(1, 500)
        self.maxWordsSpinBox.setRange(1, 100)
        self.beamSizeSpinBox.setRange(1, 20)
        self.bestOfSpinBox.setRange(1, 20)
        self.useBeamSearchCheckBox.setToolTip("When disabled, Media Workshop does not add --beam_size or --best_of to the Stable-TS command.")
        self.beamSizeSpinBox.setToolTip("Beam search can improve difficult audio but may significantly increase processing time when greater than 1.")
        self.bestOfSpinBox.setToolTip("Higher values may improve sampling quality but can significantly increase processing time.")
        self._update_beam_search_controls()
        self.temperatureDoubleSpinBox.setRange(0.0, 1.0)
        self.temperatureDoubleSpinBox.setSingleStep(0.1)
        self.temperatureDoubleSpinBox.setDecimals(2)
        self.initialPromptLineEdit.setPlaceholderText("Optional prompt/context for Whisper")

        self.postProcessMinDurationDoubleSpinBox.setRange(0.0, 10.0)
        self.postProcessMinDurationDoubleSpinBox.setSingleStep(0.05)
        self.postProcessMinDurationDoubleSpinBox.setDecimals(2)
        self.postProcessMaxGapDoubleSpinBox.setRange(0.0, 10.0)
        self.postProcessMaxGapDoubleSpinBox.setSingleStep(0.05)
        self.postProcessMaxGapDoubleSpinBox.setDecimals(2)
        self.postProcessMaxCombinedCharsSpinBox.setRange(1, 500)
        self.postProcessShortSubMaxCharsSpinBox.setRange(1, 250)
        self.postProcessWrapWidthSpinBox.setRange(10, 120)
        self.postProcessBackupDirLineEdit.setPlaceholderText("sub_backups")
        self.postProcessSuspiciousMaxDurationDoubleSpinBox.setRange(0.5, 30.0)
        self.postProcessSuspiciousMaxDurationDoubleSpinBox.setSingleStep(0.25)
        self.postProcessSuspiciousMaxDurationDoubleSpinBox.setDecimals(2)
        self.postProcessSuspiciousShortMaxCharsSpinBox.setRange(1, 250)



    def _update_beam_search_controls(self):
        enabled = self.useBeamSearchCheckBox.isChecked()
        for widget in (self.beamSizeLabel, self.beamSizeSpinBox, self.bestOfLabel, self.bestOfSpinBox):
            widget.setEnabled(enabled)
        self.beamWarningLabel.setVisible(enabled)
        self._save_app_settings()

    def _auto_threads_per_job(self) -> int:
        total_threads = max(1, self.threadsSpinBox.value())
        jobs = max(1, self.concurrentRipsSpinBox.value())
        return max(1, total_threads // jobs)

    def _update_threads_per_job_limit(self):
        if not hasattr(self, "threadsPerJobSpinBox"):
            return
        max_per_job = self._auto_threads_per_job()
        self.threadsPerJobSpinBox.setMaximum(max_per_job)
        if not self._threads_per_job_user_modified or self.threadsPerJobSpinBox.value() > max_per_job:
            self.threadsPerJobSpinBox.blockSignals(True)
            self.threadsPerJobSpinBox.setValue(max_per_job)
            self.threadsPerJobSpinBox.blockSignals(False)

    def _threads_or_jobs_changed(self):
        self._threads_per_job_user_modified = False
        self._update_threads_per_job_limit()
        self._save_app_settings()

    def _threads_per_job_changed(self):
        if not getattr(self, "_loading_settings", False):
            self._threads_per_job_user_modified = True
        self._save_app_settings()

    def _connect_signals(self):
        self.resetDefaultsButton.clicked.connect(self.reset_to_defaults)
        self.threadsSpinBox.valueChanged.connect(self._threads_or_jobs_changed)
        self.concurrentRipsSpinBox.valueChanged.connect(self._threads_or_jobs_changed)
        self.threadsPerJobSpinBox.valueChanged.connect(self._threads_per_job_changed)
        self.useBeamSearchCheckBox.toggled.connect(self._update_beam_search_controls)
        self.openSettingsFolderAction.triggered.connect(self.open_settings_folder)
        self.resetAllSettingsAction.triggered.connect(self.reset_all_settings)
        self.timingQualityComboBox.currentTextChanged.connect(self._apply_timing_quality_preset)
        self.ripSubtitleSizePresetComboBox.currentTextChanged.connect(self._apply_rip_subtitle_size_preset)
        self.postProcessPresetComboBox.currentTextChanged.connect(self._apply_post_processing_preset)
        self._connect_setting_persistence_signals()
        self.advancedSettingsButton.clicked.connect(self.advancedDialog.exec)
        self.renameShowNameLineEdit.textChanged.connect(self._update_rename_preview)
        self.renameSeasonSpinBox.valueChanged.connect(self._update_rename_preview)
        self.renameStartEpisodeSpinBox.valueChanged.connect(self._update_rename_preview)
        self.clearListButton.clicked.connect(self.clear_list)
        self.removeSelectedButton.clicked.connect(self.remove_selected_rows)
        self.renameEpisodesButton.clicked.connect(self.rename_episodes)
        self.consolidateBrowseButton.clicked.connect(self.browse_consolidate_destination)
        self.consolidateFilesButton.clicked.connect(self.consolidate_files)
        self.workflowTabs.currentChanged.connect(self._workflow_tab_changed)
        self.renameAddFilesButton.clicked.connect(self.add_files_from_dialog)
        self.renameAddFolderButton.clicked.connect(self.add_folder_from_dialog)
        self.addSubtitleFilesButton.clicked.connect(self.add_subtitle_files_from_dialog)
        self.addSubtitleFolderButton.clicked.connect(self.add_subtitle_folder_from_dialog)
        self.processSubtitlesButton.clicked.connect(self.process_existing_subtitles)
        self.logToggleButton.toggled.connect(self._toggle_log)
        self.startButton.clicked.connect(self.start_processing)
        self.cancelProcessingButton.clicked.connect(self.cancel_processing)
        self.closeButton.clicked.connect(self.close)
        self.addFilesButton.clicked.connect(self.add_files_from_dialog)
        self.addFolderButton.clicked.connect(self.add_folder_from_dialog)
        self.tableWidget.customContextMenuRequested.connect(self._show_table_context_menu)
        self.clearLogButton.clicked.connect(self.clear_log)
        self.selectAllLogButton.clicked.connect(self.select_all_log)
        self.saveLogButton.clicked.connect(self.save_log)
        self.openHelpAction.triggered.connect(self.open_help)
        self.aboutAction.triggered.connect(self.show_about_dialog)
        self.systemIconsAction.triggered.connect(lambda _checked=False: self._set_icon_style("system"))
        self.colorIconsAction.triggered.connect(lambda _checked=False: self._set_icon_style("color"))
        self.outlineIconsAction.triggered.connect(lambda _checked=False: self._set_icon_style("outline"))


    def _help_file_path(self) -> Path:
        return Path(__file__).resolve().parent.parent / "resources" / "media_workshop_help.html"

    def open_help(self):
        help_path = self._help_file_path()
        if not help_path.exists():
            QMessageBox.warning(self, "Help Not Found", f"Could not find help file:\n{help_path}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(help_path)))

    def show_about_dialog(self):
        QMessageBox.about(
            self,
            "About Media Workshop",
            "<b>Media Workshop</b><br><br>"
            "A desktop workflow tool for preparing TV episodes and movies for Plex.<br><br>"
            "Workflows:<br>"
            "&bull; Rename MakeMKV episode rips<br>"
            "&bull; Generate subtitles with Stable-TS<br>"
            "&bull; Post-process existing or generated SRT subtitles<br><br>"
            "Target environment: Ubuntu/KDE, Python, Qt, Stable-TS 2.19.1."
        )

    def _configure_table(self):
        table = self.tableWidget
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["File", "Status", "Progress", "Duration"])
        table.setAcceptDrops(True)
        table.viewport().setAcceptDrops(True)
        table.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        table.verticalHeader().setVisible(False)
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self._resize_columns()

    def _workflow_tab_changed(self, index: int):
        modes = {0: "rename", 1: "consolidate", 2: "rip", 3: "srt"}
        new_mode = modes.get(index, "rip")
        old_mode = self._queue_mode

        if self._active_processes or self._process is not None:
            QMessageBox.warning(self, "Processing Active", "Cancel processing before switching workflows.")
            self.workflowTabs.blockSignals(True)
            self.workflowTabs.setCurrentIndex({"rename": 0, "consolidate": 1, "rip": 2, "srt": 3}.get(old_mode, 2))
            self.workflowTabs.blockSignals(False)
            return

        # Rename Episodes, Consolidate Files, and Rip Subtitles intentionally
        # share the same media queue. This supports the normal workflow:
        # load MakeMKV files -> rename -> consolidate -> rip subtitles.
        compatible_media_modes = {"rename", "consolidate", "rip"}
        queues_are_compatible = old_mode in compatible_media_modes and new_mode in compatible_media_modes

        if self.tableWidget.rowCount() > 0 and new_mode != old_mode and not queues_are_compatible:
            reply = QMessageBox.question(
                self,
                "Clear Queue?",
                "This workflow uses a different queue type. Clear the current queue and switch?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                self.workflowTabs.blockSignals(True)
                self.workflowTabs.setCurrentIndex({"rename": 0, "consolidate": 1, "rip": 2, "srt": 3}.get(old_mode, 2))
                self.workflowTabs.blockSignals(False)
                return
            self.clear_list()

        self._queue_mode = new_mode
        if queues_are_compatible and new_mode != old_mode and self.tableWidget.rowCount() > 0:
            self.append_log(f"Workflow changed: {self.workflowTabs.tabText(index)}; media queue kept.")
        else:
            self.append_log(f"Workflow changed: {self.workflowTabs.tabText(index)}")
        self.update_status_bar()

    def eventFilter(self, watched, event):
        if watched is self.tableWidget and event.type() == QEvent.Type.Resize:
            self._resize_columns()
        return super().eventFilter(watched, event)

    def _resize_columns(self):
        total_width = max(0, self.tableWidget.viewport().width())

        # Keep the startup view looking polished even when the queue is empty.
        # The File column gets the remaining/stretch-like space, while the
        # utility columns stay wide enough to show their headers.
        min_status_width = 120
        min_progress_width = 90
        min_duration_width = 110

        status_width = max(min_status_width, int(total_width * 0.11))
        progress_width = max(min_progress_width, int(total_width * 0.08))
        duration_width = max(min_duration_width, int(total_width * 0.10))
        file_width = max(260, total_width - status_width - progress_width - duration_width)

        self.tableWidget.setColumnWidth(0, file_width)
        self.tableWidget.setColumnWidth(1, status_width)
        self.tableWidget.setColumnWidth(2, progress_width)
        self.tableWidget.setColumnWidth(3, duration_width)

    def _update_rename_preview(self):
        show_name = " ".join(self.renameShowNameLineEdit.text().strip().split()) or "Perry Mason"
        season = self.renameSeasonSpinBox.value()
        episode = self.renameStartEpisodeSpinBox.value()
        self.renamePreviewLabel.setText(f"Example output: {show_name} S{season:02d}E{episode:02d}.mkv")

    def _apply_timing_quality_preset(self, preset: str):
        """Apply simple timing presets without exposing too many Stable-TS internals.

        Fast: fewer timing passes.
        Normal: suppress silence, no refinement.
        Accurate: suppress silence plus timestamp refinement.
        """
        if preset == "Fast":
            self.suppressSilenceCheckBox.setChecked(False)
            self.refineCheckBox.setChecked(False)
        elif preset == "Accurate":
            self.suppressSilenceCheckBox.setChecked(True)
            self.refineCheckBox.setChecked(True)
        else:
            self.suppressSilenceCheckBox.setChecked(True)
            self.refineCheckBox.setChecked(False)
        if not self._loading_settings:
            self._save_app_settings()



    def _apply_rip_subtitle_size_preset(self, preset: str):
        if preset not in RIP_SUBTITLE_SIZE_PRESETS:
            return
        was_loading = self._loading_settings
        self._loading_settings = True
        values = RIP_SUBTITLE_SIZE_PRESETS[preset]
        self.maxCharsSpinBox.setValue(values["max_chars"])
        self.maxWordsSpinBox.setValue(values["max_words"])
        self._loading_settings = was_loading
        if not self._loading_settings:
            self._save_app_settings()

    def _mark_rip_subtitle_size_preset_custom(self):
        if self._loading_settings:
            return
        if self.ripSubtitleSizePresetComboBox.currentText() != "Custom":
            self.ripSubtitleSizePresetComboBox.blockSignals(True)
            self.ripSubtitleSizePresetComboBox.setCurrentText("Custom")
            self.ripSubtitleSizePresetComboBox.blockSignals(False)
        self._save_app_settings()

    def _apply_post_processing_preset(self, preset: str):
        if preset not in POST_PROCESSING_PRESETS:
            return
        was_loading = self._loading_settings
        self._loading_settings = True
        values = POST_PROCESSING_PRESETS[preset]
        self.postProcessMinDurationDoubleSpinBox.setValue(values["post_process_min_duration"])
        self.postProcessMaxGapDoubleSpinBox.setValue(values["post_process_max_gap"])
        self.postProcessMaxCombinedCharsSpinBox.setValue(values["post_process_max_combined_chars"])
        self.postProcessShortSubMaxCharsSpinBox.setValue(values["post_process_short_sub_max_chars"])
        self.postProcessWrapWidthSpinBox.setValue(values["post_process_wrap_width"])
        self._loading_settings = was_loading
        if not self._loading_settings:
            self._save_app_settings()

    def _mark_post_processing_preset_custom(self):
        if self._loading_settings:
            return
        if self.postProcessPresetComboBox.currentText() != "Custom":
            self.postProcessPresetComboBox.blockSignals(True)
            self.postProcessPresetComboBox.setCurrentText("Custom")
            self.postProcessPresetComboBox.blockSignals(False)
        self._save_app_settings()

    def _connect_setting_persistence_signals(self):
        controls = [
            self.modelComboBox, self.inputExtensionComboBox, self.outputFormatComboBox,
            self.threadsSpinBox, self.concurrentRipsSpinBox, self.threadsPerJobSpinBox,
            self.wordLevelCheckBox, self.suppressSilenceCheckBox,
            self.maxCharsSpinBox, self.maxWordsSpinBox, self.regroupCheckBox,
            self.skipExistingCheckBox, self.timingQualityComboBox, self.ripSubtitleSizePresetComboBox, self.postProcessEnabledCheckBox,
            self.taskComboBox, self.deviceComboBox, self.fp16CheckBox, self.verboseCheckBox,
            self.refineCheckBox, self.conditionPreviousTextCheckBox, self.temperatureDoubleSpinBox,
            self.useBeamSearchCheckBox, self.beamSizeSpinBox, self.bestOfSpinBox, self.initialPromptLineEdit,
            self.consolidateDestinationLineEdit, self.consolidateMoveRadioButton, self.consolidateCopyRadioButton,
            self.consolidateIncludeSubtitlesCheckBox, self.consolidateCreateFolderCheckBox,
            self.postProcessBackupDirLineEdit, self.postProcessDetectSuspiciousCheckBox,
            self.postProcessSuspiciousMaxDurationDoubleSpinBox, self.postProcessSuspiciousShortMaxCharsSpinBox,
        ]
        for control in controls:
            if isinstance(control, QComboBox):
                control.currentTextChanged.connect(lambda _=None: self._save_app_settings())
            elif isinstance(control, (QCheckBox, QRadioButton)):
                control.toggled.connect(lambda _=None: self._save_app_settings())
            elif isinstance(control, (QSpinBox, QDoubleSpinBox)):
                control.valueChanged.connect(lambda _=None: self._save_app_settings())
            elif isinstance(control, QLineEdit):
                control.editingFinished.connect(self._save_app_settings)

        self.maxCharsSpinBox.valueChanged.connect(lambda _=None: self._mark_rip_subtitle_size_preset_custom())
        self.maxWordsSpinBox.valueChanged.connect(lambda _=None: self._mark_rip_subtitle_size_preset_custom())

        for control in (
            self.postProcessMinDurationDoubleSpinBox,
            self.postProcessMaxGapDoubleSpinBox,
            self.postProcessMaxCombinedCharsSpinBox,
            self.postProcessShortSubMaxCharsSpinBox,
            self.postProcessWrapWidthSpinBox,
        ):
            control.valueChanged.connect(lambda _=None: self._mark_post_processing_preset_custom())


    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def _apply_requested_rip_defaults(self):
        """Force the user-facing Rip Subtitles defaults.

        This guards against stale Designer widget values or old saved settings
        from earlier development builds.
        """
        self.modelComboBox.setCurrentText("medium")
        self.ripSubtitleSizePresetComboBox.setCurrentText("TV Shows")
        self.maxCharsSpinBox.setValue(60)
        self.maxWordsSpinBox.setValue(15)
        self.timingQualityComboBox.setCurrentText("Normal")
        self.suppressSilenceCheckBox.setChecked(True)
        self.regroupCheckBox.setChecked(True)

    def reset_to_defaults(self):
        was_loading = self._loading_settings
        self._loading_settings = True
        self.modelComboBox.setCurrentText(DEFAULTS.model)
        self.inputExtensionComboBox.setCurrentText(DEFAULTS.input_extension)

        # Default to the maximum detected CPU thread count. With the default
        # two concurrent rips, Threads per Job becomes half of the total.
        self.threadsSpinBox.setValue(max(1, self.cpu_thread_count))
        self.concurrentRipsSpinBox.setValue(getattr(DEFAULTS, "concurrent_rips", 2))
        self._threads_per_job_user_modified = False
        self._update_threads_per_job_limit()
        self.threadsPerJobSpinBox.setValue(self._auto_threads_per_job())
        self.outputFormatComboBox.setCurrentText(DEFAULTS.output_format)
        self.wordLevelCheckBox.setChecked(DEFAULTS.word_level)
        self.suppressSilenceCheckBox.setChecked(DEFAULTS.suppress_silence)
        self.maxCharsSpinBox.setValue(DEFAULTS.max_chars)
        self.maxWordsSpinBox.setValue(DEFAULTS.max_words)
        self.regroupCheckBox.setChecked(DEFAULTS.regroup)
        self.skipExistingCheckBox.setChecked(DEFAULTS.skip_existing)
        self.timingQualityComboBox.setCurrentText(DEFAULTS.timing_quality)
        self.ripSubtitleSizePresetComboBox.setCurrentText(getattr(DEFAULTS, "rip_subtitle_size_preset", "TV Shows"))
        self._apply_timing_quality_preset(DEFAULTS.timing_quality)

        self.taskComboBox.setCurrentText(DEFAULTS.task)
        self.deviceComboBox.setCurrentText(DEFAULTS.device)
        self.fp16CheckBox.setChecked(DEFAULTS.fp16)
        self.verboseCheckBox.setChecked(DEFAULTS.verbose)
        self.refineCheckBox.setChecked(DEFAULTS.refine)
        self.conditionPreviousTextCheckBox.setChecked(DEFAULTS.condition_on_previous_text)
        self.temperatureDoubleSpinBox.setValue(DEFAULTS.temperature)
        self.useBeamSearchCheckBox.setChecked(getattr(DEFAULTS, "use_beam_search", False))
        self.beamSizeSpinBox.setValue(DEFAULTS.beam_size)
        self.bestOfSpinBox.setValue(DEFAULTS.best_of)
        self.initialPromptLineEdit.setText(DEFAULTS.initial_prompt)

        self.postProcessEnabledCheckBox.setChecked(DEFAULTS.post_process_enabled)
        self.postProcessPresetComboBox.setCurrentText(DEFAULTS.post_process_preset)
        self.postProcessMinDurationDoubleSpinBox.setValue(DEFAULTS.post_process_min_duration)
        self.postProcessMaxGapDoubleSpinBox.setValue(DEFAULTS.post_process_max_gap)
        self.postProcessMaxCombinedCharsSpinBox.setValue(DEFAULTS.post_process_max_combined_chars)
        self.postProcessShortSubMaxCharsSpinBox.setValue(DEFAULTS.post_process_short_sub_max_chars)
        self.postProcessWrapWidthSpinBox.setValue(DEFAULTS.post_process_wrap_width)
        self.postProcessBackupDirLineEdit.setText(DEFAULTS.post_process_backup_dir)
        self.postProcessDetectSuspiciousCheckBox.setChecked(DEFAULTS.post_process_detect_suspicious)
        self.postProcessSuspiciousMaxDurationDoubleSpinBox.setValue(DEFAULTS.post_process_suspicious_max_duration)
        self.postProcessSuspiciousShortMaxCharsSpinBox.setValue(DEFAULTS.post_process_suspicious_short_sub_max_chars)
        self._apply_requested_rip_defaults()
        self._update_rename_preview()
        self._loading_settings = was_loading
        if not self._loading_settings:
            self._save_app_settings()

    def current_settings(self) -> dict:
        return {
            "app_settings_version": APP_SETTINGS_VERSION,
            "model": self.modelComboBox.currentText(),
            "input_extension": self.inputExtensionComboBox.currentText(),
            "threads": self.threadsSpinBox.value(),
            "concurrent_rips": self.concurrentRipsSpinBox.value(),
            "threads_per_job": self.threadsPerJobSpinBox.value(),
            "language": DEFAULTS.language,
            "output_format": self.outputFormatComboBox.currentText(),
            "word_level": self.wordLevelCheckBox.isChecked(),
            "suppress_silence": self.suppressSilenceCheckBox.isChecked(),
            "max_chars": self.maxCharsSpinBox.value(),
            "max_words": self.maxWordsSpinBox.value(),
            "regroup": self.regroupCheckBox.isChecked(),
            "skip_existing": self.skipExistingCheckBox.isChecked(),
            "timing_quality": self.timingQualityComboBox.currentText(),
            "rip_subtitle_size_preset": self.ripSubtitleSizePresetComboBox.currentText(),
            "task": self.taskComboBox.currentText(),
            "device": self.deviceComboBox.currentText(),
            "fp16": self.fp16CheckBox.isChecked(),
            "verbose": self.verboseCheckBox.isChecked(),
            "refine": self.refineCheckBox.isChecked(),
            "condition_on_previous_text": self.conditionPreviousTextCheckBox.isChecked(),
            "temperature": self.temperatureDoubleSpinBox.value(),
            "use_beam_search": self.useBeamSearchCheckBox.isChecked(),
            "beam_size": self.beamSizeSpinBox.value(),
            "best_of": self.bestOfSpinBox.value(),
            "initial_prompt": self.initialPromptLineEdit.text().strip(),
            "post_process_enabled": self.postProcessEnabledCheckBox.isChecked(),
            "post_process_preset": self.postProcessPresetComboBox.currentText(),
            "post_process_min_duration": self.postProcessMinDurationDoubleSpinBox.value(),
            "post_process_max_gap": self.postProcessMaxGapDoubleSpinBox.value(),
            "post_process_max_combined_chars": self.postProcessMaxCombinedCharsSpinBox.value(),
            "post_process_short_sub_max_chars": self.postProcessShortSubMaxCharsSpinBox.value(),
            "post_process_wrap_width": self.postProcessWrapWidthSpinBox.value(),
            "post_process_backup_dir": self.postProcessBackupDirLineEdit.text().strip() or DEFAULTS.post_process_backup_dir,
            "post_process_detect_suspicious": self.postProcessDetectSuspiciousCheckBox.isChecked(),
            "post_process_suspicious_max_duration": self.postProcessSuspiciousMaxDurationDoubleSpinBox.value(),
            "post_process_suspicious_short_sub_max_chars": self.postProcessSuspiciousShortMaxCharsSpinBox.value(),
            "consolidate_destination": self.consolidateDestinationLineEdit.text().strip(),
            "consolidate_operation": "copy" if self.consolidateCopyRadioButton.isChecked() else "move",
            "consolidate_include_subtitles": self.consolidateIncludeSubtitlesCheckBox.isChecked(),
            "consolidate_create_folder": self.consolidateCreateFolderCheckBox.isChecked(),
        }


    def _settings_path(self) -> Path:
        return settings_file_path()

    def _save_app_settings(self):
        if getattr(self, "_loading_settings", False):
            return
        try:
            path = self._settings_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            data = self.current_settings()
            data.update({
                "icon_style": self._icon_style,
                "window_width": self.width(),
                "window_height": self.height(),
                "show_log_expanded": self.logToggleButton.isChecked(),
            })
            path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        except Exception:
            # Settings persistence should never interrupt media processing.
            pass

    def _load_app_settings(self):
        path = self._settings_path()
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return

        # Settings from older development builds may contain bad experimental
        # values (for example max_chars=1, verbose=false, skip_existing=false).
        # When upgrading to this version, keep cosmetic/window preferences but
        # let the corrected rip-subtitle defaults take effect.
        if int(data.get("app_settings_version", 0) or 0) < APP_SETTINGS_VERSION:
            for key in (
                "model", "input_extension", "output_format",
                "threads", "concurrent_rips", "threads_per_job",
                "word_level", "suppress_silence", "max_chars", "max_words",
                "regroup", "skip_existing", "timing_quality", "rip_subtitle_size_preset",
                "task", "device", "fp16", "verbose", "refine",
                "condition_on_previous_text", "temperature",
                "use_beam_search", "beam_size", "best_of", "initial_prompt",
                "post_process_enabled", "post_process_preset",
                "post_process_min_duration", "post_process_max_gap",
                "post_process_max_combined_chars", "post_process_short_sub_max_chars",
                "post_process_wrap_width",
            ):
                data.pop(key, None)

        self._loading_settings = True
        try:
            self.modelComboBox.setCurrentText(data.get("model", self.modelComboBox.currentText()))
            self.inputExtensionComboBox.setCurrentText(data.get("input_extension", self.inputExtensionComboBox.currentText()))
            self.outputFormatComboBox.setCurrentText(data.get("output_format", self.outputFormatComboBox.currentText()))
            if "threads" in data:
                self.threadsSpinBox.setValue(min(int(data["threads"]), self.cpu_thread_count))
            if "concurrent_rips" in data:
                self.concurrentRipsSpinBox.setValue(max(1, min(3, int(data["concurrent_rips"]))))
            self._threads_per_job_user_modified = "threads_per_job" in data
            self._update_threads_per_job_limit()
            if "threads_per_job" in data:
                self.threadsPerJobSpinBox.setValue(max(1, min(int(data["threads_per_job"]), self.threadsPerJobSpinBox.maximum())))
            self.wordLevelCheckBox.setChecked(bool(data.get("word_level", self.wordLevelCheckBox.isChecked())))
            self.suppressSilenceCheckBox.setChecked(bool(data.get("suppress_silence", self.suppressSilenceCheckBox.isChecked())))
            if "max_chars" in data:
                self.maxCharsSpinBox.setValue(int(data["max_chars"]))
            if "max_words" in data:
                self.maxWordsSpinBox.setValue(int(data["max_words"]))
            self.regroupCheckBox.setChecked(bool(data.get("regroup", self.regroupCheckBox.isChecked())))
            self.skipExistingCheckBox.setChecked(bool(data.get("skip_existing", self.skipExistingCheckBox.isChecked())))
            self.timingQualityComboBox.setCurrentText(data.get("timing_quality", self.timingQualityComboBox.currentText()))
            self.ripSubtitleSizePresetComboBox.setCurrentText(data.get("rip_subtitle_size_preset", self.ripSubtitleSizePresetComboBox.currentText()))

            self.taskComboBox.setCurrentText(data.get("task", self.taskComboBox.currentText()))
            self.deviceComboBox.setCurrentText(data.get("device", self.deviceComboBox.currentText()))
            self.fp16CheckBox.setChecked(bool(data.get("fp16", self.fp16CheckBox.isChecked())))
            self.verboseCheckBox.setChecked(bool(data.get("verbose", self.verboseCheckBox.isChecked())))
            self.refineCheckBox.setChecked(bool(data.get("refine", self.refineCheckBox.isChecked())))
            self.conditionPreviousTextCheckBox.setChecked(bool(data.get("condition_on_previous_text", self.conditionPreviousTextCheckBox.isChecked())))
            if "temperature" in data:
                self.temperatureDoubleSpinBox.setValue(float(data["temperature"]))
            self.useBeamSearchCheckBox.setChecked(bool(data.get("use_beam_search", getattr(DEFAULTS, "use_beam_search", False))))
            if "beam_size" in data:
                self.beamSizeSpinBox.setValue(int(data["beam_size"]))
            if "best_of" in data:
                self.bestOfSpinBox.setValue(int(data["best_of"]))
            self.initialPromptLineEdit.setText(data.get("initial_prompt", self.initialPromptLineEdit.text()))
            self._update_beam_search_controls()
            self.consolidateDestinationLineEdit.setText(data.get("consolidate_destination", self.consolidateDestinationLineEdit.text()))
            if data.get("consolidate_operation") == "copy":
                self.consolidateCopyRadioButton.setChecked(True)
            else:
                self.consolidateMoveRadioButton.setChecked(True)
            self.consolidateIncludeSubtitlesCheckBox.setChecked(bool(data.get("consolidate_include_subtitles", self.consolidateIncludeSubtitlesCheckBox.isChecked())))
            self.consolidateCreateFolderCheckBox.setChecked(bool(data.get("consolidate_create_folder", self.consolidateCreateFolderCheckBox.isChecked())))

            self.postProcessEnabledCheckBox.setChecked(bool(data.get("post_process_enabled", self.postProcessEnabledCheckBox.isChecked())))
            self.postProcessPresetComboBox.setCurrentText(data.get("post_process_preset", self.postProcessPresetComboBox.currentText()))
            if "post_process_min_duration" in data:
                self.postProcessMinDurationDoubleSpinBox.setValue(float(data["post_process_min_duration"]))
            if "post_process_max_gap" in data:
                self.postProcessMaxGapDoubleSpinBox.setValue(float(data["post_process_max_gap"]))
            if "post_process_max_combined_chars" in data:
                self.postProcessMaxCombinedCharsSpinBox.setValue(int(data["post_process_max_combined_chars"]))
            if "post_process_short_sub_max_chars" in data:
                self.postProcessShortSubMaxCharsSpinBox.setValue(int(data["post_process_short_sub_max_chars"]))
            if "post_process_wrap_width" in data:
                self.postProcessWrapWidthSpinBox.setValue(int(data["post_process_wrap_width"]))
            self.postProcessBackupDirLineEdit.setText(data.get("post_process_backup_dir", self.postProcessBackupDirLineEdit.text()))
            self.postProcessDetectSuspiciousCheckBox.setChecked(bool(data.get("post_process_detect_suspicious", self.postProcessDetectSuspiciousCheckBox.isChecked())))
            if "post_process_suspicious_max_duration" in data:
                self.postProcessSuspiciousMaxDurationDoubleSpinBox.setValue(float(data["post_process_suspicious_max_duration"]))
            if "post_process_suspicious_short_sub_max_chars" in data:
                self.postProcessSuspiciousShortMaxCharsSpinBox.setValue(int(data["post_process_suspicious_short_sub_max_chars"]))

            width = int(data.get("window_width", self.width()))
            height = int(data.get("window_height", self.height()))
            self.resize(max(900, width), max(700, height))
            self.logToggleButton.setChecked(bool(data.get("show_log_expanded", self.logToggleButton.isChecked())))
            self._toggle_log(self.logToggleButton.isChecked())
        finally:
            self._loading_settings = False

        self._apply_timing_quality_preset(self.timingQualityComboBox.currentText())
        self._set_icon_style(data.get("icon_style", self._icon_style))

    def open_settings_folder(self):
        settings_dir = self._settings_path().parent
        settings_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(settings_dir)))

    def reset_all_settings(self):
        reply = QMessageBox.question(
            self,
            "Reset All Settings",
            "Reset all Media Workshop settings to defaults?\n\nThis will reset saved preferences such as icon style, timing quality, window size, and post-processing preset.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self._settings_path().unlink(missing_ok=True)
        except Exception:
            pass
        self._loading_settings = True
        self.reset_to_defaults()
        self._loading_settings = False
        self._set_icon_style("color")
        self._save_app_settings()
        QMessageBox.information(self, "Settings Reset", "All settings have been reset to defaults.")

    def closeEvent(self, event):
        self._save_app_settings()
        super().closeEvent(event)

    def build_stable_ts_args(self, file_path: str) -> list[str]:
        settings = self.current_settings()
        input_path = Path(file_path)
        output_path = input_path.with_suffix(f".{settings['output_format']}")

        args = [
            "stable-ts",
            str(input_path),
            "-o", str(output_path),
            "--model", settings["model"],
            "--language", DEFAULTS.language,
            "--output_format", settings["output_format"],
            "--word_level", str(settings["word_level"]).lower(),
            "--suppress_silence", str(settings["suppress_silence"]).lower(),
            "--max_chars", str(settings["max_chars"]),
            "--max_words", str(settings["max_words"]),
            "--regroup", str(settings["regroup"]).lower(),
            "--task", settings["task"],
            "--device", settings["device"],
            "--fp16", str(settings["fp16"]).lower(),
            "--temperature", str(settings["temperature"]),
            "--condition_on_previous_text", str(settings["condition_on_previous_text"]).lower(),
        ]
        # Do not pass --verbose 0. In non-interactive QProcess runs that can
        # suppress the Stable-TS progress stream and make the UI look frozen.
        # When unchecked, omit the flag and let Stable-TS use its own default.
        if settings.get("verbose"):
            args.extend(["--verbose", "1"])
        if settings.get("use_beam_search"):
            args.extend(["--beam_size", str(settings["beam_size"]), "--best_of", str(settings["best_of"])])
        if settings["refine"]:
            args.append("--refine")
        if settings["initial_prompt"]:
            args.extend(["--initial_prompt", settings["initial_prompt"]])
        return args

    # ------------------------------------------------------------------
    # Queue management
    # ------------------------------------------------------------------
    def _find_srt_files(self, paths: list[str]) -> list[Path]:
        found: list[Path] = []
        seen: set[Path] = set()
        for raw_path in paths:
            path = Path(raw_path).expanduser()
            if not path.exists():
                continue
            candidates = []
            if path.is_file() and path.suffix.lower() == ".srt":
                candidates = [path]
            elif path.is_dir():
                candidates = sorted(path.rglob("*.srt"), key=lambda p: str(p).lower())
            for candidate in candidates:
                resolved = candidate.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(resolved)
        return found

    def _ensure_mode_for_manual_add(self, mode: str):
        if self._queue_mode == mode:
            return
        index = {"rename": 0, "consolidate": 1, "rip": 2, "srt": 3}[mode]
        self.workflowTabs.setCurrentIndex(index)

    def add_dropped_paths(self, paths: list[str]):
        before_count = self.tableWidget.rowCount()
        if self._queue_mode == "srt":
            subtitle_files = self._find_srt_files(paths)
            for subtitle_file in subtitle_files:
                self.add_media_file(subtitle_file)
            added_count = self.tableWidget.rowCount() - before_count
            self.append_log(f"SRT drop received: {added_count} file(s) added, {len(subtitle_files) - added_count} duplicate/skipped.")
        else:
            selected_extension = self.inputExtensionComboBox.currentText() if self._queue_mode == "rip" else "All"
            media_files = find_media_files(paths, selected_extension)
            for media_file in media_files:
                self.add_media_file(media_file)
            added_count = self.tableWidget.rowCount() - before_count
            self.append_log(f"Media drop received: {added_count} file(s) added, {len(media_files) - added_count} duplicate/skipped.")
        self._resize_columns()
        self.update_status_bar()

    def add_files_from_dialog(self):
        exts = " ".join(f"*.{ext}" for ext in INPUT_EXTENSIONS if ext != "All")
        files, _ = QFileDialog.getOpenFileNames(self, "Add Media Files", str(Path.home()), f"Media Files ({exts});;All Files (*)")
        if files:
            self.add_dropped_paths(files)

    def add_folder_from_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "Add Media Folder", str(Path.home()))
        if folder:
            self.add_dropped_paths([folder])

    def add_subtitle_files_from_dialog(self):
        self._ensure_mode_for_manual_add("srt")
        files, _ = QFileDialog.getOpenFileNames(self, "Add Subtitle Files", str(Path.home()), "Subtitle Files (*.srt);;All Files (*)")
        if files:
            self.add_dropped_paths(files)

    def add_subtitle_folder_from_dialog(self):
        self._ensure_mode_for_manual_add("srt")
        folder = QFileDialog.getExistingDirectory(self, "Add Subtitle Folder", str(Path.home()))
        if folder:
            self.add_dropped_paths([folder])

    def add_media_file(self, path: Path):
        file_key = str(path)
        if file_key in self._known_files:
            return

        self._known_files.add(file_key)
        row = self.tableWidget.rowCount()
        self.tableWidget.insertRow(row)

        file_item = QTableWidgetItem(file_key)
        status_item = QTableWidgetItem("Pending")
        progress_item = QTableWidgetItem("-")
        duration_item = QTableWidgetItem("-")

        file_item.setData(self.PATH_ROLE, file_key)
        file_item.setToolTip(file_key)
        status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        progress_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        duration_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

        self.tableWidget.setItem(row, 0, file_item)
        self.tableWidget.setItem(row, 1, status_item)
        self.tableWidget.setItem(row, 2, progress_item)
        self.tableWidget.setItem(row, 3, duration_item)
        self._apply_row_status(row, "Pending", "-")
        self.update_status_bar()

    def clear_list(self):
        if self._active_processes or self._process is not None:
            QMessageBox.warning(self, "Processing Active", "Cancel processing before clearing the list.")
            return
        self.tableWidget.setRowCount(0)
        self._known_files.clear()
        self._row_start_times.clear()
        self.update_status_bar()
        self.append_log("Queue cleared.")

    def remove_selected_rows(self):
        if self._active_processes or self._process is not None:
            QMessageBox.warning(self, "Processing Active", "Cancel processing before removing items.")
            return

        rows = sorted({index.row() for index in self.tableWidget.selectedIndexes()}, reverse=True)
        if not rows:
            return

        for row in rows:
            path = self._path_for_row(row)
            if path:
                self._known_files.discard(path)
            self.tableWidget.removeRow(row)

        self.update_status_bar()
        self.append_log(f"Removed {len(rows)} selected file(s).")


    def browse_consolidate_destination(self):
        start_dir = self.consolidateDestinationLineEdit.text().strip() or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Select Destination Folder", start_dir)
        if folder:
            self.consolidateDestinationLineEdit.setText(folder)
            self._save_app_settings()

    def consolidate_files(self):
        if self._active_processes or self._process is not None:
            QMessageBox.warning(self, "Processing Active", "Cancel processing before consolidating files.")
            return
        if self.tableWidget.rowCount() == 0:
            QMessageBox.information(self, "No Files", "Add media files before consolidating.")
            return

        destination_dir = Path(self.consolidateDestinationLineEdit.text().strip()).expanduser()
        if not str(destination_dir):
            QMessageBox.warning(self, "Destination Required", "Select a destination folder before consolidating files.")
            self.consolidateDestinationLineEdit.setFocus()
            return

        create_folder = self.consolidateCreateFolderCheckBox.isChecked()
        if not destination_dir.exists():
            if not create_folder:
                QMessageBox.warning(self, "Destination Missing", f"Destination folder does not exist:\n{destination_dir}")
                return
            try:
                destination_dir.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                QMessageBox.warning(self, "Create Folder Failed", f"Could not create destination folder:\n{destination_dir}\n\n{exc}")
                return
        if not destination_dir.is_dir():
            QMessageBox.warning(self, "Invalid Destination", f"Destination is not a folder:\n{destination_dir}")
            return

        include_subtitles = self.consolidateIncludeSubtitlesCheckBox.isChecked()
        copy_files = self.consolidateCopyRadioButton.isChecked()
        operation_label = "Copy" if copy_files else "Move"

        planned: list[tuple[int, Path, Path, str]] = []
        seen_destinations: set[Path] = set()
        for row in range(self.tableWidget.rowCount()):
            source_text = self._path_for_row(row)
            if not source_text:
                continue
            source_path = Path(source_text)
            if not source_path.exists():
                QMessageBox.warning(self, "Consolidate Blocked", f"Source file not found:\n{source_path}")
                return

            destination_path = destination_dir / source_path.name
            planned.append((row, source_path, destination_path, "media"))
            seen_destinations.add(destination_path)

            if include_subtitles:
                subtitle_source = source_path.with_suffix(".srt")
                if subtitle_source.exists():
                    subtitle_destination = destination_dir / subtitle_source.name
                    if subtitle_destination in seen_destinations:
                        QMessageBox.warning(self, "Consolidate Blocked", f"Duplicate destination generated:\n{subtitle_destination}")
                        return
                    planned.append((row, subtitle_source, subtitle_destination, "subtitle"))
                    seen_destinations.add(subtitle_destination)

        conflicts = []
        for _row, source, destination, _kind in planned:
            try:
                same_file = source.resolve() == destination.resolve()
            except OSError:
                same_file = False
            if destination.exists() and not same_file:
                conflicts.append(destination)
        if conflicts:
            preview = "\n".join(str(path) for path in conflicts[:8])
            extra = "\n..." if len(conflicts) > 8 else ""
            QMessageBox.warning(self, "Consolidate Blocked", f"The following destination file(s) already exist:\n{preview}{extra}")
            return

        media_count = sum(1 for _row, _source, _destination, kind in planned if kind == "media")
        subtitle_count = sum(1 for _row, _source, _destination, kind in planned if kind == "subtitle")
        reply = QMessageBox.question(
            self,
            f"Confirm {operation_label}",
            f"{operation_label} {media_count} media file(s)"
            f" and {subtitle_count} matching subtitle file(s)"
            f" to:\n{destination_dir}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        completed = 0
        media_updates: dict[int, Path] = {}
        for row, source, destination, kind in planned:
            try:
                try:
                    same_file = source.resolve() == destination.resolve()
                except OSError:
                    same_file = False
                if same_file:
                    self.append_log(f"Consolidate skipped: already in destination: {source}")
                elif copy_files:
                    shutil.copy2(source, destination)
                    self.append_log(f"Copied: {source} -> {destination}")
                else:
                    shutil.move(str(source), str(destination))
                    self.append_log(f"Moved: {source} -> {destination}")
                completed += 1
                if kind == "media":
                    media_updates[row] = destination
            except OSError as exc:
                QMessageBox.warning(self, "Consolidate Failed", f"Could not consolidate:\n{source}\n\n{exc}")
                self.append_log(f"Consolidate failed: {source} -> {destination}: {exc}")
                break

        for row, destination in media_updates.items():
            old_path = self._path_for_row(row)
            if old_path:
                self._known_files.discard(old_path)
            self._known_files.add(str(destination))
            file_item = self.tableWidget.item(row, 0)
            if file_item:
                file_item.setText(str(destination))
                file_item.setData(self.PATH_ROLE, str(destination))
                file_item.setData(self.OUTPUT_PATH_ROLE, None)
                file_item.setToolTip(str(destination))
            self._apply_row_status(row, "Completed", "100%")

        self.update_status_bar()
        QMessageBox.information(self, "Consolidate Complete", f"Consolidated {completed} file(s).")

    def rename_episodes(self):
        if self._active_processes or self._process is not None:
            QMessageBox.warning(self, "Processing Active", "Cancel processing before renaming files.")
            return
        if self.tableWidget.rowCount() == 0:
            QMessageBox.information(self, "No Files", "Add files before renaming episodes.")
            return

        show_name = " ".join(self.renameShowNameLineEdit.text().strip().split())
        if not show_name:
            QMessageBox.warning(self, "Show Name Required", "Enter a show name before renaming episodes.")
            self.renameShowNameLineEdit.setFocus()
            return
        season = self.renameSeasonSpinBox.value()
        episode = self.renameStartEpisodeSpinBox.value()

        planned: list[tuple[int, Path, Path]] = []
        seen_destinations: set[Path] = set()
        for row in range(self.tableWidget.rowCount()):
            source_path_text = self._path_for_row(row)
            if not source_path_text:
                continue
            source_path = Path(source_path_text)
            destination = source_path.with_name(f"{show_name} S{season:02d}E{episode:02d}{source_path.suffix}")
            episode += 1
            if destination in seen_destinations:
                QMessageBox.warning(self, "Rename Failed", f"Duplicate destination generated:\n{destination}")
                return
            seen_destinations.add(destination)
            planned.append((row, source_path, destination))

        conflicts = [destination for _, source, destination in planned if destination.exists() and destination != source]
        if conflicts:
            preview = "\n".join(str(path) for path in conflicts[:8])
            extra = "\n..." if len(conflicts) > 8 else ""
            QMessageBox.warning(self, "Rename Blocked", f"The following output file(s) already exist:\n{preview}{extra}")
            return

        confirmation_lines = []
        for _, source, destination in planned[:10]:
            confirmation_lines.append(f"{source.name}  →  {destination.name}")
        if len(planned) > 10:
            confirmation_lines.append("...")
        reply = QMessageBox.question(
            self,
            "Confirm Rename",
            "Rename queued files in this order?\n\n" + "\n".join(confirmation_lines),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        renamed_count = 0
        for row, source, destination in planned:
            try:
                if source != destination:
                    source.rename(destination)
            except OSError as exc:
                QMessageBox.warning(self, "Rename Failed", f"Could not rename:\n{source}\n\n{exc}")
                self.append_log(f"Rename failed: {source} -> {destination}: {exc}")
                break

            self._known_files.discard(str(source))
            self._known_files.add(str(destination))
            file_item = self.tableWidget.item(row, 0)
            if file_item:
                file_item.setText(str(destination))
                file_item.setData(self.PATH_ROLE, str(destination))
                file_item.setData(self.OUTPUT_PATH_ROLE, None)
                file_item.setToolTip(str(destination))
            renamed_count += 1
            self.append_log(f"Renamed: {source} -> {destination}")

        self.update_status_bar()
        QMessageBox.information(self, "Rename Complete", f"Renamed {renamed_count} file(s).")

    def _path_for_row(self, row: int) -> Optional[str]:
        item = self.tableWidget.item(row, 0)
        return item.data(self.PATH_ROLE) if item is not None else None

    def _output_path_for_row(self, row: int) -> Optional[Path]:
        item = self.tableWidget.item(row, 0)
        if item is None:
            return None

        stored_output_path = item.data(self.OUTPUT_PATH_ROLE)
        if stored_output_path:
            return Path(stored_output_path)

        source_path = item.data(self.PATH_ROLE)
        if not source_path:
            return None
        path = Path(source_path)
        if self._queue_mode == "srt" or path.suffix.lower() == ".srt":
            return path
        return path.with_suffix(f".{self.outputFormatComboBox.currentText()}")

    def _status_for_row(self, row: int) -> str:
        item = self.tableWidget.item(row, 1)
        return item.text() if item is not None else ""

    # ------------------------------------------------------------------
    # Processing
    # ------------------------------------------------------------------
    def start_processing(self):
        if self._queue_mode != "rip":
            QMessageBox.information(self, "Wrong Workflow", "Use the Rip Subtitles tab to run Stable-TS.")
            return
        if self._active_processes:
            return
        if self.tableWidget.rowCount() == 0:
            QMessageBox.information(self, "No Files", "Add files before starting processing.")
            return

        self._cancel_requested = False
        self._rows_attempted_this_run.clear()
        self._last_progress_percent.clear()
        self.startButton.setEnabled(False)
        self.cancelProcessingButton.setEnabled(True)
        self._reset_restartable_skipped_rows()
        self.append_log("==========================================")
        self.append_log("Processing started")
        self.append_log("==========================================")
        self._start_next_pending_file()

    def _reset_restartable_skipped_rows(self):
        """Allow a previously skipped row to run again when the subtitle is gone.

        Common workflow: skip existing subtitles, notice one needs to be rebuilt,
        delete the .srt, then press Start Processing again. Without this reset,
        the row would stay permanently Skipped.
        """
        reset_count = 0
        for row in range(self.tableWidget.rowCount()):
            if self._status_for_row(row) != "Skipped":
                continue
            output_path = self._output_path_for_row(row)
            if output_path is None or not output_path.exists() or not self.skipExistingCheckBox.isChecked():
                self._apply_row_status(row, "Pending", "-")
                self._set_row_duration(row, "-")
                reset_count += 1

        if reset_count:
            self.append_log(f"Reset {reset_count} skipped row(s) back to pending.")
            self.update_status_bar()

    def _remove_existing_output_before_stable_ts(self, output_path: Path) -> bool:
        """Prevent Stable-TS from stopping for an interactive overwrite prompt.

        QProcess is not an interactive terminal, so Stable-TS asking
        'overwrite y/n?' can make the batch appear stuck. If the user did not
        enable 'Skip if subtitle already exists', overwrite is implied, so remove
        the existing output before launching Stable-TS.
        """
        if not output_path.exists():
            return True

        try:
            output_path.unlink()
        except OSError as exc:
            self.append_log(f"Could not remove existing subtitle before overwrite: {output_path}: {exc}")
            return False

        self.append_log(f"Existing subtitle removed before Stable-TS overwrite: {output_path}")
        return True

    def cancel_processing(self):
        self._cancel_requested = True
        self.append_log("Cancel requested.")
        if self._active_processes:
            for process in list(self._active_processes.keys()):
                process.kill()
        elif self._process is not None:
            self._process.kill()

    def _start_next_pending_file(self):
        if self._cancel_requested:
            if not self._active_processes:
                self._finish_queue("Processing cancelled.")
            return

        settings = self.current_settings()
        max_jobs = max(1, int(settings.get("concurrent_rips", 1)))

        launched_any = False
        while len(self._active_processes) < max_jobs:
            row = self._next_pending_row()
            if row is None:
                break

            if self._start_row_process(row, settings):
                launched_any = True

        if not self._active_processes and self._next_pending_row() is None:
            self._finish_queue("Processing complete.")

    def _start_row_process(self, row: int, settings: dict) -> bool:
        self._rows_attempted_this_run.add(row)
        file_path = self._path_for_row(row)
        if not file_path:
            self._apply_row_status(row, "Failed", "-")
            return False

        output_path = Path(file_path).with_suffix(f".{settings['output_format']}")
        file_item = self.tableWidget.item(row, 0)
        if file_item is not None:
            file_item.setData(self.OUTPUT_PATH_ROLE, str(output_path))
        if settings["skip_existing"] and output_path.exists():
            self._set_row_duration(row, "-")
            self._apply_row_status(row, "Skipped", "100%")
            self.append_log(f"Skipped existing subtitle: {output_path}")
            self.update_status_bar()
            return True

        if not settings["skip_existing"] and output_path.exists():
            if not self._remove_existing_output_before_stable_ts(output_path):
                self._apply_row_status(row, "Failed", "-")
                self.update_status_bar()
                return False

        self._row_start_times[row] = time.monotonic()
        self._set_row_duration(row, "00:00:00")
        self._duration_timer.start()
        self._apply_row_status(row, "Processing", "0%")
        cmd = self.build_stable_ts_args(file_path)
        threads_per_job = max(1, int(settings.get("threads_per_job", settings.get("threads", 1))))
        self.append_log("")
        self.append_log("==========================================")
        self.append_log(f"Processing: {file_path}")
        self.append_log(f"Parallel jobs: {settings.get('concurrent_rips', 1)} | Threads per job: {threads_per_job}")
        self.append_log("Command: " + " ".join(shlex.quote(part) for part in cmd))

        thread_env_vars = (
            "OMP_NUM_THREADS",
        )
        self.append_log(
            "Thread env: "
            + ", ".join(f"{var}={threads_per_job}" for var in thread_env_vars)
        )
        self.append_log("==========================================")

        process = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        for var in thread_env_vars:
            env.insert(var, str(threads_per_job))
        process.setProcessEnvironment(env)
        process.setWorkingDirectory(str(Path(file_path).parent))
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(self._read_process_output)
        process.finished.connect(self._process_finished)
        process.errorOccurred.connect(self._process_error)
        self._active_processes[process] = row
        self._process_output_buffers[process] = ""
        self._process = process
        process.start(cmd[0], cmd[1:])
        return True

    def _next_pending_row(self) -> Optional[int]:
        # Treat Cancelled and Failed rows as restartable so pressing Start Processing
        # after a cancel can resume/retry the queue instead of doing nothing.
        restartable_statuses = {"Pending", "Failed", "Cancelled"}
        for row in range(self.tableWidget.rowCount()):
            if row in self._rows_attempted_this_run:
                continue
            item = self.tableWidget.item(row, 1)
            if item and item.text() in restartable_statuses:
                return row
        return None


    @staticmethod
    def _is_progress_output_line(line: str) -> bool:
        """Return True for noisy progress/status lines that should not be logged.

        Stable-TS/tqdm can emit many carriage-return progress updates. Logging
        every one into QTextEdit is much slower than a terminal and can throttle
        parallel runs. We still parse these lines for the table progress column.
        """
        return bool(re.search(r"(Transcribe|Progress|Refine|Align|Regroup|Save):\s*\d+%", line))

    @staticmethod
    def _strip_ansi(text: str) -> str:
        """Remove ANSI control sequences from subprocess output."""
        return re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)

    def _read_process_output(self):
        process = self.sender()
        if not isinstance(process, QProcess):
            process = self._process
        if process is None:
            return

        row = self._active_processes.get(process, self._current_row)
        raw_data = bytes(process.readAllStandardOutput()).decode(errors="replace")
        if not raw_data:
            return

        # tqdm/stable-ts progress is often written as carriage-return updates
        # and QProcess may deliver partial chunks that do not end in a newline.
        # Parse the raw chunk first, then keep a per-process buffer so split
        # chunks can be reassembled for normal message logging.
        clean_data = self._strip_ansi(raw_data)
        self._update_progress_from_output(clean_data, row)

        buffered = self._process_output_buffers.get(process, "") + clean_data
        parts = re.split(r"[\r\n]+", buffered)

        # If the latest chunk did not end with a separator, keep the final
        # fragment for the next readyRead signal. Otherwise all parts are
        # complete and the buffer can be cleared.
        if buffered.endswith(("\r", "\n")):
            complete_parts = parts
            self._process_output_buffers[process] = ""
        else:
            complete_parts = parts[:-1]
            self._process_output_buffers[process] = parts[-1] if parts else ""

        for line in complete_parts:
            line = line.strip()
            if not line:
                continue

            self._update_progress_from_output(line, row)

            # Do not append every progress refresh to QTextEdit. That was the
            # main performance difference between terminal runs and UI runs.
            # Log major/non-progress messages only.
            if self._is_progress_output_line(line):
                continue

            prefix = f"[Row {row + 1}] " if row is not None else ""
            self.append_log(prefix + line)

    @staticmethod
    def _parse_stable_ts_progress(line: str) -> Optional[tuple[int, Optional[str]]]:
        """Parse stable-ts/tqdm progress output.

        stable-ts can report an integer tqdm percentage that lags behind the
        real current/total progress values shown later in the same line, for
        example:

            Transcribe: 10%| ... | 331.98/3166.4 [05:58<58:18, 1.23s/sec]

        Prefer the calculated current/total percentage when available. This
        keeps the table progress closer to what is visible in a terminal.
        """
        if not re.search(r"(Transcribe|Progress|Refine|Align|Regroup|Save):", line):
            return None

        tqdm_percent: Optional[int] = None
        percent_match = re.search(r"(Transcribe|Progress|Refine|Align|Regroup|Save):\s*(\d+)%", line)
        if percent_match:
            tqdm_percent = int(percent_match.group(2))

        calculated_percent: Optional[int] = None
        debug_text: Optional[str] = None
        ratio_match = re.search(
            r"(?<![\w.])([0-9]+(?:\.[0-9]+)?)/([0-9]+(?:\.[0-9]+)?)(?![\w.])",
            line,
        )
        if ratio_match:
            try:
                current = float(ratio_match.group(1))
                total = float(ratio_match.group(2))
                if total > 0:
                    calculated = (current / total) * 100
                    calculated_percent = int(calculated)
                    debug_text = (
                        f"raw progress: {current:g}/{total:g} -> {calculated:.2f}%"
                    )
            except ValueError:
                calculated_percent = None

        candidates = [p for p in (tqdm_percent, calculated_percent) if p is not None]
        if not candidates:
            return None

        percent = max(0, min(100, max(candidates)))
        return percent, debug_text

    def _update_progress_from_output(self, line: str, row: Optional[int] = None) -> bool:
        if row is None:
            row = self._current_row
        if row is None:
            return False

        parsed = self._parse_stable_ts_progress(line)
        if parsed is None:
            return False

        percent, debug_text = parsed
        if self._last_progress_percent.get(row) == percent:
            return False

        self._last_progress_percent[row] = percent
        progress_item = self.tableWidget.item(row, 2)
        if progress_item:
            progress_item.setText(f"{percent}%")

        self.update_status_bar()
        return True

    def _process_finished(self, exit_code: int, exit_status: QProcess.ExitStatus):
        process = self.sender()
        if isinstance(process, QProcess):
            row = self._active_processes.pop(process, None)
            self._process_output_buffers.pop(process, None)
        else:
            row = self._current_row
        cancelled = self._cancel_requested
        if process is self._process or not self._active_processes:
            self._process = next(iter(self._active_processes.keys()), None)
        self._current_row = None

        if row is not None:
            self._last_progress_percent.pop(row, None)
            self._finalize_row_duration(row)
            if cancelled:
                self._apply_row_status(row, "Cancelled", "-")
            elif exit_status == QProcess.ExitStatus.NormalExit and exit_code == 0:
                self.append_log(f"Stable-TS finished successfully for row {row + 1}.")
                if self._post_process_output_for_row(row):
                    self._apply_row_status(row, "Completed", "100%")
                else:
                    self._apply_row_status(row, "Failed", "-")
            else:
                self._apply_row_status(row, "Failed", "-")
                self.append_log(f"Row {row + 1} failed with exit code {exit_code}.")

        self.update_status_bar()
        self._start_next_pending_file()

    def _update_active_duration(self):
        active_rows = set(self._active_processes.values())
        if not active_rows and self._current_row is not None:
            active_rows.add(self._current_row)
        if not active_rows:
            self._duration_timer.stop()
            return
        now = time.monotonic()
        for row in active_rows:
            start_time = self._row_start_times.get(row)
            if start_time is None:
                continue
            elapsed = int(now - start_time)
            self._set_row_duration(row, self._format_duration(elapsed))

    def _finalize_row_duration(self, row: int):
        start_time = self._row_start_times.pop(row, None)
        if start_time is None:
            return
        elapsed = int(time.monotonic() - start_time)
        self._set_row_duration(row, self._format_duration(elapsed))
        if not self._row_start_times:
            self._duration_timer.stop()

    def _set_row_duration(self, row: int, duration: str):
        duration_item = self.tableWidget.item(row, 3)
        if duration_item:
            duration_item.setText(duration)

    @staticmethod
    def _format_duration(total_seconds: int) -> str:
        total_seconds = max(0, total_seconds)
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def _process_error(self, error):
        process = self.sender()
        row = self._active_processes.get(process) if isinstance(process, QProcess) else None
        prefix = f"Row {row + 1} " if row is not None else ""
        self.append_log(f"{prefix}process error: {error.name if hasattr(error, 'name') else error}")

    def _post_process_output_for_row(self, row: int) -> bool:
        settings = self.current_settings()
        output_path = self._output_path_for_row(row)

        if not settings["post_process_enabled"]:
            self.append_log("Post-processing skipped: disabled in settings.")
            return True

        if settings["output_format"].lower() != "srt":
            self.append_log(f"Post-processing skipped: output format is {settings['output_format']}, not srt.")
            return True

        if output_path is None or not output_path.exists():
            self.append_log(f"Post-processing failed: subtitle file not found: {output_path}")
            return False

        options = PostProcessingOptions(
            enabled=True,
            min_duration=settings["post_process_min_duration"],
            max_gap=settings["post_process_max_gap"],
            max_combined_chars=settings["post_process_max_combined_chars"],
            short_sub_max_chars=settings["post_process_short_sub_max_chars"],
            wrap_width=settings["post_process_wrap_width"],
            backup_dir=settings["post_process_backup_dir"],
            detect_suspicious=settings["post_process_detect_suspicious"],
            suspicious_max_duration=settings["post_process_suspicious_max_duration"],
            suspicious_short_sub_max_chars=settings["post_process_suspicious_short_sub_max_chars"],
        )

        self.append_log(f"Post-processing started: {output_path}")
        try:
            result = post_process_srt(output_path, options)
        except Exception as exc:
            self.append_log(f"Post-processing failed: {exc}")
            return False

        self.append_log(f"Backup created: {result.backup_path}")
        self.append_log(f"Original subtitle blocks: {result.original_count}")
        self.append_log(f"Cleaned subtitle blocks: {result.cleaned_count}")
        self.append_log(f"Merged subtitles: {result.merged_count}")
        self.append_log(f"Wrapped subtitles: {result.wrapped_count}")
        self._log_suspicious_subtitles(result)
        self.append_log("Post-processing complete.")
        return True

    def process_existing_subtitles(self):
        if self._active_processes or self._process is not None:
            return
        if self._queue_mode != "srt":
            QMessageBox.information(self, "Wrong Workflow", "Use the Process Subtitles tab for existing .srt files.")
            return
        if self.tableWidget.rowCount() == 0:
            QMessageBox.information(self, "No Subtitles", "Add .srt files before post-processing.")
            return

        self.append_log("==========================================")
        self.append_log("Subtitle post-processing started")
        self.append_log("==========================================")
        completed = failed = skipped = 0
        for row in range(self.tableWidget.rowCount()):
            path_text = self._path_for_row(row)
            if not path_text:
                self._apply_row_status(row, "Failed", "-")
                failed += 1
                continue
            path = Path(path_text)
            if path.suffix.lower() != ".srt":
                self._apply_row_status(row, "Skipped", "-")
                self.append_log(f"Post-processing skipped: not an SRT file: {path}")
                skipped += 1
                continue
            if not path.exists():
                self._apply_row_status(row, "Failed", "-")
                self.append_log(f"Post-processing failed: file not found: {path}")
                failed += 1
                continue
            start_time = time.monotonic()
            self._apply_row_status(row, "Processing", "0%")
            self.append_log(f"Post-processing started: {path}")
            settings = self.current_settings()
            options = PostProcessingOptions(
                enabled=True,
                min_duration=settings["post_process_min_duration"],
                max_gap=settings["post_process_max_gap"],
                max_combined_chars=settings["post_process_max_combined_chars"],
                short_sub_max_chars=settings["post_process_short_sub_max_chars"],
                wrap_width=settings["post_process_wrap_width"],
                backup_dir=settings["post_process_backup_dir"],
                detect_suspicious=settings["post_process_detect_suspicious"],
                suspicious_max_duration=settings["post_process_suspicious_max_duration"],
                suspicious_short_sub_max_chars=settings["post_process_suspicious_short_sub_max_chars"],
            )
            try:
                result = post_process_srt(path, options)
            except Exception as exc:
                self.append_log(f"Post-processing failed: {path}: {exc}")
                self._apply_row_status(row, "Failed", "-")
                failed += 1
                continue
            elapsed = int(time.monotonic() - start_time)
            self._set_row_duration(row, self._format_duration(elapsed))
            self.append_log(f"Backup created: {result.backup_path}")
            self.append_log(f"Original subtitle blocks: {result.original_count}")
            self.append_log(f"Cleaned subtitle blocks: {result.cleaned_count}")
            self.append_log(f"Merged subtitles: {result.merged_count}")
            self.append_log(f"Wrapped subtitles: {result.wrapped_count}")
            self.append_log("Post-processing complete.")
            self._apply_row_status(row, "Completed", "100%")
            completed += 1

        self.append_log("==========================================")
        self.append_log(f"Subtitle post-processing complete | Completed: {completed} | Failed: {failed} | Skipped: {skipped}")
        self.append_log("==========================================")
        self.update_status_bar()

    def _log_suspicious_subtitles(self, result):
        suspicious_count = getattr(result, "suspicious_count", 0)
        if not suspicious_count:
            self.append_log("Suspicious subtitle durations: 0")
            return

        self.append_log(f"Suspicious subtitle durations: {suspicious_count}")
        examples = getattr(result, "suspicious_examples", ())
        if examples:
            self.append_log("Suspicious examples:")
            for example in examples:
                self.append_log(f"  {example}")

    def _finish_queue(self, message: str):
        self.startButton.setEnabled(True)
        self.cancelProcessingButton.setEnabled(False)
        self._active_processes.clear()
        self._process = None
        self._current_row = None
        self._duration_timer.stop()
        self.append_log("==========================================")
        self.append_log(message)
        self.append_log("==========================================")
        self.update_status_bar()

    def _apply_row_status(self, row: int, status: str, progress: str):
        color = self.STATUS_COLORS.get(status, QColor(255, 255, 255))
        status_item = self.tableWidget.item(row, 1)
        progress_item = self.tableWidget.item(row, 2)
        if status_item:
            status_item.setText(status)
        if progress_item:
            progress_item.setText(progress)
        for col in range(self.tableWidget.columnCount()):
            item = self.tableWidget.item(row, col)
            if item:
                item.setBackground(color)
        self.update_status_bar()

    # ------------------------------------------------------------------
    # Status/log/context menu
    # ------------------------------------------------------------------
    def update_status_bar(self):
        counts = {"Pending": 0, "Processing": 0, "Completed": 0, "Failed": 0, "Skipped": 0, "Cancelled": 0}
        for row in range(self.tableWidget.rowCount()):
            item = self.tableWidget.item(row, 1)
            status = item.text() if item else "Pending"
            counts[status] = counts.get(status, 0) + 1

        total = self.tableWidget.rowCount()
        remaining = counts.get("Pending", 0) + counts.get("Processing", 0)
        self.statusSummaryLabel.setText(
            f"Files: {total} | Completed: {counts.get('Completed', 0)} | "
            f"Processing: {counts.get('Processing', 0)} | Failed: {counts.get('Failed', 0)} | "
            f"Skipped: {counts.get('Skipped', 0)} | Remaining: {remaining}"
        )

    def append_log(self, message: str):
        self.logTextEdit.append(message)
        self.logTextEdit.moveCursor(QTextCursor.MoveOperation.End)
        self.logTextEdit.ensureCursorVisible()
        self._append_to_log_file(message)

    def _create_log_file_path(self) -> Path:
        log_dir = Path.home() / ".local" / "share" / "media-workshop" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        return log_dir / f"media-workshop-{timestamp}.log"

    def _append_to_log_file(self, message: str):
        try:
            with self._log_file_path.open("a", encoding="utf-8") as log_file:
                log_file.write(message + "\n")
        except OSError:
            # The on-screen log should continue working even if the file cannot be written.
            pass

    def clear_log(self):
        self.logTextEdit.clear()
        try:
            self._log_file_path.write_text("", encoding="utf-8")
        except OSError:
            pass

    def select_all_log(self):
        self.logTextEdit.selectAll()
        self.logTextEdit.setFocus()

    def save_log(self):
        default_name = self._log_file_path.name
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Save Log",
            str(Path.home() / default_name),
            "Log Files (*.log);;Text Files (*.txt);;All Files (*)",
        )
        if not destination:
            return
        try:
            Path(destination).write_text(self.logTextEdit.toPlainText(), encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Save Log Failed", f"Could not save log:\n{exc}")

    def _toggle_log(self, checked: bool):
        self.logPanelWidget.setVisible(checked)
        self.logToggleButton.setText("Hide Log" if checked else "Show Log")

        if checked:
            # The settings/buttons/table panel has a real minimum height. If the
            # current window is too short, grow the dialog instead of letting Qt
            # squeeze controls inside the Advanced group or overlap the buttons.
            required_height = 900
            if self.height() < required_height:
                self.resize(max(self.width(), 1120), required_height)

            total_height = max(1, self.mainSplitter.height())
            log_height = 240
            top_height = max(self.topPanelWidget.minimumHeight(), total_height - log_height)
            self.mainSplitter.setSizes([top_height, log_height])
        else:
            self.mainSplitter.setSizes([max(1, self.mainSplitter.height()), 0])

    def _show_table_context_menu(self, position):
        row = self.tableWidget.rowAt(position.y())
        if row < 0:
            return
        self.tableWidget.selectRow(row)
        path = self._path_for_row(row)
        if not path:
            return

        status = self._status_for_row(row)
        output_path = self._output_path_for_row(row)

        menu = QMenu(self)
        open_subtitle_action = QAction("Open Subtitle", self)
        open_subtitle_action.setIcon(self._named_icon("open_file", QStyle.StandardPixmap.SP_FileIcon))
        open_subtitle_action.setEnabled(output_path is not None and output_path.exists())
        open_folder_action = QAction("Open Containing Folder", self)
        open_folder_action.setIcon(self._named_icon("open_folder", QStyle.StandardPixmap.SP_DirOpenIcon))
        copy_path_action = QAction("Copy Full Path", self)
        copy_path_action.setIcon(self._named_icon("copy", QStyle.StandardPixmap.SP_FileDialogDetailedView))
        copy_subtitle_path_action = QAction("Copy Subtitle Path", self)
        copy_subtitle_path_action.setIcon(self._named_icon("copy", QStyle.StandardPixmap.SP_FileDialogDetailedView))
        copy_subtitle_path_action.setEnabled(output_path is not None)
        remove_action = QAction("Remove", self)
        remove_action.setIcon(self._named_icon("trash", QStyle.StandardPixmap.SP_TrashIcon))

        menu.addAction(open_subtitle_action)
        menu.addAction(open_folder_action)
        menu.addAction(copy_path_action)
        menu.addAction(copy_subtitle_path_action)
        menu.addSeparator()
        menu.addAction(remove_action)

        action = menu.exec(self.tableWidget.viewport().mapToGlobal(position))
        if action == open_subtitle_action and output_path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(output_path)))
        elif action == open_folder_action:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))
        elif action == copy_path_action:
            self.clipboard().setText(path)
        elif action == copy_subtitle_path_action and output_path is not None:
            self.clipboard().setText(str(output_path))
        elif action == remove_action:
            self.tableWidget.selectRow(row)
            self.remove_selected_rows()

    def clipboard(self):
        from PyQt6.QtWidgets import QApplication
        return QApplication.clipboard()
