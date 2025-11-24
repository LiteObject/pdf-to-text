"""Replace text in a PDF file."""

from __future__ import annotations

import argparse
import logging
import os
import re
from typing import Optional

import fitz  # type: ignore  # PyMuPDF

__version__ = "0.1.0"

logger = logging.getLogger(__name__)


class PdfTextError(RuntimeError):
    """Raised when PDF text operations fail."""


def replace_text_in_pdf(
    pdf_path: str,
    search_text: str,
    replacement_text: str,
    output_path: str,
    case_sensitive: bool = True,
    whole_word: bool = False,
    regex: bool = False,
    overwrite: bool = False,
    font_size: Optional[float] = None,
) -> int:
    """Replace text in a PDF file.

    Args:
        pdf_path: Path to the input PDF file.
        search_text: Text to search for (or regex pattern if regex=True).
        replacement_text: Text to replace with.
        output_path: Path to save the modified PDF.
        case_sensitive: If True, search is case-sensitive.
        whole_word: If True, match whole words only.
        regex: If True, treat search_text as a regex pattern.
        overwrite: If True, overwrite the output file if it exists.
        font_size: Font size to use for replacement text. If None, preserves original size.

    Returns:
        Number of replacements made.

    Raises:
        FileNotFoundError: If input PDF not found.
        ValueError: If output file exists and overwrite is False.
        PdfTextError: If text replacement fails.
    """
    if not os.path.isfile(pdf_path):
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    if os.path.exists(output_path) and not overwrite:
        raise ValueError(
            f"output file {output_path} already exists; use --overwrite to replace"
        )

    # Log if font size is specified
    if font_size is not None:
        logger.info("Using custom font size: %.1f", font_size)

    try:
        # Open the PDF
        doc = fitz.open(pdf_path)
        total_replacements = 0

        # Process each page
        for page_num, page in enumerate(doc, start=1):
            replacements_on_page = 0

            # Build search pattern
            if regex:
                pattern = re.compile(
                    search_text, flags=0 if case_sensitive else re.IGNORECASE
                )
            else:
                # Escape special regex characters if not using regex mode
                escaped_text = re.escape(search_text)
                if whole_word:
                    escaped_text = r"\b" + escaped_text + r"\b"
                pattern = re.compile(
                    escaped_text, flags=0 if case_sensitive else re.IGNORECASE
                )

            # Choose method based on whether custom font size is specified
            if font_size is not None:
                # Use direct text replacement for custom font sizes - more reliable than redaction
                logger.debug(
                    "Using direct replacement method for custom font size %.1f on page %d",
                    font_size,
                    page_num,
                )

                try:
                    # Get detailed text information including font data
                    text_dict = page.get_text("dict")
                    found_any = False

                    # Process each block and span to find and replace text
                    for block in text_dict["blocks"]:
                        if "lines" in block:
                            for line in block["lines"]:
                                for span in line["spans"]:
                                    # Skip spans that don't have text
                                    if "text" not in span:
                                        continue

                                    span_text = span["text"]

                                    # Check if this span contains our search text
                                    if pattern.search(span_text):
                                        found_any = True

                                        # Get original formatting
                                        original_fontsize = span.get("size", 11)
                                        color_rgb = span.get("color", 0)

                                        # Convert color from integer to RGB tuple
                                        if isinstance(color_rgb, int):
                                            r = ((color_rgb >> 16) & 0xFF) / 255.0
                                            g = ((color_rgb >> 8) & 0xFF) / 255.0
                                            b = (color_rgb & 0xFF) / 255.0
                                            color = (r, g, b)
                                        else:
                                            color = (0, 0, 0)  # Default to black

                                        # Get position
                                        bbox = span["bbox"]
                                        rect = fitz.Rect(bbox)

                                        logger.debug(
                                            "Found text '%s' at position (%.1f, %.1f), original size: %.1f, new size: %.1f",
                                            span_text[:50],
                                            rect.x0,
                                            rect.y0,
                                            original_fontsize,
                                            font_size,
                                        )

                                        # Perform the replacement
                                        new_span_text = pattern.sub(
                                            replacement_text, span_text
                                        )

                                        if span_text != new_span_text:
                                            # Use redaction to completely remove original text
                                            # This is more reliable than drawing a white rectangle
                                            page.add_redact_annot(rect)
                                            page.apply_redactions()

                                            logger.debug(
                                                "Redacted original text from rect (%.1f, %.1f, %.1f, %.1f)",
                                                rect.x0,
                                                rect.y0,
                                                rect.x1,
                                                rect.y1,
                                            )

                                            # Calculate adjusted rectangle based on new font size
                                            # Adjust height to accommodate larger/smaller font
                                            height_ratio = (
                                                font_size / original_fontsize
                                                if original_fontsize > 0
                                                else 1.0
                                            )
                                            new_height = rect.height * height_ratio

                                            # Create adjusted rect - maintain x position and top, adjust height
                                            adjusted_rect = fitz.Rect(
                                                rect.x0,
                                                rect.y0,
                                                rect.x1,
                                                rect.y0
                                                + max(
                                                    new_height, font_size * 1.2
                                                ),  # Ensure minimum height
                                            )

                                            logger.debug(
                                                "Original rect height: %.1f, adjusted height: %.1f",
                                                rect.height,
                                                adjusted_rect.height,
                                            )

                                            try:
                                                # Use insert_text instead of insert_textbox for better control
                                                # insert_text allows color specification and is more reliable

                                                # Calculate insertion point (bottom-left of text baseline)
                                                # For insert_text, we need the baseline position, not top-left
                                                insert_point = fitz.Point(
                                                    rect.x0,
                                                    rect.y0
                                                    + font_size,  # Baseline is font_size below top
                                                )

                                                logger.debug(
                                                    "Inserting text at point (%.1f, %.1f) with color %s",
                                                    insert_point.x,
                                                    insert_point.y,
                                                    color,
                                                )

                                                # Insert text with explicit color
                                                rc = page.insert_text(
                                                    insert_point,
                                                    new_span_text,
                                                    fontsize=font_size,
                                                    fontname="helv",
                                                    color=color,
                                                )

                                                if rc >= 0:
                                                    logger.debug(
                                                        "Successfully inserted text with font size %.1f and color %s",
                                                        font_size,
                                                        color,
                                                    )
                                                    replacements_on_page += 1
                                                else:
                                                    logger.warning(
                                                        "insert_text failed with return code %d",
                                                        rc,
                                                    )

                                            except (ValueError, RuntimeError) as e:
                                                logger.debug(
                                                    "Failed to insert text: %s, trying fallback with default color",
                                                    e,
                                                )
                                                try:
                                                    # Fallback: try with default black color
                                                    page.draw_rect(
                                                        rect,
                                                        color=(1, 1, 1),
                                                        fill=(1, 1, 1),
                                                    )
                                                    insert_point = fitz.Point(
                                                        rect.x0, rect.y0 + font_size
                                                    )
                                                    rc = page.insert_text(
                                                        insert_point,
                                                        new_span_text,
                                                        fontsize=font_size,
                                                        fontname="helv",
                                                        color=(0, 0, 0),  # Force black
                                                    )
                                                    if rc >= 0:
                                                        replacements_on_page += 1
                                                        logger.debug(
                                                            "Used fallback with black color"
                                                        )
                                                except Exception as fallback_e:
                                                    logger.warning(
                                                        "Failed to replace text even with fallback: %s",
                                                        fallback_e,
                                                    )

                    if not found_any:
                        logger.debug(
                            "No text matching '%s' found on page %d",
                            search_text,
                            page_num,
                        )

                except (ValueError, RuntimeError, IndexError, KeyError) as exc:
                    logger.debug(
                        "Direct replacement method failed on page %d: %s", page_num, exc
                    )
                    logger.debug("Attempting fallback to redaction method")

                    # Fallback: Try redaction method
                    try:
                        text_instances = page.search_for(search_text, quads=True)
                        if text_instances:
                            logger.debug(
                                "Found %d instances with redaction search",
                                len(text_instances),
                            )
                            for inst in text_instances:
                                page.add_redact_annot(
                                    inst,
                                    text=replacement_text,
                                    fontsize=font_size,
                                    fontname="helv",
                                )
                                replacements_on_page += 1
                            page.apply_redactions()
                            logger.debug("Applied redaction fallback")
                        else:
                            logger.debug(
                                "No instances found with redaction search either"
                            )
                    except Exception as redact_exc:
                        logger.debug("Redaction fallback also failed: %s", redact_exc)
            else:
                # Use enhanced method for preserving original formatting
                try:
                    # Get detailed text information including font data
                    text_dict = page.get_text("dict")

                    # Process each block and span to preserve formatting
                    for block in text_dict["blocks"]:
                        if "lines" in block:
                            for line in block["lines"]:
                                for span in line["spans"]:
                                    # Skip spans that don't have text
                                    if "text" not in span:
                                        continue

                                    span_text = span["text"]

                                    # Check if this span contains our search text
                                    if pattern.search(span_text):
                                        # Get detailed font and style information
                                        fontname = span.get("font", "helv")
                                        fontsize = span.get("size", 11)
                                        flags = span.get("flags", 0)
                                        color_rgb = span.get("color", 0)

                                        logger.debug(
                                            "Found text '%s' on page %d with original size %.1f",
                                            span_text[:50],
                                            page_num,
                                            fontsize,
                                        )

                                        # Convert color from integer to RGB tuple
                                        if isinstance(color_rgb, int):
                                            r = ((color_rgb >> 16) & 0xFF) / 255.0
                                            g = ((color_rgb >> 8) & 0xFF) / 255.0
                                            b = (color_rgb & 0xFF) / 255.0
                                            color = (r, g, b)
                                        else:
                                            color = (0, 0, 0)  # Default to black

                                        # Determine font style from flags
                                        # Bit 0: superscript, Bit 1: italic, Bit 2: serifed
                                        # Bit 3: monospaced, Bit 4: bold
                                        is_bold = bool(flags & 16)
                                        is_italic = bool(flags & 2)

                                        # Get position
                                        bbox = span["bbox"]
                                        rect = fitz.Rect(bbox)

                                        # Perform the replacement
                                        new_span_text = pattern.sub(
                                            replacement_text, span_text
                                        )

                                        if span_text != new_span_text:
                                            # Clear the original text area with white background
                                            page.draw_rect(
                                                rect, color=(1, 1, 1), fill=(1, 1, 1)
                                            )

                                            # Try to apply font style modifiers
                                            font_modifier = ""
                                            if is_bold and is_italic:
                                                font_modifier = "bi"  # bold-italic
                                            elif is_bold:
                                                font_modifier = "bo"  # bold
                                            elif is_italic:
                                                font_modifier = "it"  # italic

                                            # Construct font name with modifier
                                            if font_modifier and not fontname.endswith(
                                                ("-" + font_modifier)
                                            ):
                                                # Try common font variations
                                                if (
                                                    "helvetica" in fontname.lower()
                                                    or "helv" in fontname.lower()
                                                ):
                                                    fontname = f"helv{font_modifier}"
                                                elif "times" in fontname.lower():
                                                    fontname = f"ti{font_modifier}"
                                                elif "courier" in fontname.lower():
                                                    fontname = f"cour{font_modifier}"

                                            try:
                                                # Insert the modified text with original formatting
                                                page.insert_textbox(
                                                    rect,
                                                    new_span_text,
                                                    fontsize=fontsize,
                                                    fontname="Helvetica",
                                                    color=color,
                                                    align=fitz.TEXT_ALIGN_LEFT,
                                                )
                                                logger.debug(
                                                    "Inserted text with preserved formatting"
                                                )
                                            except (ValueError, RuntimeError):
                                                # Fallback to basic font if custom font fails
                                                logger.debug(
                                                    "Font not available, using default"
                                                )
                                                try:
                                                    page.insert_textbox(
                                                        rect,
                                                        new_span_text,
                                                        fontsize=fontsize,
                                                        fontname="helv",
                                                        color=color,
                                                        align=fitz.TEXT_ALIGN_LEFT,
                                                    )
                                                except (ValueError, RuntimeError):
                                                    # Last resort: use system default
                                                    logger.debug(
                                                        "Using system default font"
                                                    )
                                                    page.insert_textbox(
                                                        rect,
                                                        new_span_text,
                                                        fontsize=fontsize,
                                                        color=color,
                                                        align=fitz.TEXT_ALIGN_LEFT,
                                                    )

                                            # Count replacements
                                            replacements_on_page += len(
                                                pattern.findall(span_text)
                                            )

                except (ValueError, RuntimeError, IndexError, KeyError) as exc:
                    logger.debug(
                        "Enhanced formatting method failed on page %d: %s",
                        page_num,
                        exc,
                    )

                    # Fallback: Try redaction method
                    try:
                        text_instances = page.search_for(search_text, quads=True)

                        if text_instances and len(text_instances) <= 100:
                            for inst in text_instances:
                                page.add_redact_annot(inst, text=replacement_text)
                                replacements_on_page += 1
                            page.apply_redactions()
                            logger.debug("Used redaction fallback on page %d", page_num)
                    except Exception as redact_exc:
                        logger.debug("Redaction fallback also failed: %s", redact_exc)

            if replacements_on_page > 0:
                logger.info(
                    "Replaced %d instance(s) on page %d", replacements_on_page, page_num
                )
                total_replacements += replacements_on_page

        # Save the modified PDF
        doc.save(output_path)
        doc.close()

        logger.info(
            "Successfully replaced %d instance(s) of text in %s",
            total_replacements,
            output_path,
        )

        return total_replacements

    except Exception as exc:
        raise PdfTextError(f"Failed to replace text: {exc}") from exc


def _configure_logging(args: argparse.Namespace) -> None:
    """Initialize logging with the desired verbosity."""
    level = (
        logging.WARNING
        if args.quiet
        else getattr(logging, args.log_level.upper(), logging.INFO)
    )
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(message)s")


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point for replacing text in PDF files."""
    parser = argparse.ArgumentParser(
        description="Replace text in a PDF file.",
        epilog=(
            "Note: Text replacement in PDFs has limitations. "
            "It works best with PDFs that have selectable text. "
            "Scanned PDFs (images) will not work without OCR. "
            "Font, size, and style are preserved when possible."
        ),
    )
    parser.add_argument("pdf", help="Path to the PDF file")
    parser.add_argument("search", help="Text to search for")
    parser.add_argument("replace", help="Text to replace with")
    parser.add_argument(
        "-o",
        "--output",
        help="Path to the output PDF file (defaults to <input>_text_replaced.pdf)",
    )
    parser.add_argument(
        "-i",
        "--ignore-case",
        action="store_true",
        help="Case-insensitive search",
    )
    parser.add_argument(
        "-w",
        "--whole-word",
        action="store_true",
        help="Match whole words only",
    )
    parser.add_argument(
        "-r",
        "--regex",
        action="store_true",
        help="Treat search text as a regular expression",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite the output file if it exists",
    )
    parser.add_argument(
        "--size",
        type=float,
        help="Font size to use for replacement text (preserves original size if not specified)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress informational logging",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Logging level (DEBUG, INFO, WARNING, ERROR)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"replace-text {__version__}",
    )

    args = parser.parse_args(argv)
    _configure_logging(args)

    pdf_path = os.path.abspath(args.pdf)

    if args.output:
        output_path = os.path.abspath(args.output)
    else:
        base, ext = os.path.splitext(pdf_path)
        output_path = f"{base}_text_replaced{ext}"

    try:
        count = replace_text_in_pdf(
            pdf_path,
            args.search,
            args.replace,
            output_path,
            case_sensitive=not args.ignore_case,
            whole_word=args.whole_word,
            regex=args.regex,
            overwrite=args.overwrite,
            font_size=args.size,
        )

        if count == 0:
            logger.warning("No instances of '%s' found in the PDF", args.search)
            return 1

        logger.info("PDF text replacement complete: %s", output_path)
        return 0

    except (FileNotFoundError, ValueError, PdfTextError) as exc:
        logger.error("%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
