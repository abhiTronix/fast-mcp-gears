# Tools

Tools come in groups. `FMM_TOOLSETS` names the groups the server registers; the [Claude Code plugin](<https://abhitronix.github.io/fast-mcp-gears/latest/install/claude-code/index.md#plugin-options>) sets it with its `toolsets` option. The default setup has 24 tools; with every group and devices on there are 43.

Tools that use a camera, a screen or a microphone exist only with `FMM_ALLOW_DEVICES=1`, and the `expert` group only with `FMM_ALLOW_RAW_FFMPEG=1`. New here? Read [How tools work](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md>) first.

On by default. [Details and parameters](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/inspect/index.md>)

- [`system_info`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/inspect/index.md#system_info>)

  ---

  Report versions (VidGear, DeFFcode, OpenCV, MCP), the FFmpeg binary and its build flags, which video encoders really work here (hardware and driver included), optional backends, display availability, enabled toolsets, readable roots, the output directory and limits.

  *read-only · idempotent*
- [`list_ffmpeg_capabilities`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/inspect/index.md#list_ffmpeg_capabilities>)

  ---

  List what this FFmpeg build supports: video `encoders`, video `decoders`, `demuxers`, `pixfmts` (with bits per pixel), `protocols`, `hwaccels` or `filters`.

  *read-only · idempotent*
- [`probe_media`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/inspect/index.md#probe_media>)

  ---

  Inspect a video or audio source: resolution, fps, pixel format, codec and profile, duration, frame count, bitrates, rotation, SAR/DAR, colour/HDR, field order and audio.

  *read-only · idempotent · open world*
- [`list_capture_devices`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/inspect/index.md#list_capture_devices>)

  ---

  List cameras (with the index to capture from) and monitors (index 0 = all monitors; Windows captures only one at a time).

  *read-only · idempotent*

On by default. [Details and parameters](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/frames/index.md>)

- [`grab_frame`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/frames/index.md#grab_frame>)

  ---

  See one frame of a video at `at_sec` seconds, as an image.

  *read-only · idempotent · open world*
- [`extract_frames`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/frames/index.md#extract_frames>)

  ---

  See several moments of a video.

  *read-only · idempotent · open world*
- [`extract_keyframes`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/frames/index.md#extract_keyframes>)

  ---

  See the first `limit` keyframes after `start`, with their timestamps.

  *read-only · idempotent · open world*
- [`frame_timeline`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/frames/index.md#frame_timeline>)

  ---

  List single frames with timestamp, type (I/P/B) and keyframe flag, one page at a time.

  *read-only · idempotent · open world*
- [`analyze_video`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/frames/index.md#analyze_video>)

  ---

  Measure a whole video: scene cuts, black and frozen parts, variable frame rate, and GOP structure (keyframe distance, I/P/B counts).

  *read-only · idempotent · open world*
- [`storyboard`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/frames/index.md#storyboard>)

  ---

  Watch a whole video in one image: a grid with pictures from every scene, each labelled with scene number and time, plus the list of scenes and of the parts it has no picture of.

  *read-only · idempotent · open world*
- [`capture_screenshot`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/frames/index.md#capture_screenshot>)

  ---

  Take a screenshot of a monitor, or a region of it, as an image.

  *read-only · idempotent · needs devices*
- [`capture_camera_snapshot`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/frames/index.md#capture_camera_snapshot>)

  ---

  Take one picture with a camera.

  *read-only · idempotent · needs devices*

On by default. [Details and parameters](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md>)

- [`trim_video`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#trim_video>)

  ---

  Cut \[start, end) seconds out of a video.

  *destructive · open world*
- [`video_to_gif`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#video_to_gif>)

  ---

  Make an animated GIF (looping, palette-optimised) from part of a video.

  *destructive · open world*
- [`generate_test_video`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#generate_test_video>)

  ---

  Generate a synthetic H.264 test video from an FFmpeg pattern, optionally with a tone.

  *destructive*
- [`extract_audio`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#extract_audio>)

  ---

  Extract the audio track of a video.

  *destructive · open world*
- [`replace_audio`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#replace_audio>)

  ---

  Replace a video's audio with another track.

  *destructive · open world*
- [`images_to_video`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#images_to_video>)

  ---

  Turn an image sequence, or a single still, into an H.264 video.

  *destructive*
- [`transcode_video`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#transcode_video>)

  ---

  Convert a video: codec, quality or bitrate, container, audio, `speed` (faster or slower), and typed `filters` (scale, crop, fps, deinterlace, text, ...).

  *destructive · open world*
- [`stabilize_video`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#stabilize_video>)

  ---

  Remove camera shake (H.264/AAC output, audio kept in sync).

  *destructive · open world*
- [`remove_silence`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#remove_silence>)

  ---

  Find the silent parts of a video and cut them out, picture and sound together (jump cuts).

  *destructive*
- [`compose_videos`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#compose_videos>)

  ---

  Combine videos into one: side by side, stacked, in a grid, picture-in-picture, or one after the other with hard cuts or crossfades.

  *destructive · open world*
- [`add_watermark`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#add_watermark>)

  ---

  Put a logo over a whole video.

  *destructive · open world*
- [`package_adaptive_stream`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/index.md#package_adaptive_stream>)

  ---

  Package a video file for adaptive streaming: a DASH or HLS manifest plus H.264/AAC segments, in one or more resolutions (`ladder`).

  *destructive*

Off by default. [Details and parameters](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/live/index.md>)

- [`open_source`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/live/index.md#open_source>)

  ---

  Open a live source (stream, camera, screen, or a file played at normal speed) and keep it open.

  *open world*
- [`read_frames`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/live/index.md#read_frames>)

  ---

  See what an open source shows right now: its newest frame, or `count` frames from now on.

  *read-only · open world*
- [`start_recording`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/live/index.md#start_recording>)

  ---

  Record a live stream (with its audio) or an open\_source session to a file.

  *destructive · open world*
- [`monitor_stream`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/live/index.md#monitor_stream>)

  ---

  Watch a stream for some time and report its health: real frame rate, stalls, drops, and black or frozen picture, plus the last frame.

  *read-only · idempotent · open world*
- [`start_restream`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/live/index.md#start_restream>)

  ---

  Broadcast a source or an open\_source session to a streaming server (YouTube, Twitch, or your own).

  *destructive · open world*
- [`start_live_adaptive_stream`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/live/index.md#start_live_adaptive_stream>)

  ---

  Turn a source or an open\_source session into a live HLS or DASH stream: a folder that always holds the last few segments.

  *destructive · open world*
- [`record_screen`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/live/index.md#record_screen>)

  ---

  Record a monitor, or a region of it, to an H.264 file, optionally with a microphone.

  *destructive · needs devices*
- [`start_virtual_camera`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/live/index.md#start_virtual_camera>)

  ---

  Show an open\_source session as a camera that other programs on this Linux machine can use, such as a video call.

  *destructive · needs devices*

Off by default. [Details and parameters](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/serve/index.md>)

- [`serve_directory`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/serve/index.md#serve_directory>)

  ---

  Serve a folder of the output directory over HTTP, so that a player can open a DASH or HLS stream.

  *open world*
- [`start_preview_server`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/serve/index.md#start_preview_server>)

  ---

  Show a live picture on a web page (WebGear).

  *open world*
- [`start_webrtc_server`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/serve/index.md#start_webrtc_server>)

  ---

  Show an open\_source session on a web page over WebRTC: less delay and far less bandwidth than start\_preview\_server, for several viewers.

  *open world*

Off by default. [Details and parameters](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/network/index.md>)

- [`start_netgear_sender`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/network/index.md#start_netgear_sender>)

  ---

  Send an open\_source session's pictures to a NetGear receiver on another machine: this server's start\_netgear\_receiver, or any VidGear program.

  *destructive · open world*
- [`start_netgear_receiver`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/network/index.md#start_netgear_receiver>)

  ---

  Listen for the pictures of a NetGear sender, or of several as one grid.

  *open world*
- [`start_netgear_async`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/network/index.md#start_netgear_async>)

  ---

  Send or receive pictures like start\_netgear\_sender and start\_netgear\_receiver, for programs that use VidGear's NetGear\_Async (0.3.8 or newer), which speaks another format.

  *destructive · open world*
- [`generate_netgear_keys`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/network/index.md#generate_netgear_keys>)

  ---

  Make the key pairs for NetGear's secure modes, or show which ones this machine has.

  *destructive*

Off by default. [Details and parameters](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/expert/index.md>)

- [`run_ffmpeg`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/expert/index.md#run_ffmpeg>)

  ---

  Run FFmpeg with your own options, for what the other tools cannot do.

  *destructive · open world*
- [`decode_custom`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/expert/index.md#decode_custom>)

  ---

  See the first pictures that your own FFmpeg filter graph makes, without writing a file.

  *read-only · idempotent · open world*

Always on. [Details and parameters](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md>)

- [`get_session`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md#get_session>)

  ---

  Check on a long-running job or live session: status, progress, and the result (file links, images, live numbers).

  *read-only · idempotent*
- [`list_sessions`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md#list_sessions>)

  ---

  List live sessions and queued, running and recently finished jobs.

  *read-only · idempotent*
- [`close_session`](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md#close_session>)

  ---

  End a live session, cancel a job, or drop a finished one, and return its final state.

  *idempotent*
