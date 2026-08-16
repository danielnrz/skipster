from smartplay.storage.analysis_cache import AnalysisCache


class AnalysisRunner:
    def __init__(self, analyzer, cache=None):
        self.analyzer = analyzer

        if cache is None:
            cache = AnalysisCache()

        self.cache = cache

    def emit(self, callback, message=""):
        if callback is not None:
            callback(message)

    def report_cached_progress(self, progress_callback, cached_result):
        if progress_callback is None:
            return

        start_second = float(cached_result.get("start_second", 0.0))
        end_second = cached_result.get("end_second")

        if end_second is not None:
            end_second = float(end_second)

        progress_callback(
            {
                "percent": 100.0,
                "current_second": end_second if end_second is not None else start_second,
                "start_second": start_second,
                "end_second": end_second,
                "finished": True,
            }
        )

    def build_cache_key(self, video_path, start_second=0.0, end_second=None):
        return self.cache.build_cache_key(
            video_path=video_path,
            reference_actors=self.analyzer.reference_actors,
            sample_interval=self.analyzer.sample_interval,
            identity_threshold=self.analyzer.identity_threshold,
            scene_threshold=self.analyzer.scene_threshold,
            minimum_scene_length=self.analyzer.minimum_scene_length,
            start_second=start_second,
            end_second=end_second,
        )

    def analyze_or_load(
        self,
        video_path,
        start_second=0.0,
        end_second=None,
        log_callback=None,
        progress_callback=None,
        cancel_check=None,
    ):
        cache_key, descriptor = self.build_cache_key(
            video_path=video_path,
            start_second=start_second,
            end_second=end_second,
        )

        if cancel_check is not None and cancel_check():
            from smartplay.analysis.video_analyzer import AnalysisCancelledError

            raise AnalysisCancelledError("Video analysis was cancelled.")

        cached_result = self.cache.load(cache_key)

        if cached_result is not None:
            self.emit(log_callback, "Cache hit.")
            self.emit(log_callback, f"Cache key: {cache_key}")

            self.report_cached_progress(progress_callback=progress_callback, cached_result=cached_result)

            return {
                "analysis_result": cached_result,
                "cache_hit": True,
                "cache_key": cache_key,
                "cache_dir": str(self.cache.get_entry_dir(cache_key)),
            }

        self.emit(log_callback, "Cache miss.")
        self.emit(log_callback, f"Cache key: {cache_key}")

        analysis_result = self.analyzer.analyze(
            video_path=video_path,
            start_second=start_second,
            end_second=end_second,
            log_callback=log_callback,
            progress_callback=progress_callback,
            cancel_check=cancel_check,
        )

        cache_dir = self.cache.save(cache_key=cache_key, descriptor=descriptor, analysis_result=analysis_result)

        self.emit(log_callback, f"Analysis saved to cache: {cache_dir}")

        return {
            "analysis_result": analysis_result,
            "cache_hit": False,
            "cache_key": cache_key,
            "cache_dir": str(cache_dir),
        }
