"""Shared bounds for documents rendered from tenant-supplied data."""

PDF_MAX_CHARS = 25_000
PDF_MAX_LINES = 1_200


def enforce_export_limits(text: str) -> None:
    """Reject oversized input before any export format lays out the document."""
    if len(text) > PDF_MAX_CHARS:
        raise ValueError(f"Export exceeds the {PDF_MAX_CHARS}-character limit.")
    if len(text.splitlines()) > PDF_MAX_LINES:
        raise ValueError(f"Export exceeds the {PDF_MAX_LINES}-line limit.")


def enforce_pdf_limits(text: str) -> None:
    """Reject oversized input before ReportLab lays out the whole document."""
    if len(text) > PDF_MAX_CHARS:
        raise ValueError(f"PDF export exceeds the {PDF_MAX_CHARS}-character limit.")
    if len(text.splitlines()) > PDF_MAX_LINES:
        raise ValueError(f"PDF export exceeds the {PDF_MAX_LINES}-line limit.")
