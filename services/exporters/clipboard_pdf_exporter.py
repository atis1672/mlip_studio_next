from __future__ import annotations

from pathlib import Path


def format_for_clipboard(title: str, rows: dict[str, object]) -> str:
    lines = [f"=== {title} ==="]
    for k, v in rows.items():
        lines.append(f"{k}: {v}")
    return "\n".join(lines)


def _escape_pdf_text(text: str) -> str:
    ascii_safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _sanitize_pdf_scientific_text(text: str) -> str:
    replacements = {
        "\u00c5\u00b3": "A^3",
        "\u00c5\u00b2": "A^2",
        "\u00c5": "Angstrom",
        "\u00b3": "^3",
        "\u00b2": "^2",
        "\u2212": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2248": "~=",
        "\u2192": "->",
        "\u2190": "<-",
        "\u2194": "<->",
        "\u00b1": "+/-",
        "\u00d7": "x",
        "\u00b7": ".",
        "\u00b0": " deg",
    }
    out = text
    for k, v in replacements.items():
        out = out.replace(k, v)
    return out


def export_report_pdf(out_pdf: Path, title: str, sections: list[tuple[str, str]]) -> Path:
    """Generates a clean, valid PDF report from structured sections."""
    import textwrap as _tw
    title = _sanitize_pdf_scientific_text(title)
    sections = [(_sanitize_pdf_scientific_text(h), _sanitize_pdf_scientific_text(b)) for h, b in sections]
    out_pdf = Path(out_pdf)
    out_pdf.parent.mkdir(parents=True, exist_ok=True)

    stream_lines = ["BT", "/F1 14 Tf", "50 760 Td", f"({_escape_pdf_text(title)}) Tj", "/F1 10 Tf", "0 -22 Td"]
    for heading, body in sections:
        stream_lines.append(f"({_escape_pdf_text(heading)}) Tj")
        stream_lines.append("0 -14 Td")
        for raw_line in body.splitlines() or [""]:
            wrapped = _tw.wrap(raw_line, width=85, break_long_words=False, break_on_hyphens=False) or [""]
            for part in wrapped:
                stream_lines.append(f"({_escape_pdf_text(part)}) Tj")
                stream_lines.append("0 -13 Td")
        stream_lines.append("0 -8 Td")
    stream_lines.append("ET")
    content_stream = "\n".join(stream_lines).encode("latin-1", errors="replace")

    objs: list[bytes] = []
    objs.append(b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n")
    objs.append(b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n")
    objs.append(
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
    )
    objs.append(b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n")
    objs.append(
        f"5 0 obj << /Length {len(content_stream)} >> stream\n".encode("ascii")
        + content_stream
        + b"\nendstream endobj\n"
    )

    pdf_parts = [b"%PDF-1.4\n"]
    offsets = [0]
    cursor = len(pdf_parts[0])
    for obj in objs:
        offsets.append(cursor)
        pdf_parts.append(obj)
        cursor += len(obj)

    xref_pos = cursor
    xref_lines = [f"xref\n0 {len(objs) + 1}\n", "0000000000 65535 f \n"]
    for off in offsets[1:]:
        xref_lines.append(f"{off:010d} 00000 n \n")
    xref_bytes = "".join(xref_lines).encode("ascii")
    trailer = f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")

    out_pdf.write_bytes(b"".join(pdf_parts) + xref_bytes + trailer)
    return out_pdf


