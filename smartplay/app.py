import os
import sys

from dotenv import load_dotenv

# libVLC 3 uses an X11 window ID for embedded video on Linux.
# This desktop runs Wayland, so Qt is forced through XWayland via xcb.
if sys.platform.startswith("linux"):
    os.environ["QT_QPA_PLATFORM"] = "xcb"

load_dotenv()

from PySide6.QtCore import Qt, QSettings, QThread, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from smartplay.analysis.analysis_worker import AnalysisWorker
from smartplay.metadata.identify_worker import IdentifyWorker
from smartplay.player.libvlc_player import LibVLCPlayer
from smartplay.rules.playback_rule_engine import PlaybackRuleEngine
from smartplay.timeline.timeline_builder import build_intervals
from smartplay.timeline.timeline_loader import load_timeline
from smartplay.ui.cast_dialog import CastDialog
from smartplay.ui.seek_bar import ActorSeekBar
from smartplay.ui.style import (
    ACTOR_TIMELINE_COLORS,
    DEFAULT_THEME,
    build_stylesheet,
    set_active_theme,
    theme_names,
)

MANUAL_ACTOR_KEY = "manual"

# If a selected actor briefly leaves frame (cut to another character) and
# comes back within this many seconds, treat it as one continuous
# appearance rather than dropping back to normal speed and re-accelerating
# a moment later.
ACTOR_GAP_HOLD_SECONDS = 5.0

LAYOUT_NAMES = ["Standard", "Theater", "Sidebar"]
DEFAULT_LAYOUT = "Standard"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("SmartPlay")
        self.resize(1280, 820)

        self.vlc_player = LibVLCPlayer()
        self.rule_engine = PlaybackRuleEngine()

        self.current_video_path = None

        # [{"key", "name", "character", "reference_paths", "rate"}, ...]
        self.selected_actors = []
        self.actor_colors = {}

        self.timeline_loaded = False
        self.auto_mode_enabled = False
        self.current_rate = 1.0

        self.analysis_thread = None
        self.analysis_worker = None

        self.identify_thread = None
        self.identify_worker = None

        self.is_fullscreen = False

        self.settings = QSettings("SmartPlay", "SmartPlay")
        saved_theme = self.settings.value("theme", DEFAULT_THEME)
        set_active_theme(saved_theme if saved_theme in theme_names() else DEFAULT_THEME)

        self.build_ui()
        self.apply_theme(set_combo=True)

        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.update_playback_info)
        self.timer.start()

    def build_ui(self):
        self.create_widgets()

        header_layout = QHBoxLayout()

        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        app_title = QLabel("SmartPlay")
        app_title.setObjectName("appTitle")
        app_tagline = QLabel("Speeds up when your picked actors are on screen")
        app_tagline.setObjectName("appTagline")
        title_box.addWidget(app_title)
        title_box.addWidget(app_tagline)

        header_layout.addLayout(title_box)
        header_layout.addStretch(1)
        header_layout.addWidget(QLabel("Layout"))
        header_layout.addWidget(self.layout_combo)
        header_layout.addSpacing(8)
        header_layout.addWidget(QLabel("Theme"))
        header_layout.addWidget(self.theme_combo)
        header_layout.addSpacing(8)
        header_layout.addWidget(self.open_button)

        self.header_widget = QWidget()
        self.header_widget.setLayout(header_layout)

        self.body_container = QWidget()

        root_layout = QVBoxLayout()
        root_layout.setSpacing(12)
        root_layout.setContentsMargins(16, 14, 16, 16)
        root_layout.addWidget(self.header_widget)
        root_layout.addWidget(self.body_container, 1)

        container = QWidget()
        container.setLayout(root_layout)
        self.setCentralWidget(container)

        saved_layout = self.settings.value("layout", DEFAULT_LAYOUT)
        self.apply_layout(saved_layout if saved_layout in LAYOUT_NAMES else DEFAULT_LAYOUT, set_combo=True)

    def create_widgets(self):
        """Instantiate every persistent widget and wire its signals, without
        placing any of them in a layout yet -- layout arrangement is built
        separately per selected UI layout (see build_standard_layout /
        build_theater_layout) so the same widgets can be rearranged.
        """
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(theme_names())
        self.theme_combo.currentTextChanged.connect(self.handle_theme_changed)

        self.layout_combo = QComboBox()
        self.layout_combo.addItems(LAYOUT_NAMES)
        self.layout_combo.currentTextChanged.connect(self.handle_layout_changed)

        self.open_button = QPushButton("Open Video")
        self.open_button.setObjectName("primaryButton")
        self.open_button.clicked.connect(self.open_video)

        self.video_frame = QFrame()
        self.video_frame.setObjectName("videoFrame")
        self.video_frame.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        self.video_frame.setMinimumHeight(360)

        self.current_time_label = QLabel("00:00")
        self.duration_label = QLabel("00:00")

        self.seek_bar = ActorSeekBar()
        self.seek_bar.setEnabled(False)
        self.seek_bar.seek_preview.connect(self.preview_seek)
        self.seek_bar.seek_requested.connect(self.seek_video)

        self.actor_legend_layout = QHBoxLayout()
        self.actor_legend_layout.setSpacing(12)
        self.actor_legend_widget = QWidget()
        self.actor_legend_widget.setLayout(self.actor_legend_layout)

        self.play_button = QPushButton("Play")
        self.play_button.clicked.connect(self.vlc_player.play)
        self.play_button.setEnabled(False)

        self.pause_button = QPushButton("Pause")
        self.pause_button.clicked.connect(self.vlc_player.pause)
        self.pause_button.setEnabled(False)

        self.stop_button = QPushButton("Stop")
        self.stop_button.clicked.connect(self.vlc_player.stop)
        self.stop_button.setEnabled(False)

        self.speed_label = QLabel("Speed: 1x")
        self.speed_label.setObjectName("mutedLabel")

        self.speed_buttons = {}

        for rate in (1.0, 1.5, 2.0, 3.0):
            button = QPushButton(f"{rate:g}x")
            button.setEnabled(False)
            button.setCheckable(True)
            button.clicked.connect(lambda _checked, r=rate: self.change_speed(r))
            self.speed_buttons[rate] = button

        self.load_timeline_button = QPushButton("Load Timeline")
        self.load_timeline_button.clicked.connect(self.load_actor_timeline)
        self.load_timeline_button.setEnabled(False)

        self.auto_mode_button = QPushButton("Auto Mode: Off")
        self.auto_mode_button.setObjectName("primaryButton")
        self.auto_mode_button.clicked.connect(self.toggle_auto_mode)
        self.auto_mode_button.setEnabled(False)

        self.fullscreen_button = QPushButton("Fullscreen")
        self.fullscreen_button.clicked.connect(self.toggle_fullscreen)

        self.actor_status_label = QLabel("Actor: No Timeline")
        self.actor_status_label.setObjectName("statusPill")

        self.media_status_label = QLabel("Media: Not Identified")
        self.media_status_label.setObjectName("mutedLabel")

        self.find_cast_button = QPushButton("Find Cast")
        self.find_cast_button.clicked.connect(self.start_identification)
        self.find_cast_button.setEnabled(False)

        self.select_references_button = QPushButton("Select Reference Images (manual)")
        self.select_references_button.clicked.connect(self.select_reference_images)
        self.select_references_button.setEnabled(False)

        self.reference_status_label = QLabel("References: None")
        self.reference_status_label.setObjectName("mutedLabel")
        self.reference_status_label.setWordWrap(True)

        self.analyze_button = QPushButton("Analyze Movie")
        self.analyze_button.setObjectName("primaryButton")
        self.analyze_button.clicked.connect(self.start_actor_analysis)
        self.analyze_button.setEnabled(False)

        self.cancel_analysis_button = QPushButton("Cancel")
        self.cancel_analysis_button.setObjectName("dangerButton")
        self.cancel_analysis_button.clicked.connect(self.cancel_actor_analysis)
        self.cancel_analysis_button.setEnabled(False)

        self.analysis_progress = QProgressBar()
        self.analysis_progress.setRange(0, 100)
        self.analysis_progress.setValue(0)
        self.analysis_progress.setTextVisible(True)

        self.analysis_status_label = QLabel("Analysis: Not Started")
        self.analysis_status_label.setObjectName("mutedLabel")

        self.actor_summary_label = QLabel("")
        self.actor_summary_label.setObjectName("mutedLabel")
        self.actor_summary_label.setWordWrap(True)

    def build_standard_layout(self):
        """The original layout: boxed panels with section headers."""
        self.play_button.setText("Play")
        self.pause_button.setText("Pause")
        self.stop_button.setText("Stop")

        timeline_layout = QHBoxLayout()
        timeline_layout.addWidget(self.current_time_label)
        timeline_layout.addWidget(self.seek_bar, 1)
        timeline_layout.addWidget(self.duration_label)

        playback_panel = QFrame()
        playback_panel.setObjectName("panel")
        playback_layout = QVBoxLayout(playback_panel)
        playback_layout.setSpacing(10)

        playback_header = QLabel("PLAYBACK")
        playback_header.setObjectName("sectionHeader")
        playback_layout.addWidget(playback_header)

        speed_buttons_layout = QHBoxLayout()
        speed_buttons_layout.setSpacing(4)

        for button in self.speed_buttons.values():
            speed_buttons_layout.addWidget(button)

        transport_row = QHBoxLayout()
        transport_row.setSpacing(8)
        transport_row.addWidget(self.play_button)
        transport_row.addWidget(self.pause_button)
        transport_row.addWidget(self.stop_button)
        transport_row.addSpacing(14)
        transport_row.addLayout(speed_buttons_layout)
        transport_row.addWidget(self.speed_label)
        transport_row.addStretch(1)
        transport_row.addWidget(self.load_timeline_button)
        transport_row.addWidget(self.auto_mode_button)
        transport_row.addWidget(self.fullscreen_button)

        status_row = QHBoxLayout()
        status_row.addWidget(self.actor_status_label)
        status_row.addStretch(1)

        playback_layout.addLayout(timeline_layout)
        playback_layout.addWidget(self.actor_legend_widget)
        playback_layout.addLayout(transport_row)
        playback_layout.addLayout(status_row)

        cast_panel = QFrame()
        cast_panel.setObjectName("panel")
        cast_layout = QVBoxLayout(cast_panel)
        cast_layout.setSpacing(10)

        cast_header = QLabel("CAST & ANALYSIS")
        cast_header.setObjectName("sectionHeader")
        cast_layout.addWidget(cast_header)

        media_layout = QHBoxLayout()
        media_layout.addWidget(self.media_status_label)
        media_layout.addWidget(self.find_cast_button)
        media_layout.addWidget(self.select_references_button)
        media_layout.addStretch(1)

        cast_layout.addLayout(media_layout)
        cast_layout.addWidget(self.reference_status_label)

        analysis_controls_layout = QHBoxLayout()
        analysis_controls_layout.addWidget(self.analyze_button)
        analysis_controls_layout.addWidget(self.cancel_analysis_button)
        analysis_controls_layout.addWidget(self.analysis_progress, 1)
        analysis_controls_layout.addWidget(self.analysis_status_label)
        cast_layout.addLayout(analysis_controls_layout)
        cast_layout.addWidget(self.actor_summary_label)

        self.cast_panel = cast_panel

        body_layout = QVBoxLayout()
        body_layout.setSpacing(12)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.addWidget(self.video_frame, 1)
        body_layout.addWidget(playback_panel)
        body_layout.addWidget(cast_panel)

        return body_layout

    def build_theater_layout(self):
        """A flatter, condensed layout: no panel framing, pill-shaped
        transport controls (styled via the #theaterControlBar ancestor
        selector in the stylesheet), everything closer to the video.
        Play/pause/stop use short ASCII symbols here instead of text
        labels, matching the more compact, icon-driven feel of this layout.
        """
        self.play_button.setText(">")
        self.pause_button.setText("||")
        self.stop_button.setText("[]")

        timeline_layout = QHBoxLayout()
        timeline_layout.addWidget(self.current_time_label)
        timeline_layout.addWidget(self.seek_bar, 1)
        timeline_layout.addWidget(self.duration_label)

        control_bar = QWidget()
        control_bar.setObjectName("theaterControlBar")
        control_row = QHBoxLayout(control_bar)
        control_row.setContentsMargins(6, 6, 6, 6)
        control_row.setSpacing(8)
        control_row.addWidget(self.play_button)
        control_row.addWidget(self.pause_button)
        control_row.addWidget(self.stop_button)
        control_row.addSpacing(10)

        for button in self.speed_buttons.values():
            control_row.addWidget(button)

        control_row.addStretch(1)
        control_row.addWidget(self.load_timeline_button)
        control_row.addWidget(self.auto_mode_button)
        control_row.addWidget(self.fullscreen_button)

        cast_row = QWidget()
        cast_row.setObjectName("theaterCastRow")
        cast_row_layout = QHBoxLayout(cast_row)
        cast_row_layout.setContentsMargins(6, 6, 6, 6)
        cast_row_layout.setSpacing(8)
        cast_row_layout.addWidget(self.find_cast_button)
        cast_row_layout.addWidget(self.select_references_button)
        cast_row_layout.addWidget(self.analyze_button)
        cast_row_layout.addWidget(self.cancel_analysis_button)
        cast_row_layout.addWidget(self.analysis_progress, 1)

        info_row = QHBoxLayout()
        info_row.addWidget(self.media_status_label)
        info_row.addWidget(self.actor_status_label)
        info_row.addStretch(1)
        info_row.addWidget(self.analysis_status_label)

        self.cast_panel = cast_row

        body_layout = QVBoxLayout()
        body_layout.setSpacing(8)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.addWidget(self.video_frame, 1)
        body_layout.addLayout(timeline_layout)
        body_layout.addWidget(self.actor_legend_widget)
        body_layout.addWidget(control_bar)
        body_layout.addWidget(cast_row)
        body_layout.addLayout(info_row)
        body_layout.addWidget(self.reference_status_label)
        body_layout.addWidget(self.actor_summary_label)

        return body_layout

    def build_sidebar_layout(self):
        """Video on the left, everything else stacked in a fixed-width
        sidebar on the right, instead of stacked below the video. Sidebar
        buttons are full-width and left-aligned (styled via the
        #sidebarPanel ancestor selector), like a typical app side panel
        rather than a row of buttons.
        """
        self.play_button.setText("Play")
        self.pause_button.setText("Pause")
        self.stop_button.setText("Stop")

        sidebar = QWidget()
        sidebar.setObjectName("sidebarPanel")
        sidebar.setFixedWidth(300)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setSpacing(8)

        timeline_layout = QHBoxLayout()
        timeline_layout.addWidget(self.current_time_label)
        timeline_layout.addWidget(self.seek_bar, 1)
        timeline_layout.addWidget(self.duration_label)
        sidebar_layout.addLayout(timeline_layout)
        sidebar_layout.addWidget(self.actor_legend_widget)

        transport_header = QLabel("PLAYBACK")
        transport_header.setObjectName("sectionHeader")
        sidebar_layout.addWidget(transport_header)

        for button in (self.play_button, self.pause_button, self.stop_button):
            sidebar_layout.addWidget(button)

        speed_row = QHBoxLayout()
        speed_row.setSpacing(4)

        for button in self.speed_buttons.values():
            speed_row.addWidget(button)

        sidebar_layout.addLayout(speed_row)
        sidebar_layout.addWidget(self.load_timeline_button)
        sidebar_layout.addWidget(self.auto_mode_button)
        sidebar_layout.addWidget(self.fullscreen_button)
        sidebar_layout.addWidget(self.actor_status_label)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        sidebar_layout.addWidget(divider)

        cast_header = QLabel("CAST & ANALYSIS")
        cast_header.setObjectName("sectionHeader")
        sidebar_layout.addWidget(cast_header)
        sidebar_layout.addWidget(self.media_status_label)
        sidebar_layout.addWidget(self.find_cast_button)
        sidebar_layout.addWidget(self.select_references_button)
        sidebar_layout.addWidget(self.reference_status_label)
        sidebar_layout.addWidget(self.analyze_button)
        sidebar_layout.addWidget(self.cancel_analysis_button)
        sidebar_layout.addWidget(self.analysis_progress)
        sidebar_layout.addWidget(self.analysis_status_label)
        sidebar_layout.addWidget(self.actor_summary_label)
        sidebar_layout.addStretch(1)

        self.cast_panel = sidebar

        body_layout = QHBoxLayout()
        body_layout.setSpacing(12)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.addWidget(self.video_frame, 1)
        body_layout.addWidget(sidebar)

        return body_layout

    def persistent_widgets(self):
        """Every widget that survives a layout switch (as opposed to the
        throwaway panel/row containers that build_*_layout() constructs
        fresh each call). Used to detach them safely before the old
        layout tree is discarded.
        """
        widgets = [
            self.video_frame,
            self.current_time_label,
            self.duration_label,
            self.seek_bar,
            self.actor_legend_widget,
            self.play_button,
            self.pause_button,
            self.stop_button,
            self.speed_label,
            self.load_timeline_button,
            self.auto_mode_button,
            self.fullscreen_button,
            self.actor_status_label,
            self.media_status_label,
            self.find_cast_button,
            self.select_references_button,
            self.reference_status_label,
            self.analyze_button,
            self.cancel_analysis_button,
            self.analysis_progress,
            self.analysis_status_label,
            self.actor_summary_label,
        ]
        widgets.extend(self.speed_buttons.values())
        return widgets

    def discard_body_layout(self):
        # Detach every persistent widget to a parentless-but-still-
        # Python-referenced state *before* discarding the old layout tree.
        # Must happen first: if the old throwaway containers (panels/rows)
        # were destroyed while a persistent widget (e.g. the actor legend)
        # was still parented to one, Qt would destroy it too.
        for widget in self.persistent_widgets():
            widget.setParent(None)

        old_layout = self.body_container.layout()

        if old_layout is not None:
            # Orphan the now-empty-of-persistent-widgets old layout onto a
            # throwaway widget so Qt allows assigning a new one -- it
            # won't let you setLayout() twice on the same widget.
            QWidget().setLayout(old_layout)

    def apply_layout(self, name, set_combo=False):
        if name not in LAYOUT_NAMES:
            name = DEFAULT_LAYOUT

        self.discard_body_layout()

        if name == "Theater":
            new_layout = self.build_theater_layout()
        elif name == "Sidebar":
            new_layout = self.build_sidebar_layout()
        else:
            new_layout = self.build_standard_layout()

        self.body_container.setLayout(new_layout)

        self.settings.setValue("layout", name)

        if set_combo:
            self.layout_combo.blockSignals(True)
            self.layout_combo.setCurrentText(name)
            self.layout_combo.blockSignals(False)

        # Re-populate anything that's rebuilt per-layout-switch rather than
        # being a persistent widget (the legend and any live status text).
        self.update_actor_legend()

    def handle_layout_changed(self, name):
        self.apply_layout(name)

    def open_video(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Open Video", "", "Video Files (*.mp4 *.mkv *.avi *.mov *.webm);;All Files (*)"
        )

        if not file_path:
            return

        window_id = int(self.video_frame.winId())

        print("Opening:", file_path)
        print("Video window ID:", window_id)

        self.vlc_player.set_video_output(window_id)
        self.vlc_player.open_video(file_path)

        self.current_video_path = file_path
        self.selected_actors = []

        self.reference_status_label.setText("References: None")
        self.analysis_progress.setValue(0)
        self.analysis_status_label.setText("Analysis: Not Started")

        self.seek_bar.setEnabled(True)
        self.seek_bar.set_segments([])
        self.clear_actor_legend()
        self.play_button.setEnabled(True)
        self.pause_button.setEnabled(True)
        self.stop_button.setEnabled(True)

        for button in self.speed_buttons.values():
            button.setEnabled(True)

        self.load_timeline_button.setEnabled(True)
        self.select_references_button.setEnabled(True)
        self.analyze_button.setEnabled(False)

        self.media_status_label.setText("Media: Not Identified")
        self.actor_summary_label.setText("")
        self.find_cast_button.setEnabled(True)

        self.clear_actor_timeline()
        self.change_speed(1.0)

        self.start_identification()

    def select_reference_images(self):
        file_paths, _ = QFileDialog.getOpenFileNames(
            self, "Select Actor Reference Images", "", "Image Files (*.jpg *.jpeg *.png *.webp);;All Files (*)"
        )

        if not file_paths:
            return

        self.selected_actors = [
            {
                "key": MANUAL_ACTOR_KEY,
                "name": "Selected actor",
                "character": "",
                "reference_paths": list(file_paths),
                "rate": 2.0,
            }
        ]
        self.assign_actor_colors()

        count = len(file_paths)
        label = "References: 1 image (manual)" if count == 1 else f"References: {count} images (manual)"
        self.reference_status_label.setText(label)

        self.analyze_button.setEnabled(self.current_video_path is not None)

        self.clear_actor_timeline()
        self.analysis_progress.setValue(0)
        self.analysis_status_label.setText("Analysis: Ready")

        print("Selected reference images:")
        for path in file_paths:
            print("Reference:", path)

    def start_identification(self):
        if self.current_video_path is None:
            print("No video is open.")
            return

        if self.identify_thread is not None:
            print("Identification is already running.")
            return

        self.find_cast_button.setEnabled(False)
        self.media_status_label.setText("Media: Identifying...")

        self.identify_thread = QThread(self)
        self.identify_worker = IdentifyWorker(self.current_video_path)
        self.identify_worker.moveToThread(self.identify_thread)

        self.identify_thread.started.connect(self.identify_worker.run)
        self.identify_worker.status.connect(self.handle_identify_status)
        self.identify_worker.finished.connect(self.handle_identify_finished)
        self.identify_worker.failed.connect(self.handle_identify_failed)

        self.identify_worker.finished.connect(self.identify_thread.quit)
        self.identify_worker.failed.connect(self.identify_thread.quit)

        self.identify_thread.finished.connect(self.identify_worker.deleteLater)
        self.identify_thread.finished.connect(self.identify_thread_finished)

        self.identify_thread.start()

    def handle_identify_status(self, message):
        print("Identify:", message)
        self.media_status_label.setText(f"Media: {message}")

    def handle_identify_failed(self, error):
        print("Identification failed:", error)
        self.media_status_label.setText(f"Media: Identification failed ({error})")

    def handle_identify_finished(self, cast_info):
        if not cast_info["cast"]:
            self.media_status_label.setText(f"Media: {cast_info['title']} (no usable cast portraits found)")
            return

        self.media_status_label.setText(f"Media: {cast_info['title']}")

        dialog = CastDialog(cast_info, self)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            print("Cast selection cancelled.")
            return

        selections = dialog.get_selection()

        if not selections:
            return

        self.apply_cast_selections(selections)

    def identify_thread_finished(self):
        self.identify_worker = None

        thread = self.identify_thread
        self.identify_thread = None

        if thread is not None:
            thread.deleteLater()

        self.find_cast_button.setEnabled(self.current_video_path is not None)

    def apply_cast_selections(self, selections):
        self.selected_actors = [
            {
                "key": str(member["person_id"]),
                "name": member["name"],
                "character": member["character"],
                "reference_paths": list(member["portrait_paths"]),
                "rate": rate,
            }
            for member, rate in selections
        ]
        self.assign_actor_colors()

        names = ", ".join(f"{actor['name']} ({actor['rate']:g}x)" for actor in self.selected_actors)
        self.reference_status_label.setText(f"References (auto): {names}")

        for actor in self.selected_actors:
            print(f"Selected actor: {actor['name']} as {actor['character']!r} at {actor['rate']:g}x")

        self.start_actor_analysis()

    def clear_actor_timeline(self):
        self.timeline_loaded = False
        self.auto_mode_enabled = False

        self.rule_engine.clear()
        self.seek_bar.set_segments([])

        self.auto_mode_button.setEnabled(False)
        self.auto_mode_button.setText("Auto Mode: Off")
        self.actor_status_label.setText("Actor: No Timeline")

        if self.current_video_path is not None:
            for button in self.speed_buttons.values():
                button.setEnabled(True)

            if self.current_rate != 1.0:
                self.change_speed(1.0)

    def assign_actor_colors(self):
        self.actor_colors = {
            actor["key"]: ACTOR_TIMELINE_COLORS[index % len(ACTOR_TIMELINE_COLORS)]
            for index, actor in enumerate(self.selected_actors)
        }

    def clear_actor_legend(self):
        while self.actor_legend_layout.count():
            item = self.actor_legend_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def update_actor_legend(self):
        self.clear_actor_legend()

        for actor in self.selected_actors:
            color = self.actor_colors.get(actor["key"], ACTOR_TIMELINE_COLORS[0])

            entry = QWidget()
            entry_layout = QHBoxLayout(entry)
            entry_layout.setContentsMargins(0, 0, 0, 0)
            entry_layout.setSpacing(5)

            swatch = QFrame()
            swatch.setFixedSize(10, 10)
            swatch.setStyleSheet(f"background-color: {color}; border-radius: 5px;")
            entry_layout.addWidget(swatch)

            label = QLabel(f"{actor['name']} ({actor['rate']:g}x)")
            label.setStyleSheet("font-size: 11px; font-weight: 600;")
            entry_layout.addWidget(label)

            self.actor_legend_layout.addWidget(entry)

        self.actor_legend_layout.addStretch(1)

    def handle_theme_changed(self, theme_name):
        set_active_theme(theme_name)
        self.settings.setValue("theme", theme_name)
        self.apply_theme()

    def apply_theme(self, set_combo=False):
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_stylesheet())

        if set_combo:
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentText(self.settings.value("theme", DEFAULT_THEME))
            self.theme_combo.blockSignals(False)

        self.seek_bar.update()

    def get_analysis_range(self):
        start_value = os.environ.get("SMARTPLAY_ANALYSIS_START")
        end_value = os.environ.get("SMARTPLAY_ANALYSIS_END")

        start_second = float(start_value) if start_value else 0.0
        end_second = float(end_value) if end_value else None

        return start_second, end_second

    def start_actor_analysis(self):
        if self.current_video_path is None:
            print("No video is open.")
            return

        if not self.selected_actors:
            print("No actors selected.")
            return

        if self.analysis_thread is not None:
            print("Analysis is already running.")
            return

        self.clear_actor_timeline()
        self.analysis_progress.setValue(0)
        self.analysis_status_label.setText("Analysis: Starting...")

        self.open_button.setEnabled(False)
        self.select_references_button.setEnabled(False)
        self.analyze_button.setEnabled(False)
        self.cancel_analysis_button.setEnabled(True)

        start_second, end_second = self.get_analysis_range()

        print()
        print("Starting actor analysis")
        print("Actors:", [actor["name"] for actor in self.selected_actors])
        print("Analysis start:", start_second)
        print("Analysis end:", "video end" if end_second is None else end_second)

        cache_root = os.environ.get("SMARTPLAY_CACHE_ROOT")

        reference_actors = [
            {"key": actor["key"], "reference_paths": actor["reference_paths"]} for actor in self.selected_actors
        ]

        self.analysis_thread = QThread(self)
        self.analysis_worker = AnalysisWorker(
            video_path=self.current_video_path,
            reference_actors=reference_actors,
            sample_interval=0.5,
            identity_threshold=0.30,
            start_second=start_second,
            end_second=end_second,
            cache_root=cache_root,
        )

        self.analysis_worker.moveToThread(self.analysis_thread)

        self.analysis_thread.started.connect(self.analysis_worker.run)
        self.analysis_worker.progress.connect(self.handle_analysis_progress)
        self.analysis_worker.status.connect(self.handle_analysis_status)
        self.analysis_worker.finished.connect(self.handle_analysis_finished)
        self.analysis_worker.cancelled.connect(self.handle_analysis_cancelled)
        self.analysis_worker.failed.connect(self.handle_analysis_failed)

        self.analysis_worker.finished.connect(self.analysis_thread.quit)
        self.analysis_worker.cancelled.connect(self.analysis_thread.quit)
        self.analysis_worker.failed.connect(self.analysis_thread.quit)

        self.analysis_thread.finished.connect(self.analysis_worker.deleteLater)
        self.analysis_thread.finished.connect(self.analysis_thread_finished)

        self.analysis_thread.start()

    def cancel_actor_analysis(self):
        if self.analysis_worker is None:
            return

        self.analysis_status_label.setText("Analysis: Cancelling...")
        self.cancel_analysis_button.setEnabled(False)

        print("Analysis cancellation requested.")
        self.analysis_worker.cancel()

    def handle_analysis_progress(self, percent):
        self.analysis_progress.setValue(percent)

    def handle_analysis_status(self, message):
        print("Analysis:", message)

        if "|" in message:
            return

        if message.startswith("Cache key:"):
            return

        if message.startswith("Analysis saved to cache:"):
            self.analysis_status_label.setText("Analysis: Cached")
            return

        self.analysis_status_label.setText(f"Analysis: {message}")

    def handle_analysis_finished(self, run_result):
        analysis_result = run_result["analysis_result"]
        samples = analysis_result["samples"]
        sample_interval = analysis_result["sample_interval"]

        any_found = False
        summary_parts = []
        seek_bar_segments = []

        for actor in self.selected_actors:
            intervals = build_intervals(
                samples=samples,
                actor_key=actor["key"],
                sample_interval=sample_interval,
                max_gap_seconds=ACTOR_GAP_HOLD_SECONDS,
                pre_roll_seconds=0.25,
                post_roll_seconds=0.50,
            )

            playback_intervals = [(int(interval["start_ms"]), int(interval["end_ms"])) for interval in intervals]

            self.rule_engine.set_actor_config(
                actor["key"], playback_intervals, actor["rate"], name=actor["name"]
            )

            color = self.actor_colors.get(actor["key"], ACTOR_TIMELINE_COLORS[0])
            for start_ms, end_ms in playback_intervals:
                seek_bar_segments.append((start_ms, end_ms, color))

            print(f"{actor['name']}: {len(playback_intervals)} interval(s)")
            for start_ms, end_ms in playback_intervals:
                print("  ", start_ms, "->", end_ms)

            if playback_intervals:
                any_found = True
                total_ms = sum(end_ms - start_ms for start_ms, end_ms in playback_intervals)
                summary_parts.append(
                    f"{actor['name']}: {len(playback_intervals)} segment(s), {self.format_time(total_ms)}"
                )
            else:
                summary_parts.append(f"{actor['name']}: not detected")

        self.timeline_loaded = any_found
        self.auto_mode_button.setEnabled(any_found)
        self.actor_status_label.setText("Actor: Timeline Ready" if any_found else "Actor: Not Found")
        self.actor_summary_label.setText("  |  ".join(summary_parts))
        self.seek_bar.set_segments(seek_bar_segments)
        self.update_actor_legend()

        self.analysis_progress.setValue(100)

        status_text = "Analysis: Complete (Cache)" if run_result["cache_hit"] else "Analysis: Complete"
        self.analysis_status_label.setText(status_text)

        print()
        print("Actor analysis complete.")
        print("Cache hit:", run_result["cache_hit"])

    def handle_analysis_cancelled(self):
        self.analysis_status_label.setText("Analysis: Cancelled")
        self.analysis_progress.setValue(0)
        self.actor_status_label.setText("Actor: No Timeline")

        print("Actor analysis cancelled.")

    def handle_analysis_failed(self, error):
        self.analysis_status_label.setText("Analysis: Failed")
        self.analysis_progress.setValue(0)
        self.actor_status_label.setText("Actor: No Timeline")

        print("Actor analysis failed:", error)

    def analysis_thread_finished(self):
        self.analysis_worker = None

        thread = self.analysis_thread
        self.analysis_thread = None

        if thread is not None:
            thread.deleteLater()

        self.open_button.setEnabled(True)

        if self.current_video_path is not None:
            self.select_references_button.setEnabled(True)

        self.analyze_button.setEnabled(bool(self.current_video_path and self.selected_actors))
        self.cancel_analysis_button.setEnabled(False)

    def load_actor_timeline(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Load Actor Timeline", "", "JSON Files (*.json);;All Files (*)")

        if not file_path:
            return

        try:
            intervals = load_timeline(file_path)
        except Exception as error:
            print("Could not load timeline:", error)
            return

        if not intervals:
            print("Timeline contains no intervals.")
            return

        self.rule_engine.clear()
        self.rule_engine.set_actor_config(MANUAL_ACTOR_KEY, intervals, 2.0, name="Loaded timeline")

        color = ACTOR_TIMELINE_COLORS[0]
        self.seek_bar.set_segments([(start_ms, end_ms, color) for start_ms, end_ms in intervals])

        self.timeline_loaded = True
        self.auto_mode_button.setEnabled(True)
        self.actor_status_label.setText("Actor: Timeline Loaded")

        print("Timeline loaded:", file_path)
        print("Intervals loaded:", len(intervals))

        for start_ms, end_ms in intervals:
            print("Interval:", start_ms, "->", end_ms)

    def toggle_auto_mode(self):
        if not self.timeline_loaded:
            return

        self.auto_mode_enabled = not self.auto_mode_enabled

        if self.auto_mode_enabled:
            self.auto_mode_button.setText("Auto Mode: On")

            for button in self.speed_buttons.values():
                button.setEnabled(False)

            current_time = self.vlc_player.get_time()

            if current_time < 0:
                current_time = 0

            self.update_automatic_speed(current_time)
        else:
            self.auto_mode_button.setText("Auto Mode: Off")
            self.actor_status_label.setText("Actor: Timeline Loaded")

            for button in self.speed_buttons.values():
                button.setEnabled(True)

            self.change_speed(1.0)

    def update_automatic_speed(self, current_time):
        present_names = self.rule_engine.get_present_actor_names(current_time)
        desired_rate = self.rule_engine.get_rate_for_time(current_time)

        if present_names:
            self.actor_status_label.setText(f"Actor: {', '.join(present_names)} present -> {desired_rate:g}x")
        else:
            self.actor_status_label.setText("Actor: Absent")

        if desired_rate != self.current_rate:
            self.change_speed(desired_rate)

    def update_playback_info(self):
        current_time = self.vlc_player.get_time()
        duration = self.vlc_player.get_duration()

        if current_time < 0:
            current_time = 0

        if self.auto_mode_enabled:
            self.update_automatic_speed(current_time)

        if duration <= 0:
            return

        self.current_time_label.setText(self.format_time(current_time))
        self.duration_label.setText(self.format_time(duration))

        self.seek_bar.set_duration(duration)
        self.seek_bar.set_position(current_time)

    def preview_seek(self, position_ms):
        self.current_time_label.setText(self.format_time(position_ms))

    def seek_video(self, position_ms):
        self.vlc_player.set_time(position_ms)

    def change_speed(self, rate):
        result = self.vlc_player.set_rate(rate)

        if result == 0:
            self.current_rate = rate
            self.speed_label.setText(f"Speed: {rate:g}x")

            for button_rate, button in self.speed_buttons.items():
                button.setChecked(button_rate == rate)

            print("Playback speed:", rate)
        else:
            print("Could not change playback speed")

    def format_time(self, time_ms):
        total_seconds = time_ms // 1000
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60

        if hours > 0:
            return f"{hours:02}:{minutes:02}:{seconds:02}"

        return f"{minutes:02}:{seconds:02}"

    def toggle_fullscreen(self):
        self.is_fullscreen = not self.is_fullscreen

        self.header_widget.setVisible(not self.is_fullscreen)
        self.cast_panel.setVisible(not self.is_fullscreen)

        if self.is_fullscreen:
            self.fullscreen_button.setText("Exit Fullscreen")
            self.showFullScreen()
        else:
            self.fullscreen_button.setText("Fullscreen")
            self.showNormal()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.is_fullscreen:
            self.toggle_fullscreen()
            return

        if event.key() == Qt.Key.Key_F11:
            self.toggle_fullscreen()
            return

        super().keyPressEvent(event)

    def closeEvent(self, event):
        self.timer.stop()

        if self.analysis_worker is not None:
            self.analysis_worker.cancel()

        if self.analysis_thread is not None:
            self.analysis_thread.quit()
            self.analysis_thread.wait(5000)

        if self.identify_thread is not None:
            self.identify_thread.quit()
            self.identify_thread.wait(5000)

        self.vlc_player.shutdown()

        event.accept()


def main():
    app = QApplication(sys.argv)
    print("Qt platform:", app.platformName())

    window = MainWindow()  # applies the saved/default theme on construction
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
