"""Dependency-free PDF writer for the Insights report.

The browser draws the colourful charts and sends them as JPEGs; this module lays them out on A4
pages together with the AI findings and key numbers. It writes plain PDF 1.4 using the built-in
Helvetica fonts, so text outside Latin-1 (e.g. Chinese) is replaced with ``?`` in the text parts of
the report; the charts themselves, drawn by the browser, keep every language.
"""

from __future__ import annotations

import base64
import re
import struct
from datetime import datetime
from typing import Any

PAGE_W, PAGE_H = 595.0, 842.0
MARGIN = 40.0
CONTENT_W = PAGE_W - 2 * MARGIN
MAX_IMAGES = 24
MAX_IMAGE_BYTES = 3_000_000

# Helvetica advance widths (1/1000 em) for ASCII 32..126.
_WIDTHS = [
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
]

ACCENT = (0.20, 0.35, 0.95)
INK = (0.12, 0.16, 0.23)
MUTED = (0.40, 0.45, 0.53)


def _latin1(text: Any) -> str:
    text = str(text or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = text.replace("→", " to ").replace("★", "*").replace("…", "...").replace("–", "-").replace("—", "-").replace("•", "-")
    return "".join(ch if ch == "\n" or 32 <= ord(ch) < 127 or 160 <= ord(ch) < 256 else "?" for ch in text)


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_width(text: str, size: float, bold: bool = False) -> float:
    total = sum(_WIDTHS[ord(ch) - 32] if 32 <= ord(ch) < 127 else 556 for ch in text)
    return total * size / 1000.0 * (1.07 if bold else 1.0)


def wrap(text: str, size: float, width: float, bold: bool = False) -> list[str]:
    lines: list[str] = []
    for paragraph in _latin1(text).split("\n"):
        current = ""
        for word in paragraph.split(" "):
            candidate = f"{current} {word}".strip()
            if text_width(candidate, size, bold) <= width or not current:
                current = candidate
                # A single over-long word: hard-split it.
                while text_width(current, size, bold) > width and len(current) > 1:
                    cut = len(current)
                    while cut > 1 and text_width(current[:cut], size, bold) > width:
                        cut -= 1
                    lines.append(current[:cut])
                    current = current[cut:]
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def jpeg_size(data: bytes) -> tuple[int, int]:
    """(width, height) from a JPEG's SOF marker; raises ValueError if it is not a baseline/progressive JPEG."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            height, width = struct.unpack(">HH", data[i + 5 : i + 9])
            return width, height
        if marker == 0xFF or 0xD0 <= marker <= 0xD9 or marker == 0x01:
            i += 2 if marker != 0xFF else 1
            continue
        i += 2 + struct.unpack(">H", data[i + 2 : i + 4])[0]
    raise ValueError("no JPEG size found")


def decode_data_url(value: str) -> bytes:
    match = re.match(r"^data:image/jpe?g;base64,(.+)$", value or "", re.DOTALL)
    if not match:
        raise ValueError("charts must be JPEG data URLs")
    data = base64.b64decode(match.group(1), validate=False)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("a chart image is too large")
    return data


class _Pdf:
    def __init__(self, title: str) -> None:
        self.title = title
        self.pages: list[list[str]] = []
        self.images: list[tuple[bytes, int, int]] = []
        self.y = 0.0
        self._new_page()

    # —— page management ——
    def _new_page(self) -> None:
        self.pages.append([])
        self.y = PAGE_H - MARGIN

    def _ops(self, op: str) -> None:
        self.pages[-1].append(op)

    def ensure(self, height: float) -> None:
        if self.y - height < MARGIN + 18:
            self._new_page()

    # —— drawing ——
    def rect(self, x: float, y: float, w: float, h: float, color: tuple[float, float, float]) -> None:
        self._ops("%.3f %.3f %.3f rg %.1f %.1f %.1f %.1f re f" % (*color, x, y, w, h))

    def text(self, x: float, y: float, value: str, size: float, bold: bool = False, color=INK) -> None:
        font = "F2" if bold else "F1"
        self._ops("BT /%s %.1f Tf %.3f %.3f %.3f rg %.1f %.1f Td (%s) Tj ET" % (font, size, *color, x, y, _escape(value)))

    def heading(self, value: str, size: float = 15, color=ACCENT) -> None:
        self.ensure(size * 3)
        self.y -= size * 1.3
        self.rect(MARGIN, self.y - 3, 4, size + 3, color)
        self.text(MARGIN + 11, self.y, _latin1(value), size, bold=True)
        self.y -= size * 1.1

    def paragraph(self, value: str, size: float = 10, bold: bool = False, color=INK, indent: float = 0, bullet: bool = False) -> None:
        leading = size * 1.38
        width = CONTENT_W - indent - (12 if bullet else 0)
        lines = wrap(value, size, width, bold)
        for number, line in enumerate(lines):
            self.ensure(leading)
            self.y -= leading
            if bullet and number == 0:
                self.rect(MARGIN + indent + 2, self.y + size * 0.3, 3.2, 3.2, ACCENT)
            self.text(MARGIN + indent + (12 if bullet else 0), self.y, line, size, bold, color)
        self.y -= size * 0.35

    def facts(self, rows: list[tuple[str, str]]) -> None:
        if not rows:
            return
        col = CONTENT_W / 3
        per_row = 3
        for start in range(0, len(rows), per_row):
            self.ensure(40)
            top = self.y
            for offset, (label, value) in enumerate(rows[start : start + per_row]):
                x = MARGIN + offset * col
                self.rect(x, top - 34, col - 8, 34, (0.94, 0.96, 1.0))
                self.text(x + 8, top - 15, _latin1(value)[:22], 14, bold=True, color=ACCENT)
                self.text(x + 8, top - 28, _latin1(label)[:34], 8, color=MUTED)
            self.y = top - 42

    def image_grid(self, images: list[tuple[bytes, int, int]]) -> None:
        if not images:
            return
        gap = 12.0
        cell = (CONTENT_W - gap) / 2
        for start in range(0, len(images), 2):
            row = images[start : start + 2]
            scaled = []
            for data, w, h in row:
                width = CONTENT_W if len(row) == 1 and w / max(h, 1) > 2.4 else cell
                scaled.append((data, w, h, width, width * h / max(w, 1)))
            height = max(item[4] for item in scaled)
            self.ensure(height + 8)
            x = MARGIN
            for data, w, h, width, scaled_h in scaled:
                self.images.append((data, w, h))
                index = len(self.images)
                self._ops("q %.1f 0 0 %.1f %.1f %.1f cm /Im%d Do Q" % (width, scaled_h, x, self.y - scaled_h, index))
                x += width + gap
            self.y -= height + 10

    # —— serialisation ——
    def render(self) -> bytes:
        objects: list[bytes] = []

        def add(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        add(b"")  # 1: catalog (filled below)
        add(b"")  # 2: pages (filled below)
        font_regular = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        font_bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        image_ids = []
        for data, w, h in self.images:
            head = f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(data)} >>\nstream\n".encode()
            image_ids.append(add(head + data + b"\nendstream"))
        xobjects = " ".join(f"/Im{i + 1} {obj} 0 R" for i, obj in enumerate(image_ids))

        page_ids = []
        total = len(self.pages)
        for number, ops in enumerate(self.pages, start=1):
            footer = "BT /F1 8 Tf %.3f %.3f %.3f rg %.1f 22 Td (%s) Tj ET" % (
                *MUTED, MARGIN, _escape(_latin1(f"{self.title}  |  Page {number} of {total}"))
            )
            stream = ("\n".join(ops + [footer])).encode("latin-1", "replace")
            content = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
            page = add(
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W:.0f} {PAGE_H:.0f}] "
                    f"/Resources << /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R >> /XObject << {xobjects} >> >> "
                    f"/Contents {content} 0 R >>"
                ).encode()
            )
            page_ids.append(page)
        objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
        objects[1] = ("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(f"{p} 0 R" for p in page_ids), len(page_ids))).encode()

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for number, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
        for offset in offsets:
            out += f"{offset:010d} 00000 n \n".encode()
        out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        return bytes(out)


def _pairs(value: Any) -> list[tuple[str, str]]:
    return [(str(row[0]), str(row[1])) for row in value or [] if isinstance(row, (list, tuple)) and len(row) == 2]


def _analysis_block(pdf: _Pdf, analysis: dict[str, Any] | None) -> None:
    if not analysis:
        return
    if analysis.get("summary"):
        pdf.paragraph(analysis["summary"], 10.5)
    for title, key in (("Highlights", "highlights"), ("Concerns", "concerns"), ("Suggestions", "suggestions")):
        items = [x for x in analysis.get(key) or [] if str(x).strip()]
        if items:
            pdf.paragraph(title, 10.5, bold=True, color=ACCENT)
            for item in items:
                pdf.paragraph(str(item), 10, bullet=True)


def build_report_pdf(report: dict[str, Any]) -> bytes:
    """``report``: ``{title, query, overall: analysis, facts: [[label, value]], sections: [{title, facts, images, analysis}]}``."""
    title = str(report.get("title") or "Doogee Insights Report")[:80]
    query = " ".join(str(report.get("query") or "").split())[:120]
    pdf = _Pdf(_latin1(title))

    # Cover band
    pdf.rect(0, PAGE_H - 120, PAGE_W, 120, ACCENT)
    pdf.text(MARGIN, PAGE_H - 62, _latin1(title), 24, bold=True, color=(1, 1, 1))
    subtitle = f"Keyword: {query}   |   {datetime.now().strftime('%d %b %Y, %H:%M')}" if query else datetime.now().strftime("%d %b %Y, %H:%M")
    pdf.text(MARGIN, PAGE_H - 88, _latin1(subtitle), 11, color=(0.88, 0.92, 1.0))
    pdf.y = PAGE_H - 150

    facts = _pairs(report.get("facts"))[:9]
    if facts:
        pdf.facts(facts)
    overall = report.get("overall")
    if overall:
        pdf.heading("Overview")
        _analysis_block(pdf, overall)

    image_budget = MAX_IMAGES
    for section in report.get("sections") or []:
        if not isinstance(section, dict):
            continue
        pdf.heading(str(section.get("title") or "Section"))
        section_facts = _pairs(section.get("facts"))[:6]
        pdf.facts(section_facts)
        images = []
        for value in section.get("images") or []:
            if image_budget <= 0:
                break
            data = decode_data_url(str(value))
            width, height = jpeg_size(data)
            images.append((data, width, height))
            image_budget -= 1
        pdf.image_grid(images)
        _analysis_block(pdf, section.get("analysis"))
    return pdf.render()
