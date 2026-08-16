from PySide6.QtCore import QObject, Signal, Slot

from smartplay.metadata.cast_service import identify_and_fetch_cast


class IdentifyWorker(QObject):
    status = Signal(str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, video_path):
        super().__init__()
        self.video_path = str(video_path)

    def handle_log(self, message):
        if message:
            self.status.emit(str(message))

    @Slot()
    def run(self):
        try:
            self.status.emit("Identifying video...")
            result = identify_and_fetch_cast(self.video_path, log_callback=self.handle_log)
        except Exception as error:
            self.failed.emit(str(error))
            return

        self.finished.emit(result)
