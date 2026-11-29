"""Configurable DM message template and direct PDF URL validator."""

from __future__ import annotations

from urllib.parse import urlparse

DEFAULT_DM_TEMPLATE = (
    "Hey {{username}}! Thanks for commenting on our post.\n\n"
    "Here's your free guide:\n\n"
    "{{guide_title}}\n\n"
    "{{direct_pdf_url}}\n\n"
    "You can open or download the PDF directly.\n\n"
    "Save it for future reference and follow @dataaimentor for more Data Engineering and AI learning resources!"
)


class InvalidPDFURLError(ValueError):
    """Raised when a PDF URL is missing, non-HTTPS, or points to a generic directory."""


def validate_direct_pdf_url(url: str | None) -> str:
    """Validate that url is a direct HTTPS link to a specific PDF file, never a collection directory."""
    if not url or not isinstance(url, str):
        raise InvalidPDFURLError("Associated PDF URL is missing.")
    clean = url.strip()
    parsed = urlparse(clean)
    if parsed.scheme != "https" or not parsed.netloc:
        raise InvalidPDFURLError(f"PDF URL must use https://, got: {clean!r}")

    path_lower = parsed.path.lower().rstrip("/")
    if not path_lower or path_lower.endswith("/guides") or not path_lower.endswith(".pdf"):
        raise InvalidPDFURLError(
            f"PDF URL must point directly to a specific .pdf file, never a generic directory: {clean!r}"
        )
    return clean


class DMTemplateRenderer:
    """Renders personalized Instagram Private Reply messages for a specific Reel PDF."""

    def __init__(self, template: str | None = None) -> None:
        self.template = template or DEFAULT_DM_TEMPLATE

    def render(
        self,
        guide_title: str,
        direct_pdf_url: str,
        username: str | None = None,
    ) -> str:
        """Render DM text with validated direct PDF URL."""
        validated_url = validate_direct_pdf_url(direct_pdf_url)
        display_user = f"@{username.lstrip('@')}" if username else "there"
        return (
            self.template
            .replace("{{username}}", display_user)
            .replace("{{guide_title}}", guide_title.strip())
            .replace("{{direct_pdf_url}}", validated_url)
        )
