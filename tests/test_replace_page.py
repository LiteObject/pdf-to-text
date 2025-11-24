"""Tests for the replace_page module."""

import os
import tempfile

import pytest
from PIL import Image

from replace_page import replace_page, PdfPageError


@pytest.fixture
def sample_pdf():  # pylint: disable=redefined-outer-name
    """Create a simple two-page PDF for testing."""
    from PyPDF2 import PdfWriter

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        pdf_path = f.name

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_blank_page(width=612, height=792)

    with open(pdf_path, "wb") as f:
        writer.write(f)

    yield pdf_path

    if os.path.exists(pdf_path):
        os.unlink(pdf_path)


@pytest.fixture
def sample_single_page_pdf():  # pylint: disable=redefined-outer-name
    """Create a simple single-page PDF for testing PDF replacement."""
    from PyPDF2 import PdfWriter

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        pdf_path = f.name

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)  # Standard letter size

    with open(pdf_path, "wb") as f:
        writer.write(f)

    yield pdf_path

    if os.path.exists(pdf_path):
        os.unlink(pdf_path)


@pytest.fixture
def sample_image():  # pylint: disable=redefined-outer-name
    """Create a simple test image."""
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        image_path = f.name

    img = Image.new("RGB", (400, 300), color="red")
    img.save(image_path)

    yield image_path

    if os.path.exists(image_path):
        os.unlink(image_path)


def test_replace_page_success(
    sample_pdf, sample_image
):  # pylint: disable=redefined-outer-name
    """Test successfully replacing a page with an image."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        output_path = f.name

    try:
        replace_page(sample_pdf, sample_image, 1, output_path, overwrite=True)
        assert os.path.exists(output_path)
        assert os.path.getsize(output_path) > 0
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_replace_page_missing_pdf(sample_image):  # pylint: disable=redefined-outer-name
    """Test error handling when PDF file doesn't exist."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        output_path = f.name

    try:
        with pytest.raises(FileNotFoundError):
            replace_page("nonexistent.pdf", sample_image, 1, output_path)
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_replace_page_missing_image(sample_pdf):  # pylint: disable=redefined-outer-name
    """Test error handling when image file doesn't exist."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        output_path = f.name

    try:
        with pytest.raises(FileNotFoundError):
            replace_page(sample_pdf, "nonexistent.png", 1, output_path)
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_replace_page_invalid_page_number(
    sample_pdf, sample_image
):  # pylint: disable=redefined-outer-name
    """Test error when page number is invalid."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        output_path = f.name

    try:
        with pytest.raises(PdfPageError):
            replace_page(sample_pdf, sample_image, 999, output_path, overwrite=True)
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_replace_page_output_exists_no_overwrite(
    sample_pdf, sample_image
):  # pylint: disable=redefined-outer-name
    """Test error when output file exists and overwrite is False."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        output_path = f.name

    try:
        with pytest.raises(ValueError):
            replace_page(sample_pdf, sample_image, 1, output_path, overwrite=False)
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_replace_page_second_page(
    sample_pdf, sample_image
):  # pylint: disable=redefined-outer-name
    """Test replacing the second page."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        output_path = f.name

    try:
        replace_page(sample_pdf, sample_image, 2, output_path, overwrite=True)
        assert os.path.exists(output_path)
        assert os.path.getsize(output_path) > 0
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_replace_page_with_pdf(
    sample_pdf, sample_single_page_pdf
):  # pylint: disable=redefined-outer-name
    """Test successfully replacing a page with another PDF page."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        output_path = f.name

    try:
        replace_page(sample_pdf, sample_single_page_pdf, 1, output_path, overwrite=True)
        assert os.path.exists(output_path)
        assert os.path.getsize(output_path) > 0
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_replace_page_invalid_file_type(
    sample_pdf,
):  # pylint: disable=redefined-outer-name
    """Test error when replacement file has invalid extension."""
    # Create a dummy file with invalid extension
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
        invalid_file = f.name
        f.write(b"dummy content")

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        output_path = f.name

    try:
        with pytest.raises(ValueError, match="replacement file must be an image"):
            replace_page(sample_pdf, invalid_file, 1, output_path, overwrite=True)
    finally:
        if os.path.exists(invalid_file):
            os.unlink(invalid_file)
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_replace_page_pdf_multiple_pages(
    sample_pdf,
):  # pylint: disable=redefined-outer-name
    """Test error when replacement PDF has multiple pages."""
    # Create a multi-page PDF
    from PyPDF2 import PdfWriter

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        multi_page_pdf = f.name

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_blank_page(width=612, height=792)

    with open(multi_page_pdf, "wb") as f:
        writer.write(f)

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        output_path = f.name

    try:
        with pytest.raises(
            ValueError, match="replacement PDF must contain exactly 1 page"
        ):
            replace_page(sample_pdf, multi_page_pdf, 1, output_path, overwrite=True)
    finally:
        if os.path.exists(multi_page_pdf):
            os.unlink(multi_page_pdf)
        if os.path.exists(output_path):
            os.unlink(output_path)
