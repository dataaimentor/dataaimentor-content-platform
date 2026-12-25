"""Playwright HTML-to-PDF renderer for educational field guides."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright


class PDFRenderer:
    """Renders a GuideSpec into a multi-page A4 PDF using headless Chromium."""

    def __init__(self, template_path: Path) -> None:
        self.template_path = Path(template_path)

    def render_html(self, spec: dict[str, Any]) -> str:
        """Populate guide_template.html with escaped content from GuideSpec."""
        template = self.template_path.read_text(encoding="utf-8")

        toc_items = "".join(
            f"<li>{html.escape(sec['heading'])}</li>" for sec in spec.get("sections", [])
        )

        sections_html_parts: list[str] = []
        for sec in spec.get("sections", []):
            code_block = ""
            if sec.get("code"):
                code_block += f"<pre><code>{html.escape(sec['code'])}</code></pre>"
            if sec.get("expected_output"):
                code_block += (
                    f"<div class='expected-output'><strong>Expected Output:</strong> "
                    f"{html.escape(sec['expected_output'])}</div>"
                )
            callout = (
                f"<div class='callout'>{html.escape(sec['callout'])}</div>"
                if sec.get("callout")
                else ""
            )
            sections_html_parts.append(
                f"<section>"
                f"<h2>{html.escape(sec['heading'])}</h2>"
                f"<p>{html.escape(sec['body'])}</p>"
                f"{code_block}"
                f"{callout}"
                f"</section>"
            )

        exercises_html = "".join(
            f"<li><strong>{html.escape(ex['prompt'])}</strong><br/><em>Hint: {html.escape(ex['hint'])}</em></li>"
            for ex in spec.get("exercises", [])
        )
        summary_html = "".join(
            f"<li>{html.escape(item)}</li>" for item in spec.get("summary", [])
        )
        refs_html = "".join(
            f"<li>{html.escape(r['title'])}: <a href='{html.escape(r['url'])}'>{html.escape(r['url'])}</a></li>"
            for r in spec.get("references", [])
        )
        # Group Exercises + Summary + References into a single final page
        closing_html = (
            f"<section>"
            f"<h2>Practical Exercises</h2><ul>{exercises_html}</ul>"
            f"<h2>Revision Summary</h2><ul>{summary_html}</ul>"
            f"<h2>Official References</h2><ul>{refs_html}</ul>"
            f"</section>"
        )

        replacements = {
            "{{TITLE}}": html.escape(spec["title"]),
            "{{SUBTITLE}}": html.escape(spec["subtitle"]),
            "{{DIFFICULTY}}": html.escape(spec["difficulty"].title()),
            "{{LEARNING_OBJECTIVE}}": html.escape(spec["learning_objective"]),
            "{{TOC_ITEMS}}": toc_items,
            "{{SECTIONS_HTML}}": "\n".join(sections_html_parts) + "\n" + closing_html,
            "{{EXERCISES_HTML}}": "",
            "{{SUMMARY_HTML}}": "",
            "{{REFERENCES_HTML}}": "",
        }
        # Owner (25 Dec 2026): every book has our logo on the cover and the
        # last page, clickable links to our Instagram accounts and a follow line.
        import base64
        from content_platform.lead_magnet.premium_pdf import FOLLOW_ACCOUNTS, LOGO
        replacements["{{LOGO_SRC}}"] = ("data:image/png;base64," + base64.b64encode(LOGO.read_bytes()).decode()
                                        if LOGO.exists() else "")
        replacements["{{FOLLOW_LINKS}}"] = "".join(
            f"<p><a href='{html.escape(url)}'><strong>{html.escape(h)}</strong></a> · {html.escape(w)}</p>"
            for h, w, url in FOLLOW_ACCOUNTS)
        rendered = template
        for key, val in replacements.items():
            rendered = rendered.replace(key, val)
        return rendered

    def render(self, spec: dict[str, Any], output_pdf: Path) -> Path:
        """Render GuideSpec to output_pdf."""
        output_pdf.parent.mkdir(parents=True, exist_ok=True)
        html_content = self.render_html(spec)
        if "{{LOGO_SRC}}" in html_content or 'src=""' in html_content or "instagram.com" not in html_content:
            raise ValueError("guide PDF fails the brand rule: logo or Instagram links missing")
        html_file = output_pdf.with_suffix(".html")
        html_file.write_text(html_content, encoding="utf-8")

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.goto(html_file.resolve().as_uri(), wait_until="load")
            page.pdf(path=str(output_pdf), format="A4", print_background=True)
            browser.close()

        return output_pdf
