"""
profile.py — author profile component.

DESIGN NOTE

The profile appears at the *foot* of Start Here, never at the top. A visitor
should understand what the platform does before learning who built it — the
work should earn the introduction, not the other way round.

Everything degrades gracefully:
  - no config file          -> nothing renders
  - enabled = false         -> nothing renders
  - photo missing           -> initials in a circle, not a broken image
  - no links                -> the block still renders, just without buttons

That last property matters for anyone forking this repository: they inherit
the code without inheriting an identity block they must remember to remove.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "app" / "config" / "profile.toml"


@dataclass
class Brand:
    """
    Platform identity, kept separate from the demo environment.

    Three names, three roles:
        ARBI Workforce Intelligence  — the platform
        Helios Logistics             — the fictional company in the demo data
        Ahmad Kurtubi                — the author

    Conflating the first two is the most common way a portfolio project
    confuses its reader: they cannot tell whether the name refers to the
    product or the customer.
    """
    name: str = ""
    short: str = ""
    domain: str = ""
    tagline: str = ""
    lead: str = ""
    demo_company: str = ""
    demo_description: str = ""
    name_origin: str = ""

    @property
    def renderable(self) -> bool:
        return bool(self.name)


@dataclass
class Profile:
    enabled: bool = False
    name: str = ""
    headline: str = ""
    summary: str = ""
    photo: Path | None = None
    photo_small: Path | None = None
    links: dict[str, str] = field(default_factory=dict)
    internal_links: dict[str, str] = field(default_factory=dict)

    @property
    def initials(self) -> str:
        """Fallback avatar when no photo is available."""
        bagian = [p for p in self.name.split() if p]
        if not bagian:
            return "?"
        if len(bagian) == 1:
            return bagian[0][:2].upper()
        return (bagian[0][0] + bagian[-1][0]).upper()

    @property
    def has_photo(self) -> bool:
        return self.photo is not None and self.photo.exists()

    @property
    def renderable(self) -> bool:
        return self.enabled and bool(self.name)


def _rapikan(teks: str) -> str:
    """TOML line continuations leave stray whitespace; collapse to one line."""
    return " ".join(str(teks or "").split())


def load_brand(path: Path | None = None) -> Brand:
    """Read platform branding. A missing file yields an empty, non-renderable brand."""
    berkas = path or CONFIG
    if not berkas.exists():
        return Brand()
    try:
        data = tomllib.loads(berkas.read_text(encoding="utf-8"))
    except Exception:                                # noqa: BLE001
        return Brand()

    b = data.get("brand", {})
    return Brand(
        name=str(b.get("name", "")).strip(),
        short=str(b.get("short", "")).strip(),
        domain=str(b.get("domain", "")).strip(),
        tagline=_rapikan(b.get("tagline")),
        lead=_rapikan(b.get("lead")),
        demo_company=str(b.get("demo_company", "")).strip(),
        demo_description=_rapikan(b.get("demo_description")),
        name_origin=_rapikan(b.get("name_origin")),
    )


def load_profile(path: Path | None = None) -> Profile:
    """Read the profile config. A missing or malformed file yields a disabled profile."""
    berkas = path or CONFIG
    if not berkas.exists():
        return Profile(enabled=False)

    try:
        data = tomllib.loads(berkas.read_text(encoding="utf-8"))
    except Exception:                                # noqa: BLE001
        return Profile(enabled=False)

    p = data.get("profile", {})

    def _jalur(kunci: str) -> Path | None:
        nilai = p.get(kunci)
        return (ROOT / nilai) if nilai else None

    return Profile(
        enabled=bool(p.get("enabled", False)),
        name=str(p.get("name", "")).strip(),
        headline=str(p.get("headline", "")).strip(),
        summary=_rapikan(p.get("summary")),
        photo=_jalur("photo"),
        photo_small=_jalur("photo_small"),
        links={k: v for k, v in data.get("links", {}).items() if v},
        internal_links={k: v for k, v in data.get("internal_links", {}).items() if v},
    )


# ---------------------------------------------------------------- rendering
# Brand marks as inline SVG. Two reasons over an image file or a CDN link:
# nothing extra to ship or fetch, and `currentColor` lets each mark take the
# colour of the text around it, so they sit in the theme rather than on top
# of it.
IKON = {
    "linkedin": (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
        '<path d="M20.45 20.45h-3.56v-5.57c0-1.33-.02-3.04-1.85-3.04-1.85 0-2.14 '
        '1.45-2.14 2.94v5.67H9.35V9h3.41v1.56h.05c.48-.9 1.63-1.85 3.36-1.85 '
        '3.6 0 4.27 2.37 4.27 5.45v6.29zM5.34 7.43a2.06 2.06 0 1 1 0-4.13 '
        '2.06 2.06 0 0 1 0 4.13zM7.12 20.45H3.56V9h3.56v11.45zM22.22 0H1.77C.79 '
        '0 0 .77 0 1.72v20.56C0 23.23.79 24 1.77 24h20.45c.98 0 1.78-.77 '
        '1.78-1.72V1.72C24 .77 23.2 0 22.22 0z"/></svg>'
    ),
    "github": (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
        '<path d="M12 .3a12 12 0 0 0-3.79 23.4c.6.11.82-.26.82-.58v-2.23c-3.34.73'
        '-4.04-1.6-4.04-1.6-.55-1.4-1.34-1.77-1.34-1.77-1.09-.74.08-.73.08-.73 '
        '1.2.09 1.84 1.24 1.84 1.24 1.07 1.84 2.81 1.3 3.5 1 .1-.78.42-1.31.76-'
        '1.61-2.67-.3-5.47-1.33-5.47-5.93 0-1.31.47-2.38 1.24-3.22-.14-.3-.54-1.5'
        '2.1-3.18 0 0 1.01-.32 3.3 1.23a11.5 11.5 0 0 1 6.01 0c2.28-1.55 3.29-1.23 '
        '3.29-1.23.66 1.66.25 2.88.13 3.18a4.63 4.63 0 0 1 1.23 3.22c0 4.61-2.8 '
        '5.63-5.48 5.92.43.37.81 1.1.81 2.22v3.29c0 .32.22.7.83.58A12 12 0 0 0 '
        '12 .3z"/></svg>'
    ),
    "doc": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 '
        '2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M9 13h6"/>'
        '<path d="M9 17h6"/></svg>'
    ),
}


def _ikon_untuk(nama: str) -> str:
    """Pick a mark for a link, falling back to a generic document."""
    n = nama.lower()
    if "linkedin" in n:
        return IKON["linkedin"]
    if "github" in n:
        return IKON["github"]
    return IKON["doc"]


_CSS = """
<style>
.helios-profile {
    border-top: 1px solid rgba(128,128,128,.25);
    margin-top: 2.5rem; padding-top: 1.75rem;
    display: flex; gap: 1.5rem; align-items: flex-start;
}
.helios-profile-avatar {
    width: 96px; height: 96px; border-radius: 50%;
    object-fit: cover; flex-shrink: 0;
    border: 1px solid rgba(128,128,128,.25);
}
.helios-profile-initials {
    width: 96px; height: 96px; border-radius: 50%; flex-shrink: 0;
    display: flex; align-items: center; justify-content: center;
    background: rgba(128,128,128,.15); font-size: 2rem; font-weight: 600;
    letter-spacing: .05em;
}
.helios-profile-name { font-size: 1.15rem; font-weight: 600; margin: 0; }
.helios-profile-headline {
    font-size: .9rem; opacity: .75; margin: .15rem 0 .6rem 0;
}
.helios-profile-summary {
    font-size: .88rem; line-height: 1.55; opacity: .9; margin: 0 0 .8rem 0;
    max-width: 62ch;
}
.helios-profile-links a {
    display: inline-flex; align-items: center; gap: .4rem;
    margin-right: .55rem; font-size: .85rem; text-decoration: none;
    padding: .3rem .8rem; border: 1px solid rgba(128,128,128,.3);
    border-radius: 4px; transition: border-color .15s, background .15s;
}
.helios-profile-links a:hover {
    border-color: currentColor; background: rgba(128,128,128,.06);
}
.helios-profile-links svg { width: 15px; height: 15px; flex-shrink: 0; }
.helios-sidebar-link {
    display: inline-flex; align-items: center; gap: .35rem;
    font-size: .8rem; text-decoration: none;
}
.helios-sidebar-link svg { width: 13px; height: 13px; }
</style>
"""


def _avatar_html(p: Profile, size: int = 96) -> str:
    if p.has_photo:
        import base64
        b64 = base64.b64encode(p.photo.read_bytes()).decode()
        return (f'<img class="helios-profile-avatar" '
                f'style="width:{size}px;height:{size}px" '
                f'src="data:image/jpeg;base64,{b64}" alt="{p.name}">')
    return (f'<div class="helios-profile-initials" '
            f'style="width:{size}px;height:{size}px">{p.initials}</div>')


_HEADER_CSS = """
<style>
.arbi-hero {
    border: 1px solid rgba(128,128,128,.22); border-radius: 10px;
    padding: 1.6rem 1.8rem; margin-bottom: 1.6rem;
}
.arbi-hero h1 { font-size: 1.9rem; margin: 0 0 .35rem 0; letter-spacing: -.01em; }
.arbi-hero .arbi-tagline {
    font-size: .82rem; text-transform: uppercase; letter-spacing: .12em;
    opacity: .55; margin: 0 0 1rem 0;
}
.arbi-hero .arbi-lead {
    font-size: 1.02rem; line-height: 1.6; margin: 0 0 1rem 0; max-width: 68ch;
}
.arbi-hero .arbi-demo {
    font-size: .87rem; opacity: .75; margin: 0;
    padding-top: .9rem; border-top: 1px solid rgba(128,128,128,.18);
}
.arbi-hero .arbi-demo strong { opacity: .95; }
</style>
"""


def render_header(st, brand: Brand | None = None) -> bool:
    """
    The hero block on Start Here.

    Reads in three layers, in this order: what the platform is, what it is
    running against, and only later — in the footer — who built it. A visitor
    should understand the work before meeting the author.
    """
    b = brand or load_brand()
    if not b.renderable:
        return False

    demo = ""
    if b.demo_description:
        demo = (f'<p class="arbi-demo">{b.demo_description}</p>'
                .replace(b.demo_company, f"<strong>{b.demo_company}</strong>", 1)
                if b.demo_company else f'<p class="arbi-demo">{b.demo_description}</p>')

    # Markdown treats any line indented by four or more spaces as a code
    # block, which is why an indented HTML string renders as source text
    # instead of markup. The literal below therefore starts at the margin.
    html = (
        f'<div class="arbi-hero">'
        f'<h1>{b.name}</h1>'
        f'<p class="arbi-tagline">{b.tagline}</p>'
        f'<p class="arbi-lead">{b.lead}</p>'
        f'{demo}'
        f'</div>'
    )
    st.markdown(_HEADER_CSS + html, unsafe_allow_html=True)
    return True


def render_footer(st, profile: Profile | None = None) -> bool:
    """
    Render the profile footer. Returns True if anything was rendered.

    `st` is passed in rather than imported so this module can be tested
    without Streamlit installed.
    """
    p = profile or load_profile()
    if not p.renderable:
        return False

    def _label(nama: str) -> str:
        return {"linkedin": "LinkedIn", "github": "GitHub"}.get(nama.lower(), nama)

    tautan = "".join(
        f'<a href="{url}" target="_blank" rel="noopener">'
        f'{_ikon_untuk(nama)}{_label(nama)}</a>'
        for nama, url in {**p.links, **p.internal_links}.items()
    )

    html = (
        f'<div class="helios-profile">'
        f'{_avatar_html(p)}'
        f'<div>'
        f'<p class="helios-profile-name">{p.name}</p>'
        f'<p class="helios-profile-headline">{p.headline}</p>'
        f'<p class="helios-profile-summary">{p.summary}</p>'
        f'<div class="helios-profile-links">{tautan}</div>'
        f'</div>'
        f'</div>'
    )
    st.markdown(_CSS + html, unsafe_allow_html=True)
    return True


def render_sidebar_brand(st, brand: Brand | None = None) -> bool:
    """Platform name at the top of the sidebar — short form only."""
    b = brand or load_brand()
    if not b.renderable:
        return False
    st.sidebar.markdown(
        f"<div style='font-size:1.15rem;font-weight:600;letter-spacing:-.01em'>"
        f"{b.short}</div>"
        f"<div style='font-size:.72rem;opacity:.55;margin-bottom:.4rem'>"
        f"{b.domain}</div>",
        unsafe_allow_html=True,
    )
    return True


def render_sidebar(st, profile: Profile | None = None) -> bool:
    """A single quiet line at the bottom of the sidebar."""
    p = profile or load_profile()
    if not p.renderable:
        return False

    st.sidebar.markdown("---")
    linkedin = p.links.get("linkedin")
    baris = f"<span style='font-size:.8rem;opacity:.7'>Built by {p.name}</span>"
    if linkedin:
        baris += (f"<br><a class='helios-sidebar-link' href='{linkedin}' "
                  f"target='_blank' rel='noopener'>"
                  f"{IKON['linkedin']}LinkedIn</a>")
    st.sidebar.markdown(_CSS + baris, unsafe_allow_html=True)
    return True


def render_about(st, profile: Profile | None = None,
                 brand: Brand | None = None) -> bool:
    """Longer form, for the About page — including where the name comes from."""
    p = profile or load_profile()
    b = brand or load_brand()

    if b.renderable and b.name_origin:
        st.markdown(f"#### Why *{b.short}*")
        st.write(b.name_origin)
        st.markdown("---")

    if not p.renderable:
        return False

    kolom = st.columns([1, 3])
    with kolom[0]:
        if p.has_photo:
            st.image(str(p.photo), width=160)
        else:
            st.markdown(
                _CSS + f'<div class="helios-profile-initials" '
                       f'style="width:160px;height:160px;font-size:3rem">'
                       f'{p.initials}</div>',
                unsafe_allow_html=True)
    with kolom[1]:
        st.markdown(f"### {p.name}")
        st.caption(p.headline)
        st.write(p.summary)
        def _label(nama: str) -> str:
            return {"linkedin": "LinkedIn",
                    "github": "GitHub"}.get(nama.lower(), nama)

        tautan = "".join(
            f'<a href="{url}" target="_blank" rel="noopener">'
            f'{_ikon_untuk(nama)}{_label(nama)}</a>'
            for nama, url in {**p.links, **p.internal_links}.items()
        )
        st.markdown(_CSS + f'<div class="helios-profile-links">{tautan}</div>',
                    unsafe_allow_html=True)
    return True
