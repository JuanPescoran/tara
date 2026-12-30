import re
from pathlib import Path

WEB = Path(__file__).parent.parent / "web"


def test_la_pagina_no_pide_nada_a_internet_ni_pinta_html():
    for archivo in [*WEB.glob("*.html"), *WEB.glob("*.css"), *WEB.glob("*.js")]:
        texto = archivo.read_text(encoding="utf-8")
        assert not re.search(r"(src|href)=\"https?:|url\(\s*['\"]?https?:|fetch\(\s*['\"]https?:", texto)
        assert "innerHTML" not in texto
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "Content-Security-Policy" in html and "unsafe-inline" not in html
    assert not re.search(r"<script(?![^>]*\bsrc=)|\sstyle=|\son\w+=", html)
