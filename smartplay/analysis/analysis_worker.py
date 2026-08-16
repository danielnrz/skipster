import threading

from PySide6.QtCore import QObject, Signal, Slot

from smartplay.analysis.analysis_runner import AnalysisRunner
from smartplay.analysis.video_analyzer import AnalysisCancelledError, VideoAnalyzer
from smartplay.storage.analysis_cache import AnalysisCache


class AnalysisWorker(QObject):
    progress = Signal(int)
    status = Signal(str)

    finished = Signal(object)
    cancelled = Signal()
    failed = Signal(str)

    def __init__(
        self,
        video_path,
        reference_actors,
        sample_interval=0.25,
        identity_threshold=0.30,
        start_second=0.0,
        end_second=None,
        cache_root=None,
    ):
        super().__init__()

        self.video_path = str(video_path)
        self.reference_actors = reference_actors
        self.sample_interval = float(sample_interval)
        self.identity_threshold = float(identity_threshold)
        self.start_second = float(start_second)
        self.end_second = None if end_second is None else float(end_second)
        self.cache_root = cache_root

        self.cancel_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()

    def should_cancel(self):
        return self.cancel_event.is_set()

    def handle_progress(self, progress_data):
        percent = progress_data.get("percent")

        if percent is None:
            return

        percent = max(0, min(100, int(round(percent))))
        self.progress.emit(percent)

    def handle_log(self, message):
        if not message:
            return

        self.status.emit(str(message))

    @Slot()
    def run(self):
        try:
            self.status.emit("Preparing analysis...")

            analyzer = VideoAnalyzer(
                reference_actors=self.reference_actors,
                sample_interval=self.sample_interval,
                identity_threshold=self.identity_threshold,
            )

            cache = AnalysisCache(cache_root=self.cache_root)
            runner = AnalysisRunner(analyzer=analyzer, cache=cache)

            self.status.emit("Analyzing...")

            result = runner.analyze_or_load(
                video_path=self.video_path,
                start_second=self.start_second,
                end_second=self.end_second,
                log_callback=self.handle_log,
                progress_callback=self.handle_progress,
                cancel_check=self.should_cancel,
            )
        except AnalysisCancelledError:
            self.status.emit("Analysis cancelled.")
            self.cancelled.emit()
            return
        except Exception as error:
            self.status.emit("Analysis failed.")
            self.failed.emit(str(error))
            return

        self.status.emit("Analysis complete.")
        self.finished.emit(result)
