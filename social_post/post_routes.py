# -*- coding: utf-8 -*-
"""
Doc "Bang dang bai" (data\\post_map.json, FoxProfile ghi; xem foxprofile core/post_map.py) theo 2 nghia:

  - "profiles": kenh ma moi profile GIU (Trang Facebook tai khoan quan ly, tai khoan TikTok, kenh YouTube dang nhap o
    trinh duyet cua profile do) + max_per_day / hours / caption_lang cua kenh. Dang len kenh luon chay trong trinh
    duyet cua profile giu kenh (proxy / post_direct cua profile do).
  - "routes": video trong hang doi cua profile NGUON di dau, theo tung nen tang: kenh bat ky cua profile bat ky.
    Nguon khong co route (hoac nen tang khong co trong route) = kenh chinh no giu, nhu truoc khi co route.

Dich (target) cua 1 video trong auto_post_state.json:
  "tiktok" / "youtube"      kenh cua chinh nguon (nhu cu)
  "tiktok:<handle>"         kenh do profile khac giu (hoac kenh thu 2 tro di)
  "fanpage"                 cac Trang nguon giu (1 lan chay fanpage_post.py)
  "fanpage@<profile>"       cac Trang profile khac giu (1 lan chay tren trinh duyet profile do)

Chu de / tag thuoc TUNG KENH: "channel_topics" {"fanpage:<id>" / "tiktok:<handle>" / "youtube:<handle>": [khoa chu de]},
"topic_labels" {khoa: ten}, "topics_off" {nguon: [khoa]}. Muse ghi chu de vao bo dang bai ("topic"); video chu de T di
len MOI kenh gan tag T (tren nen tang profile nguon tick Tu dong dang). Chua kenh nao co tag T (va nguon chua chon
"khong dang" T): bot hoi chu gan tag vao kenh nao (pin_topic); tu do video cung chu de tu dang. Video khong co chu de:
theo "routes" nhu cu.
"""

import fnmatch
import json
import os
import re
import unicodedata
from pathlib import Path

PLATFORMS = ("fanpage", "tiktok", "youtube")
LABEL = {"fanpage": "Fanpage", "tiktok": "TikTok", "youtube": "YouTube"}
MAP_FILE = Path(__file__).resolve().parent / "data" / "post_map.json"


def load(path: Path = MAP_FILE) -> tuple[dict, dict]:
    """(profiles, routes) doc lai moi lan (FoxProfile co the vua sua)."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, {}
    if not isinstance(raw, dict):
        return {}, {}
    profiles = {str(k): v for k, v in (raw.get("profiles") or {}).items() if isinstance(v, dict)}
    routes = {str(k): v for k, v in (raw.get("routes") or {}).items() if isinstance(v, dict)}
    return profiles, routes


def _norm(platform: str, key: str) -> str:
    key = unicodedata.normalize("NFC", str(key or "")).lstrip("@").strip()
    return key.lower()


def held(entry: dict) -> dict[str, list[str]]:
    """Kenh 1 muc trong profiles giu: Page ID, handle TikTok, handle YouTube."""
    return {
        "fanpage": [str(p.get("id")) for p in entry.get("fanpages") or [] if isinstance(p, dict) and p.get("id")],
        "tiktok": [str(entry["tiktok"]).lstrip("@").lower()] if entry.get("tiktok") else [],
        "youtube": ([str(entry["youtube"]).lstrip("@")] if entry.get("youtube") else [])
        + [str(k).lstrip("@") for k in entry.get("youtube_more") or [] if k],
    }


def holders(profiles: dict) -> dict[tuple[str, str], tuple[str, str]]:
    """(nen tang, khoa khong phan biet hoa thuong) -> (profile giu, khoa nhu da luu)."""
    out = {}
    for name, entry in profiles.items():
        for platform, keys in held(entry).items():
            for key in keys:
                out[(platform, _norm(platform, key))] = (name, key)
    return out


def destinations(profiles: dict, routes: dict, source: str) -> dict[str, list[tuple[str, str]]]:
    """Video cua source di dau: nen tang -> [(khoa kenh, profile giu kenh)]."""
    owner = holders(profiles)
    own = held(profiles.get(source) or {})
    route = routes.get(source) or {}
    out = {}
    for platform in PLATFORMS:
        keys = route[platform] if isinstance(route.get(platform), list) else own[platform]
        seen, items = set(), []
        for k in keys:
            found = owner.get((platform, _norm(platform, k)))
            if found and found not in seen:
                seen.add(found)
                items.append((found[1], found[0]))
        out[platform] = items
    return out


def caption_lang(profiles: dict, routes: dict, source: str) -> str:
    """Ngon ngu caption cho video cua source: cua cac kenh video se len (FoxProfile chi cho 1 ngon ngu / nguon)."""
    hosts = [h for dest in destinations(profiles, routes, source).values() for _, h in dest]
    for host in hosts or [source]:
        lang = (profiles.get(host) or {}).get("caption_lang") or ""
        if lang:
            return lang
    return ""


def platform_of(target: str) -> str:
    return target.split(":", 1)[0].split("@", 1)[0]


def targets(profiles: dict, routes: dict, source: str, platforms: list[str]) -> dict[str, dict]:
    """Dich cua 1 video cua source tren cac nen tang da chon:
    target id -> {"platform", "holder", "keys": [khoa kenh]} (keys rong = nen tang chua map kenh nao)."""
    dest = destinations(profiles, routes, source)
    own = {p: {_norm(p, k) for k in ks} for p, ks in held(profiles.get(source) or {}).items()}
    out: dict[str, dict] = {}
    for platform in PLATFORMS:
        if platform not in platforms:
            continue
        items = dest[platform]
        if not items:
            out[platform] = {"platform": platform, "holder": source, "keys": []}
        elif platform == "fanpage":
            for key, holder in items:  # cac Trang cung 1 profile giu: 1 lan chay fanpage_post.py
                tid = "fanpage" if holder == source else f"fanpage@{holder}"
                out.setdefault(tid, {"platform": platform, "holder": holder, "keys": []})["keys"].append(key)
        else:
            for key, holder in items:
                mine = holder == source and _norm(platform, key) in own[platform] and platform not in out
                out[platform if mine else f"{platform}:{key}"] = {"platform": platform, "holder": holder, "keys": [key]}
    return out


def history_keys(platform: str, keys: list[str]) -> list[str]:
    """Khoa trong posted_history.json: fb:<page id>, tt:<username>, yt:<handle chu thuong>."""
    prefix = {"fanpage": "fb:", "tiktok": "tt:", "youtube": "yt:"}[platform]
    return [prefix + (k if platform == "fanpage" else _norm(platform, k)) for k in keys]


def target_label(target: str, holder: str = "") -> str:
    """'youtube:ChanTwo' -> 'YouTube @ChanTwo', 'fanpage@Muse3' -> 'Fanpage (Muse3)', 'tiktok' -> 'TikTok'."""
    platform = platform_of(target)
    label = LABEL.get(platform, platform)
    if ":" in target:
        label += " @" + target.split(":", 1)[1]
    if "@" in target and ":" not in target:
        holder = holder or target.split("@", 1)[1]
    return f"{label} ({holder})" if holder and ("@" in target or ":" in target) else label


def resolved_entry(profiles: dict, routes: dict, source: str) -> dict:
    """Dich cua source theo dang 1 muc Bang dang bai (cho bot): {"fanpages": [{id, name, holder}], "tiktok",
    "youtube" (chuoi hien thi, nhieu kenh noi bang ', @'), "tiktoks", "youtubes" ([khoa]), "caption_lang", "holders"}."""
    dest = destinations(profiles, routes, source)
    names = {str(p.get("id")): p.get("name") or "" for e in profiles.values() for p in e.get("fanpages") or []
             if isinstance(p, dict)}
    tts = [k for k, _ in dest["tiktok"]]
    yts = [k for k, _ in dest["youtube"]]
    return {
        "fanpages": [{"id": k, "name": names.get(k, ""), "holder": h} for k, h in dest["fanpage"]],
        "tiktok": ", @".join(tts),
        "youtube": ", @".join(yts),
        "tiktoks": tts,
        "youtubes": yts,
        "caption_lang": caption_lang(profiles, routes, source),
        "holders": sorted({h for items in dest.values() for _, h in items}),
    }


# ---------- chu de / tag (giong foxprofile core/post_map.py) ----------

TOPIC_MAX = 60


def topic_key(raw) -> str:
    """'Meo Cam 3D!' (co dau) -> 'meo-cam-3d': bo dau, chu thuong, noi bang '-'. Giong post_map.topic_key."""
    text = unicodedata.normalize("NFKD", str(raw or "").replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:TOPIC_MAX].strip("-")


def tag_key(raw) -> str:
    """Khoa tag cua kenh: chu de thuong nhu topic_key; tag co the la MAU bao quat rong hon: 'Long Tâm *' ->
    'long-tam*' (moi chu de bat dau bang long-tam), '*' (moi chu de), '?' (1 ky tu). Giong post_map.tag_key."""
    parts = re.split(r"([*?])", str(raw or ""))
    out = "".join(p if p in ("*", "?") else topic_key(p) for p in parts)
    return re.sub(r"-*([*?])-*", r"\1", out).strip("-")[:TOPIC_MAX]


def tag_hit(tag: str, topic: str) -> bool:
    """Tag kenh (chu de hoac mau) co bao chu de topic (da topic_key) khong."""
    if not tag or not topic:
        return False
    return fnmatch.fnmatchcase(topic, tag) if ("*" in tag or "?" in tag) else tag == topic


def channel_id(platform: str, key: str) -> str:
    return f"{platform}:{key}"


def load_auto_rules(path: Path | None = None) -> list[dict]:
    """Quy tac tu duyet theo chu de / tag trong Bang dang bai ("auto_rules", FoxProfile va /tuduyet cung sua):
    [{"id", "profile", "label", "match", "exclude", "min", "on"}]. Doc lai moi lan."""
    try:
        raw = json.loads(Path(path or MAP_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rules = raw.get("auto_rules") if isinstance(raw, dict) else None
    return [r for r in rules if isinstance(r, dict) and r.get("id")] if isinstance(rules, list) else []


def save_auto_rules(rules: list[dict], path: Path | None = None) -> None:
    """Ghi lai danh sach quy tac tu duyet, giu nguyen moi khoa khac cua post_map.json (ghi tam roi doi ten)."""
    path = Path(path or MAP_FILE)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    raw["auto_rules"] = list(rules)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(raw, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def load_tags(path: Path = MAP_FILE) -> dict:
    """{"channels": {"<nen tang>:<khoa>": [chu de]}, "labels": {chu de: ten}, "off": {nguon: [chu de]}} (doc lai moi lan;
    doc ca kieu cu "topics" theo nguon)."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    out = {"channels": {}, "labels": {}, "off": {}}

    def part(name):
        return raw.get(name) if isinstance(raw.get(name), dict) else {}

    for cid, items in part("channel_topics").items():
        keys = [tag_key(t) for t in items if tag_key(t)] if isinstance(items, list) else []
        if keys and str(cid).partition(":")[0] in PLATFORMS:
            out["channels"][str(cid)] = keys
    for t, label in part("topic_labels").items():
        if tag_key(t):
            out["labels"][tag_key(t)] = str(label)
    for source, items in part("topics_off").items():
        out["off"][str(source)] = [topic_key(t) for t in items if topic_key(t)] if isinstance(items, list) else []
    for source, items in part("topics").items():  # kieu cu (sang 2026-11-19): chu de theo nguon
        for t, item in (items.items() if isinstance(items, dict) else []):
            if not isinstance(item, dict) or not topic_key(t):
                continue
            chans = [channel_id(p, k) for p in PLATFORMS for k in (item.get(p) or [])]
            for cid in chans:
                out["channels"].setdefault(cid, []).append(topic_key(t))
            if not chans:
                out["off"].setdefault(str(source), []).append(topic_key(t))
            out["labels"].setdefault(topic_key(t), str(item.get("label") or t))
    out["channels"] = {c: list(dict.fromkeys(ts)) for c, ts in out["channels"].items()}
    out["off"] = {src: list(dict.fromkeys(ts)) for src, ts in out["off"].items() if ts}
    return out


def topic_route(profiles: dict, tags: dict, source: str, raw_topic, platforms: list[str]):
    """Video chu de raw_topic cua source di dau: (trang thai, dich).
    ("", None) khong co chu de -> theo routes; ("wait", None) chua kenh nao co tag nay va source chua chon khong dang
    -> cho chu chon; ("skip", {}) chu chon khong dang / kenh co tag khong thuoc nen tang source tick; ("tags", dich)."""
    t = topic_key(raw_topic)
    if not t:
        return "", None
    owner = holders(profiles)
    picks = {p: [] for p in PLATFORMS}
    for cid, topics in (tags.get("channels") or {}).items():
        platform, _, key = cid.partition(":")
        found = owner.get((platform, _norm(platform, key))) if platform in PLATFORMS else None
        if any(tag_hit(x, t) for x in topics) and found and found[1] not in picks[platform]:
            picks[platform].append(found[1])
    if not any(picks.values()):
        return ("skip", {}) if t in ((tags.get("off") or {}).get(source) or []) else ("wait", None)
    found = {tid: d for tid, d in targets(profiles, {source: picks}, source, platforms).items() if d["keys"]}
    return ("tags", found) if found else ("skip", {})


def source_topics(profiles: dict, routes: dict, tags: dict, source: str) -> list[str]:
    """Ten cac chu de lien quan toi source (tag tren kenh source dang toi + chu de source da chon khong dang)."""
    keys = []
    for platform, items in destinations(profiles, routes, source).items():
        for key, _ in items:
            keys += (tags.get("channels") or {}).get(channel_id(platform, key)) or []
    keys += (tags.get("off") or {}).get(source) or []
    labels = tags.get("labels") or {}
    return [labels.get(k) or k for k in dict.fromkeys(keys)]


def pin_topic(source: str, raw_topic, label: str, picks: dict, path: Path = MAP_FILE) -> str:
    """Chu chon kenh cho chu de: gan tag vao tung kenh trong picks ({nen tang: [khoa kenh]}); picks rong = source khong
    dang chu de nay (topics_off). Giu nguyen moi khoa khac cua post_map.json. Tra khoa chu de."""
    key = topic_key(raw_topic)
    if not key:
        raise ValueError("chu de rong")
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    tags = load_tags(path)  # gom ca kieu cu "topics" roi bo no
    raw.pop("topics", None)
    chans, off, labels = tags["channels"], tags["off"], tags["labels"]
    chosen = [(p, k) for p in PLATFORMS for k in picks.get(p) or [] if k]
    for platform, k in chosen:
        lst = chans.setdefault(channel_id(platform, k), [])
        if key not in lst:
            lst.append(key)
    mine = [x for x in off.get(source) or [] if x != key]
    if not chosen:
        mine.append(key)
    if mine:
        off[source] = mine
    else:
        off.pop(source, None)
    labels[key] = str(label or raw_topic)[:TOPIC_MAX]
    raw.update(channel_topics=chans, topics_off=off, topic_labels=labels)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(raw, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return key
