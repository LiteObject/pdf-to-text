"""Unit tests for the page-range parsing helpers."""

import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pdf_to_text import PageRangeError, parse_page_range


def test_parse_whole_range():
    """Single range with explicit start/end returns tuple of ints."""
    assert parse_page_range("1-5") == (1, 5)


def test_parse_open_end_range():
    """Open-ended ranges yield None for the end value."""
    assert parse_page_range("10-") == (10, None)


def test_parse_single_page():
    """A single page input produces the same start/end page number."""
    assert parse_page_range("3") == (3, 3)


def test_parse_invalid_empty():
    """Empty strings trigger a validation error."""
    with pytest.raises(PageRangeError):
        parse_page_range("")


def test_parse_negative_page():
    """Zero or negative page numbers are invalid."""
    with pytest.raises(PageRangeError):
        parse_page_range("0-3")


def test_parse_backward_range():
    """End values before the start should raise PageRangeError."""
    with pytest.raises(PageRangeError):
        parse_page_range("5-2")
