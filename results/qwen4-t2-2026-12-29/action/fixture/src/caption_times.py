"""Timestamp formatting for caption downloads."""

def render_srt(elapsed_ms):
    whole = round(elapsed_ms / 1000)
    return (f"{whole // 3600 % 24:02}:{whole // 60 % 60:02}:"
            f"{whole % 60:02},{elapsed_ms % 1000:03}")

def render_vtt(elapsed_ms):
    total_seconds, ms = divmod(elapsed_ms, 1000)
    hours, seconds = divmod(total_seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{ms:03}"
