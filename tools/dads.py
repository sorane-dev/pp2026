"""Apply the vendored DADS HTML components to soraneSites' generated markup."""
import re
import shutil

from import_plan import ROOT

DISCLOSURE_ICON = (
    '<svg class="dads-disclosure__icon" width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">'
    '<circle cx="12" cy="12" r="11" fill="currentColor"/>'
    '<circle class="dads-disclosure__icon-circle" cx="12" cy="12" r="8" fill="currentColor"/>'
    '<path class="dads-disclosure__icon-triangle" d="M17 10H7L12 15L17 10Z" fill="Canvas"/>'
    '</svg>'
)
DADS_SIZES = {"1": 36, "2": 28, "3": 24, "4": 20, "5": 18, "6": 16}
FONTS = ("noto-sans-jp", "noto-sans-mono")


def copy_fonts(media):
    for font in FONTS:
        source = ROOT / "node_modules" / "@fontsource-variable" / font
        target = media / "dads/fonts" / font
        shutil.copytree(source / "files", target / "files", dirs_exist_ok=True)
        for asset in ("index.css", "LICENSE"):
            shutil.copyfile(source / asset, target / asset)


def style_html(html):
    def add_class(attributes, css_class):
        if ' class="' in attributes:
            return attributes.replace(' class="', f' class="{css_class} ', 1)
        return attributes + f' class="{css_class}"'

    def heading(match):
        level, attributes = match.groups()
        if 'id="原典位置-' in attributes:
            return match[0]
        return f'<h{level}{add_class(attributes, "dads-heading")} data-size="{DADS_SIZES[level]}">'

    def button(tag, attributes, variant="outline"):
        return f'<{tag}{add_class(attributes, "dads-button")} data-type="{variant}" data-size="md">'

    def menu_item(match):
        attributes = match[1]
        current = ' data-current=""' if 'aria-current="page"' in attributes else ""
        return f'<a{add_class(attributes, "dads-menu-list__item")} data-size="regular" data-type="standard"{current}>'

    def disclosure(match):
        attributes, label, content = match.groups()
        return (
            f'<details{add_class(attributes, "dads-disclosure")}>'
            f'<summary class="dads-disclosure__summary">{DISCLOSURE_ICON}{label}</summary>'
            f'<div class="dads-disclosure__content">{content}</div></details>'
        )

    def table(match):
        attributes, rows = match.groups()
        rows = re.sub(r'<th(?=[ >])', '<th scope="col" class="dads-table__col-header"', rows)
        return (
            '<div class="dads-table pp-table" role="region" aria-label="表" tabindex="0">'
            f'<table{add_class(attributes, "dads-table__table")} data-cell-border="bottom">'
            f'{rows}</table></div>'
        )

    if '<h1' not in html and '<div class="search" data-search' in html:
        html = html.replace('<div class="search" data-search',
                            '<h1>全文検索</h1>\n<div class="search" data-search', 1)
    html = re.sub(r'<h([1-6])([^>]*)>', heading, html)
    html = html.replace('class="docs-sidebar-nav"', 'class="dads-menu-list docs-sidebar-nav"')
    html = html.replace('class="docs-nav-list"', 'class="dads-menu-list__list docs-nav-list"')
    html = re.sub(r'<a([^>]*class="docs-nav-link"[^>]*)>', menu_item, html)
    html = re.sub(r'<(button)([^>]*class="[^"]*search-submit[^"]*"[^>]*)>',
                  lambda m: button(*m.groups(), "solid-fill"), html)
    html = re.sub(r'(<nav class="site-nav"[^>]*>)<(a)([^>]*)>', lambda m: m[1] + button(m[2], m[3]), html)
    html = re.sub(
        r'<p><a (href="(?:slides/index\.html|https://docs\.sorane\.dev/editor\?[^"]+)")>概要を開く</a>\s*'
        r'<a (href="https://docs\.sorane\.dev/editor\?[^"]+")>本文を開く</a></p>',
        lambda match: (
            '<p class="pp-edition-links">'
            + button("a", f' {match[1]}', "solid-fill") + '概要を開く</a>'
            + button("a", f' {match[2]}') + '本文を開く</a></p>'
        ),
        html,
    )
    html = re.sub(
        r'<input([^>]*class="search-input"[^>]*)>',
        lambda m: f'<input{add_class(m[1], "dads-input-text__input")} data-size="md">',
        html,
    )
    html = re.sub(
        r'<select([^>]*)>(.*?)</select>',
        lambda m: (
            '<span class="dads-select pp-select"><span class="dads-select__control">'
            f'<select{add_class(m[1], "dads-select__select")} data-size="md">{m[2]}</select></span></span>'
        ),
        html, flags=re.S,
    )
    html = re.sub(r'<details([^>]*)>\s*<summary>(.*?)</summary>(.*?)</details>', disclosure, html, flags=re.S)
    return re.sub(r'<table([^>]*)>(.*?)</table>', table, html, flags=re.S)
