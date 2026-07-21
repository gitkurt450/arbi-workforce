"""
test_profile.py — author profile component.

Two things matter here, and neither is cosmetic:

  1. **It degrades to nothing.** Anyone forking this repository inherits the
     code, not an identity block they must remember to delete.
  2. **A missing photo never renders broken.** Initials in a circle instead.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.components.profile import (
    Brand,
    Profile,
    load_brand,
    load_profile,
    render_about,
    render_footer,
    render_header,
    render_sidebar,
    render_sidebar_brand,
)

ROOT = Path(__file__).resolve().parents[2]


class FakeSidebar:
    def __init__(self):
        self.calls: list[str] = []

    def markdown(self, text, **kw):
        self.calls.append(text)


class FakeStreamlit:
    """Records what would have been rendered, so no Streamlit is needed."""

    def __init__(self):
        self.markdown_calls: list[str] = []
        self.sidebar = FakeSidebar()
        self.images: list[str] = []
        self.writes: list[str] = []

    def markdown(self, text, **kw):
        self.markdown_calls.append(text)

    def columns(self, spec):
        return [self, self]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def image(self, path, **kw):
        self.images.append(str(path))

    def caption(self, text):
        self.writes.append(text)

    def write(self, text):
        self.writes.append(text)


# ------------------------------------------------------------ degradation
def test_missing_config_renders_nothing(tmp_path):
    p = load_profile(tmp_path / "does-not-exist.toml")
    assert not p.enabled and not p.renderable

    st = FakeStreamlit()
    assert render_footer(st, p) is False
    assert not st.markdown_calls


def test_disabled_profile_renders_nothing(tmp_path):
    cfg = tmp_path / "profile.toml"
    cfg.write_text('[profile]\nenabled = false\nname = "Someone"\n')
    st = FakeStreamlit()
    assert render_footer(st, load_profile(cfg)) is False
    assert not st.markdown_calls


def test_malformed_config_does_not_crash(tmp_path):
    cfg = tmp_path / "profile.toml"
    cfg.write_text("this is not valid toml [[[")
    p = load_profile(cfg)
    assert not p.renderable


def test_profile_without_name_is_not_rendered(tmp_path):
    cfg = tmp_path / "profile.toml"
    cfg.write_text('[profile]\nenabled = true\nname = ""\n')
    assert not load_profile(cfg).renderable


# ---------------------------------------------------------------- initials
@pytest.mark.parametrize("name, expected", [
    ("Ahmad Kurtubi", "AK"),
    ("Ahmad Zaki Kurtubi", "AK"),
    ("Kurtubi", "KU"),
    ("", "?"),
])
def test_initials_fallback(name, expected):
    assert Profile(name=name).initials == expected


def test_missing_photo_renders_initials_not_broken_image(tmp_path):
    cfg = tmp_path / "profile.toml"
    cfg.write_text('[profile]\nenabled = true\nname = "Ahmad Kurtubi"\n'
                   'photo = "app/assets/no-such-file.jpg"\n')
    p = load_profile(cfg)
    assert not p.has_photo

    st = FakeStreamlit()
    assert render_footer(st, p) is True
    rendered = " ".join(st.markdown_calls)
    assert "helios-profile-initials" in rendered
    assert "AK" in rendered
    assert "<img" not in rendered


# ----------------------------------------------------------------- content
def test_real_profile_loads():
    p = load_profile()
    assert p.renderable
    assert p.name == "Ahmad Kurtubi"
    assert "linkedin" in p.links
    assert p.has_photo, "profile photo should exist in the repository"


def test_footer_includes_name_headline_and_links():
    st = FakeStreamlit()
    assert render_footer(st) is True
    rendered = " ".join(st.markdown_calls)
    assert "Ahmad Kurtubi" in rendered
    assert "Workforce Analytics" in rendered
    assert "linkedin.com/in/ahmad-kurtubi" in rendered
    assert 'target="_blank"' in rendered
    assert 'rel="noopener"' in rendered, "external links need noopener"


def test_footer_embeds_photo_inline():
    """Base64 keeps the component self-contained — no static file server needed."""
    st = FakeStreamlit()
    render_footer(st)
    assert "data:image/jpeg;base64," in " ".join(st.markdown_calls)


def test_sidebar_is_quiet():
    """The sidebar mention should be one small line, not a second footer."""
    st = FakeStreamlit()
    assert render_sidebar(st) is True
    rendered = " ".join(st.sidebar.calls)
    assert "Ahmad Kurtubi" in rendered
    assert "LinkedIn" in rendered
    # the long summary belongs in the footer, not the sidebar
    assert "warehouse modelling" not in rendered


def test_about_page_uses_longer_form():
    st = FakeStreamlit()
    assert render_about(st) is True
    assert st.images, "About page should show the photo via st.image"
    assert any("warehouse modelling" in w for w in st.writes)


def test_summary_is_collapsed_to_one_paragraph():
    """The TOML uses line continuations; the rendered text must not keep them."""
    p = load_profile()
    assert "\n" not in p.summary
    assert "  " not in p.summary


def test_photo_files_are_reasonably_sized():
    for name in ("profile.jpg", "profile_small.jpg"):
        f = ROOT / "app" / "assets" / name
        assert f.exists(), f"{name} missing"
        assert f.stat().st_size < 300_000, f"{name} is too large for a repository"


# ============================================================== branding
#
# The point of these tests is not cosmetic. A portfolio project that uses one
# name for both the product and the demo customer leaves the reader unable to
# tell which is which — so the separation is worth enforcing.

def test_brand_loads():
    b = load_brand()
    assert b.renderable
    assert b.name == "ARBI Workforce Intelligence"
    assert b.short == "ARBI"
    assert b.domain == "arbi-workforce.com"


def test_platform_and_demo_company_are_distinct():
    """ARBI is the platform; Helios is the fictional company being analysed."""
    b = load_brand()
    assert "Helios" not in b.name, (
        "the platform name must not contain the demo company name"
    )
    assert b.demo_company == "Helios Logistics"
    assert b.demo_company.lower() not in b.lead.lower(), (
        "the lead sentence describes the platform, not the demo data"
    )


def test_demo_is_labelled_as_synthetic():
    b = load_brand()
    teks = (b.demo_description + " " + b.lead).lower()
    assert "fictional" in teks or "synthetic" in teks, (
        "visitors must not mistake demo data for real data"
    )


def test_missing_brand_config_renders_nothing(tmp_path):
    b = load_brand(tmp_path / "absent.toml")
    assert not b.renderable
    st = FakeStreamlit()
    assert render_header(st, b) is False
    assert not st.markdown_calls


def test_header_shows_platform_then_demo():
    """Order matters: what this is, then what it runs against."""
    st = FakeStreamlit()
    assert render_header(st) is True
    rendered = " ".join(st.markdown_calls)
    assert "ARBI Workforce Intelligence" in rendered
    assert "Helios Logistics" in rendered
    assert rendered.index("ARBI Workforce Intelligence") < rendered.index("Helios Logistics")


def test_header_does_not_mention_the_author():
    """The author belongs in the footer — the work introduces the person."""
    st = FakeStreamlit()
    render_header(st)
    assert "Ahmad Kurtubi" not in " ".join(st.markdown_calls)


def test_sidebar_brand_uses_short_form():
    st = FakeStreamlit()
    assert render_sidebar_brand(st) is True
    rendered = " ".join(st.sidebar.calls)
    assert "ARBI" in rendered
    assert "arbi-workforce.com" in rendered
    # the full lead sentence would crowd a sidebar
    assert "traced back to the file" not in rendered


def test_name_origin_appears_only_in_about():
    """A detail worth finding, not one that has to be explained upfront."""
    b = load_brand()
    assert "Advanced Resource Business Intelligence" in b.name_origin

    st_header = FakeStreamlit()
    render_header(st_header)
    assert "Advanced Resource" not in " ".join(st_header.markdown_calls)

    st_about = FakeStreamlit()
    render_about(st_about)
    assert any("Advanced Resource" in m for m in st_about.markdown_calls + st_about.writes)


def test_author_summary_names_the_platform_not_the_demo():
    p = load_profile()
    assert "Built ARBI" in p.summary
    assert "Built Helios" not in p.summary


def test_line_continuations_are_collapsed():
    b = load_brand()
    for teks in (b.lead, b.demo_description, b.name_origin):
        assert "\n" not in teks
        assert "  " not in teks
