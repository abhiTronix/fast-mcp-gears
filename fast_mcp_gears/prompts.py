"""Prompts (PLAN §6.10): short recipes that chain the tools."""

from __future__ import annotations


def watch_video(source: str) -> str:
    """Watch a video and summarise it."""
    return f"""Watch {source!r} and tell me what happens in it.

1. Call probe_media to learn its length and format. Mention anything in `warnings` that matters.
2. Call storyboard. If it returns a session_id without a result, call get_session until it is completed.
3. Where the storyboard is unclear or a scene looks important, look closer with grab_frame or extract_frames.
4. Summarise the video scene by scene with timestamps. Say what you could not see or are unsure about; \
you have not heard the audio."""


def fix_shaky_footage(source: str) -> str:
    """Stabilize a shaky video, choosing the better of two methods on a short sample."""
    return f"""Remove the camera shake from {source!r}.

1. Call probe_media, then storyboard, and pick about 5 seconds that represent the footage.
2. Cut them out with trim_video (accurate=true).
3. Run stabilize_video on that sample twice: mode="asw" and mode="kalman", both with crop_n_zoom=true. \
The sample is in the output directory; pass its absolute path as source. If that directory is not under the \
readable roots (see system_info), skip the sample and use mode="asw" on the whole video.
4. Put both results next to each other with compose_videos (layout="side_by_side") and compare them with \
extract_frames: how much the picture still jumps, how much is cropped, and any warping.
5. Run stabilize_video on the whole video with the better mode and background=true, and follow it with get_session.
6. Tell me which mode you chose and why, and where the result is."""


def make_streamable(source: str, platform: str = "web browsers") -> str:
    """Package a video for adaptive streaming (DASH or HLS)."""
    return f"""Prepare {source!r} for adaptive streaming to {platform}.

1. Call probe_media for its resolution, frame rate and `warnings`. Fix interlaced or anamorphic video with \
transcode_video filters first.
2. Choose the format: HLS for Apple devices and the widest support, DASH for other players.
3. Choose a ladder of 2 or 3 renditions below the source resolution with the same aspect ratio, for example \
1280x720 at 3M and 854x480 at 1200k. Never upscale.
4. Call package_adaptive_stream with background=true and follow it with get_session.
5. Tell me where the folder is and which renditions it holds. This server cannot serve it yet: the whole folder \
goes on any static web server, and players open the manifest."""


# prompt -> tool groups it needs
PROMPTS = [
    (watch_video, {"inspect", "frames"}),
    (fix_shaky_footage, {"inspect", "frames", "edit"}),
    (make_streamable, {"inspect", "edit"}),
]
