"""Pick a parser for an uploaded file."""

from __future__ import annotations

import gzip

from app.modules.activities.parsers import fit, gpx, tcx
from app.modules.activities.parsers.base import ParseError, ParsedActivity

PARSERS = {"fit": fit.parse, "gpx": gpx.parse, "tcx": tcx.parse}


def decompress(data: bytes, filename: str | None) -> bytes:
    """Undo gzip, which watches and Garmin Connect use for .fit.gz exports.

    A gzip member starts 1f 8b, so the bytes say so themselves; the filename is only a hint. The
    result is the same file the rest of the pipeline already understands, so nothing downstream
    needs to know it arrived compressed.
    """

    if not data.startswith(b"\x1f\x8b"):
        return data
    try:
        return gzip.decompress(data)
    except OSError as exc:
        raise ParseError(f"the file says it is gzipped but could not be unpacked: {exc}") from exc


def detect(filename: str | None, content_type: str | None, data: bytes) -> str:
    """Work out which parser to use, from the name, the type, then the bytes."""

    name = (filename or "").lower()
    # A gzipped export is named run.tcx.gz or run.fit.gz: the inner suffix is the format, and
    # the bytes are unpacked before this is called.
    if name.endswith(".gz"):
        name = name[: -len(".gz")]
    for suffix in ("fit", "gpx", "tcx"):
        if name.endswith(f".{suffix}"):
            return suffix

    if content_type:
        lowered = content_type.lower()
        if "gpx" in lowered:
            return "gpx"
        if "tcx" in lowered:
            return "tcx"
        if "fit" in lowered:
            return "fit"

    head = data[:200]
    if head.lstrip().startswith(b"<?xml") or head.lstrip().startswith(b"<"):
        lowered = data[:2000].lower()
        if b"trainingcenterdatabase" in lowered or b"<activity" in lowered:
            return "tcx"
        if b"<gpx" in lowered:
            return "gpx"
    # A FIT file starts with a 12- or 14-byte header whose byte 8 is ".FIT".
    if len(data) > 12 and data[8:12] == b".FIT":
        return "fit"
    raise ParseError("unrecognised file: expected .fit, .gpx or .tcx")


def parse(kind: str, data: bytes) -> ParsedActivity:
    """Parse bytes with the named format's parser."""

    parser = PARSERS.get(kind)
    if parser is None:
        raise ParseError(f"unsupported format: {kind}")
    return parser(data)
