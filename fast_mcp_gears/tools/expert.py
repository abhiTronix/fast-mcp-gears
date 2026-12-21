"""FFmpeg with options written by the caller (group `expert`, only with
FMM_ALLOW_RAW_FFMPEG=1).
"""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Annotated, Literal

import cv2
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult
from pydantic import BaseModel, ConfigDict, Field

from fast_mcp_gears import jobs, media, safety
from fast_mcp_gears.jobs import JobStatus
from fast_mcp_gears.tools import (
    OUTPUT_DOC,
    READ_ONLY_OPEN,
    SOURCE_DOC,
    WRITES_OPEN,
    Background,
    OutputFile,
    link,
    output_file,
    run,
    staged,
)
from fast_mcp_gears.tools import output as _output
from fast_mcp_gears.tools import source as _source
from fast_mcp_gears.tools.frames import MaxDim

Options = Annotated[
    list[str],
    Field(
        max_length=200,
        description=(
            "FFmpeg options, one list item per word and without shell quotes: "
            '["-vf", "hflip", "-an"]. Options and filters that open other files are refused'
        ),
    ),
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(description=SOURCE_DOC)
    options: Options = Field([], description='FFmpeg options for this input, such as ["-ss", "5"]')


Inputs = Annotated[
    list[Input],
    Field(
        max_length=16,
        description="In the order of their numbers in filter graphs. None for a graph that "
        "makes its own",
    ),
]


async def _inputs(inputs: list[Input]) -> list[str]:
    args = []
    for i in inputs:
        src, opts = await asyncio.to_thread(_source, i.source)
        args += [*safety.check_raw(i.options), *opts, "-i", src]
    return args


class FFmpegRun(BaseModel):
    file: OutputFile | None = Field(description="null when no output was asked for")
    log: str = Field(
        description="The end of FFmpeg's log, where measuring filters print their results"
    )


async def run_ffmpeg(
    ctx: Context,
    inputs: Inputs,
    options: Options,
    output: Annotated[
        str | None, Field(description=f"{OUTPUT_DOC} Without it only the log comes back")
    ] = None,
    overwrite: bool = False,
    background: Background = False,
) -> Annotated[CallToolResult, JobStatus[FFmpegRun]]:
    """Run FFmpeg with your own options, for what the other tools cannot
    do. Prefer those: they check their arguments and choose sensible
    settings.
    """
    args = [*await _inputs(inputs), *safety.check_raw(options)]
    out = _output(output, overwrite) if output else None

    def work(job: jobs.Job):
        if out is None:
            log = run([*args, "-f", "null", "-"], job.report, job.cancel)
            job.check()
            return FFmpegRun(file=None, log=log[-4000:]), []
        with staged(out) as tmp:
            log = run([*args, "-y", str(tmp)], job.report, job.cancel)
            job.check()
            if not tmp.exists():
                raise ToolError("FFmpeg wrote nothing under the output's name.")
        f = output_file(out)
        return FFmpegRun(file=f, log=log[-4000:].replace(tmp.name, out.name)), [link(f)]

    return await jobs.run(ctx, "run_ffmpeg", work, background)


class Decoded(BaseModel):
    frames: int


async def decode_custom(
    ctx: Context,
    inputs: Inputs,
    options: Options,
    count: Annotated[
        int,
        Field(
            ge=1, le=16, description="Pictures to return; add fps=1 to the filter to space them"
        ),
    ] = 9,
    return_as: Annotated[
        Literal["contact_sheet", "images"],
        Field(description="contact_sheet = one numbered grid image"),
    ] = "contact_sheet",
    max_dim: MaxDim = 768,
) -> Annotated[CallToolResult, JobStatus[Decoded]]:
    """See the first pictures that your own FFmpeg filter graph makes,
    without writing a file. Use it to try a graph before run_ffmpeg.
    """
    args = [*await _inputs(inputs), *safety.check_raw(options)]

    def work(job: jobs.Job):
        with tempfile.TemporaryDirectory(prefix="fmm-decode-") as folder:
            run(
                [
                    *args,
                    "-frames:v",
                    str(count),
                    "-f",
                    "image2",
                    "-c:v",
                    "png",
                    f"{folder}/%02d.png",
                ],
                job.report,
                job.cancel,
            )
            job.check()
            frames = [cv2.imread(str(p), cv2.IMREAD_COLOR) for p in sorted(Path(folder).iterdir())]
        if not frames:
            raise ToolError("The options gave no picture.")
        data = Decoded(frames=len(frames))
        if len(frames) > 1 and return_as == "contact_sheet":
            frames = [media.contact_sheet(frames, [str(n + 1) for n in range(len(frames))])]
        return data, [media.to_image(f, max_dim).to_image_content() for f in frames]

    return await jobs.run(ctx, "decode_custom", work)


TOOLS = [(run_ffmpeg, WRITES_OPEN), (decode_custom, READ_ONLY_OPEN)]
