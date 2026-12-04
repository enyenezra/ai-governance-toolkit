"""Shared bounds for ReportLab documents built from tenant data."""

PDF_MAX_CHARS = 25_000
PDF_MAX_LINES = 1_200


def enforce_pdf_limits(text: str) -> None:
    """Reject oversized input before ReportLab lays out the whole document."""
    if len(text) > PDF_MAX_CHARS:
        raise ValueError(f"PDF export exceeds the {PDF_MAX_CHARS}-character limit.")
    if len(text.splitlines()) > PDF_MAX_LINES:
        raise ValueError(f"PDF export exceeds the {PDF_MAX_LINES}-line limit.")
