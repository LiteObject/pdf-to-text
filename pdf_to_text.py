"""Convert very large PDF documents into plain text without loading everything into memory."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
import time
from functools import lru_cache
from importlib import import_module
from itertools import cycle
from typing import Any, Callable, Iterator, Optional, Tuple, TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - only for static analysis
    from pdfminer.converter import TextConverter
    from pdfminer.layout import LAParams
    from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
    from pdfminer.pdfpage import PDFPage
    from pdfminer.pdfparser import PDFSyntaxError
    from pdfminer.pdfdocument import PDFTextExtractionNotAllowed

__version__ = "0.1.0"

logger = logging.getLogger(__name__)


class PdfMinerUnavailable(RuntimeError):
    """Raised when pdfminer.six cannot be imported."""


class Spinner:
    """Render a lightweight CLI spinner while work is in progress."""

    def __init__(
        self,
        message: str = "Processing",
        interval: float = 0.1,
        enabled: bool = True,
        stream=None,
    ) -> None:
        self._stream = stream or sys.stderr
        is_tty = bool(self._stream and getattr(self._stream, "isatty", lambda: False)())
        self._enabled = bool(enabled and is_tty)
        self._interval = interval
        self._status = message
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    def __enter__(self) -> "Spinner":
        """Start the spinner thread when entering the context manager."""
        if self._enabled:
            self._thread = threading.Thread(target=self._animate, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, exc_type, exc, exc_tb) -> None:
        """Ensure the spinner stops when leaving the context manager."""
        self.stop()

    def update(self, page_number: int) -> None:
        """Refresh the spinner status with the latest processed page."""
        if not self._enabled:
            return
        with self._lock:
            self._status = f"Processing page {page_number}"

    def stop(self) -> None:
        """Stop the spinner animation and clear the line."""
        if not self._enabled or self._stop_event.is_set():
            return
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join()
        self._clear_line()

    def _animate(self) -> None:
        """Continuously render the spinner frames until stopped."""
        frames = cycle("|/-\\")
        while not self._stop_event.wait(self._interval):
            with self._lock:
                status = self._status
            frame = next(frames)
            self._write(f"{status} {frame}")
        self._clear_line()

    def _write(self, text: str) -> None:
        """Write a carriage-returned line to the output stream."""
        if not self._enabled:
            return
        self._stream.write(f"\r{text}")
        self._stream.flush()

    def _clear_line(self) -> None:
        """Clear the spinner line from the terminal."""
        if not self._enabled:
            return
        self._stream.write("\r" + " " * (len(self._status) + 2) + "\r")
        self._stream.flush()


@lru_cache()
def _pdfminer_components() -> dict[str, Any]:
    """Dynamically import pdfminer modules to avoid hard dependency at import time."""
    try:
        converter_mod = import_module("pdfminer.converter")
        layout_mod = import_module("pdfminer.layout")
        interp_mod = import_module("pdfminer.pdfinterp")
        page_mod = import_module("pdfminer.pdfpage")
        parser_mod = import_module("pdfminer.pdfparser")
        document_mod = import_module("pdfminer.pdfdocument")
    except (
        ImportError
    ) as exc:  # pragma: no cover - executed only when dependency missing
        raise PdfMinerUnavailable(
            "pdfminer.six is required. Install it with 'pip install pdfminer.six'."
        ) from exc

    return {
        "TextConverter": converter_mod.TextConverter,
        "LAParams": layout_mod.LAParams,
        "PDFPageInterpreter": interp_mod.PDFPageInterpreter,
        "PDFResourceManager": interp_mod.PDFResourceManager,
        "PDFPage": page_mod.PDFPage,
        "PDFSyntaxError": parser_mod.PDFSyntaxError,
        "PDFTextExtractionNotAllowed": document_mod.PDFTextExtractionNotAllowed,
    }


def _handled_exceptions() -> Tuple[type[BaseException], ...]:
    """Return exceptions raised by pdfminer that should be surfaced gracefully."""
    components = _pdfminer_components()
    return (
        OSError,
        components["PDFSyntaxError"],
        components["PDFTextExtractionNotAllowed"],
    )


class PageRangeError(ValueError):
    """Raised when the page-range CLI argument is malformed."""


def _format_bytes(byte_count: int) -> str:
    """Return a human-friendly string representation of a byte count."""
    step = 1024.0
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    num = float(byte_count)
    for unit in units:
        if num < step or unit == units[-1]:
            if unit == "B":
                return f"{int(num)} {unit}"
            return f"{num:.1f} {unit}"
        num /= step
    return f"{num:.1f} {units[-1]}"


def parse_page_range(value: str) -> Tuple[Optional[int], Optional[int]]:
    """Parse user provided page range (1-indexed)."""
    if not value or value.strip() == "":
        raise PageRangeError("page range cannot be empty")

    parts = value.split("-")
    if len(parts) == 1:
        start = int(parts[0])
        end = start
    elif len(parts) == 2:
        start_str, end_str = parts
        start = int(start_str) if start_str.strip() else 1
        end = int(end_str) if end_str.strip() else None
    else:
        raise PageRangeError("invalid page range format")

    if start <= 0:
        raise PageRangeError("page numbers are 1-based")
    if end is not None and end < start:
        raise PageRangeError("end page cannot be before start page")

    return start, end


def _build_laparams(args: argparse.Namespace) -> Any:
    """Construct `LAParams` from the provided CLI arguments."""
    components = _pdfminer_components()
    params: dict[str, Any] = {}
    if args.char_margin is not None:
        params["char_margin"] = args.char_margin
    if args.line_margin is not None:
        params["line_margin"] = args.line_margin
    if args.word_margin is not None:
        params["word_margin"] = args.word_margin
    if args.boxes_flow is not None:
        params["boxes_flow"] = args.boxes_flow
    if args.detect_vertical:
        params["detect_vertical"] = args.detect_vertical
    laparams_cls = components["LAParams"]
    return laparams_cls(**params) if params else laparams_cls()


def iterate_pages(
    fp, start_page: Optional[int], end_page: Optional[int], password: Optional[str]
) -> Iterator[Tuple[int, Any]]:
    """Yield page numbers and page objects while respecting user limits."""
    components = _pdfminer_components()
    page_cls = components["PDFPage"]
    page_generator = page_cls.get_pages(
        fp, password=password or "", caching=True, check_extractable=True
    )

    for idx, page in enumerate(page_generator, start=1):
        if start_page is not None and idx < start_page:
            continue
        if end_page is not None and idx > end_page:
            break
        yield idx, page


# pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
def convert_pdf_to_text(
    input_path: str,
    output_path: str,
    start_page: Optional[int] = None,
    end_page: Optional[int] = None,
    password: Optional[str] = None,
    laparams: Optional[Any] = None,
    append: bool = False,
    encoding: str = "utf-8",
    progress_callback: Optional[Callable[[int], None]] = None,
) -> int:
    """Convert PDF pages into a text file in streaming fashion."""
    components = _pdfminer_components()
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"input PDF not found: {input_path}")

    if laparams is None:
        laparams = components["LAParams"]()

    mode = "ab" if append else "wb"
    processed = 0

    with open(input_path, "rb") as pdf_fp, open(output_path, mode) as output_fp:
        resource_manager = components["PDFResourceManager"]()
        text_converter = components["TextConverter"]
        interpreter_cls = components["PDFPageInterpreter"]
        device = text_converter(
            resource_manager, output_fp, codec=encoding, laparams=laparams
        )
        interpreter = interpreter_cls(resource_manager, device)

        try:
            for page_number, page in iterate_pages(
                pdf_fp, start_page, end_page, password
            ):
                interpreter.process_page(page)
                processed = page_number
                logger.debug("processed page %d", page_number)
                if progress_callback is not None:
                    progress_callback(page_number)
        finally:
            device.close()

    return processed


def _configure_logging(args: argparse.Namespace) -> None:
    """Initialize logging with the desired verbosity."""
    level = (
        logging.WARNING
        if args.quiet
        else getattr(logging, args.log_level.upper(), logging.INFO)
    )
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(message)s")


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point for converting PDFs into text files."""
    parser = argparse.ArgumentParser(
        description="Convert large PDF files to text incrementally (minimal memory usage).",
    )
    parser.add_argument("input", help="Path to the PDF to convert")
    parser.add_argument(
        "-o",
        "--output",
        help="Path to the output text file (defaults to <input>.txt)",
    )
    parser.add_argument(
        "--page-range",
        help="1-indexed range (e.g. 5-10 or 20-) to limit extraction",
    )
    parser.add_argument("--password", help="Password for encrypted PDFs", default=None)
    parser.add_argument(
        "--encoding",
        default="utf-8",
        help="Character encoding for the generated text",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite the output file (requires --output when not the default path)",
    )
    parser.add_argument(
        "--append",
        action="store_true",
        help="Append to the output file instead of replacing it",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress informational logging",
    )
    parser.add_argument(
        "--no-spinner",
        action="store_true",
        help="Disable the CLI spinner animation while processing",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Logging level passed to pdfminer (DEBUG, INFO, WARNING, ERROR)",
    )
    parser.add_argument(
        "--char-margin",
        type=float,
        default=None,
        help="Character grouping margin passed to LAParams",
    )
    parser.add_argument(
        "--line-margin",
        type=float,
        default=None,
        help="Line grouping margin passed to LAParams",
    )
    parser.add_argument(
        "--word-margin",
        type=float,
        default=None,
        help="Word grouping margin passed to LAParams",
    )
    parser.add_argument(
        "--boxes-flow",
        type=float,
        default=None,
        help="Determines how much a horizontal or vertical ordering is preferred (LAParams)",
    )
    parser.add_argument(
        "--detect-vertical",
        action="store_true",
        help="Enable heuristic detection for vertical text",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"pdf-to-text {__version__}",
    )

    args = parser.parse_args(argv)
    _configure_logging(args)

    start_page = None
    end_page = None
    if args.page_range:
        start_page, end_page = parse_page_range(args.page_range)

    input_path = os.path.abspath(args.input)
    output_path = (
        os.path.abspath(args.output)
        if args.output
        else os.path.splitext(input_path)[0] + ".txt"
    )

    if os.path.exists(output_path) and not args.append and not args.overwrite:
        parser.error(
            (
                f"output file {output_path} already exists; "
                "pass --overwrite to replace it or --append to extend"
            )
        )

    if args.append and args.overwrite:
        parser.error("cannot use --append and --overwrite at the same time")

    laparams = _build_laparams(args)
    handled_exceptions = _handled_exceptions()
    start_time = time.perf_counter()

    spinner_enabled = not args.no_spinner and not args.quiet
    with Spinner(enabled=spinner_enabled) as spinner:
        try:
            pages = convert_pdf_to_text(
                input_path,
                output_path,
                start_page,
                end_page,
                password=args.password,
                laparams=laparams,
                append=args.append,
                encoding=args.encoding,
                progress_callback=spinner.update,
            )
        except handled_exceptions:
            logger.exception("failed to convert PDF")
            return 1

    duration = time.perf_counter() - start_time
    source_size = os.path.getsize(input_path)
    output_size = os.path.getsize(output_path)
    logger.info("wrote %s (extracted %d page(s))", output_path, pages)
    logger.info(
        "Conversion summary:\n"
        "  Source: %s (%s)\n"
        "  Output: %s (%s)\n"
        "  Duration: %.2f seconds",
        input_path,
        _format_bytes(source_size),
        output_path,
        _format_bytes(output_size),
        duration,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
