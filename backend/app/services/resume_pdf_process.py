"""Read an uploaded PDF in a separate process that can be stopped.

A small PDF can be built to take minutes to parse. A thread doing that cannot be stopped, and it slows
every other request meanwhile, so the parsing runs in a short-lived process with a time limit.
"""

import json
import logging
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from app.services.resume_pdf import ResumePdfError, ResumePdfText, extract_resume_pdf_text

logger = logging.getLogger(__name__)

# A normal resume takes well under a second; the rest is for small servers with a fraction of a CPU.
MAX_PARSE_SECONDS = 20.0
# Leaves room for the two servers on the smallest supported host, which has 512 MB.
_MAX_MEMORY_BYTES = 256 * 1024 * 1024
_BACKEND_DIR = Path(__file__).resolve().parents[2]


def read_resume_pdf(content: bytes, timeout: float = MAX_PARSE_SECONDS) -> ResumePdfText:
    """Like ``extract_resume_pdf_text``, but gives up after ``timeout`` seconds. Blocks, so call it in a thread."""
    try:
        process = subprocess.run(
            [sys.executable, "-m", __name__],
            input=content,
            stdout=subprocess.PIPE,  # stderr is left alone, so the process's warnings reach the server log
            cwd=_BACKEND_DIR,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        logger.warning("Stopped reading an uploaded resume PDF after %.0f seconds.", timeout)
        raise ResumePdfError(
            "This PDF took too long to read. Try exporting it again or paste the resume text instead."
        ) from exc

    if process.returncode != 0:
        logger.warning("The process reading an uploaded resume PDF failed with code %d.", process.returncode)
        raise ResumePdfError(
            "This PDF could not be read. Try exporting it again or paste the resume text instead."
        )
    reply = json.loads(process.stdout)
    if "error" in reply:
        raise ResumePdfError(reply["error"])
    return ResumePdfText(**reply)


def _limit_memory() -> None:
    try:
        import resource
    except ImportError:  # Windows, used for development only
        return
    resource.setrlimit(resource.RLIMIT_AS, (_MAX_MEMORY_BYTES, _MAX_MEMORY_BYTES))


def _main() -> None:
    _limit_memory()
    try:
        reply = asdict(extract_resume_pdf_text(sys.stdin.buffer.read()))
    except ResumePdfError as exc:
        reply = {"error": str(exc)}
    sys.stdout.write(json.dumps(reply))


if __name__ == "__main__":
    _main()
