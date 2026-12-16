#!/usr/bin/env python3
"""One-off: turn the canvas mockups (mockup/*.dc.html) into plain static pages.
After this, edit the files in site/ directly; this script is kept for reference."""
import os, re, json
SRC = "mockup"; OUT = "site"
IMG = {
    "/_blob/c0b4d54791c0cf30d8a2db943bf1d497": "/assets/img/lart-t26e-pan.jpg",
    "/_blob/0da2732c1963c5371f7521ce47df1ebf": "/assets/img/lart-t26e-front.jpg",
    "/_blob/e697ebd057a8d0d0f5859d20ae04f379": "/assets/img/t26e-dash.jpg",
}
LINKS = {"Main.dc.html": "/", "CV.dc.html": "/cv/", "Main-pt.dc.html": "/pt/", "CV-pt.dc.html": "/pt/cv/"}
PAGES = {  # mockup -> (output path, canonical url, alternate, description)
    "Main.dc.html": ("index.html", "/", "/pt/", "Bruno Santos: low-voltage electronics at LART Formula Student, electrical and computer engineering student at ULO, Leiria."),
    "CV.dc.html": ("cv/index.html", "/cv/", "/pt/cv/", "CV of Bruno Santos, as a datasheet: LART Formula Student electronics, projects, skills and history."),
    "Main-pt.dc.html": ("pt/index.html", "/pt/", "/", "Bruno Santos: eletrónica de baixa tensão na LART Formula Student, estudante de Engenharia Eletrotécnica e de Computadores na ULO, Leiria."),
    "CV-pt.dc.html": ("pt/cv/index.html", "/pt/cv/", "/cv/", "CV de Bruno Santos em formato datasheet: eletrónica na LART Formula Student, projetos, competências e percurso."),
}
for name, (out, canon, alt, desc) in PAGES.items():
    s = open(os.path.join(SRC, name)).read()
    lang = re.search(r'<html lang="([^"]+)"', s).group(1)
    title = re.search(r"<title>(.*?)</title>", s).group(1)
    accent = re.search(r'"accent":\{[^}]*"default":"(#[0-9A-Fa-f]{6})"', s).group(1)
    helmet = re.search(r"<helmet>(.*?)</helmet>", s, re.S).group(1).strip()
    body = re.search(r"</helmet>(.*?)</x-dc>", s, re.S).group(1).strip()
    for k, v in IMG.items():
        body = body.replace(k, v)
    for k, v in LINKS.items():
        body = body.replace(f'href="{k}"', f'href="{v}"')
    body = body.replace("{{accent}}", "var(--accent)")
    assert "{{" not in body, (name, re.findall(r"\{\{.*?\}\}", body)[:3])
    body = re.sub(r"<img ", '<img decoding="async" ', body)
    other_lang = "pt-PT" if lang == "en" else "en"
    head = f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="https://brunations.com{canon}">
<link rel="alternate" hreflang="{lang}" href="https://brunations.com{canon}">
<link rel="alternate" hreflang="{other_lang}" href="https://brunations.com{alt}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="https://brunations.com/assets/img/lart-t26e-pan.jpg">
<meta property="og:url" content="https://brunations.com{canon}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
{helmet.replace('<style>', '<style>:root{--accent:' + accent + '}', 1)}
</head>
<body>
{body}
</body>
</html>
"""
    path = os.path.join(OUT, out)
    os.makedirs(os.path.dirname(path) or OUT, exist_ok=True)
    open(path, "w").write(head)
    print("wrote", path)
