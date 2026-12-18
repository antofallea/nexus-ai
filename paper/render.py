"""Generate the printable technical report using Markdown and headless Chromium."""

import argparse
from pathlib import Path

import markdown
from playwright.sync_api import sync_playwright

root = Path(__file__).parent
parser = argparse.ArgumentParser()
parser.add_argument("--validation", action="store_true")
validation = parser.parse_args().validation
number = "02" if validation else "01"
source = "validation.md" if validation else "report.md"
target = "validation.pdf" if validation else "nexus-ai.pdf"
pages = (root / source).read_text().split("<!-- page -->")
style = """
@page {size:A4; margin:0}
body{margin:0;color:#1b332d;font:10.1pt/1.49 'Liberation Sans',sans-serif}
section{box-sizing:border-box;position:relative;padding:16mm 18mm 18mm;min-height:297mm;break-after:page}
section:last-child{break-after:auto}
header,footer{font:bold 9pt monospace;color:#2d7752;letter-spacing:1px;display:flex;justify-content:space-between}
header{border-top:5px solid #228555;padding-top:10px;margin-bottom:20px}
footer{position:absolute;bottom:12mm;left:18mm;right:18mm}
h1{font-size:26pt;line-height:1.04;letter-spacing:-1px;margin:12px 0}
h2{font-size:15pt;line-height:1.12;letter-spacing:-.3px;margin:20px 0 7px}
p{margin:8px 0} a{color:#197148;text-decoration-color:#8ec3a8}
pre{font:8.7pt/1.6 'DejaVu Sans Mono',monospace;background:#eef6ef;padding:10px;border-left:3px solid #26865b;white-space:pre-wrap}
table{width:100%;border-collapse:collapse;font-size:9.5pt;margin:14px 0}
th,td{text-align:left;padding:7px;border-bottom:1px solid #d5e0d9}
th{background:#1b3c2d;color:white} tr:nth-child(even){background:#eff7f0}
"""
html = "<title>NEXUS AI • Technical report</title><style>" + style + "</style>"
for i, page in enumerate(pages, 1):
    content = markdown.markdown(page, extensions=["tables", "fenced_code"])
    html += f"""<section><header>NEXUS AI <span>BENCHLAB / RESEARCH</span></header>
    <div>{content}</div><footer>TECHNICAL REPORT {number}<span>{i:02} / {len(pages):02}</span></footer></section>"""
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    tab = browser.new_page(viewport={"width": 794, "height": 1123})
    tab.set_content(html)
    assert tab.evaluate("""Array.from(document.querySelectorAll('section')).every(s =>
        s.querySelector('div').getBoundingClientRect().bottom+10<s.querySelector('footer').getBoundingClientRect().top)""")
    tab.pdf(path=str(root / target), prefer_css_page_size=True, print_background=True)
    browser.close()
