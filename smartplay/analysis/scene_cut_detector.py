from scenedetect import ContentDetector
from scenedetect.common import FrameTimecode
from scenedetect.detector import FlashFilter


class SceneCutDetector:
    def __init__(self, frame_rate, threshold=30.0, min_scene_len=0.40):
        self.frame_rate = frame_rate

        self.detector = ContentDetector(
            threshold=threshold,
            min_scene_len=min_scene_len,
            filter_mode=FlashFilter.Mode.SUPPRESS,
        )

        self.last_timecode = None

    def process_frame(self, image, timestamp):
        timecode = FrameTimecode(float(timestamp), self.frame_rate)
        self.last_timecode = timecode

        cuts = self.detector.process_frame(timecode, image)

        return [float(cut.seconds) for cut in cuts]

    def finish(self):
        if self.last_timecode is None:
            return []

        cuts = self.detector.post_process(self.last_timecode)

        return [float(cut.seconds) for cut in cuts]
