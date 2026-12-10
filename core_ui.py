"""Design system: global CSS, cards, badges, headers and chart styling."""
from __future__ import annotations

import html
from typing import Iterable

import plotly.graph_objects as go
import streamlit as st

import core_config as config

TONES = {
    "teal": ("#CCFBF1", "#0F766E"),
    "indigo": ("#E0E7FF", "#4338CA"),
    "rose": ("#FFE4E6", "#BE123C"),
    "amber": ("#FEF3C7", "#B45309"),
    "sky": ("#E0F2FE", "#0369A1"),
    "green": ("#DCFCE7", "#15803D"),
    "red": ("#FEE2E2", "#B91C1C"),
    "gray": ("#F1F5F9", "#475569"),
    "orange": ("#FFEDD5", "#C2410C"),
    "yellow": ("#FEF9C3", "#A16207"),
    "blue": ("#DBEAFE", "#1D4ED8"),
    "violet": ("#EDE9FE", "#6D28D9"),
}

STATUS_TONE = {
    "confirmed": "blue",
    "pending": "amber",
    "completed": "green",
    "cancelled": "red",
    "no_show": "gray",
    "paid": "green",
    "refunded": "orange",
}

CHART_COLORS = ["#0D9488", "#6366F1", "#F59E0B", "#EC4899", "#0EA5E9", "#8B5CF6", "#10B981", "#EF4444"]

CSS = """
<style>
:root{
  --cs-brand:#0D9488; --cs-brand-2:#4F46E5; --cs-ink:#0F172A; --cs-muted:#64748B;
  --cs-line:#E2E8F0; --cs-card:#FFFFFF; --cs-shadow:0 1px 2px rgba(15,23,42,.04),0 8px 24px -12px rgba(15,23,42,.12);
}
.msr{font-family:'Material Symbols Rounded';font-weight:normal;font-style:normal;line-height:1;
  letter-spacing:normal;text-transform:none;display:inline-block;white-space:nowrap;direction:ltr;
  -webkit-font-feature-settings:'liga';-webkit-font-smoothing:antialiased;font-variation-settings:'FILL' 1;}
.block-container{padding-top:2.2rem;padding-bottom:4rem;max-width:1320px;}
#MainMenu, footer{visibility:hidden;}
[data-testid="stHeader"]{background:transparent;}
/* hide every top-right button (menu, share, star, GitHub, fork, deploy, running status) for all visitors */
/* (the left side of the toolbar holds the logo and the phone menu button, so only the right-side items are hidden) */
[data-testid="stToolbarActions"], [data-testid="stToolbarActionButton"],
[data-testid="stMainMenu"], [data-testid="stAppDeployButton"], [data-testid="stStatusWidget"],
[data-testid="stDecoration"], #GithubIcon, .stAppDeployButton{display:none !important;}

/* cards */
[class*="st-key-card"], div[data-testid="stMetric"]{
  background:var(--cs-card); border-radius:18px !important; box-shadow:var(--cs-shadow);
}
[class*="st-key-card"]{padding:18px 20px !important;}
div[data-testid="stMetric"]{padding:14px 18px;}
[data-testid="stExpander"] details{background:#fff;border-radius:14px;}

/* buttons */
button[kind="primary"], [data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"]{
  background:linear-gradient(135deg,#0D9488 0%,#0F766E 100%) !important; border:0 !important;
  box-shadow:0 6px 16px -6px rgba(13,148,136,.55); transition:transform .12s ease, box-shadow .12s ease;
}
button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover{
  transform:translateY(-1px); box-shadow:0 10px 22px -8px rgba(13,148,136,.6);
}

button[kind="primary"]:disabled, [data-testid="stBaseButton-primary"]:disabled{
  background:#E2E8F0 !important; color:#94A3B8 !important; box-shadow:none !important; transform:none !important;
}

/* hero */
.cs-hero{position:relative;overflow:hidden;border-radius:24px;padding:30px 34px;color:#fff;margin-bottom:18px;
  background:radial-gradient(1200px 400px at 100% 0%,rgba(99,102,241,.55),transparent 60%),
             linear-gradient(135deg,#0F766E 0%,#0D9488 45%,#4F46E5 100%);
  box-shadow:0 20px 40px -24px rgba(15,118,110,.7);}
.cs-hero:after{content:"";position:absolute;right:-60px;top:-60px;width:240px;height:240px;border-radius:50%;
  background:rgba(255,255,255,.08);}
.cs-hero:before{content:"";position:absolute;right:120px;bottom:-90px;width:200px;height:200px;border-radius:50%;
  background:rgba(255,255,255,.06);}
.cs-hero .eyebrow{font-size:.78rem;letter-spacing:.14em;text-transform:uppercase;opacity:.85;font-weight:600;}
.cs-hero h1{color:#fff;font-size:2rem;margin:.2rem 0 .35rem 0;padding:0;line-height:1.2;}
.cs-hero p{opacity:.92;margin:0;font-size:1.02rem;max-width:760px;}
.cs-hero .chips{margin-top:14px;display:flex;gap:8px;flex-wrap:wrap;position:relative;z-index:1;}
.cs-hero .chip{background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.25);border-radius:999px;
  padding:5px 12px;font-size:.82rem;backdrop-filter:blur(6px);}

/* page header */
.cs-ph{display:flex;align-items:center;gap:14px;margin:0 0 14px 0;}
.cs-ph .ic{width:46px;height:46px;border-radius:14px;display:flex;align-items:center;justify-content:center;
  background:linear-gradient(135deg,#CCFBF1,#E0E7FF);color:#0F766E;font-size:26px;}
.cs-ph h2{margin:0;padding:0;font-size:1.6rem;color:var(--cs-ink);}
.cs-ph p{margin:0;color:var(--cs-muted);font-size:.95rem;}

/* stat card */
.cs-stat{background:#fff;border:1px solid var(--cs-line);border-radius:18px;padding:16px 18px;box-shadow:var(--cs-shadow);
  display:flex;gap:14px;align-items:center;height:100%;}
.cs-stat .ic{width:46px;height:46px;border-radius:14px;display:flex;align-items:center;justify-content:center;font-size:24px;flex:none;}
.cs-stat .lbl{color:var(--cs-muted);font-size:.8rem;font-weight:600;text-transform:uppercase;letter-spacing:.04em;}
.cs-stat .val{color:var(--cs-ink);font-size:1.55rem;font-weight:800;line-height:1.2;}
.cs-stat .sub{color:var(--cs-muted);font-size:.8rem;}

/* badges & avatars */
.cs-badge{display:inline-flex;align-items:center;gap:4px;border-radius:999px;padding:2px 10px;font-size:.75rem;font-weight:700;
  white-space:nowrap;}
.cs-avatar{border-radius:50%;display:inline-flex;align-items:center;justify-content:center;color:#fff;font-weight:700;flex:none;
  box-shadow:0 0 0 3px rgba(255,255,255,.9),0 4px 10px -4px rgba(15,23,42,.35);}
.cs-row{display:flex;align-items:center;gap:12px;}
.cs-name{font-weight:700;color:var(--cs-ink);font-size:1.02rem;line-height:1.25;}
.cs-meta{color:var(--cs-muted);font-size:.84rem;}
.cs-pill-row{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;}
.cs-kv{display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px dashed var(--cs-line);font-size:.92rem;}
.cs-kv span:first-child{color:var(--cs-muted);}
.cs-kv span:last-child{font-weight:600;color:var(--cs-ink);text-align:right;}
.cs-empty{text-align:center;padding:34px 10px;color:var(--cs-muted);}
.cs-empty .msr{font-size:44px;color:#94A3B8;}
.cs-empty .t{font-weight:700;color:#334155;margin-top:6px;}
.cs-note{font-size:.8rem;color:var(--cs-muted);}
.cs-alert{border-radius:16px;padding:16px 18px;border:1px solid;}

/* sidebar (also applied when .streamlit/config.toml is absent) */
section[data-testid="stSidebar"]{background:#0B1F3A !important;}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a span,
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] span,
section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"],
section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] *{color:#E2E8F0 !important;}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a:hover,
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a[aria-current="page"]{background:rgba(255,255,255,.08) !important;}
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] *{color:#94A3B8 !important;}
section[data-testid="stSidebar"] button[kind="secondary"], section[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]{
  background:#13294B !important; color:#E2E8F0 !important; border-color:#1E3A5F !important;}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] *, section[data-testid="stSidebar"] [data-testid="stLogoSpacer"] *{color:#E2E8F0 !important;}
section[data-testid="stSidebar"] .cs-user{display:flex;gap:12px;align-items:center;padding:12px;border-radius:16px;
  background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.08);margin-bottom:8px;}
section[data-testid="stSidebar"] .cs-user .n{color:#F8FAFC;font-weight:700;font-size:.95rem;line-height:1.2;}
section[data-testid="stSidebar"] .cs-user .r{color:#94A3B8;font-size:.78rem;text-transform:capitalize;}
section[data-testid="stSidebar"] .cs-brand{display:flex;align-items:center;gap:10px;margin:2px 0 14px 2px;}
section[data-testid="stSidebar"] .cs-brand .logo{width:38px;height:38px;border-radius:12px;display:flex;align-items:center;
  justify-content:center;background:linear-gradient(135deg,#14B8A6,#6366F1);color:#fff;font-size:22px;}
section[data-testid="stSidebar"] .cs-brand .t{color:#fff;font-weight:800;font-size:1.15rem;letter-spacing:-.01em;}
section[data-testid="stSidebar"] .cs-brand .s{color:#94A3B8;font-size:.72rem;}

/* auth page */
.cs-auth-hero{border-radius:28px;padding:40px 38px;color:#fff;min-height:560px;position:relative;overflow:hidden;
  background:radial-gradient(800px 380px at 0% 100%,rgba(20,184,166,.55),transparent 60%),
             radial-gradient(700px 380px at 100% 0%,rgba(99,102,241,.65),transparent 60%),#0B1F3A;}
.cs-auth-hero h1{color:#fff;font-size:2.4rem;line-height:1.15;margin:.6rem 0 .6rem 0;padding:0;}
.cs-auth-hero p.lead{color:#CBD5E1;font-size:1.05rem;max-width:520px;}
.cs-feat{display:flex;gap:12px;align-items:flex-start;margin-top:16px;}
.cs-feat .ic{width:38px;height:38px;border-radius:12px;background:rgba(255,255,255,.1);display:flex;align-items:center;
  justify-content:center;font-size:21px;color:#5EEAD4;flex:none;}
.cs-feat b{color:#F8FAFC;} .cs-feat div{color:#94A3B8;font-size:.9rem;}
.cs-trust{display:flex;gap:26px;margin-top:30px;}
.cs-trust .v{font-size:1.5rem;font-weight:800;color:#fff;} .cs-trust .l{color:#94A3B8;font-size:.78rem;}

/* chat */
[data-testid="stChatMessage"]{background:#fff;border-radius:16px;border:1px solid var(--cs-line);}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""))


def icon(name: str, size: int = 20, color: str | None = None) -> str:
    style = f"font-size:{size}px;" + (f"color:{color};" if color else "")
    return f'<span class="msr" style="{style}">{esc(name)}</span>'


def money(amount, decimals: int = 0) -> str:
    try:
        return f"{config.CURRENCY}{float(amount or 0):,.{decimals}f}"
    except (TypeError, ValueError):
        return f"{config.CURRENCY}0"


def initials(name: str) -> str:
    parts = [p for p in str(name or "?").replace("Dr.", "").split() if p]
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper() if parts else "?"


def avatar(name: str, color: str | None = None, size: int = 44) -> str:
    color = color or "#0D9488"
    return (
        f'<span class="cs-avatar" style="width:{size}px;height:{size}px;font-size:{int(size * 0.38)}px;'
        f'background:linear-gradient(135deg,{esc(color)},{esc(color)}CC);">{esc(initials(name))}</span>'
    )


def badge(text: str, tone: str = "gray", icon_name: str | None = None) -> str:
    bg, fg = TONES.get(tone, TONES["gray"])
    ic = icon(icon_name, 14, fg) if icon_name else ""
    return f'<span class="cs-badge" style="background:{bg};color:{fg};">{ic}{esc(text)}</span>'


def status_badge(status: str) -> str:
    return badge(str(status).replace("_", " ").title(), STATUS_TONE.get(status, "gray"))


def html_block(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def hero(title: str, subtitle: str = "", eyebrow: str = "", chips: Iterable[str] = ()) -> None:
    chip_html = "".join(f'<span class="chip">{esc(c)}</span>' for c in chips)
    html_block(
        f'<div class="cs-hero"><div class="eyebrow">{esc(eyebrow)}</div><h1>{esc(title)}</h1>'
        f'<p>{esc(subtitle)}</p>{f"<div class=chips>{chip_html}</div>" if chip_html else ""}</div>'
    )


def page_header(title: str, subtitle: str = "", icon_name: str = "dashboard") -> None:
    html_block(
        f'<div class="cs-ph"><div class="ic">{icon(icon_name, 26)}</div>'
        f'<div><h2>{esc(title)}</h2><p>{esc(subtitle)}</p></div></div>'
    )


def stat_card(label: str, value, icon_name: str, tone: str = "teal", sub: str = "") -> str:
    bg, fg = TONES.get(tone, TONES["teal"])
    return (
        f'<div class="cs-stat"><div class="ic" style="background:{bg};color:{fg};">{icon(icon_name, 24)}</div>'
        f'<div><div class="lbl">{esc(label)}</div><div class="val">{esc(value)}</div>'
        f'{f"<div class=sub>{esc(sub)}</div>" if sub else ""}</div></div>'
    )


def stat_row(cards: list[dict]) -> None:
    cols = st.columns(len(cards))
    for col, c in zip(cols, cards):
        with col:
            html_block(stat_card(c["label"], c["value"], c.get("icon", "insights"), c.get("tone", "teal"), c.get("sub", "")))


def person_row(name: str, color: str | None, line1: str = "", line2_html: str = "", size: int = 48) -> str:
    return (
        f'<div class="cs-row">{avatar(name, color, size)}<div><div class="cs-name">{esc(name)}</div>'
        f'<div class="cs-meta">{esc(line1)}</div>{line2_html}</div></div>'
    )


def kv(label: str, value) -> str:
    return f'<div class="cs-kv"><span>{esc(label)}</span><span>{esc(value if value not in (None, "") else "—")}</span></div>'


def empty(title: str, hint: str = "", icon_name: str = "inbox") -> None:
    html_block(f'<div class="cs-empty">{icon(icon_name, 44)}<div class="t">{esc(title)}</div><div>{esc(hint)}</div></div>')


def alert(title: str, body_md: str, tone: str = "red", icon_name: str = "emergency") -> None:
    bg, fg = TONES.get(tone, TONES["red"])
    html_block(
        f'<div class="cs-alert" style="background:{bg};border-color:{fg}33;">'
        f'<div style="display:flex;gap:10px;align-items:center;color:{fg};font-weight:800;font-size:1.1rem;">'
        f'{icon(icon_name, 26, fg)}{esc(title)}</div></div>'
    )
    if body_md:
        st.markdown(body_md)


def card(key: str, **kwargs):
    """Bordered white card. `key` must be unique on the page."""
    return st.container(border=True, key=f"card-{key}", **kwargs)


def section(title: str, caption: str = "") -> None:
    st.markdown(f"#### {title}")
    if caption:
        st.caption(caption)


def stars(rating: float | None) -> str:
    r = float(rating or 0)
    return f"★ {r:.1f}" if r else "New"


def style_fig(fig: go.Figure, height: int = 320, legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=36, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color="#334155", size=12),
        colorway=CHART_COLORS,
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title=None),
        hoverlabel=dict(bgcolor="#0F172A", font_color="#fff", bordercolor="#0F172A"),
        title=dict(font=dict(size=14, color="#0F172A")),
    )
    fig.update_xaxes(showgrid=False, linecolor="#E2E8F0", title=None)
    fig.update_yaxes(gridcolor="#EEF2F7", zeroline=False, title=None)
    return fig


def chart(fig: go.Figure, key: str | None = None) -> None:
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=key)


def medical_disclaimer() -> None:
    st.caption(
        f"⚕️ {config.APP_NAME} provides information and remote consultations; it is not a substitute for emergency care. "
        f"In an emergency call **{config.EMERGENCY_NUMBER}**."
    )
