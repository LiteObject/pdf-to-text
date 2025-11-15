"""Convert very large PDF documents into plain text without loading everything into memory."""

from __future__ import annotations

import argparse
import logging
import os
from functools import lru_cache
from importlib import import_module
from typing import Any, Iterator, Optional, Tuple, TYPE_CHECKING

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
        )
    except handled_exceptions:
        logger.exception("failed to convert PDF")
        return 1

    logger.info("wrote %s (extracted %d page(s))", output_path, pages)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
