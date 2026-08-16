"""
Phase 0, step 1-2: prove python-vlc + PySide6 playback works, and that
set_rate()/seeking work programmatically against the real test file.

Run: python3 prototypes/00_vlc_playback.py /path/to/video.mkv
Opens a window, autoplays, and cycles 1x -> 2x -> 3x -> 1x every 5s while
printing the actual reported rate/time so we can confirm libVLC applies it.
"""

import sys

import vlc
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QFrame, QVBoxLayout, QWidget


class PlayerWindow(QWidget):
    def __init__(self, path: str):
        super().__init__()
        self.setWindowTitle("SmartPlay - Phase 0 playback test")
        self.resize(960, 600)

        self.video_frame = QFrame(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.video_frame)

        self.instance = vlc.Instance()
        self.player = self.instance.media_player_new()
        media = self.instance.media_new(path)
        self.player.set_media(media)

        self.rate_cycle = [1.0, 2.0, 3.0, 1.0]
        self.rate_index = 0

        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self.print_status)
        self.status_timer.start(1000)

        self.rate_timer = QTimer(self)
        self.rate_timer.timeout.connect(self.cycle_rate)
        self.rate_timer.start(5000)

    def showEvent(self, event):
        super().showEvent(event)
        # must attach the native window handle after the widget is shown
        self.player.set_xwindow(int(self.video_frame.winId()))
        self.player.play()

    def cycle_rate(self):
        self.rate_index = (self.rate_index + 1) % len(self.rate_cycle)
        target = self.rate_cycle[self.rate_index]
        self.player.set_rate(target)
        print(f"[rate change] requested={target}x")

    def print_status(self):
        t_ms = self.player.get_time()
        rate = self.player.get_rate()
        state = self.player.get_state()
        print(f"[status] t={t_ms}ms rate={rate}x state={state}")


def main():
    if len(sys.argv) < 2:
        print("usage: python3 00_vlc_playback.py /path/to/video.mkv")
        sys.exit(1)

    app = QApplication(sys.argv)
    win = PlayerWindow(sys.argv[1])
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
