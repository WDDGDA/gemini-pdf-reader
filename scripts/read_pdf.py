#!/usr/bin/env python3
"""Read PDF files using Google Gemini multimodal API.

Supports text extraction, image/chart analysis, and Q&A over PDF content.
Uses Gemini's native multimodal capabilities to handle both text and visual elements.
"""

import argparse
import json
import os
import sys
import base64
import mimetypes
from urllib import request as urllib_request
from urllib.error import HTTPError

API_KEY = os.environ.get("GEMINI_API_KEY", "")
DEFAULT_MODEL = "gemini-3-flash-preview"
API_BASE = "https://generativelanguage.googleapis.com/v1beta"


def upload_file(file_path: str) -> dict:
    """Upload a file to the Gemini Files API."""
    mime_type = mimetypes.guess_type(file_path)[0] or "application/pdf"
    file_size = os.path.getsize(file_path)
    display_name = os.path.basename(file_path)

    # Step 1: Initiate resumable upload
    metadata = json.dumps({
        "file": {"displayName": display_name}
    }).encode("utf-8")

    init_url = (
        f"{API_BASE}/upload/v1beta/files"
        f"?key={API_KEY}"
    )
    init_headers = {
        "X-Goog-Upload-Protocol": "resumable",
        "X-Goog-Upload-Command": "start",
        "X-Goog-Upload-Header-Content-Length": str(file_size),
        "X-Goog-Upload-Header-Content-Type": mime_type,
        "Content-Type": "application/json",
    }
    req = urllib_request.Request(init_url, data=metadata, headers=init_headers, method="POST")
    resp = urllib_request.urlopen(req)
    upload_url = resp.headers.get("X-Goog-Upload-URL")

    if not upload_url:
        raise RuntimeError("Failed to get upload URL from Gemini API")

    # Step 2: Upload the actual file bytes
    with open(file_path, "rb") as f:
        file_bytes = f.read()

    upload_headers = {
        "Content-Length": str(file_size),
        "X-Goog-Upload-Offset": "0",
        "X-Goog-Upload-Command": "upload, finalize",
    }
    req2 = urllib_request.Request(upload_url, data=file_bytes, headers=upload_headers, method="POST")
    resp2 = urllib_request.urlopen(req2)
    result = json.loads(resp2.read().decode("utf-8"))
    return result.get("file", result)


def wait_for_file_active(file_name: str, max_retries: int = 30):
    """Poll the file status until it becomes ACTIVE."""
    import time
    for _ in range(max_retries):
        url = f"{API_BASE}/{file_name}?key={API_KEY}"
        req = urllib_request.Request(url, method="GET")
        resp = urllib_request.urlopen(req)
        info = json.loads(resp.read().decode("utf-8"))
        state = info.get("state", "")
        if state == "ACTIVE":
            return info
        if state == "FAILED":
            raise RuntimeError(f"File processing failed: {info}")
        time.sleep(2)
    raise TimeoutError("File did not become ACTIVE in time")


def _add_thinking_config(body: dict, model: str, thinking_budget: int):
    """Add appropriate thinking config based on model version."""
    if thinking_budget == 0:
        return
    # Gemini 3+ models use thinkingLevel, 2.5 models use thinkingBudget
    if "gemini-3" in model:
        level = "high" if thinking_budget == -1 else "medium"
        body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": level}
    elif "gemini-2.5" in model:
        body["generationConfig"]["thinkingConfig"] = {"thinkingBudget": thinking_budget}
    # gemini-2.0 and others: skip thinking (not supported)


def generate_content(
    file_uri: str,
    file_mime_type: str,
    prompt: str,
    model: str = DEFAULT_MODEL,
    thinking_budget: int = -1,
    pages: str = None,
) -> str:
    """Call Gemini generateContent with the uploaded file and a prompt."""
    url = f"{API_BASE}/models/{model}:generateContent?key={API_KEY}"

    parts = [
        {
            "fileData": {
                "mimeType": file_mime_type,
                "fileUri": file_uri,
            }
        },
        {"text": prompt},
    ]

    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {},
    }

    # Add thinking config based on model version
    _add_thinking_config(body, model, thinking_budget)

    data = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    req = urllib_request.Request(url, data=data, headers=headers, method="POST")

    try:
        resp = urllib_request.urlopen(req, timeout=300)
    except HTTPError as e:
        error_body = e.read().decode("utf-8")
        # If thinking config causes error, retry without it
        if "thinkingConfig" in error_body or "thinking" in error_body.lower():
            body["generationConfig"].pop("thinkingConfig", None)
            data = json.dumps(body).encode("utf-8")
            req = urllib_request.Request(url, data=data, headers=headers, method="POST")
            resp = urllib_request.urlopen(req, timeout=300)
        else:
            print(f"API Error: {error_body}", file=sys.stderr)
            raise

    result = json.loads(resp.read().decode("utf-8"))

    # Extract text from response
    candidates = result.get("candidates", [])
    if not candidates:
        error_info = result.get("error", {})
        if error_info:
            raise RuntimeError(f"API error: {error_info.get('message', json.dumps(error_info))}")
        return "No response generated."

    parts = candidates[0].get("content", {}).get("parts", [])
    text_parts = [p["text"] for p in parts if "text" in p]
    return "\n".join(text_parts)


def inline_pdf_content(file_path: str, prompt: str, model: str, thinking_budget: int) -> str:
    """Use inline data (base64) for smaller PDFs instead of file upload."""
    with open(file_path, "rb") as f:
        file_bytes = f.read()

    encoded = base64.b64encode(file_bytes).decode("utf-8")
    mime_type = "application/pdf"

    url = f"{API_BASE}/models/{model}:generateContent?key={API_KEY}"

    parts = [
        {
            "inlineData": {
                "mimeType": mime_type,
                "data": encoded,
            }
        },
        {"text": prompt},
    ]

    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {},
    }

    _add_thinking_config(body, model, thinking_budget)

    data = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    req = urllib_request.Request(url, data=data, headers=headers, method="POST")

    try:
        resp = urllib_request.urlopen(req, timeout=300)
    except HTTPError as e:
        error_body = e.read().decode("utf-8")
        if "thinkingConfig" in error_body or "thinking" in error_body.lower():
            body["generationConfig"].pop("thinkingConfig", None)
            data = json.dumps(body).encode("utf-8")
            req = urllib_request.Request(url, data=data, headers=headers, method="POST")
            resp = urllib_request.urlopen(req, timeout=300)
        else:
            print(f"API Error: {error_body}", file=sys.stderr)
            raise

    result = json.loads(resp.read().decode("utf-8"))

    candidates = result.get("candidates", [])
    if not candidates:
        error_info = result.get("error", {})
        if error_info:
            raise RuntimeError(f"API error: {error_info.get('message', json.dumps(error_info))}")
        return "No response generated."

    parts = candidates[0].get("content", {}).get("parts", [])
    text_parts = [p["text"] for p in parts if "text" in p]
    return "\n".join(text_parts)


def main():
    parser = argparse.ArgumentParser(
        description="Read and analyze PDF files using Google Gemini multimodal API"
    )
    parser.add_argument("pdf_path", help="Path to the PDF file")
    parser.add_argument(
        "-p", "--prompt",
        default="Read this PDF document thoroughly. Extract and describe ALL content including text, tables, charts, images, diagrams, and any visual elements. Preserve the document structure (headings, sections, lists). For any images or charts, provide a detailed description of what they show.",
        help="Prompt/question to ask about the PDF"
    )
    parser.add_argument(
        "-m", "--model",
        default=DEFAULT_MODEL,
        help=f"Gemini model to use (default: {DEFAULT_MODEL})"
    )
    parser.add_argument(
        "--thinking-budget",
        type=int,
        default=-1,
        help="Thinking budget (-1=dynamic/high, 0=off, or positive integer)"
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="Gemini API key (default: reads from GEMINI_API_KEY env var)"
    )
    parser.add_argument(
        "--inline",
        action="store_true",
        help="Use inline base64 encoding instead of file upload (for smaller PDFs < 20MB)"
    )

    args = parser.parse_args()

    global API_KEY
    if args.api_key:
        API_KEY = args.api_key
    if not API_KEY:
        print("Error: No API key. Set GEMINI_API_KEY env var or use --api-key.", file=sys.stderr)
        sys.exit(1)

    if not os.path.isfile(args.pdf_path):
        print(f"Error: File not found: {args.pdf_path}", file=sys.stderr)
        sys.exit(1)

    file_size = os.path.getsize(args.pdf_path)
    use_inline = args.inline or file_size < 10 * 1024 * 1024  # Auto-inline for < 10MB

    try:
        if use_inline:
            result = inline_pdf_content(args.pdf_path, args.prompt, args.model, args.thinking_budget)
        else:
            # Upload file via Files API for larger PDFs
            print("Uploading PDF to Gemini...", file=sys.stderr)
            file_info = upload_file(args.pdf_path)
            file_uri = file_info.get("uri", "")
            file_name = file_info.get("name", "")
            file_mime = file_info.get("mimeType", "application/pdf")

            if not file_uri:
                raise RuntimeError(f"Upload failed, no URI returned: {json.dumps(file_info)}")

            # Wait for file to be processed
            print("Waiting for file processing...", file=sys.stderr)
            wait_for_file_active(file_name)

            result = generate_content(
                file_uri=file_uri,
                file_mime_type=file_mime,
                prompt=args.prompt,
                model=args.model,
                thinking_budget=args.thinking_budget,
            )

        print(result)

    except HTTPError as e:
        error_body = e.read().decode("utf-8") if hasattr(e, "read") else str(e)
        print(f"HTTP Error {e.code}: {error_body}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
