"""Posting map for Muse2Tele auto-post. Kept in social_post/data/post_map.json:

    {"profiles": {"<profile>": {"fanpages": [{"id": "1234567890", "name": "Phim 365"}],
                                "tiktok": "handle", "youtube": "Handle", "max_per_day": 3, "hours": "11-13, 19-23",
                                "caption_lang": "en"}},
     "routes": {"<source profile>": {"fanpage": ["1234567890"], "tiktok": ["handle"], "youtube": ["Handle", "Other"]}},
     "channel_topics": {"fanpage:1234567890": ["meo-cam-3d"]}, "topic_labels": {"meo-cam-3d": "Mèo Cam 3D"},
     "topics_off": {"<source profile>": ["vit"]}}

"youtube_more" (optional) lists further YouTube channels of the same Google account: youtube_post.py switches channel.
The table (save_table) lets a source pick ANY channel any profile's account manages; the profile whose account
manages it then holds it automatically. Topics / tags belong to each channel: see topic_key() below. The posting map does not need a Muse team.

"profiles" lists the channels each profile HOLDS: the Facebook Pages its account manages, the TikTok account and the
YouTube channel logged in there. Posting to a channel always runs in the browser of the profile that holds it (so with
that profile's proxy / post_direct), and max_per_day, hours and caption_lang are the channel's own.
"routes" says where the videos queued for a profile go, per platform: any channels of any profiles. A profile without
a route (or a platform missing from its route) posts to the channels it holds itself, as before routes existed.

social_post/auto_post.py posts only to the Pages listed here (never to every Page the account
manages), at most max_per_day posts per Page / TikTok account / YouTube channel a day (0 = no limit), only inside
the hours (empty = any time), and never the same video twice to the same Page / account.
fanpage_post.py picks each Page by its ID and stops if the logged-in account does not manage it;
tiktok_post.py stops when the logged-in TikTok account is not the one listed. caption_lang: the
Muse team bot asks for a caption in that language for videos posted through this profile.
A Page ID, TikTok account or YouTube channel (handle without @, case kept, compared ignoring case)
is held by one profile only; a route may only name channels some profile holds.

"Check accounts" runs social_post/check_accounts.py for one profile in the background: it opens
the profile, lists the Pages the Facebook account manages and reads the TikTok account, without
posting, and writes social_post/data/account_check_<profile>.json.

The table is the owner's word: a channel the owner drops from the table is released even when topics were on it
(they follow to the channel that replaced it, else they go), and it is listed in "removed_channels"
({"tiktok:handle": "2026-12-04 18:00"}) so no tool (the account check's fill) maps it again; picking it again in the
table takes it off that list.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import unquote

from .logging import get_logger
from .upload_dirs import env_file

logger = get_logger("post_map")

FILE_NAME = "post_map.json"
MAX_PAGES = 30
MAX_PER_DAY = 100
CHECK_STALE_SECONDS = 15 * 60
PAGE_ID_RE = re.compile(r"^\d{5,25}$")
TIKTOK_RE = re.compile(r"^[a-z0-9._]{2,24}$")
# YouTube handles may use letters of any script (@QuỳnhCosmos); \w is Unicode-aware, youtube_handle() NFC-normalises.
YOUTUBE_RE = re.compile(r"^[\w.-]{3,30}$")
HOURS_RE = re.compile(r"^(\d{1,2})\s*-\s*(\d{1,2})$")


PLATFORMS = ("fanpage", "tiktok", "youtube")
# Caption languages. The posting map stands on its own (it works without a Muse team), so it keeps its own list.
LANGS = {
    "": "Mặc định (theo tin nhắn)",
    "vi": "Tiếng Việt",
    "en": "English",
    "zh": "中文",
    "ja": "日本語",
    "ko": "한국어",
    "th": "ไทย",
    "id": "Bahasa Indonesia",
}
MAX_YOUTUBE = 10
TOPIC_MAX = 60
REMOVED_KEY = "removed_channels"  # channels the owner dropped from the table: never filled in again by a tool
REMOVED_MAX = 300


class PostMapError(ValueError):
    """The posting map cannot be saved."""


@dataclass
class PostMap:
    file: str
    profiles: dict[str, dict] = field(default_factory=dict)
    installed: bool = False
    routes: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    tags: Tags = field(default_factory=lambda: Tags())
    auto_rules: list[dict] = field(default_factory=list)


def data_dir():
    return env_file().parent / "social_post" / "data"


def config_file():
    return data_dir() / FILE_NAME


def _safe(profile: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in profile)


def known_pages(profile: str) -> list[dict[str, str]]:
    """Pages fanpage_post.py last found for this profile (social_post/data/fb_pages_<profile>.json)."""
    try:
        raw = json.loads((data_dir() / f"fb_pages_{_safe(profile)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [
        {"id": str(p.get("asset_id")), "name": str(p.get("name") or "")}
        for p in raw if isinstance(p, dict) and p.get("asset_id")
    ]


def _cache(name: str, profile: str) -> dict:
    try:
        raw = json.loads((data_dir() / f"{name}_{_safe(profile)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def known_tiktok(profile: str) -> str:
    """TikTok account last seen logged in on this profile (check_accounts.py: tt_account_<profile>.json)."""
    return tiktok_handle(_cache("tt_account", profile).get("account"))


def known_youtube(profile: str) -> list[dict[str, str]]:
    """YouTube channels the profile's Google account manages (youtube_post.py --list-channels:
    yt_channels_<profile>.json): [{"name", "handle"}]."""
    out = []
    for c in _cache("yt_channels", profile).get("channels") or []:
        if isinstance(c, dict) and YOUTUBE_RE.match(str(c.get("handle") or "")):
            out.append({"name": str(c.get("name") or ""), "handle": str(c["handle"])})
    return out


def tiktok_handle(raw: object) -> str:
    """'@Abc.Def', 'https://www.tiktok.com/@abc.def?lang=vi' -> 'abc.def'."""
    text = str(raw or "").strip()
    m = re.search(r"tiktok\.com/@([^/?#\s]+)", text)
    return (m.group(1) if m else text).lstrip("@").strip().lower()


def youtube_handle(raw: object) -> str:
    """'@LongTamHoRong', 'https://www.youtube.com/@LongTamHoRong/videos' -> 'LongTamHoRong' (case kept)."""
    text = unicodedata.normalize("NFC", unquote(str(raw or "").strip()))
    m = re.search(r"youtube\.com/@([^/?#\s]+)", text, re.IGNORECASE)
    return (m.group(1) if m else text).lstrip("@").strip()


def page_ids(raw: object) -> list[str]:
    """Page IDs from a list or from text separated by commas, spaces or new lines; Facebook
    links like facebook.com/profile.php?id=123 are read too."""
    items = raw if isinstance(raw, list) else re.split(r"[\s,;]+", str(raw or ""))
    out: list[str] = []
    for item in items:
        text = str(item.get("id") if isinstance(item, dict) else item).strip()
        m = re.search(r"[?&](?:id|asset_id)=(\d+)", text)
        text = m.group(1) if m else text
        if text and text not in out:
            out.append(text)
    return out


def hours(raw: object) -> str:
    """'8-11,19 - 23' -> '8-11, 19-23'; '' = any time. Raises PostMapError on a bad range.
    A range runs from the start hour up to (not including) the end hour; 22-2 crosses midnight."""
    out = []
    for part in [p for p in re.split(r"[,;]+", str(raw or "")) if p.strip()]:
        m = HOURS_RE.match(part.strip())
        if not m or not (0 <= int(m.group(1)) <= 23 and 0 <= int(m.group(2)) <= 24) or m.group(1) == m.group(2):
            raise PostMapError(f"Posting hours must look like 11-13, 19-23 (got {part.strip()[:20]})")
        out.append(f"{int(m.group(1))}-{int(m.group(2))}")
    return ", ".join(out)


def _clean(raw: object) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for name, item in (raw.items() if isinstance(raw, dict) else []):
        if not isinstance(item, dict):
            continue
        pages = [
            {"id": str(p.get("id")), "name": str(p.get("name") or "")}
            for p in item.get("fanpages") or [] if isinstance(p, dict) and PAGE_ID_RE.match(str(p.get("id")))
        ]
        tiktok = tiktok_handle(item.get("tiktok"))
        tiktok = tiktok if TIKTOK_RE.match(tiktok) else ""
        youtube = youtube_handle(item.get("youtube"))
        youtube = youtube if YOUTUBE_RE.match(youtube) else ""
        more: list[str] = []
        listed_more = item.get("youtube_more") if isinstance(item.get("youtube_more"), list) else []
        for raw_yt in listed_more:
            handle = youtube_handle(raw_yt)
            if YOUTUBE_RE.match(handle) and handle.lower() not in {h.lower() for h in [youtube, *more]}:
                more.append(handle)
        if more and not youtube:
            youtube, more = more[0], more[1:]
        try:
            per_day = min(MAX_PER_DAY, max(0, int(item.get("max_per_day") or 0)))
        except (TypeError, ValueError):
            per_day = 0
        try:
            span = hours(item.get("hours"))
        except PostMapError:
            span = ""
        lang = str(item.get("caption_lang") or "")
        if str(name).strip() and (pages or tiktok or youtube or per_day or span or lang in LANGS and lang):
            out[str(name).strip()] = {"fanpages": pages, "tiktok": tiktok, "youtube": youtube,
                                      "max_per_day": per_day, "hours": span, "caption_lang": lang if lang in LANGS else ""}
            if more:
                out[str(name).strip()]["youtube_more"] = more
    return out


# ---------- every channel an account manages (held or not) ----------


def known_channels(profile: str) -> dict[str, list[dict[str, str]]]:
    """Channels the profile's accounts manage, from the last scans: platform -> [{"key", "name"}]."""
    tiktok = known_tiktok(profile)
    return {
        "fanpage": [{"key": p["id"], "name": p["name"]} for p in known_pages(profile) if PAGE_ID_RE.match(p["id"])],
        "tiktok": [{"key": tiktok, "name": ""}] if TIKTOK_RE.match(tiktok) else [],
        "youtube": [{"key": c["handle"], "name": c["name"]} for c in known_youtube(profile)],
    }


def inventory(names: list[str], profiles: dict[str, dict]) -> dict[str, list[dict[str, str]]]:
    """Every channel a route may pick: the ones held in the map and the ones any profile's account manages.
    platform -> [{"key", "name", "holder", "held"}]; a channel held in the map is listed once, with its holder;
    one only seen on accounts is listed once per profile that manages it."""
    out: dict[str, list[dict[str, str]]] = {p: [] for p in PLATFORMS}
    seen: set[tuple[str, str]] = set()
    page_names = {p["id"]: p.get("name", "") for e in profiles.values() for p in e.get("fanpages") or []}
    for name in sorted(profiles):
        for platform, keys in held(profiles[name]).items():
            for key in keys:
                out[platform].append({"key": key, "name": page_names.get(key, "") if platform == "fanpage" else "",
                                      "holder": name, "held": True})
                seen.add((platform, key.lower()))
    known = {name: known_channels(name) for name in sorted(set(names))}
    for platform in PLATFORMS:
        for item in out[platform]:  # names from the scans for held channels too
            if not item["name"]:
                item["name"] = next((c["name"] for k in known.values() for c in k[platform]
                                     if c["key"].lower() == item["key"].lower() and c["name"]), "")
        for name, chans in known.items():
            for c in chans[platform]:
                if (platform, c["key"].lower()) not in seen:
                    out[platform].append({"key": c["key"], "name": c["name"], "holder": name, "held": False})
    return out


# ---------- topics / tags: each CHANNEL carries its own topics ----------
# "channel_topics": {"fanpage:123": ["meo-cam-3d"], "youtube:Handle": [...], "tiktok:acc": [...]},
# "topic_labels": {"meo-cam-3d": "Mèo Cam 3D"}, "topics_off": {"<source>": ["vit"]}.
# The Muse writes the topic in each video's post kit. A video of topic T goes to every channel tagged T (on the
# platforms its profile auto-posts to). No channel tagged T yet: the Telegram bot asks the owner which channels get the
# tag, or "do not post" (topics_off of that source). Removing the tag from every channel makes the bot ask again.
# A Page, TikTok account or YouTube channel with a tag stays held (its holder's browser posts there).


def topic_key(raw: object) -> str:
    """'Mèo Cam 3D!' -> 'meo-cam-3d' (no accents, lower case, words joined by '-'). Same as social_post/post_routes."""
    text = unicodedata.normalize("NFKD", str(raw or "").replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:TOPIC_MAX].strip("-")


def tag_key(raw: object) -> str:
    """Key of a channel tag. A plain topic as topic_key(); a tag may also be a PATTERN that covers more topics:
    'Long Tâm *' -> 'long-tam*' (every topic starting with long-tam), '*' (every topic), '?' (one character).
    Same as social_post/post_routes.tag_key."""
    parts = re.split(r"([*?])", str(raw or ""))
    out = "".join(p if p in ("*", "?") else topic_key(p) for p in parts)
    return re.sub(r"-*([*?])-*", r"\1", out).strip("-")[:TOPIC_MAX]


def tag_hit(tag: str, topic: str) -> bool:
    """Does the channel tag (a topic key or a pattern) cover this topic key?"""
    if not tag or not topic:
        return False
    return fnmatch.fnmatchcase(topic, tag) if ("*" in tag or "?" in tag) else tag == topic


def channel_id(platform: str, key: str) -> str:
    """'youtube:Handle' (key as held, case kept)."""
    return f"{platform}:{key}"


@dataclass
class Tags:
    channels: dict[str, list[str]] = field(default_factory=dict)  # channel id -> topic keys
    labels: dict[str, str] = field(default_factory=dict)  # topic key -> label
    off: dict[str, list[str]] = field(default_factory=dict)  # source -> topic keys not posted


def _clean_tags(raw: dict, profiles: dict[str, dict]) -> Tags:
    """Tags of held channels only, from the file (also reads the old per-source "topics" layout)."""
    owner = holders(profiles)
    out = Tags()
    labels: dict[str, str] = {}

    def add(platform: str, key: object, topic: object, label: object = "") -> None:
        found = owner.get((platform, channel_key(platform, key).lower())) if platform in PLATFORMS else None
        t = tag_key(topic)  # a channel tag may be a pattern ("long-tam*", "*")
        if not found or not t:
            return
        lst = out.channels.setdefault(channel_id(platform, found[1]), [])
        if t not in lst:
            lst.append(t)
        if str(label or "").strip():
            labels.setdefault(t, str(label).strip()[:TOPIC_MAX])

    def off(source: object, topic: object) -> None:
        t, source = topic_key(topic), str(source).strip()
        if t and source and t not in out.off.setdefault(source, []):
            out.off[source].append(t)

    raw_labels = raw.get("topic_labels") if isinstance(raw.get("topic_labels"), dict) else {}
    for t, label in raw_labels.items():
        if tag_key(t) and str(label or "").strip():
            labels[tag_key(t)] = str(label).strip()[:TOPIC_MAX]
    raw_tags = raw.get("channel_topics") if isinstance(raw.get("channel_topics"), dict) else {}
    for cid, items in raw_tags.items():
        platform, _, key = str(cid).partition(":")
        for t in items if isinstance(items, list) else []:
            add(platform, key, t)
    raw_off = raw.get("topics_off") if isinstance(raw.get("topics_off"), dict) else {}
    for source, items in raw_off.items():
        for t in items if isinstance(items, list) else []:
            off(source, t)
    old = raw.get("topics") if isinstance(raw.get("topics"), dict) else {}  # layout of 2026-11-19 morning
    for source, items in old.items():
        for t, item in (items.items() if isinstance(items, dict) else []):
            if not isinstance(item, dict):
                continue
            chans = [(p, k) for p in PLATFORMS for k in (item.get(p) or []) if isinstance(item.get(p), list)]
            for p, k in chans:
                add(p, k, t, item.get("label"))
            if not chans:
                off(source, t)
                if item.get("label"):
                    labels.setdefault(topic_key(t), str(item["label"])[:TOPIC_MAX])
    out.channels = {c: ts for c, ts in out.channels.items() if ts}
    out.off = {s: ts for s, ts in out.off.items() if ts}
    used = {t for ts in out.channels.values() for t in ts} | {t for ts in out.off.values() for t in ts}
    out.labels = {t: labels.get(t) or t for t in sorted(used)}
    return out


def _tags_raw(tags: Tags) -> dict:
    return {"channel_topics": tags.channels, "topic_labels": tags.labels, "topics_off": tags.off}


# ---------- auto-approve rules: approve a topic / tag once, then videos that pass the bot score post by themselves ----
# "auto_rules": [{"id": "A1", "profile": "Muse2" | "*", "label": "Long Tâm", "match": ["long-tam*", "#longtam"],
#                 "exclude": ["*-review"], "min": 8, "on": true}]
# muse_telebot reads them before sending an approval card (social_post/post_routes.load_auto_rules): a video whose
# post kit topic or hashtag matches a rule, and whose bot score (0-10, measured with ffmpeg) is at least "min", is
# approved without a card. Patterns as tag_key(); "#tag" matches a hashtag. The bot keeps the counters itself.

AUTO_MIN_DEFAULT = 8
AUTO_RULES_MAX = 100
AUTO_PATTERNS_MAX = 30
AUTO_ID_RE = re.compile(r"^A\d{1,4}$")


def auto_pattern(raw: object) -> str:
    """'#Long Tâm' -> '#longtam' (hashtag), 'Long Tâm *' -> 'long-tam*' (topic or pattern), '' if nothing left."""
    raw = str(raw or "").strip()
    if raw.startswith("#"):
        key = topic_key(raw[1:]).replace("-", "")
        return "#" + key if key else ""
    return tag_key(raw)


def _patterns(raw: object) -> list[str]:
    """'long-tam*, #longtam' (comma / semicolon / new line between patterns) or a list -> patterns."""
    if isinstance(raw, str):
        items: list = re.split(r"[,;\n]+", raw)
    else:
        items = raw if isinstance(raw, list) else []
    out: list[str] = []
    for item in items:
        p = auto_pattern(item)
        if p and p not in out:
            out.append(p)
    return out[:AUTO_PATTERNS_MAX]


def clean_auto_rules(raw: object, strict: bool = False) -> list[dict]:
    """Rules as saved: unknown fields dropped, patterns normalised, missing ids given. strict: raise on a bad rule
    (a rule with no pattern, a score outside 0-10) instead of dropping it."""
    out: list[dict] = []
    used: set[str] = set()
    items = list(raw.values()) if isinstance(raw, dict) else raw if isinstance(raw, list) else []
    for n, item in enumerate(items, 1):
        if not isinstance(item, dict):
            continue
        match = _patterns(item.get("match"))
        label = str(item.get("label") or "").strip()[:TOPIC_MAX]
        name = label or n
        if not match:
            if strict:
                raise PostMapError(f"Auto-approve rule {name}: needs a topic / #tag pattern")
            continue
        try:
            low = float(item.get("min", AUTO_MIN_DEFAULT))
        except (TypeError, ValueError):
            low = -1
        if not 0 <= low <= 10:
            if strict:
                raise PostMapError(f"Auto-approve rule {name}: the score must be between 0 and 10")
            low = AUTO_MIN_DEFAULT
        rid = str(item.get("id") or "").strip().upper()
        if not AUTO_ID_RE.match(rid) or rid in used:
            rid = ""
        out.append(
            {
                "id": rid,
                "profile": str(item.get("profile") or "*").strip() or "*",
                "label": label or match[0],
                "match": match,
                "exclude": _patterns(item.get("exclude")),
                "min": int(low) if low == int(low) else low,
                "on": bool(item.get("on", True)),
            }
        )
        if rid:
            used.add(rid)
    for rule in out:  # new rules: next free A<n>
        if not rule["id"]:
            n = 1
            while f"A{n}" in used:
                n += 1
            rule["id"] = f"A{n}"
            used.add(rule["id"])
    if strict and len(out) > AUTO_RULES_MAX:
        raise PostMapError(f"At most {AUTO_RULES_MAX} auto-approve rules")
    return out[:AUTO_RULES_MAX]


def tagged(tags: Tags) -> dict[str, list[str]]:
    """platform -> channel keys that carry at least one topic (they must stay held)."""
    out: dict[str, list[str]] = {p: [] for p in PLATFORMS}
    for cid in tags.channels:
        platform, _, key = cid.partition(":")
        if platform in out:
            out[platform].append(key)
    return out


def topic_channels(tags: Tags, topic: object) -> dict[str, list[str]]:
    """platform -> channel keys whose tags cover this topic (a tag may be a pattern)."""
    t = topic_key(topic)
    out: dict[str, list[str]] = {p: [] for p in PLATFORMS}
    for cid, topics in tags.channels.items():
        platform, _, key = cid.partition(":")
        if t and any(tag_hit(x, t) for x in topics) and platform in out:
            out[platform].append(key)
    return out


# ---------- routes: source profile -> channels of any profile ----------


def held(entry: dict) -> dict[str, list[str]]:
    """Channel keys a map entry holds, per platform: Page IDs, the TikTok handle, the YouTube handle."""
    return {
        "fanpage": [str(p["id"]) for p in entry.get("fanpages") or []],
        "tiktok": [entry["tiktok"]] if entry.get("tiktok") else [],
        "youtube": ([entry["youtube"]] if entry.get("youtube") else []) + list(entry.get("youtube_more") or []),
    }


def channel_key(platform: str, raw: object) -> str:
    """Canonical key of a channel as routes store it ('' if it cannot be one)."""
    if platform == "fanpage":
        ids = page_ids([raw])
        return ids[0] if ids and PAGE_ID_RE.match(ids[0]) else ""
    if platform == "tiktok":
        key = tiktok_handle(raw)
        return key if TIKTOK_RE.match(key) else ""
    key = youtube_handle(raw)
    return key if YOUTUBE_RE.match(key) else ""


def holders(profiles: dict[str, dict]) -> dict[tuple[str, str], tuple[str, str]]:
    """(platform, key compared ignoring case) -> (profile holding it, key as stored)."""
    out = {}
    for name, entry in profiles.items():
        for platform, keys in held(entry).items():
            for key in keys:
                out[(platform, key.lower())] = (name, key)
    return out


def destinations(profiles: dict[str, dict], routes: dict, source: str) -> dict[str, list[tuple[str, str]]]:
    """Where videos queued for source go: platform -> [(channel key, profile holding it)]."""
    owner = holders(profiles)
    own = held(profiles.get(source) or {})
    route = routes.get(source) or {}
    out: dict[str, list[tuple[str, str]]] = {}
    for platform in PLATFORMS:
        keys = route[platform] if platform in route else own[platform]
        out[platform] = [owner[(platform, k.lower())][::-1] for k in keys if (platform, k.lower()) in owner]
    return out


def _clean_routes(raw: object, profiles: dict[str, dict], strict: bool = False) -> dict[str, dict[str, list[str]]]:
    """Routes naming held channels only. A platform equal to the source's own channels is left out (= default).
    strict: raise PostMapError on anything wrong instead of dropping it."""
    owner = holders(profiles)
    out: dict[str, dict[str, list[str]]] = {}
    for source, route in raw.items() if isinstance(raw, dict) else []:
        source = str(source).strip()
        if not source or not isinstance(route, dict):
            continue
        own = held(profiles.get(source) or {})
        clean: dict[str, list[str]] = {}
        for platform, items in route.items():
            if platform not in PLATFORMS:
                if strict:
                    raise PostMapError(f"{source}: unknown platform {str(platform)[:20]}")
                continue
            keys: list[str] = []
            listed = items if isinstance(items, list) else re.split(r"[\s,;]+", str(items or ""))
            for item in listed:
                key = channel_key(platform, item)
                if not key:
                    if strict and str(item).strip():
                        raise PostMapError(f"{source}: not a {platform} channel: {str(item)[:40]}")
                    continue
                found = owner.get((platform, key.lower()))
                if not found:
                    if strict:
                        raise PostMapError(f"{source} → {platform} {key}: no profile holds this channel")
                    continue
                if found[1] not in keys:
                    keys.append(found[1])
            if [k.lower() for k in keys] != [k.lower() for k in own[platform]]:
                clean[platform] = keys
        if clean:
            out[source] = clean
    return out


def _carry_routes(old: PostMap, profiles: dict[str, dict]) -> dict:
    """Routes kept when the map is saved without them (rebrand.py, check fills): a channel that was replaced (its
    holder now holds exactly one new channel on that platform, e.g. a new Page / YouTube channel) is followed."""
    old_owner = holders(old.profiles)
    out: dict[str, dict[str, list[str]]] = {}
    for source, route in old.routes.items():
        out[source] = {}
        for platform, keys in route.items():
            moved = []
            for key in keys:
                host = old_owner.get((platform, key.lower()), ("", ""))[0]
                now = held(profiles.get(host) or {})[platform]
                before = {k.lower() for k in held(old.profiles.get(host) or {})[platform]}
                new = [k for k in now if k.lower() not in before]
                if key.lower() in {k.lower() for k in now}:
                    moved.append(key)
                elif len(new) == 1:
                    logger.info("Route %s -> %s %s follows to %s", source, platform, key, new[0])
                    moved.append(new[0])
                else:
                    logger.warning("Route %s -> %s %s dropped: no profile holds it any more", source, platform, key)
            out[source][platform] = moved
    return out


def _check_langs(profiles: dict[str, dict], routes: dict) -> None:
    """One caption language per source: its Muse writes one caption set for every channel the video goes to."""
    for source in sorted(set(profiles) | set(routes)):
        hosts = {h for dest in destinations(profiles, routes, source).values() for _, h in dest}
        langs = {(profiles.get(h) or {}).get("caption_lang") for h in hosts} - {"", None}
        if len(langs) > 1:
            raise PostMapError(
                f"{source} posts to channels with different caption languages ({', '.join(sorted(langs))}); "
                "give those profiles the same caption language"
            )


def caption_lang(profiles: dict[str, dict], routes: dict, source: str) -> str:
    """Caption language for videos queued for source: the language of the channels they go to."""
    hosts = [h for dest in destinations(profiles, routes, source).values() for _, h in dest]
    for host in hosts or [source]:
        lang = (profiles.get(host) or {}).get("caption_lang") or ""
        if lang:
            return lang
    return ""


def _read_raw() -> dict:
    try:
        raw = json.loads(config_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    return raw if isinstance(raw, dict) else {}


def removed_channels(raw: dict | None = None) -> dict[str, str]:
    """Channels the owner dropped from the table: '<platform>:<key>' -> when."""
    raw = _read_raw() if raw is None else raw
    items = raw.get(REMOVED_KEY) if isinstance(raw.get(REMOVED_KEY), dict) else {}
    return {str(k): str(v) for k, v in items.items() if str(k).partition(":")[0] in PLATFORMS}


def _drop_removed(removed: dict[str, str], keys: set[tuple[str, str]]) -> dict[str, str]:
    """The list without the channels in keys ((platform, key lower case)): mapped again, so wanted again."""
    return {c: at for c, at in removed.items() if (c.partition(":")[0], c.partition(":")[2].lower()) not in keys}


def current() -> PostMap:
    path = config_file()
    raw = _read_raw()
    profiles = _clean(raw.get("profiles"))
    return PostMap(
        file=str(path),
        profiles=profiles,
        installed=path.parent.parent.is_dir(),
        routes=_clean_routes(raw.get("routes"), profiles),
        tags=_clean_tags(raw, profiles),
        auto_rules=clean_auto_rules(raw.get("auto_rules")),
    )


def _carry_tags(old: PostMap, profiles: dict[str, dict]) -> Tags:
    """Tags kept when the map is saved by another tool: a replaced channel (rebrand: new handle) keeps its tags."""
    pseudo = {cid: {cid.partition(":")[0]: [cid.partition(":")[2]]} for cid in old.tags.channels}
    moved = _carry_routes(PostMap(file=old.file, profiles=old.profiles, routes=pseudo), profiles)
    chans: dict[str, list[str]] = {}
    for cid, route in moved.items():
        for platform, keys in route.items():
            for key in keys:
                chans.setdefault(channel_id(platform, key), []).extend(old.tags.channels[cid])
    return Tags(channels=chans, labels=dict(old.tags.labels), off={s: list(t) for s, t in old.tags.off.items()})


def _youtubes(item: dict) -> list[str]:
    """YouTube handles of a profiles entry: "youtube" (text or list) then "youtube_more"."""
    raw = item.get("youtube")
    listed = list(raw) if isinstance(raw, list) else [raw] if raw else []
    listed += list(item.get("youtube_more") or []) if isinstance(item.get("youtube_more"), list) else []
    out: list[str] = []
    for one in listed:
        handle = youtube_handle(one)
        if handle and handle.lower() not in {h.lower() for h in out}:
            out.append(handle)
    return out


def save(
    profiles: dict[str, dict],
    routes: dict | None = None,
    tags: Tags | None = None,
    auto_rules: list | None = None,
    removed: dict[str, str] | None = None,
) -> PostMap:
    """profiles: name -> {"fanpages": IDs (list or text), "tiktok": handle or link,
    "youtube": channel handle or link (or a list: a Google account can hold several channels), "youtube_more",
    "max_per_day", "hours", "caption_lang"}. Page names are filled in from the Pages last found for that profile.
    routes: source -> {platform: [channel keys or links]}, checked strictly; None keeps the saved routes.
    tags: the topics of each channel (Tags); None keeps the saved ones (following renamed channels).
    auto_rules: auto-approve rules (clean_auto_rules, checked strictly); None keeps the saved ones.
    removed: channels the owner dropped (removed_channels); None keeps the saved list. A channel held after the save
    leaves the list either way."""
    rules = None if auto_rules is None else clean_auto_rules(auto_rules, strict=True)
    old = current()
    old_names = {p["id"]: p.get("name", "") for e in old.profiles.values() for p in e.get("fanpages") or []}
    clean: dict[str, dict] = {}
    owner_page: dict[str, str] = {}
    owner_tiktok: dict[str, str] = {}
    owner_youtube: dict[str, str] = {}
    for name, item in (profiles or {}).items():
        name = str(name).strip()
        if not name or not isinstance(item, dict):
            continue
        ids = page_ids(item.get("fanpages"))
        if len(ids) > MAX_PAGES:
            raise PostMapError(f"{name}: at most {MAX_PAGES} Pages")
        bad = [i for i in ids if not PAGE_ID_RE.match(i)]
        if bad:
            raise PostMapError(f"{name}: not a Page ID (digits only): {', '.join(bad)[:80]}")
        tiktok = tiktok_handle(item.get("tiktok"))
        if tiktok and not TIKTOK_RE.match(tiktok):
            raise PostMapError(f"{name}: not a TikTok username: {tiktok[:40]}")
        youtubes = _youtubes(item)
        for youtube in youtubes:
            if not YOUTUBE_RE.match(youtube):
                raise PostMapError(f"{name}: not a YouTube channel handle: {youtube[:40]}")
        if len(youtubes) > MAX_YOUTUBE:
            raise PostMapError(f"{name}: at most {MAX_YOUTUBE} YouTube channels")
        try:
            per_day = int(item.get("max_per_day") or 0)
        except (TypeError, ValueError):
            raise PostMapError(f"{name}: posts per day must be a whole number") from None
        if not 0 <= per_day <= MAX_PER_DAY:
            raise PostMapError(f"{name}: posts per day must be between 0 and {MAX_PER_DAY}")
        span = hours(item.get("hours"))
        lang = str(item.get("caption_lang") or "")
        if lang not in LANGS:
            raise PostMapError(f"{name}: unknown caption language {lang[:10]}")
        for i in ids:
            if i in owner_page:
                raise PostMapError(f"Page {i} is mapped to both {owner_page[i]} and {name}")
            owner_page[i] = name
        if tiktok:
            if tiktok in owner_tiktok:
                raise PostMapError(f"TikTok @{tiktok} is mapped to both {owner_tiktok[tiktok]} and {name}")
            owner_tiktok[tiktok] = name
        for youtube in youtubes:
            key = youtube.lower()
            if key in owner_youtube:
                raise PostMapError(f"YouTube @{youtube} is mapped to both {owner_youtube[key]} and {name}")
            owner_youtube[key] = name
        if not (ids or tiktok or youtubes or per_day or span or lang):
            continue
        given = {str(p.get("id")): str(p.get("name") or "") for p in item.get("fanpages") or []
                 if isinstance(p, dict)} if isinstance(item.get("fanpages"), list) else {}
        names = {**old_names, **{k: v for k, v in given.items() if v},
                 **{p["id"]: p["name"] for p in known_pages(name) if p["name"]}}
        clean[name] = {"fanpages": [{"id": i, "name": names.get(i, "")} for i in ids], "tiktok": tiktok,
                       "youtube": youtubes[0] if youtubes else "", "max_per_day": per_day, "hours": span,
                       "caption_lang": lang}
        if youtubes[1:]:
            clean[name]["youtube_more"] = youtubes[1:]
    if routes is None:
        clean_routes = _clean_routes(_carry_routes(old, clean), clean)
    else:
        clean_routes = _clean_routes(routes, clean, strict=True)
    clean_tags = _clean_tags(_tags_raw(_carry_tags(old, clean) if tags is None else tags), clean)
    _check_langs(clean, clean_routes)
    path = config_file()
    if not path.parent.parent.is_dir():
        raise PostMapError(f"social_post folder not found: {path.parent.parent}")
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = _read_raw()  # keep keys other tools add to the file
    tmp = path.with_name(path.name + ".tmp")
    raw.pop("topics", None)  # old per-source layout, now in channel_topics / topics_off
    data = {**raw, "profiles": clean, "routes": clean_routes, **_tags_raw(clean_tags)}
    if rules is not None:
        data["auto_rules"] = rules
    gone = _drop_removed(removed_channels(raw) if removed is None else removed, set(holders(clean)))
    gone = dict(sorted(gone.items(), key=lambda kv: kv[1])[-REMOVED_MAX:])
    if gone:
        data[REMOVED_KEY] = gone
    else:
        data.pop(REMOVED_KEY, None)
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    logger.info("Posting map saved to %s (%d profiles, %d routes, %d tagged channels)", path, len(clean),
                len(clean_routes), len(clean_tags.channels))
    return current()


# ---------- the table: per source, channels of ANY account; holders follow from the picks ----------


def save_table(
    names: list[str],
    settings: dict[str, dict],
    routes: dict[str, dict[str, list]],
    tags_removed: list | None = None,
    tags_added: list | None = None,
    off_removed: list | None = None,
    auto_rules: list | None = None,
) -> PostMap:
    """Save the posting table. Each source picks its channels per platform from every channel any profile's
    account manages, not only the ones already held:

    names: every profile name (to look up the channels each account manages).
    settings: profile -> {"max_per_day", "hours", "caption_lang"} for the channels that profile holds.
    routes: source -> {platform: [key or {"key", "holder"}]}, explicit per platform (a platform left out: nothing).
        "holder" says which profile's browser posts there; without it the channel keeps its holder, else goes to a
        profile whose account manages it, else to the source itself (a channel typed by hand).
    tags_removed: [[platform, key, topic]] topics taken off a channel (no channel left with it: the bot asks again).
    tags_added: [[platform, key, label(, holder)]] topics put on a channel (any channel an account manages).
    off_removed: [[source, topic]] "not posted" topics to forget (the bot asks again).
    auto_rules: the whole list of auto-approve rules (clean_auto_rules); None keeps the saved ones.
    A tag may be a pattern ("long-tam*" covers every topic starting with long-tam, "*" every topic): tag_key().

    A channel is held only while some route or topic posts to it, or a rebrand of it runs; a profile holds one TikTok
    account at most. The table is the owner's word: a profile's own channel taken out of its column, or a TikTok
    account replaced by a new pick, is dropped even with topics on it (see below) and listed in removed_channels."""
    names = [str(n).strip() for n in names if str(n).strip()]
    old = current()
    old_owner = holders(old.profiles)
    known = {n: known_channels(n) for n in names}
    tags = Tags(channels={c: list(t) for c, t in old.tags.channels.items()}, labels=dict(old.tags.labels),
                off={s: list(t) for s, t in old.tags.off.items()})
    for item in tags_removed or []:
        platform, key, topic = (list(item) + ["", "", ""])[:3]
        found = old_owner.get((platform, channel_key(platform, key).lower()))
        cid = channel_id(platform, found[1]) if found else ""
        if cid in tags.channels:
            tags.channels[cid] = [t for t in tags.channels[cid] if t != tag_key(topic)]
    for item in off_removed or []:
        source, topic = (list(item) + ["", ""])[:2]
        if source in tags.off:
            tags.off[source] = [t for t in tags.off[source] if t != topic_key(topic)]
    held_now: dict[str, dict[str, list[str]]] = {}
    assigned: dict[tuple[str, str], str] = {}
    page_names: dict[str, str] = {}

    def manages(name: str, platform: str, key: str) -> bool:
        return any(c["key"].lower() == key.lower() for c in known.get(name, {}).get(platform, []))

    def place(platform: str, key: str, hint: str, source: str) -> str:
        """Profile holding the channel (assigned once, the first pick wins)."""
        low = key.lower()
        if (platform, low) in assigned:
            return assigned[(platform, low)]
        if hint and hint in names:
            holder = hint
        elif (platform, low) in old_owner:
            holder = old_owner[(platform, low)][0]
        else:
            holder = next((n for n in [source, *sorted(names)] if manages(n, platform, key)), source)
        assigned[(platform, low)] = holder
        lst = held_now.setdefault(holder, {p: [] for p in PLATFORMS})[platform]
        if (platform, low) in old_owner:
            key = old_owner[(platform, low)][1]
        else:  # keep the case the account shows (YouTube handles)
            key = next((c["key"] for c in known.get(holder, {}).get(platform, []) if c["key"].lower() == low), key)
        lst.append(key)
        return holder

    clean_routes: dict[str, dict[str, list[str]]] = {}
    for source, route in (routes or {}).items():
        source = str(source).strip()
        if not source or not isinstance(route, dict):
            continue
        out: dict[str, list[str]] = {}
        for platform in PLATFORMS:
            keys: list[str] = []
            for item in route.get(platform) or []:
                raw, hint = (item.get("key"), str(item.get("holder") or "")) if isinstance(item, dict) else (item, "")
                key = channel_key(platform, raw)
                if not key:
                    if str(raw or "").strip():
                        raise PostMapError(f"{source}: not a {platform} channel: {str(raw)[:40]}")
                    continue
                if isinstance(item, dict) and item.get("name"):
                    page_names[key] = str(item["name"])
                holder = place(platform, key, hint, source)
                key = next((k for k in held_now[holder][platform] if k.lower() == key.lower()), key)
                if key.lower() not in {k.lower() for k in keys}:
                    keys.append(key)
            out[platform] = keys
        clean_routes[source] = out
    # topics put on channels (from the table): the channel gets held like a route pick
    for item in tags_added or []:
        platform, key, label, hint = (list(item) + ["", "", "", ""])[:4]
        key, t = channel_key(str(platform), key) if platform in PLATFORMS else "", tag_key(label)
        if not key or not t:
            raise PostMapError(f"Not a topic for a channel: {str(item)[:60]}")
        hint = str(hint or "")
        if not hint and (platform, key.lower()) not in old_owner and not any(manages(n, platform, key) for n in names):
            raise PostMapError(f"{platform} {key}: no profile holds or manages this channel")
        holder = place(platform, key, hint, hint)
        key = next((k for k in held_now[holder][platform] if k.lower() == key.lower()), key)
        lst = tags.channels.setdefault(channel_id(platform, key), [])
        if t not in lst:
            lst.append(t)
        tags.labels.setdefault(t, str(label).strip()[:TOPIC_MAX])
    # The owner's word wins over what kept a channel held before (its topics, a rebrand):
    # - a profile's OWN channel taken out of that profile's column is dropped (a channel of another profile taken
    #   out of a column only stops that route);
    # - a TikTok account picked now for a profile replaces the account it held (one browser, one TikTok account)
    #   unless that old account is still picked somewhere.
    # A dropped channel's topics follow to the one new channel its holder got on that platform, else they go.
    picked_now = set(assigned)
    dropped: set[tuple[str, str]] = set()
    for source in clean_routes:
        for platform, pairs in destinations(old.profiles, old.routes, source).items():
            for key, holder in pairs:
                if holder == source and (platform, key.lower()) not in picked_now:
                    dropped.add((platform, key.lower()))
    for holder, mine in held_now.items():
        old_tt = str((old.profiles.get(holder) or {}).get("tiktok") or "").lower()
        fresh_tt = [k for k in mine["tiktok"] if old_owner.get(("tiktok", k.lower()), ("",))[0] != holder]
        if old_tt and fresh_tt and ("tiktok", old_tt) not in picked_now:
            dropped.add(("tiktok", old_tt))
    for platform, low in sorted(dropped):
        holder, hkey = old_owner[(platform, low)]
        moved = tags.channels.pop(channel_id(platform, hkey), [])
        fresh = [k for k in (held_now.get(holder) or {}).get(platform, []) if (platform, k.lower()) not in old_owner]
        if moved and len(fresh) == 1:
            lst = tags.channels.setdefault(channel_id(platform, fresh[0]), [])
            lst += [t for t in moved if t not in lst]
            logger.info("%s %s dropped by the owner; its topics move to %s", platform, hkey, fresh[0])
        else:
            logger.info("%s %s dropped by the owner (%d topics dropped with it)", platform, hkey, len(moved))
    # channels that keep a topic, and channels being rebranded, stay held by their holder
    busy = [(r.get("platform"), str(r.get("key"))) for r in rebrands().values() if r.get("status") in REBRAND_ACTIVE]
    for cid, topics in tags.channels.items():
        if topics:
            busy.append((cid.partition(":")[0], cid.partition(":")[2]))
    for platform, key in busy:
        if (platform, key.lower()) in old_owner and (platform, key.lower()) not in dropped:
            place(platform, key, old_owner[(platform, key.lower())][0], "")
    profiles: dict[str, dict] = {}
    for name in sorted(set(settings) | set(held_now)):
        mine = held_now.get(name) or {p: [] for p in PLATFORMS}
        if len(mine["tiktok"]) > 1:
            raise PostMapError(
                f"{name}: one browser is logged in to one TikTok account, not {', '.join('@' + k for k in mine['tiktok'])}"
            )
        before = old.profiles.get(name) or {}
        # keep the primary YouTube channel first (rebrand and the account check use it)
        yts = sorted(mine["youtube"], key=lambda k: k.lower() != str(before.get("youtube") or "").lower())
        conf = settings.get(name) or {}
        profiles[name] = {
            "fanpages": [{"id": k, "name": page_names.get(k, "")} for k in mine["fanpage"]],
            "tiktok": mine["tiktok"][0] if mine["tiktok"] else "",
            "youtube": yts,
            "max_per_day": conf.get("max_per_day", before.get("max_per_day", 0)),
            "hours": conf.get("hours", before.get("hours", "")),
            "caption_lang": conf.get("caption_lang", before.get("caption_lang", "")),
        }
    removed = _drop_removed(removed_channels(), picked_now)  # picked again: wanted again
    stamp = time.strftime("%Y-%m-%d %H:%M")
    for platform, low in dropped:
        if (platform, low) not in assigned:
            removed[channel_id(platform, old_owner[(platform, low)][1])] = stamp
    return save(profiles, clean_routes, tags, auto_rules, removed)


# ---------- account check (social_post/check_accounts.py) ----------

def check_file(profile: str):
    return data_dir() / f"account_check_{_safe(profile)}.json"


def check_result(profile: str) -> dict | None:
    """Last account check of a profile: {"running", "at", "fanpage": {...}, "tiktok": {...}} or None.
    A run that never finished (killed) counts as done after CHECK_STALE_SECONDS."""
    try:
        raw = json.loads(check_file(profile).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    if raw.get("running") and time.time() - float(raw.get("started") or 0) > CHECK_STALE_SECONDS:
        raw.update(running=False, error="Check did not finish")
    return raw


def start_check(profile: str) -> dict:
    """Start check_accounts.py for one profile in the background (opens the profile, posts nothing)."""
    script = data_dir().parent / "check_accounts.py"
    if not script.is_file():
        raise PostMapError(f"Not found: {script}")
    old = check_result(profile)
    if old and old.get("running"):
        raise PostMapError(f"{profile} is being checked already")
    data_dir().mkdir(parents=True, exist_ok=True)
    state = {"running": True, "started": time.time(), "at": time.strftime("%Y-%m-%d %H:%M")}
    check_file(profile).write_text(json.dumps(state), encoding="utf-8")
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [sys.executable, str(script), "--profile", profile],
        cwd=script.parent,
        creationflags=flags,
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    logger.info("Account check started for %s", profile)
    return state


# ---------- delete posted content (social_post/wipe_posts.py) ----------

WIPE_PLATFORMS = ("fanpage", "youtube", "tiktok")
WIPE_STALE_SECONDS = 4 * 3600


def wipe_file(profile: str):
    return data_dir() / f"wipe_{_safe(profile)}.json"


def wipe_result(profile: str) -> dict | None:
    """Last delete-posts run of a profile: {"running", "at", "platforms", "results": {platform: {...}}} or None."""
    try:
        raw = json.loads(wipe_file(profile).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    if raw.get("running") and time.time() - float(raw.get("started") or 0) > WIPE_STALE_SECONDS:
        raw.update(running=False, error="Did not finish")
    return raw


def start_wipe(profile: str, platforms: list[str], keep_today: bool = False) -> dict:
    """Start wipe_posts.py in the background: deletes every post on the profile's mapped Facebook Page, YouTube
    channel and/or TikTok account. Cannot be undone; the caller must have confirmed it."""
    script = data_dir().parent / "wipe_posts.py"
    if not script.is_file():
        raise PostMapError(f"Not found: {script}")
    chosen = [p for p in WIPE_PLATFORMS if p in platforms]
    if not chosen:
        raise PostMapError("Choose at least one of: " + ", ".join(WIPE_PLATFORMS))
    old = wipe_result(profile)
    if old and old.get("running"):
        raise PostMapError(f"{profile} is deleting posts already")
    data_dir().mkdir(parents=True, exist_ok=True)
    state = {"running": True, "started": time.time(), "at": time.strftime("%Y-%m-%d %H:%M"), "platforms": chosen,
             "results": {}}
    wipe_file(profile).write_text(json.dumps(state), encoding="utf-8")
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [sys.executable, str(script), "--profile", profile, "--platforms", ",".join(chosen)]
        + (["--keep-today"] if keep_today else []),
        cwd=script.parent,
        creationflags=flags,
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    logger.info("Delete posts started for %s: %s", profile, ", ".join(chosen))
    return state


# ---------- rebrand one channel (muse_telebot picks the request up) ----------
# FoxProfile writes data/rebrand_requests/<platform>_<key>.json {"platform", "key", "holder", "note", "keep_name",
# "at", "status": "queued"}; the bot asks the holder's Muse for a new brand kit and applies it to that channel only
# (rebrand.py --in-place --only <platform>), writing "status" (queued, kit, apply, done, failed, cancelled; "wipe" only
# on older requests) and "message" back into the same file. Posts are kept and the channel stays in the posting table.

REBRAND_ACTIVE = ("queued", "wipe", "kit", "apply")
REBRAND_STALE_SECONDS = 2 * 24 * 3600


def rebrand_dir():
    return data_dir() / "rebrand_requests"


def _rebrand_file(platform: str, key: str):
    return rebrand_dir() / f"{platform}_{_safe(key.lower())}.json"


def rebrands() -> dict[str, dict]:
    """'<platform>:<key>' -> request with its status, newest first. A request the bot never moved past an active
    status for REBRAND_STALE_SECONDS counts as failed."""
    out = {}
    for path in sorted(rebrand_dir().glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(raw, dict) or raw.get("platform") not in PLATFORMS or not raw.get("key"):
            continue
        if raw.get("status") in REBRAND_ACTIVE and time.time() - path.stat().st_mtime > REBRAND_STALE_SECONDS:
            raw.update(status="failed", message=raw.get("message") or "The bot did not finish")
        out.setdefault(f"{raw['platform']}:{raw['key']}", raw)
    return out


def unmap_channel(platform: str, key: str) -> PostMap:
    """Take one channel out of the posting table: no source posts there any more (routes made explicit without it) and
    its topics are dropped. The holder keeps holding it while a rebrand of it runs; the owner maps it again after."""
    cfg = current()
    found = holders(cfg.profiles).get((platform, channel_key(platform, key).lower()))
    if not found:
        return cfg
    key = found[1]
    routes = {src: dict(r) for src, r in cfg.routes.items()}
    for source in sorted(set(cfg.profiles) | set(cfg.routes)):
        dest = destinations(cfg.profiles, cfg.routes, source)
        if any(k.lower() == key.lower() for k, _ in dest[platform]):
            routes[source] = {p: [k for k, _ in dest[p] if not (p == platform and k.lower() == key.lower())]
                              for p in PLATFORMS}
    tags = Tags(channels={c: t for c, t in cfg.tags.channels.items() if c != channel_id(platform, key)},
                labels=dict(cfg.tags.labels), off={s: list(t) for s, t in cfg.tags.off.items()})
    logger.info("Channel %s %s taken out of the posting table (rebrand)", platform, key)
    return save(cfg.profiles, routes, tags)


def start_rebrand(platform: str, key: str, note: str = "", keep_name: bool = False, topic: str = "",
                  holder: str = "") -> dict:
    """Ask the bot to change one channel's identity: a new name / handle / pictures / bio from the holder's Muse,
    built around topic (empty: fits what the channel posts), applied on the channel itself. No post is deleted, no
    channel is made, and the channel stays in the posting table and keeps posting. holder: for a channel not in the
    table yet, the profile whose account manages it."""
    if platform not in PLATFORMS:
        raise PostMapError("Choose one of: " + ", ".join(PLATFORMS))
    cfg = current()
    found = holders(cfg.profiles).get((platform, channel_key(platform, key).lower()))
    if not found:
        ckey = channel_key(platform, key)
        mine = [c["key"] for c in known_channels(holder)[platform] if c["key"].lower() == ckey.lower()] if holder else []
        if not mine:
            raise PostMapError(f"{platform} {key[:40]}: no profile holds or manages this channel")
        found = (holder, mine[0])
    holder, key = found
    busy = [r for r in rebrands().values() if r.get("holder") == holder and r.get("status") in REBRAND_ACTIVE]
    if busy:
        raise PostMapError(f"{holder} is rebranding {busy[0]['platform']} {busy[0]['key']} already")
    rebrand_dir().mkdir(parents=True, exist_ok=True)
    req = {
        "platform": platform,
        "key": key,
        "holder": holder,
        "note": str(note or "").strip()[:300],
        "topic": str(topic or "").strip()[:TOPIC_MAX],
        "keep_name": bool(keep_name),
        "at": time.strftime("%Y-%m-%d %H:%M"),
        "status": "queued",
        "message": "",
    }
    path = _rebrand_file(platform, key)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(req, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)
    logger.info("Rebrand requested: %s %s (held by %s, topic %r)", platform, key, holder, req["topic"])
    return req


# ---------- channel performance (social_post/stats.py: data/stats/<profile>.jsonl, 8h and 20h + daily scan) ----------

STATS_DAY_SECONDS = 20 * 3600  # compare with the last measure at least this old (about a day before)


def _ts(at: str) -> float:
    try:
        return time.mktime(time.strptime(str(at)[:16], "%Y-%m-%dT%H:%M"))
    except ValueError:
        return 0.0


def channel_stats(names: list[str]) -> dict[str, dict]:
    """'<platform>:<key lower>' -> latest measure of the channel: {"at", "name", "url", "followers", "followers_delta",
    "posts", "views", "views_delta", "best": {"title", "views", "url"}, "views_28d", "watch_hours_28d", "error"}.
    *_delta: change since the last measure about a day earlier (None when there is none)."""
    seen: dict[str, list[tuple[float, dict]]] = {}
    errors: dict[str, tuple[float, str]] = {}
    for name in names:
        path = data_dir() / "stats" / f"{_safe(name)}.jsonl"
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                snap = json.loads(line)
            except ValueError:
                continue
            at = _ts(snap.get("at", "")) if isinstance(snap, dict) else 0
            for part in (snap.get("platforms") or []) if at else []:
                if not isinstance(part, dict) or part.get("platform") not in PLATFORMS:
                    continue
                account = str(part.get("account") or "").lstrip("@").lower()
                if part.get("error") and not account:
                    continue
                cid = f"{part['platform']}:{account}"
                if part.get("error"):
                    errors[cid] = max(errors.get(cid, (0, "")), (at, str(part["error"])[:200]))
                else:
                    seen.setdefault(cid, []).append((at, part))
    out: dict[str, dict] = {}
    for cid, items in seen.items():
        items.sort(key=lambda x: x[0])
        at, last = items[-1]
        before = next((p for t, p in reversed(items) if at - t >= STATS_DAY_SECONDS), None)
        posts = [p for p in last.get("posts") or [] if isinstance(p, dict)]
        views = sum(int(p.get("views") or 0) for p in posts)
        best = max(posts, key=lambda p: int(p.get("views") or 0), default=None)
        old_views = {str(p.get("id")): int(p.get("views") or 0) for p in (before or {}).get("posts") or []
                     if isinstance(p, dict)}
        same = [p for p in posts if str(p.get("id")) in old_views]
        followers = last.get("followers")
        out[cid] = {
            "at": time.strftime("%Y-%m-%d %H:%M", time.localtime(at)),
            "name": str(last.get("name") or ""),
            "url": str(last.get("url") or ""),
            "followers": followers,
            "followers_delta": (followers - before["followers"]) if before and isinstance(followers, int)
            and isinstance(before.get("followers"), int) else None,
            "posts": len(posts),
            "views": views,
            "views_delta": sum(int(p.get("views") or 0) - old_views[str(p.get("id"))] for p in same) if before
            else None,
            "best": {"title": str(best.get("title") or "")[:120], "views": int(best.get("views") or 0),
                     "url": str(best.get("url") or "")} if best else None,
            "views_28d": last.get("views_28d"),
            "watch_hours_28d": last.get("watch_hours_28d"),
            "error": errors[cid][1] if cid in errors and errors[cid][0] > at else "",
        }
    for cid, (at, err) in errors.items():
        out.setdefault(cid, {"at": time.strftime("%Y-%m-%d %H:%M", time.localtime(at)), "error": err})
    return out
