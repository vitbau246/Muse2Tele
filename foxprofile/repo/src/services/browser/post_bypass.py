"""Muse2Tele: posting sites that skip the profile's proxy.

Tu dong dang bai (social_post: fanpage_post, tiktok_post, youtube_post, stats...) chay trong chinh trinh duyet
cua profile. Profile.post_direct chon trang dang bai nao (Facebook / TikTok / YouTube + Google) di thang bang IP may
tinh (mac dinh ca 3), con moi trang khac (Muse, ...) van qua proxy cua profile. Firefox (Juggler) bo qua proxy cho host co DUOI trung voi
mot muc trong danh sach (host.endsWith), nen "facebook.com" phu ca www./business./m.facebook.com.
"""

import os
import re

from ...models.profile import POST_SITES, Profile

# Env var the browser runner reads (comma-separated domain suffixes).
ENV_VAR = "FOXPROFILE_PROXY_BYPASS"

# Domains per posting site (Profile.post_direct picks which go direct).
SITE_DOMAINS = {
    # Facebook / Business Suite
    "fanpage": (
        "facebook.com",
        "fbcdn.net",
        "fb.com",
        "fbsbx.com",
        "facebook.net",
    ),
    # TikTok / TikTok Studio
    "tiktok": (
        "tiktok.com",
        "tiktokcdn.com",
        "tiktokcdn-us.com",
        "tiktokv.com",
        "tiktokw.us",
        "ttwstatic.com",
        "byteoversea.com",
        "ibytedtos.com",
        "ibyteimg.com",
        "tiktokcdn-eu.com",
        "muscdn.com",
    ),
    # YouTube / YouTube Studio and the Google account behind it (same IP for the whole Google session, Drive too)
    "youtube": (
        "youtube.com",
        "youtu.be",
        "ytimg.com",
        "googlevideo.com",
        "ggpht.com",
        "youtube-nocookie.com",
        "google.com",
        "google.com.vn",
        "gstatic.com",
        "googleapis.com",
        "googleusercontent.com",
    ),
}
POSTING_DOMAINS = tuple(d for site in POST_SITES for d in SITE_DOMAINS[site])


_DOMAIN_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")


def parse_domains(text: str | None) -> tuple[list[str], list[str]]:
    """Split a user list ("a.com, https://www.b.com/x
    *.c.net") into (domains, rejected items).

        Schemes, paths, ports and leading "*." / "." are dropped, case is folded and duplicates removed."""
    domains: list[str] = []
    bad: list[str] = []
    for raw in re.split(r"[\s,;]+", text or ""):
        item = raw.strip()
        if not item:
            continue
        host = re.sub(r"^[a-z][a-z0-9+.-]*://", "", item.lower())
        host = re.split(r"[/?#:]", host, maxsplit=1)[0].lstrip("*").lstrip(".")
        if not _DOMAIN_RE.match(host):
            bad.append(item)
        elif host not in domains:
            domains.append(host)
    return domains, bad


def post_bypass(profile: Profile) -> str:
    """Domains to send direct for this profile ("" = everything goes through the proxy as configured).

    The posting sites in post_direct go direct; the profile's own extra domains always do."""
    if not profile.proxy:
        return ""
    extra = parse_domains(profile.proxy_bypass)[0]
    base = [d for site in POST_SITES if site in profile.post_direct for d in SITE_DOMAINS[site]]
    return ",".join(base + [d for d in extra if d not in base])


def bypass_from_env() -> str:
    return os.environ.get(ENV_VAR, "").strip()
