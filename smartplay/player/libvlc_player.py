import vlc


class LibVLCPlayer:
    def __init__(self):
        self.instance = vlc.Instance()
        self.player = self.instance.media_player_new()

    def set_video_output(self, window_id):
        self.player.set_xwindow(window_id)

    def open_video(self, file_path):
        media = self.instance.media_new(file_path)
        self.player.set_media(media)
        self.player.play()

    def play(self):
        self.player.play()

    def pause(self):
        self.player.set_pause(1)

    def stop(self):
        self.player.stop()

    def get_time(self):
        return self.player.get_time()

    def get_duration(self):
        return self.player.get_length()

    def set_time(self, time_ms):
        self.player.set_time(time_ms)

    def set_rate(self, rate):
        return self.player.set_rate(rate)

    def get_rate(self):
        return self.player.get_rate()

    def shutdown(self):
        self.player.stop()
        self.player.release()
        self.instance.release()
