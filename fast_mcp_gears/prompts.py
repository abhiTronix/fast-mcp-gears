"""Prompts: short recipes that chain the tools."""

from __future__ import annotations


def watch_video(source: str) -> str:
    """Watch a video and summarise it."""
    return f"""Watch {source!r} and tell me what happens in it.

1. Call probe_media to learn its length and format. Mention anything in `warnings` that matters.
2. Call storyboard. If it returns a session_id without a result, call get_session until it is \
completed.
3. The storyboard lists parts it has no picture of in `skipped`: look at them with extract_frames \
and timestamps. It does not notice small or gradual changes, so for a video of up to a minute, \
also call extract_frames with every_sec=1. For a longer one, do that only for the parts that \
matter.
4. Where a scene is unclear or looks important, look closer with grab_frame.
5. Summarise the video scene by scene with timestamps. Say what you could not see or are unsure \
about; \
you have not heard the audio."""


def fix_shaky_footage(source: str) -> str:
    """Stabilize a shaky video, choosing the best method on a short
    sample.
    """
    return f"""Remove the camera shake from {source!r}.

1. Call probe_media, then storyboard, and pick about 5 seconds that represent the footage.
2. Cut them out with trim_video (accurate=true).
3. Run stabilize_video on that sample with mode="asw", "kalman" and "vidstab", all with \
crop_n_zoom=true. \
vidstab needs an FFmpeg with libvidstab; if the tool says it is missing, compare the other two. \
The sample is in the output directory; pass its absolute path as source. If that directory is not \
under the \
readable roots (see system_info), skip the sample and use mode="asw" on the whole video.
4. Put the results next to each other with compose_videos (layout="side_by_side") and compare \
them with \
extract_frames: how much the picture still jumps, how much is cropped, and any warping.
5. Run stabilize_video on the whole video with the better mode and background=true, and follow it \
with get_session.
6. Tell me which mode you chose and why, and where the result is."""


def make_streamable(source: str, platform: str = "web browsers") -> str:
    """Package a video for adaptive streaming (DASH or HLS)."""
    return f"""Prepare {source!r} for adaptive streaming to {platform}.

1. Call probe_media for its resolution, frame rate and `warnings`. Fix interlaced or anamorphic \
video with \
transcode_video filters first.
2. Choose the format: HLS for Apple devices and the widest support, DASH for other players.
3. Choose a ladder of 2 or 3 renditions below the source resolution with the same aspect ratio, \
for example \
1280x720 at 3M and 854x480 at 1200k. Never upscale.
4. Call package_adaptive_stream with background=true and follow it with get_session.
5. If the serve_directory tool is available, call it with the folder and give me the manifest URL \
to try in a player.
6. Tell me where the folder is and which renditions it holds. To publish it, the whole folder \
goes on any static \
web server, and players open the manifest."""


def go_live(source: str, destination: str) -> str:
    """Check a live source and broadcast it to a streaming server."""
    return f"""Broadcast {source!r} to {destination!r}.

1. Call system_info for the allowed sources. If the source is a stream URL, call monitor_stream \
for 10 seconds and \
stop here if it is not healthy; tell me what is wrong.
2. Call open_source and then read_frames, and show me what viewers would see. If \
start_preview_server is available, \
start it with the session_id and give me the URL.
3. Ask me to confirm before anything is broadcast: name the destination and the stream key \
reference. Never ask for \
the key itself; it has to be set on the server as FMM_SECRET_<NAME>.
4. Call start_restream. For a file or URL pass source, which keeps its sound; for a camera or \
screen pass \
the session_id.
5. Call get_session twice, some seconds apart, and check that processed_sec grows as fast as the \
clock.
6. Give me the session_id of the broadcast, and tell me that close_session ends it."""


# prompt -> tool groups it needs
PROMPTS = [
    (watch_video, {"inspect", "frames"}),
    (fix_shaky_footage, {"inspect", "frames", "edit"}),
    (make_streamable, {"inspect", "edit"}),
    (go_live, {"inspect", "live"}),
]
