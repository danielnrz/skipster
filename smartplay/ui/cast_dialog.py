from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

SPEED_OPTIONS = [
    ("Normal", 1.0),
    ("1.5x", 1.5),
    ("2x", 2.0),
    ("3x", 3.0),
]

DEFAULT_SPEED_INDEX = 2  # 2x


def refresh_style(widget):
    """Force Qt to re-evaluate QSS for a widget after a dynamic property changed."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class CastCard(QFrame):
    clicked = Signal(int)

    def __init__(self, member, parent=None):
        super().__init__(parent)
        self.member = member
        self.setObjectName("castCard")
        self.setProperty("selected", "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        portrait_wrap = QWidget()
        portrait_wrap_layout = QVBoxLayout(portrait_wrap)
        portrait_wrap_layout.setContentsMargins(0, 0, 0, 0)

        portrait_label = QLabel()
        portrait_label.setObjectName("portraitFrame")
        portrait_label.setFixedSize(120, 150)
        portrait_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        portrait_path = member["portrait_paths"][0] if member["portrait_paths"] else None

        if portrait_path:
            pixmap = QPixmap(portrait_path)

            if not pixmap.isNull():
                pixmap = pixmap.scaled(
                    120, 150, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation
                )
                portrait_label.setPixmap(pixmap)
        else:
            portrait_label.setText("No photo")

        portrait_wrap_layout.addWidget(portrait_label)

        self.check_badge = QLabel("")
        self.check_badge.setObjectName("checkBadge")
        self.check_badge.setFixedSize(22, 22)
        self.check_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.check_badge.setParent(portrait_wrap)
        self.check_badge.move(120 - 22 + 4, -4)
        self.check_badge.hide()

        layout.addWidget(portrait_wrap)

        name_label = QLabel(member["name"])
        name_label.setObjectName("castCardName")
        name_label.setWordWrap(True)
        name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(name_label)

        character_text = member["character"] or "—"
        badge_text = "" if member["confirmed"] else " · main cast"

        character_label = QLabel(character_text + badge_text)
        character_label.setObjectName("castCardCharacter")
        character_label.setWordWrap(True)
        character_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(character_label)

        self.setFixedWidth(158)

    def set_selected(self, selected):
        self.setProperty("selected", "true" if selected else "false")
        refresh_style(self)
        self.check_badge.setVisible(selected)

    def mousePressEvent(self, event):
        self.clicked.emit(self.member["person_id"])
        super().mousePressEvent(event)


class SelectedActorRow(QFrame):
    removed = Signal(int)
    speed_changed = Signal(int, float)

    def __init__(self, member, initial_rate, parent=None):
        super().__init__(parent)
        self.member = member
        self.setObjectName("selectedActorRow")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        avatar = QLabel()
        avatar.setObjectName("portraitFrame")
        avatar.setFixedSize(32, 32)
        portrait_path = member["portrait_paths"][0] if member["portrait_paths"] else None

        if portrait_path:
            pixmap = QPixmap(portrait_path)

            if not pixmap.isNull():
                pixmap = pixmap.scaled(
                    32, 32, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation
                )
                avatar.setPixmap(pixmap)

        layout.addWidget(avatar)

        text_box = QVBoxLayout()
        text_box.setSpacing(0)
        name_label = QLabel(member["name"])
        name_label.setObjectName("castCardName")
        character_label = QLabel(member["character"] or "—")
        character_label.setObjectName("castCardCharacter")
        text_box.addWidget(name_label)
        text_box.addWidget(character_label)
        layout.addLayout(text_box, 1)

        speed_caption = QLabel("Speed")
        speed_caption.setObjectName("mutedLabel")
        layout.addWidget(speed_caption)

        self.speed_combo = QComboBox()

        for speed_label, _rate in SPEED_OPTIONS:
            self.speed_combo.addItem(speed_label)

        default_index = next(
            (index for index, (_, rate) in enumerate(SPEED_OPTIONS) if rate == initial_rate), DEFAULT_SPEED_INDEX
        )
        self.speed_combo.setCurrentIndex(default_index)
        self.speed_combo.setFixedWidth(90)
        self.speed_combo.currentIndexChanged.connect(self.handle_speed_changed)
        layout.addWidget(self.speed_combo)

        remove_button = QPushButton("Remove")
        remove_button.setObjectName("dangerButton")
        remove_button.clicked.connect(lambda: self.removed.emit(self.member["person_id"]))
        layout.addWidget(remove_button)

    def handle_speed_changed(self, index):
        self.speed_changed.emit(self.member["person_id"], SPEED_OPTIONS[index][1])

    def current_rate(self):
        return SPEED_OPTIONS[self.speed_combo.currentIndex()][1]


class CastDialog(QDialog):
    def __init__(self, cast_info, parent=None):
        super().__init__(parent)
        self.cast_info = cast_info
        self.selected_person_ids = []
        self.selected_rates = {}
        self.cards = {}
        self.selected_rows = {}

        self.setWindowTitle(f"Cast - {cast_info['title']}")
        self.resize(920, 680)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        title_label = QLabel(f"Detected: {cast_info['title']}")
        title_label.setObjectName("appTitle")
        layout.addWidget(title_label)

        hint_label = QLabel("Click one or more actors below, then set a playback speed for each.")
        hint_label.setObjectName("mutedLabel")
        layout.addWidget(hint_label)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)

        grid_container = QWidget()
        grid_layout = QGridLayout(grid_container)
        grid_layout.setSpacing(12)

        columns = 5

        for index, member in enumerate(cast_info["cast"]):
            card = CastCard(member)
            card.clicked.connect(self.handle_card_clicked)

            self.cards[member["person_id"]] = card
            grid_layout.addWidget(card, index // columns, index % columns)

        scroll_area.setWidget(grid_container)
        layout.addWidget(scroll_area, 2)

        self.selected_header_label = QLabel("SELECTED ACTORS (0)")
        self.selected_header_label.setObjectName("sectionHeader")
        layout.addWidget(self.selected_header_label)

        self.selected_scroll_area = QScrollArea()
        self.selected_scroll_area.setWidgetResizable(True)
        self.selected_scroll_area.setFixedHeight(170)

        self.selected_container = QWidget()
        self.selected_layout = QVBoxLayout(self.selected_container)
        self.selected_layout.setSpacing(6)
        self.selected_layout.addStretch(1)

        self.selected_scroll_area.setWidget(self.selected_container)
        layout.addWidget(self.selected_scroll_area, 1)

        button_row = QHBoxLayout()
        button_row.addStretch(1)

        cancel_button = QPushButton("Cancel")
        cancel_button.clicked.connect(self.reject)
        button_row.addWidget(cancel_button)

        self.start_button = QPushButton("Analyze Movie")
        self.start_button.setObjectName("primaryButton")
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self.accept)
        button_row.addWidget(self.start_button)

        layout.addLayout(button_row)

    def update_selected_header(self):
        count = len(self.selected_person_ids)
        self.selected_header_label.setText(f"SELECTED ACTORS ({count})")

    def handle_card_clicked(self, person_id):
        if person_id in self.selected_person_ids:
            self.deselect(person_id)
        else:
            self.select(person_id)

        self.start_button.setEnabled(bool(self.selected_person_ids))
        self.update_selected_header()

    def select(self, person_id):
        self.selected_person_ids.append(person_id)
        self.cards[person_id].set_selected(True)

        member = self.cards[person_id].member
        default_rate = SPEED_OPTIONS[DEFAULT_SPEED_INDEX][1]
        self.selected_rates[person_id] = default_rate

        row = SelectedActorRow(member, default_rate)
        row.removed.connect(self.handle_row_removed)
        row.speed_changed.connect(self.handle_row_speed_changed)

        self.selected_layout.insertWidget(self.selected_layout.count() - 1, row)
        self.selected_rows[person_id] = row

    def deselect(self, person_id):
        self.selected_person_ids.remove(person_id)
        self.cards[person_id].set_selected(False)
        self.selected_rates.pop(person_id, None)

        row = self.selected_rows.pop(person_id, None)

        if row is not None:
            self.selected_layout.removeWidget(row)
            row.deleteLater()

    def handle_row_removed(self, person_id):
        self.handle_card_clicked(person_id)

    def handle_row_speed_changed(self, person_id, rate):
        self.selected_rates[person_id] = rate

    def get_selection(self):
        """Returns [(member, rate), ...] for every selected actor, in click order."""
        selections = []

        for person_id in self.selected_person_ids:
            member = self.cards[person_id].member
            rate = self.selected_rates.get(person_id, SPEED_OPTIONS[DEFAULT_SPEED_INDEX][1])
            selections.append((member, rate))

        return selections
