# PDF Text Replacement Tool

Replace text in PDF files with support for case-sensitive/insensitive search, whole word matching, and regular expressions.

## Features

- **Simple text replacement**: Find and replace text strings
- **Case-insensitive search**: Option to ignore case when searching
- **Whole word matching**: Replace only complete words
- **Regular expressions**: Use regex patterns for complex replacements
- **Batch processing**: Process multiple occurrences at once
- **Layout preservation**: Attempts to maintain original PDF layout

## Installation

```bash
pip install PyMuPDF>=1.23.0
```

## Usage

### Basic Usage

```bash
# Simple text replacement
python replace_text.py document.pdf "old text" "new text"

# Specify output file
python replace_text.py document.pdf "old text" "new text" -o output.pdf

# Case-insensitive replacement
python replace_text.py document.pdf "old text" "new text" -i

# Whole word only
python replace_text.py document.pdf "the" "THE" -w

# Using regular expressions
python replace_text.py document.pdf "\b\d{3}-\d{3}-\d{4}\b" "[PHONE REDACTED]" -r
```

### Command Line Options

- `pdf`: Path to the input PDF file
- `search`: Text to search for (or regex pattern)
- `replace`: Text to replace with
- `-o, --output`: Output file path (default: `<input>_text_replaced.pdf`)
- `-i, --ignore-case`: Case-insensitive search
- `-w, --whole-word`: Match whole words only
- `-r, --regex`: Treat search text as regex pattern
- `--overwrite`: Overwrite output file if it exists
- `--quiet`: Suppress informational messages
- `--log-level`: Set logging level (DEBUG, INFO, WARNING, ERROR)

## Examples

### Replace Email Addresses
```bash
python replace_text.py document.pdf "\b[\w.-]+@[\w.-]+\.\w+\b" "[EMAIL]" -r
```

### Replace Phone Numbers
```bash
python replace_text.py document.pdf "\b\d{3}-\d{3}-\d{4}\b" "[PHONE]" -r
```

### Replace Names (Case-Insensitive)
```bash
python replace_text.py document.pdf "john doe" "[NAME REDACTED]" -i
```

### Replace Whole Words Only
```bash
python replace_text.py document.pdf "the" "THE" -w
```

## Limitations

1. **Text-based PDFs only**: Works only with PDFs containing selectable text
2. **No OCR support**: Cannot replace text in scanned images
3. **Layout complexity**: Complex layouts may not be perfectly preserved
4. **Font limitations**: Replacement text uses standard fonts
5. **Form fields**: Does not modify text in form fields
6. **Encrypted PDFs**: Cannot process password-protected PDFs without the password

## How It Works

The tool uses two methods to replace text:

1. **Redaction Method**: Uses PDF redaction features to black out text and replace it
2. **Text Extraction Method**: Extracts text, performs replacement, and re-inserts it

The tool automatically tries both methods to maximize compatibility with different PDF types.

## Error Handling

The tool provides clear error messages for common issues:
- File not found
- Output file already exists (without --overwrite)
- No text found matching the search pattern
- PDF processing errors

## Python API

```python
from replace_text import replace_text_in_pdf

# Basic replacement
count = replace_text_in_pdf(
    "input.pdf",
    "old text",
    "new text",
    "output.pdf"
)

# With options
count = replace_text_in_pdf(
    "input.pdf",
    r"\d{3}-\d{3}-\d{4}",  # Phone pattern
    "[REDACTED]",
    "output.pdf",
    case_sensitive=False,
    whole_word=True,
    regex=True,
    overwrite=True
)

print(f"Replaced {count} instances")
```

## Testing

Run the test suite:
```bash
pytest tests/test_replace_text.py -v
```

## Requirements

- Python 3.8+
- PyMuPDF (fitz) >= 1.23.0

## Notes

- Always test on a copy of your PDF first
- Complex PDFs with multiple layers may not work perfectly
- The tool preserves images and non-text content
- Replacement text may not match the original font exactly</content>
<parameter name="filePath">c:\Users\Owner\source\repos\LiteObject\pdf-tools\REPLACE_TEXT.md