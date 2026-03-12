---
name: gemini-pdf-reader
description: Read and analyze PDF files using Google Gemini multimodal API. Extracts text, images, charts, tables, and diagrams from PDFs that cannot be read natively in CLI environments. Use this skill when (1) a user provides a PDF file and you need to understand its visual content (images, charts, diagrams), (2) you need to extract structured information from a PDF with complex layouts, (3) the PDF contains scanned pages or image-based content that text extraction tools cannot handle, (4) you need to answer questions about specific visual elements in a PDF document.
---

# Gemini PDF Reader

Read PDF documents using Google Gemini's multimodal API. Handles text, images, charts, tables, and diagrams -- solving the limitation of CLI tools that cannot process visual content in PDFs.

## Quick Start

```bash
# Full document extraction (text + images + charts)
python3 ~/.claude/skills/gemini-pdf-reader/scripts/read_pdf.py /path/to/document.pdf

# Ask a specific question about the PDF
python3 ~/.claude/skills/gemini-pdf-reader/scripts/read_pdf.py /path/to/document.pdf -p "What does the chart on page 3 show?"

# Use a different model
python3 ~/.claude/skills/gemini-pdf-reader/scripts/read_pdf.py /path/to/document.pdf -m gemini-3-flash-preview
```

## Script Usage

**Script**: `scripts/read_pdf.py`

**Arguments**:
- `pdf_path` (required): Path to the PDF file
- `-p, --prompt`: Question or instruction (default: full content extraction with image descriptions)
- `-m, --model`: Gemini model ID (default: `gemini-3-flash-preview`)
- `--thinking-budget`: Thinking budget, `-1` for dynamic/high (default), `0` for off
- `--api-key`: Gemini API key (alternative to env var)
- `--inline`: Force inline base64 mode (auto-enabled for files < 10MB)

**No dependencies required** -- uses only Python standard library with direct REST API calls.

## Common Prompts

| Task | Prompt |
|------|--------|
| Full extraction | (default, no -p needed) |
| Summarize | `-p "Summarize this document in 3-5 key points"` |
| Describe charts | `-p "Describe all charts and graphs in detail, including axis labels and data trends"` |
| Extract tables | `-p "Extract all tables as markdown format"` |
| Read scanned text | `-p "OCR this scanned document, preserve formatting"` |
| Specific question | `-p "What is the total revenue shown in the financial summary?"` |

## Workflow

1. When a user provides a PDF, determine if visual content analysis is needed
2. Run `read_pdf.py` with the PDF path and an appropriate prompt
3. Use the output to answer the user's question or continue processing
4. For follow-up questions about the same PDF, run the script again with a new prompt

## Configuration

- **API Key**: Set `GEMINI_API_KEY` env var or pass `--api-key`
- **Default model**: `gemini-3-flash-preview` (fast, multimodal, 1M token context)
- **Thinking**: Dynamic by default (high budget), disable with `--thinking-budget 0`
- **File handling**: Auto-selects inline mode for PDFs < 10MB, uses Files API upload for larger documents

## Resources

### scripts/
- `read_pdf.py`: Main script for PDF reading via Gemini API. Zero external dependencies.
