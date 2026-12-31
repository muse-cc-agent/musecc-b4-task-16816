"""Checkpoint file reading and writing.

A checkpoint records how far a migration got and, once finished, the
hashes of the input and output it produced. Resume is only sound when
both hashes still match the files on disk, so the comparison helper
lives next to the format definition.
"""
import json
import os
import tempfile
from pathlib import Path

from .errors import CheckpointError
from .serialization import dumps_canonical, sha256_file


def write_checkpoint(path, payload):
    """Write a checkpoint atomically via a sibling temp file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent),
                                    prefix=".ckpt-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(dumps_canonical(payload) + "\n")
        os.replace(tmp_name, target)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def read_checkpoint(path):
    """Return the checkpoint dict, or None when absent or unreadable."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def progress_payload(processed, input_sha256):
    return {"completed": False, "processed": int(processed),
            "input_sha256": input_sha256}


def final_payload(processed, input_sha256, output_sha256, summary):
    return {"completed": True, "processed": int(processed),
            "input_sha256": input_sha256,
            "output_sha256": output_sha256,
            "summary": dict(summary)}


def resumable(checkpoint, input_path, output_path):
    """True when a completed checkpoint matches both files on disk."""
    if not checkpoint or not checkpoint.get("completed"):
        return False
    if not Path(output_path).exists():
        return False
    try:
        return (checkpoint.get("input_sha256") == sha256_file(input_path)
                and checkpoint.get("output_sha256")
                == sha256_file(output_path))
    except OSError as exc:
        raise CheckpointError(str(exc))
