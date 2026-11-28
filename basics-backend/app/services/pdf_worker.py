"""Reads one PDF in a separate, short-lived process.

PDFs from the public are a classic way to attack a server, so the parsing never
happens inside the web process. This program is started for each file with a
memory cap and a time limit (see documents.py). If a crafted file crashes or
hangs it, only this throwaway process dies.

    stdin : the PDF bytes
    argv  : "text" or "pages", then the page limit
    stdout: JSON. text  -> {"pages": n, "text": [page texts]}
                  pages -> {"pages": n, "images": [base64 JPEG per page]}"""

import base64
import io
import json
import sys


def main() -> int:
    mode, limit = sys.argv[1], int(sys.argv[2])
    side = int(sys.argv[3]) if len(sys.argv) > 3 else 2000
    data = sys.stdin.buffer.read()

    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        print(json.dumps({"error": "password" if "password" in str(exc).lower() else "invalid"}))
        return 0

    total = len(pdf)
    count = min(total, limit)
    out: dict = {"pages": total}

    if mode == "text":
        texts = []
        for i in range(count):
            page = pdf[i]
            textpage = page.get_textpage()
            texts.append(textpage.get_text_bounded())
            textpage.close()
            page.close()
        out["text"] = texts
    else:
        images = []
        for i in range(count):
            page = pdf[i]
            width, height = page.get_size()
            scale = min(side / max(width, height, 1), 4.0)     # ~2000 px on the long side
            bitmap = page.render(scale=scale)
            image = bitmap.to_pil().convert("RGB")
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=85)
            images.append(base64.b64encode(buffer.getvalue()).decode("ascii"))
            page.close()
        out["images"] = images

    pdf.close()
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
