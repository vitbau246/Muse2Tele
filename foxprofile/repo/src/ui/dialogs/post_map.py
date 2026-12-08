"""Posting map, four tabs of ruled tables.

Tab 1, one row per profile (the source of the videos): the channels its videos go to per platform, picked from every
channel any profile's account manages (or typed in), the topics / tags of each of those channels, and the posts a day,
hours and caption language of the channels it holds. Tab 2: which posting sites skip each profile's proxy. Tab 3: how
every known channel performs, its tags, and Rebrand (under the channel name). Tab 4: auto-approve rules by topic / tag (a video of a matching
topic posts without an approval card when its bot score reaches the minimum). A channel tag may be a pattern
("long-tam*", "*") to cover more topics. The posting map stands on its own: no Muse team needed. Every column can be
narrowed or widened by dragging the right edge of its header (double-click: back to the default width); the widths are
kept until the app closes."""

import threading
import time
from collections.abc import Callable

import flet as ft

from ...core import post_map
from ...core.strings import get_string
from ...interfaces import IProfileManager
from ...models.profile import POST_SITES
from ..theme.colors import COLORS, FONT_BOLD, FONT_DATA, FONT_SEMIBOLD
from ..theme.styles import ACCENT_STYLE, DLG_FIELD_KWARGS

CHECK_POLL_SECONDS = 3
REBRAND_POLL_SECONDS = 5
SITE = {"fanpage": "Fanpage", "tiktok": "TikTok", "youtube": "YouTube"}
CHANNEL_COLUMNS = ("fanpage", "tiktok", "youtube")
# Column widths (px); the tables scroll sideways when the window is narrower
W_PROFILE, W_CHANNELS, W_PER_DAY, W_HOURS, W_LANG = 240, 270, 100, 150, 200
W_NAME, W_PROXY, W_DIRECT, W_NOTE = 200, 130, 400, 340
# Tab 3: channel (+ Rebrand), platform, profile, sources, tags, followers, views, posts, best, YouTube 28 days, measured
W_STATS = (230, 90, 150, 150, 230, 110, 130, 70, 230, 150, 160)
# Tab 4: rule, name, source profile, topics / tags, except, score, on, delete
W_RULE = (80, 190, 180, 320, 200, 90, 60, 50)
CELL_PAD = ft.Padding.symmetric(horizontal=10, vertical=8)
COLUMN_MIN = 48  # narrowest a dragged column gets
_column_widths: dict[
    str, list[int]
] = {}  # table -> widths the user dragged, kept while the app runs
FIELD_KWARGS = {**DLG_FIELD_KWARGS, "dense": True, "text_size": 13}


def check_lines(result: dict | None) -> list[tuple[bool, str]]:
    """Last account check as (ok, text) lines for the table."""
    if not result:
        return []
    if result.get("running"):
        return [(True, get_string("post_map_checking"))]
    lines = [(True, get_string("post_map_check_at", at=result.get("at", "")))]
    if result.get("error"):
        lines.append(
            (False, get_string("post_map_check_error", site="Check", message=result["error"]))
        )
    if result.get("filled"):
        lines.append((True, get_string("post_map_check_filled", items=", ".join(result["filled"]))))
    fb, tt = result.get("fanpage") or {}, result.get("tiktok") or {}
    yt = result.get("youtube") or {}
    for site, part in (("Facebook", fb), ("TikTok", tt), ("YouTube", yt)):
        status = part.get("status")
        if status == "not_logged_in":
            lines.append((False, get_string("post_map_check_login", site=site)))
        elif status in ("error", "fox_unavailable"):
            lines.append(
                (
                    False,
                    get_string("post_map_check_error", site=site, message=part.get("message", "")),
                )
            )
    if fb.get("status") == "ok":
        mapped = len(fb.get("mapped") or [])
        lines.append(
            (
                True,
                get_string("post_map_check_fb_ok", count=mapped)
                if mapped
                else get_string("post_map_check_fb_found", count=len(fb.get("found") or [])),
            )
        )
    elif fb.get("status") == "mismatch":
        lines.append(
            (False, get_string("post_map_check_fb_missing", ids=", ".join(fb.get("missing") or [])))
        )
    if tt.get("status") == "ok":
        lines.append((True, get_string("post_map_check_tt_ok", account=tt.get("account", ""))))
    elif tt.get("status") == "found":
        lines.append((True, get_string("post_map_check_tt_found", account=tt.get("account", ""))))
    elif tt.get("status") == "mismatch":
        lines.append(
            (
                False,
                get_string(
                    "post_map_check_tt_bad",
                    account=tt.get("account", ""),
                    expected=tt.get("expected", ""),
                ),
            )
        )
    if yt.get("status") == "ok":
        lines.append((True, get_string("post_map_check_yt_ok", handle=yt.get("expected", ""))))
    elif yt.get("status") == "found":
        lines.append(
            (True, get_string("post_map_check_yt_found", count=len(yt.get("channels") or [])))
        )
    elif yt.get("status") == "mismatch":
        lines.append(
            (
                False,
                yt.get("message")
                or get_string("post_map_check_yt_bad", handle=yt.get("expected", "")),
            )
        )
    return lines


def rebrand_line(req: dict | None) -> tuple[bool, str] | None:
    """(ok, text) for a channel's last rebrand request, None when there is none."""
    if not req:
        return None
    status = req.get("status") or "queued"
    text = (
        get_string(f"post_map_rb_{status}")
        if status in post_map.REBRAND_ACTIVE + ("done", "failed", "cancelled")
        else status
    )
    if req.get("message"):
        text += f" — {req['message']}"
    return status != "failed", get_string(
        "post_map_rebrand_status", at=req.get("updated") or req.get("at", ""), status=text
    )


def channel_text(platform: str, key: str, name: str = "") -> str:
    if platform == "fanpage":
        return f"{name} ({key})" if name else key
    return "@" + key


class ColumnSizer:
    """Resizable columns of one table: the header of column k ends in a drag handle; dragging it sets the width of
    that column's header and every cell box at once, a double-click puts the default back. Widths live in
    _column_widths under the table's name, so they survive closing and reopening the dialog."""

    def __init__(self, name: str, defaults: tuple[int, ...] | list[int]) -> None:
        self.defaults = list(defaults)
        saved = _column_widths.get(name)
        self.widths = saved if saved and len(saved) == len(self.defaults) else list(self.defaults)
        _column_widths[name] = self.widths
        self.heads: dict[int, ft.Container] = {}
        self.boxes: dict[int, list[ft.Container]] = {}
        self.table: ft.DataTable | None = None

    def __getitem__(self, k: int) -> int:
        return self.widths[k]

    def head(self, k: int, content: ft.Control) -> ft.Container:
        handle = ft.GestureDetector(
            mouse_cursor=ft.MouseCursor.RESIZE_COLUMN,
            drag_interval=30,
            on_horizontal_drag_update=lambda e: self.drag(k, e),
            on_double_tap=lambda _: self.set_width(k, self.defaults[k]),
            content=ft.Container(
                width=12,
                height=40,
                alignment=ft.Alignment.CENTER,
                tooltip=get_string("post_map_col_resize_hint"),
                content=ft.Container(
                    width=2, height=18, border_radius=1, bgcolor=COLORS["card_border"]
                ),
            ),
        )
        box = ft.Container(
            width=self.widths[k],
            content=ft.Row(
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(expand=True, padding=ft.Padding.only(left=10), content=content),
                    handle,
                ],
            ),
        )
        self.heads[k] = box
        return box

    def cell(self, k: int, content: ft.Control) -> ft.DataCell:
        box = ft.Container(width=self.widths[k], padding=CELL_PAD, content=content)
        self.boxes.setdefault(k, []).append(box)
        return ft.DataCell(box)

    def forget_rows(self) -> None:
        """The rows are rebuilt: drop the old cell boxes."""
        self.boxes = {}

    def drag(self, k: int, e: ft.DragUpdateEvent) -> None:
        dx = (
            e.primary_delta
            if e.primary_delta is not None
            else (e.local_delta.x if e.local_delta else 0)
        )
        if dx:
            self.set_width(k, self.widths[k] + dx)

    def set_width(self, k: int, width: float) -> None:
        width = int(max(COLUMN_MIN, width))
        if width == self.widths[k]:
            return
        self.widths[k] = width
        for box in [self.heads.get(k), *self.boxes.get(k, [])]:
            if box is not None:
                box.width = width
        if self.table is not None and self.table.page:
            self.table.update()


def _cell(
    content: ft.Control, width: int, sizer: ColumnSizer | None = None, k: int = 0
) -> ft.DataCell:
    if sizer is not None:
        return sizer.cell(k, content)
    return ft.DataCell(ft.Container(width=width, padding=CELL_PAD, content=content))


def _column(
    label: str,
    width: int,
    tooltip: str | None = None,
    on_sort: Callable[[ft.DataColumnSortEvent], None] | None = None,
    sizer: ColumnSizer | None = None,
    k: int = 0,
) -> ft.DataColumn:
    text = ft.Text(label, size=12, font_family=FONT_SEMIBOLD, color=COLORS["text_dim"])
    return ft.DataColumn(
        label=sizer.head(k, text)
        if sizer is not None
        else ft.Container(width=width, padding=ft.Padding.symmetric(horizontal=10), content=text),
        tooltip=tooltip,
        on_sort=on_sort,
    )


def _table(columns: list[ft.DataColumn]) -> ft.DataTable:
    """A ruled sheet: hairlines between rows and columns, a strong hairline round it, header on paper."""
    rule = ft.BorderSide(1, COLORS["card_border"])
    return ft.DataTable(
        columns=columns,
        rows=[],
        border=ft.Border.all(1, COLORS["rule_strong"]),
        border_radius=10,
        horizontal_lines=rule,
        vertical_lines=rule,
        heading_row_color=COLORS["bg"],
        heading_row_height=40,
        data_row_color=COLORS["card_bg"],
        data_row_min_height=52,
        data_row_max_height=float("inf"),  # rows grow with their content
        column_spacing=0,
        horizontal_margin=0,
        divider_thickness=1,
        bgcolor=COLORS["card_bg"],
    )


def _is_count(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _num(value: object) -> str:
    if not _is_count(value):
        return "—"
    return f"{value:,}" if isinstance(value, int) else f"{value:,.1f}"


def _count(value: object, delta: object = None) -> ft.Control:
    """A count in the data font, with its change since about a day earlier under it (+ green, − red)."""
    controls: list[ft.Control] = [
        ft.Text(
            _num(value),
            size=12.5,
            font_family=FONT_DATA,
            color=COLORS["text_main"] if _is_count(value) else COLORS["text_dim"],
        )
    ]
    if isinstance(delta, int) and not isinstance(delta, bool):
        controls.append(
            ft.Text(
                f"+{delta:,}" if delta > 0 else f"−{-delta:,}" if delta < 0 else "±0",
                size=11.5,
                font_family=FONT_DATA,
                color=COLORS["success"]
                if delta > 0
                else COLORS["error"]
                if delta < 0
                else COLORS["text_dim"],
            )
        )
    return ft.Column(spacing=0, tight=True, controls=controls)


def _mini(icon: ft.IconData, tooltip: str, on_click: Callable, color: str) -> ft.Control:
    """A small icon you can press (fits inside a tag pill)."""
    return ft.Container(
        content=ft.Icon(icon, size=13, color=color),
        padding=2,
        border_radius=4,
        tooltip=tooltip,
        on_click=on_click,
        ink=True,
    )


def _struck(text: str, gone: bool, size: float = 11.5) -> ft.Text:
    return ft.Text(
        text,
        size=size,
        color=COLORS["text_dim"] if gone else COLORS["text_main"],
        style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH, decoration_thickness=0.8)
        if gone
        else None,
    )


def open_post_map_dialog(page: ft.Page, pm: IProfileManager, log: Callable[[str], None]) -> None:
    profiles = pm.list_profiles()
    names = [p.name for p in profiles]
    by_name = {p.name: p for p in profiles}
    state: dict = {
        "cfg": post_map.current(),
        "max": False,
        "full": False,
        "open": True,
        "rebrand_poll": False,
        "rebrands": {},
        "sort": (None, True),
    }
    state["inv"] = post_map.inventory(names, state["cfg"].profiles)
    state["stats"] = post_map.channel_stats(names)
    error = ft.Text("", size=12, color=COLORS["error"], visible=False)
    kw_dd = {k: v for k, v in DLG_FIELD_KWARGS.items() if k != "cursor_color"}
    page_names: dict[str, str] = {}
    rows: dict[str, dict] = {}
    rebrand_views: list[tuple[str, str, ft.Text, ft.Control]] = []
    # Tag edits pending until Save, shared by tab 1 and tab 3
    tags_removed: set[tuple[str, str, str]] = set()  # (platform, key as held, topic)
    tags_added: list[dict] = []  # {"platform", "key", "label", "topic", "holder"}
    off_removed: set[tuple[str, str]] = set()  # (source, topic)
    rule_rows: list[dict] = []  # tab 4: one dict of controls per auto-approve rule

    def learn_names() -> None:
        for e in state["cfg"].profiles.values():
            for p in e.get("fanpages") or []:
                if p.get("name"):
                    page_names[str(p["id"])] = p["name"]
        for c in state["inv"]["fanpage"]:
            if c.get("name"):
                page_names[c["key"]] = c["name"]

    learn_names()

    def holder_of(platform: str, key: str) -> str:
        """Profile that would post there: the one holding it, else one whose account manages it."""
        same = [c for c in state["inv"][platform] if c["key"].lower() == key.lower()]
        best = [c for c in same if c.get("held")] or same
        return best[0]["holder"] if best else ""

    def owner(platform: str, key: str) -> tuple[str, str]:
        """(holder, key as held) in the saved map, ("", "") when the channel is not held."""
        return post_map.holders(state["cfg"].profiles).get((platform, key.lower()), ("", ""))

    def initial_picks(name: str) -> dict[str, list[dict]]:
        dest = post_map.destinations(state["cfg"].profiles, state["cfg"].routes, name)
        return {
            plat: [{"key": k, "holder": h} for k, h in dest.get(plat, [])]
            for plat in post_map.PLATFORMS
        }

    picks: dict[str, dict[str, list[dict]]] = {n: initial_picks(n) for n in names}

    def active(p) -> bool:
        on = p.auto_post_fanpage or p.auto_post_tiktok or p.auto_post_youtube
        mapped = any(picks[p.name].values()) or p.name in state["cfg"].tags.off
        return bool(on or mapped)

    ordered = sorted(profiles, key=lambda p: (not active(p), p.name.lower()))

    # ---------- tags: the topics of each channel ----------

    def label_of(topic: str) -> str:
        return state["cfg"].tags.labels.get(topic) or topic

    def channel_tags(platform: str, key: str) -> list[tuple[str, str, str]]:
        """(topic, label, "saved" | "removed" | "added") of one channel."""
        out: list[tuple[str, str, str]] = []
        _, hkey = owner(platform, key)
        if hkey:
            for t in state["cfg"].tags.channels.get(post_map.channel_id(platform, hkey), []):
                gone = (platform, hkey, t) in tags_removed
                out.append((t, label_of(t), "removed" if gone else "saved"))
        for a in tags_added:
            here = a["platform"] == platform and a["key"].lower() == key.lower()
            if here and a["topic"] not in {t for t, _, _ in out}:
                out.append((a["topic"], a["label"], "added"))
        return out

    def toggle_tag(platform: str, key: str, topic: str, how: str) -> None:
        _, hkey = owner(platform, key)
        if how == "saved":
            tags_removed.add((platform, hkey, topic))
        elif how == "removed":
            tags_removed.discard((platform, hkey, topic))
        else:
            tags_added[:] = [
                a
                for a in tags_added
                if not (
                    a["platform"] == platform
                    and a["key"].lower() == key.lower()
                    and a["topic"] == topic
                )
            ]
        rerender()
        page.update()

    def ask_tag(platform: str, key: str, holder: str) -> None:
        channel = f"{SITE[platform]} " + channel_text(platform, key, page_names.get(key, ""))
        field = ft.TextField(
            label=get_string("post_map_tag_label"),
            helper=get_string("post_map_tag_label_hint"),
            autofocus=True,
            **DLG_FIELD_KWARGS,
        )
        msg = ft.Text("", size=12, color=COLORS["error"], visible=False)

        def fill(label: str) -> None:
            field.value = label
            page.update()

        known = sorted(set(state["cfg"].tags.labels.values()), key=str.lower)

        def go(_: object) -> None:
            label = (field.value or "").strip()
            topic = post_map.tag_key(label)  # a pattern ("long-tam*", "*") covers more topics
            if not topic:
                msg.value, msg.visible = get_string("post_map_tag_bad"), True
                page.update()
                return
            _, hkey = owner(platform, key)
            here = {t: how for t, _, how in channel_tags(platform, key)}
            if here.get(topic) == "removed":
                tags_removed.discard((platform, hkey, topic))
            elif topic not in here:
                tags_added.append(
                    {
                        "platform": platform,
                        "key": key,
                        "label": label,
                        "topic": topic,
                        "holder": holder,
                    }
                )
            page.pop_dialog()
            rerender()
            page.update()

        field.on_submit = go
        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=COLORS["card_bg"],
                title=ft.Text(
                    get_string("post_map_tag_title", channel=channel),
                    size=17,
                    font_family=FONT_BOLD,
                    color=COLORS["text_main"],
                ),
                content=ft.Container(
                    width=460,
                    content=ft.Column(
                        tight=True,
                        spacing=10,
                        controls=[
                            field,
                            ft.Row(
                                wrap=True,
                                spacing=2,
                                run_spacing=0,
                                visible=bool(known),
                                controls=[
                                    ft.Text(
                                        get_string("post_map_tag_known"),
                                        size=12,
                                        color=COLORS["text_dim"],
                                    ),
                                    *[
                                        ft.TextButton(
                                            label,
                                            style=ft.ButtonStyle(color=COLORS["sidebar"]),
                                            on_click=lambda _, v=label: fill(v),
                                        )
                                        for label in known[:20]
                                    ],
                                ],
                            ),
                            msg,
                        ],
                    ),
                ),
                actions=[
                    ft.TextButton(
                        get_string("cancel"),
                        style=ft.ButtonStyle(color=COLORS["text_sub"]),
                        on_click=lambda _: page.pop_dialog(),
                    ),
                    ft.Button(
                        get_string("post_map_typed_add"),
                        icon=ft.Icons.SELL_OUTLINED,
                        style=ACCENT_STYLE,
                        on_click=go,
                    ),
                ],
            )
        )

    def pill(label: str, how: str, on_toggle: Callable) -> ft.Control:
        gone = how == "removed"
        return ft.Container(
            padding=ft.Padding.only(left=7, right=2, top=1, bottom=1),
            border_radius=5,
            border=ft.Border.all(1, COLORS["rule_strong"]),
            bgcolor=COLORS["card_selected_bg"] if how == "added" else COLORS["bg"],
            content=ft.Row(
                spacing=2,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    _struck(get_string("post_map_tag_pill", label=label), gone),
                    _mini(
                        ft.Icons.UNDO if gone else ft.Icons.CLOSE,
                        get_string("post_map_topic_undo" if gone else "post_map_topic_remove"),
                        on_toggle,
                        COLORS["text_sub"],
                    ),
                ],
            ),
        )

    def tags_block(platform: str, key: str, holder: str) -> ft.Control:
        items: list[ft.Control] = [
            pill(label, how, lambda _, t=topic, h=how: toggle_tag(platform, key, t, h))
            for topic, label, how in channel_tags(platform, key)
        ]
        items.append(
            ft.Container(
                content=ft.Text(
                    get_string("post_map_tag_add"),
                    size=11.5,
                    font_family=FONT_SEMIBOLD,
                    color=COLORS["sidebar"],
                ),
                padding=ft.Padding.symmetric(horizontal=5, vertical=2),
                border_radius=5,
                tooltip=get_string("post_map_tag_add_hint"),
                on_click=lambda _: ask_tag(platform, key, holder),
                ink=True,
            )
        )
        return ft.Row(wrap=True, spacing=4, run_spacing=4, controls=items)

    def render_off(source: str) -> None:
        """The source's topics it chose not to post (× forgets one: the bot asks again)."""
        lines: list[ft.Control] = []
        for t in state["cfg"].tags.off.get(source, []):
            gone = (source, t) in off_removed

            def toggle(_: object, t: str = t) -> None:
                off_removed.symmetric_difference_update({(source, t)})
                rerender()
                page.update()

            lines.append(
                ft.Row(
                    spacing=2,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        _struck(get_string("post_map_off_line", label=label_of(t)), gone, 12),
                        _mini(
                            ft.Icons.UNDO if gone else ft.Icons.CLOSE,
                            get_string("post_map_topic_undo" if gone else "post_map_off_remove"),
                            toggle,
                            COLORS["text_sub"],
                        ),
                    ],
                )
            )
        rows[source]["off"].controls = lines

    # ---------- rebrand one channel (tab 3) ----------

    def rebrand_req(platform: str, key: str) -> dict | None:
        want = f"{platform}:{key}".lower()
        return next((r for cid, r in state["rebrands"].items() if cid.lower() == want), None)

    def show_rebrand(platform: str, key: str, view: ft.Text, button: ft.Control) -> bool:
        """Fill one status line; True while that rebrand runs."""
        req = rebrand_req(platform, key)
        line = rebrand_line(req)
        view.value = line[1] if line else ""
        view.color = COLORS["text_sub"] if not line or line[0] else COLORS["error"]
        view.visible = bool(line)
        running = bool(line) and (req or {}).get("status") in post_map.REBRAND_ACTIVE
        button.disabled = running
        return running

    def refresh_rebrands() -> bool:
        """Update the status lines; True while a request is still running."""
        state["rebrands"] = post_map.rebrands()
        running = False
        for platform, key, view, button in rebrand_views:
            running |= show_rebrand(platform, key, view, button)
        return running

    def poll_rebrands() -> None:
        if state["rebrand_poll"]:
            return
        state["rebrand_poll"] = True

        def loop() -> None:
            try:
                while state["open"]:
                    time.sleep(REBRAND_POLL_SECONDS)
                    running = refresh_rebrands()
                    try:
                        page.update()
                    except Exception:
                        return
                    if not running:
                        return
            finally:
                state["rebrand_poll"] = False

        threading.Thread(target=loop, daemon=True).start()

    def ask_rebrand(platform: str, key: str, holder: str) -> None:
        name = channel_text(platform, key, page_names.get(key, ""))
        channel = f"{SITE[platform]} {name}"
        topic = ft.TextField(
            label=get_string("post_map_rebrand_topic"),
            helper=get_string("post_map_rebrand_topic_hint"),
            **DLG_FIELD_KWARGS,
        )
        note = ft.TextField(
            label=get_string("post_map_rebrand_note"),
            multiline=True,
            min_lines=2,
            max_lines=4,
            **DLG_FIELD_KWARGS,
        )
        keep = ft.Checkbox(
            label=get_string("post_map_rebrand_keep"), value=False, active_color=COLORS["sidebar"]
        )
        msg = ft.Text("", size=12, color=COLORS["error"], visible=False)

        def go(_: object) -> None:
            try:
                reload_map(save_table())  # keep the other edits: the rebrand rewrites the map
                post_map.start_rebrand(
                    platform,
                    key,
                    note.value or "",
                    bool(keep.value),
                    topic=(topic.value or "").strip(),
                    holder=holder,
                )
            except post_map.PostMapError as e:
                msg.value, msg.visible = str(e), True
                page.update()
                return
            page.pop_dialog()
            log(get_string("post_map_rebrand_started", channel=channel))
            # The channel left every route and lost its tags: show the map as it is now
            reload_map(post_map.current(), reset_picks=True)
            if refresh_rebrands():
                poll_rebrands()
            page.update()

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=COLORS["card_bg"],
                title=ft.Text(
                    get_string("post_map_rebrand_title", channel=channel),
                    size=17,
                    font_family=FONT_BOLD,
                    color=COLORS["text_main"],
                ),
                content=ft.Container(
                    width=500,
                    content=ft.Column(
                        tight=True,
                        spacing=10,
                        controls=[
                            ft.Text(
                                get_string(
                                    "post_map_rebrand_explain", channel=channel, holder=holder
                                ),
                                size=13,
                                color=COLORS["text_sub"],
                            ),
                            topic,
                            note,
                            keep,
                            msg,
                        ],
                    ),
                ),
                actions=[
                    ft.TextButton(
                        get_string("cancel"),
                        style=ft.ButtonStyle(color=COLORS["text_sub"]),
                        on_click=lambda _: page.pop_dialog(),
                    ),
                    ft.Button(
                        get_string("post_map_rebrand_go"),
                        icon=ft.Icons.AUTORENEW,
                        style=ft.ButtonStyle(bgcolor=COLORS["error"], color=COLORS["card_bg"]),
                        on_click=go,
                    ),
                ],
            )
        )

    # ---------- channel cells (Fanpage / TikTok / YouTube) ----------

    def add_pick(source: str, platform: str, key: str, holder: str) -> None:
        chosen = picks[source][platform]
        if key.lower() not in {p["key"].lower() for p in chosen}:
            chosen.append({"key": key, "holder": holder})
        rerender()
        page.update()

    def drop_pick(source: str, platform: str, key: str) -> None:
        picks[source][platform] = [
            p for p in picks[source][platform] if p["key"].lower() != key.lower()
        ]
        rerender()
        page.update()

    def ask_typed(source: str, platform: str) -> None:
        label, hint = {
            "fanpage": ("post_map_pages", "post_map_pages_hint"),
            "tiktok": ("post_map_tiktok", "post_map_tiktok_hint"),
            "youtube": ("post_map_youtube", "post_map_youtube_hint"),
        }[platform]
        field = ft.TextField(
            label=get_string(label), helper=get_string(hint), autofocus=True, **DLG_FIELD_KWARGS
        )
        msg = ft.Text("", size=12, color=COLORS["error"], visible=False)

        def go(_: object) -> None:
            raw = (field.value or "").strip()
            items = post_map.page_ids(raw) if platform == "fanpage" else [raw]
            keys = [post_map.channel_key(platform, i) for i in items if str(i).strip()]
            if not keys or not all(keys):
                msg.value = get_string("post_map_typed_bad", site=SITE[platform], value=raw[:60])
                msg.visible = True
                page.update()
                return
            page.pop_dialog()
            for key in keys:
                add_pick(source, platform, key, "")

        field.on_submit = go
        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=COLORS["card_bg"],
                title=ft.Text(
                    get_string("post_map_typed_title", site=SITE[platform], name=source),
                    size=17,
                    font_family=FONT_BOLD,
                    color=COLORS["text_main"],
                ),
                content=ft.Container(
                    width=440,
                    content=ft.Column(
                        tight=True,
                        spacing=10,
                        controls=[
                            ft.Text(
                                get_string("post_map_typed_note", name=source),
                                size=13,
                                color=COLORS["text_sub"],
                            ),
                            field,
                            msg,
                        ],
                    ),
                ),
                actions=[
                    ft.TextButton(
                        get_string("cancel"),
                        style=ft.ButtonStyle(color=COLORS["text_sub"]),
                        on_click=lambda _: page.pop_dialog(),
                    ),
                    ft.Button(
                        get_string("post_map_typed_add"),
                        icon=ft.Icons.ADD,
                        style=ACCENT_STYLE,
                        on_click=go,
                    ),
                ],
            )
        )

    def add_menu(source: str, platform: str) -> ft.PopupMenuButton:
        picked = {p["key"].lower() for p in picks[source][platform]}
        groups: dict[str, list[dict]] = {}
        for c in state["inv"][platform]:
            if c["key"].lower() not in picked:
                groups.setdefault(c["holder"], []).append(c)
        items: list[ft.PopupMenuItem] = []
        for holder in sorted(groups, key=lambda h: (h != source, h.lower())):
            items.append(
                ft.PopupMenuItem(
                    content=ft.Text(
                        get_string("post_map_menu_holder", name=holder),
                        size=11.5,
                        font_family=FONT_SEMIBOLD,
                        color=COLORS["text_dim"],
                    ),
                    disabled=True,
                    height=30,
                )
            )
            for c in groups[holder]:
                text = channel_text(
                    platform, c["key"], c.get("name") or page_names.get(c["key"], "")
                )
                if not c.get("held"):
                    text += " " + get_string("post_map_not_held")
                items.append(
                    ft.PopupMenuItem(
                        content=ft.Text(text, size=12.5, color=COLORS["text_main"]),
                        on_click=lambda _, k=c["key"], h=holder: add_pick(source, platform, k, h),
                    )
                )
        if not items:
            items.append(
                ft.PopupMenuItem(
                    content=ft.Text(
                        get_string("post_map_route_no_channel", site=SITE[platform]),
                        size=12,
                        color=COLORS["text_dim"],
                    ),
                    disabled=True,
                )
            )
        items.append(
            ft.PopupMenuItem(
                icon=ft.Icons.EDIT_OUTLINED,
                content=ft.Text(get_string("post_map_typed"), size=12.5, color=COLORS["sidebar"]),
                on_click=lambda _: ask_typed(source, platform),
            )
        )
        return ft.PopupMenuButton(
            icon=ft.Icons.ADD,
            icon_color=COLORS["sidebar"],
            icon_size=18,
            tooltip=get_string("post_map_route_add"),
            bgcolor=COLORS["card_bg"],
            items=items,
        )

    def render_channels(source: str, platform: str) -> None:
        cell: ft.Column = rows[source]["cells"][platform]
        lines: list[ft.Control] = []
        for pick in picks[source][platform]:
            key = pick["key"]
            holder = pick["holder"] or holder_of(platform, key) or source
            text = channel_text(platform, key, page_names.get(key, ""))
            if holder != source:
                text += f" · {holder}"
            lines.append(
                ft.Column(
                    spacing=3,
                    tight=True,
                    controls=[
                        ft.Chip(
                            label=ft.Text(text, size=12, color=COLORS["text_main"]),
                            bgcolor=COLORS["bg"],
                            border_side=ft.BorderSide(1, COLORS["card_border"]),
                            on_delete=lambda _, k=key: drop_pick(source, platform, k),
                            delete_icon_tooltip=get_string("post_map_route_remove"),
                            tooltip=None if pick["holder"] else get_string("post_map_typed_chip"),
                        ),
                        ft.Container(
                            padding=ft.Padding.only(left=6),
                            content=tags_block(platform, key, holder),
                        ),
                    ],
                )
            )
        if not lines:
            lines.append(
                ft.Text(
                    get_string("post_map_route_none"),
                    size=12,
                    italic=True,
                    color=COLORS["text_dim"],
                )
            )
        cell.controls = [*lines, add_menu(source, platform)]

    def update_warning(source: str) -> None:
        p = by_name[source]
        missing = [
            SITE[plat]
            for plat, on in (
                ("fanpage", p.auto_post_fanpage),
                ("tiktok", p.auto_post_tiktok),
                ("youtube", p.auto_post_youtube),
            )
            if on and not picks[source][plat]
        ]
        warn: ft.Text = rows[source]["warning"]
        warn.value = get_string("post_map_missing", target=" / ".join(missing))
        warn.visible = bool(missing)

    # ---------- tab 3: every channel, how it performs ----------

    def query() -> str:
        return (search.value or "").strip().lower()

    def stats_items() -> list[dict]:
        out = []
        for platform in CHANNEL_COLUMNS:
            for c in state["inv"][platform]:
                st = state["stats"].get(f"{platform}:{c['key'].lower()}") or {}
                name = c.get("name") or page_names.get(c["key"], "") or str(st.get("name") or "")
                out.append(
                    {
                        "platform": platform,
                        "c": c,
                        "st": st,
                        "name": name,
                        "label": (name or c["key"]) if platform == "fanpage" else "@" + c["key"],
                        "sources": [
                            s
                            for s in names
                            if any(p["key"].lower() == c["key"].lower() for p in picks[s][platform])
                        ],
                    }
                )
        return out

    def n(value: object) -> float:
        return float(value) if _is_count(value) else -1.0

    sort_keys: dict[int, Callable[[dict], object]] = {
        0: lambda i: i["label"].lower(),
        1: lambda i: CHANNEL_COLUMNS.index(i["platform"]),
        2: lambda i: i["c"]["holder"].lower(),
        3: lambda i: ", ".join(i["sources"]).lower(),
        5: lambda i: n(i["st"].get("followers")),
        6: lambda i: n(i["st"].get("views")),
        7: lambda i: n(i["st"].get("posts")),
        8: lambda i: n((i["st"].get("best") or {}).get("views")),
        9: lambda i: n(i["st"].get("views_28d")),
        10: lambda i: str(i["st"].get("at") or ""),
    }

    def stats_row(i: dict) -> ft.DataRow:
        platform, c, st = i["platform"], i["c"], i["st"]
        key, holder = c["key"], c["holder"]
        minor = (key if i["name"] else "") if platform == "fanpage" else i["name"]
        best = st.get("best") or None
        status = ft.Text("", size=11.5, visible=False)
        button = ft.TextButton(
            get_string("post_map_rebrand"),
            icon=ft.Icons.AUTORENEW,
            tooltip=get_string("post_map_rebrand_hint"),
            style=ft.ButtonStyle(color=COLORS["sidebar"]),
            on_click=lambda _: ask_rebrand(platform, key, holder),
        )
        show_rebrand(platform, key, status, button)
        rebrand_views.append((platform, key, status, button))
        if platform == "youtube" and (
            _is_count(st.get("views_28d")) or _is_count(st.get("watch_hours_28d"))
        ):
            yt28: ft.Control = ft.Text(
                get_string(
                    "post_map_stat_28d",
                    views=_num(st.get("views_28d")),
                    hours=_num(st.get("watch_hours_28d")),
                ),
                size=12,
                font_family=FONT_DATA,
                color=COLORS["text_main"],
            )
        else:
            yt28 = ft.Text("—", size=12, color=COLORS["text_dim"])
        cells = [
            ft.Column(
                spacing=0,
                tight=True,
                controls=[
                    ft.Text(
                        i["label"], size=13, font_family=FONT_SEMIBOLD, color=COLORS["text_main"]
                    ),
                    ft.Text(minor, size=11.5, font_family=FONT_DATA, color=COLORS["text_dim"]),
                    ft.Container(
                        padding=ft.Padding.only(top=4),
                        content=ft.Column(spacing=0, tight=True, controls=[button, status]),
                    ),
                ],
            ),
            ft.Text(SITE[platform], size=12.5, color=COLORS["text_main"]),
            ft.Column(
                spacing=0,
                tight=True,
                controls=[
                    ft.Text(holder, size=12.5, color=COLORS["text_main"]),
                    ft.Text(
                        "" if c.get("held") else get_string("post_map_not_held"),
                        size=11.5,
                        color=COLORS["text_dim"],
                    ),
                ],
            ),
            ft.Text(
                ", ".join(i["sources"]) or get_string("post_map_sources_none"),
                size=12.5,
                color=COLORS["text_main"] if i["sources"] else COLORS["text_dim"],
            ),
            tags_block(platform, key, holder),
            _count(st.get("followers"), st.get("followers_delta")),
            _count(st.get("views"), st.get("views_delta")),
            _count(st.get("posts")),
            ft.Column(
                spacing=0,
                tight=True,
                controls=[
                    ft.Text(
                        best.get("title") or "—",
                        size=12,
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        tooltip=best.get("title") or None,
                        color=COLORS["text_main"],
                    ),
                    ft.Text(
                        get_string("post_map_stat_views", count=_num(best.get("views"))),
                        size=11.5,
                        font_family=FONT_DATA,
                        color=COLORS["text_dim"],
                    ),
                ],
            )
            if best
            else ft.Text("—", size=12, color=COLORS["text_dim"]),
            yt28,
            ft.Column(
                spacing=0,
                tight=True,
                controls=[
                    ft.Text(
                        st.get("at") or get_string("post_map_stat_none"),
                        size=12,
                        font_family=FONT_DATA if st.get("at") else None,
                        color=COLORS["text_main"] if st.get("at") else COLORS["text_dim"],
                    ),
                    ft.Text(
                        str(st.get("error") or ""),
                        size=11.5,
                        color=COLORS["error"],
                        visible=bool(st.get("error")),
                    ),
                ],
            ),
        ]
        return ft.DataRow(cells=[_cell(x, 0, sizer3, k) for k, x in enumerate(cells)])

    def render_stats() -> None:
        rebrand_views.clear()
        sizer3.forget_rows()
        q = query()
        items = sorted(
            stats_items(),
            key=lambda i: (
                i["c"]["holder"].lower(),
                CHANNEL_COLUMNS.index(i["platform"]),
                i["label"].lower(),
            ),
        )
        col, asc = state["sort"]
        if col in sort_keys:
            items.sort(key=sort_keys[col], reverse=not asc)
        if q:
            items = [
                i
                for i in items
                if q in i["c"]["holder"].lower()
                or q in i["label"].lower()
                or any(q in s.lower() for s in i["sources"])
            ]
        table3.rows = [stats_row(i) for i in items]
        table3.sort_column_index = col
        table3.sort_ascending = asc
        stats_empty.visible = not items

    def sort_stats(e: ft.DataColumnSortEvent) -> None:
        state["sort"] = (e.column_index, e.ascending)
        render_stats()
        page.update()

    # ---------- account check ----------

    def show_check(name: str, result: dict | None) -> None:
        rows[name]["check_box"].controls = [
            ft.Text(
                ("✓ " if ok else "✗ ") + text,
                size=11.5,
                color=COLORS["text_sub"] if ok else COLORS["error"],
            )
            for ok, text in check_lines(result)
        ]

    def rerender() -> None:
        for source in rows:
            for platform in CHANNEL_COLUMNS:
                render_channels(source, platform)
            render_off(source)
            update_warning(source)
        render_stats()

    def reload_map(
        cfg: post_map.PostMap, reset_picks: bool = False, keep_pending: bool = False
    ) -> None:
        """After a save, a check or a rebrand: the saved map, every channel the accounts manage, the stats."""
        state["cfg"] = cfg
        state["inv"] = post_map.inventory(names, cfg.profiles)
        state["stats"] = post_map.channel_stats(names)
        if not keep_pending:
            tags_removed.clear()
            tags_added.clear()
            off_removed.clear()
        if reset_picks:
            for name in names:
                picks[name] = initial_picks(name)
        # saved midway (check, rebrand): new rules now have their id
        if len(cfg.auto_rules) == len(rule_rows):
            for r, saved in zip(rule_rows, cfg.auto_rules, strict=True):
                r["id"] = saved["id"]
                r["id_text"].value, r["id_text"].color = saved["id"], COLORS["text_main"]
        learn_names()
        rerender()

    def watch(name: str) -> None:
        while state["open"]:
            time.sleep(CHECK_POLL_SECONDS)
            result = post_map.check_result(name)
            show_check(name, result)
            done = not result or not result.get("running")
            if done:
                cfg = post_map.current()
                # The check may have written the channels it found into the map: route this profile's
                # empty platforms to them, so Save keeps them
                mine = post_map.held(cfg.profiles.get(name) or {})
                for platform in post_map.PLATFORMS:
                    if not picks[name][platform]:
                        picks[name][platform] = [{"key": k, "holder": name} for k in mine[platform]]
                reload_map(cfg, keep_pending=True)
            try:
                page.update()
            except Exception:
                return
            if done:
                return

    def save_table() -> post_map.PostMap:
        return post_map.save_table(
            names,
            collect_settings(),
            collect_routes(),
            tags_removed=[[p, k, t] for p, k, t in sorted(tags_removed)],
            tags_added=[[a["platform"], a["key"], a["label"], a["holder"]] for a in tags_added],
            off_removed=[[s, t] for s, t in sorted(off_removed)],
            auto_rules=collect_rules(),
        )

    def start_check(_: object, name: str) -> None:
        try:
            reload_map(save_table())  # the check compares against the saved map
            post_map.start_check(name)
        except post_map.PostMapError as e:
            show_check(name, {"running": False, "at": "", "error": str(e)})
            page.update()
            return
        show_check(name, {"running": True})
        page.update()
        threading.Thread(target=watch, args=(name,), daemon=True).start()

    # ---------- tables ----------

    def direct_note(name: str) -> str:
        p = by_name[name]
        if not p.proxy:
            return get_string("post_map_proxy_note_none")
        via = [
            get_string(f"post_direct_{site}")
            for site, cb in rows[name]["direct"].items()
            if not cb.value
        ]
        if not via:
            return get_string("post_map_proxy_note_direct")
        return get_string("post_map_proxy_note_via", sites=", ".join(via))

    # tab 1 columns: profile, one per platform, posts a day, hours, caption language
    sizer1 = ColumnSizer(
        "channels", (W_PROFILE, *[W_CHANNELS] * len(CHANNEL_COLUMNS), W_PER_DAY, W_HOURS, W_LANG)
    )
    n_plat = len(CHANNEL_COLUMNS)
    table1 = _table(
        [
            _column(get_string("col_profile"), W_PROFILE, sizer=sizer1, k=0),
            *[
                _column(
                    SITE[plat],
                    W_CHANNELS,
                    get_string("post_map_col_channels_hint", site=SITE[plat]),
                    sizer=sizer1,
                    k=1 + n,
                )
                for n, plat in enumerate(CHANNEL_COLUMNS)
            ],
            _column(
                get_string("post_map_col_per_day"),
                W_PER_DAY,
                get_string("post_map_per_day_hint"),
                sizer=sizer1,
                k=1 + n_plat,
            ),
            _column(
                get_string("post_map_col_hours"),
                W_HOURS,
                get_string("post_map_hours_hint"),
                sizer=sizer1,
                k=2 + n_plat,
            ),
            _column(
                get_string("post_map_caption_lang"),
                W_LANG,
                get_string("post_map_caption_lang_hint"),
                sizer=sizer1,
                k=3 + n_plat,
            ),
        ]
    )
    sizer1.table = table1
    sizer2 = ColumnSizer("proxy", (W_NAME, W_PROXY, W_DIRECT, W_NOTE))
    table2 = _table(
        [
            _column(get_string("col_profile"), W_NAME, sizer=sizer2, k=0),
            _column(get_string("col_proxy"), W_PROXY, sizer=sizer2, k=1),
            _column(
                get_string("post_direct"),
                W_DIRECT,
                get_string("post_direct_hint"),
                sizer=sizer2,
                k=2,
            ),
            _column(get_string("post_map_col_note"), W_NOTE, sizer=sizer2, k=3),
        ]
    )
    sizer2.table = table2
    stats_heads = (
        ("post_map_col_channel", None),
        ("post_map_col_platform", None),
        ("col_profile", None),
        ("post_map_col_sources", "post_map_col_sources_hint"),
        ("post_map_col_topics", "post_map_col_topics_hint"),
        ("post_map_col_followers", None),
        ("post_map_col_views", "post_map_col_views_hint"),
        ("post_map_col_posts", None),
        ("post_map_col_best", None),
        ("post_map_col_yt28", None),
        ("post_map_col_at", None),
    )
    sizer3 = ColumnSizer("stats", W_STATS)
    table3 = _table(
        [
            _column(
                get_string(label),
                W_STATS[k],
                get_string(hint) if hint else None,
                sort_stats if k in sort_keys else None,
                sizer3,
                k,
            )
            for k, (label, hint) in enumerate(stats_heads)
        ]
    )
    sizer3.table = table3
    stats_empty = ft.Text(
        get_string("post_map_none_channels"), size=12.5, color=COLORS["text_dim"], visible=False
    )
    rows1: dict[str, ft.DataRow] = {}
    rows2: dict[str, ft.DataRow] = {}

    for p in ordered:
        entry = state["cfg"].profiles.get(p.name, {})
        targets = [
            SITE[plat]
            for plat, on in (
                ("fanpage", p.auto_post_fanpage),
                ("tiktok", p.auto_post_tiktok),
                ("youtube", p.auto_post_youtube),
            )
            if on
        ]
        row = {
            "cells": {plat: ft.Column(spacing=6, tight=True) for plat in CHANNEL_COLUMNS},
            "off": ft.Column(spacing=0, tight=True),
            "warning": ft.Text("", size=11.5, color=COLORS["error"], visible=False),
            "check_box": ft.Column(spacing=1, tight=True),
            "per_day": ft.TextField(
                value=str(entry.get("max_per_day") or 0),
                keyboard_type=ft.KeyboardType.NUMBER,
                **FIELD_KWARGS,
            ),
            "hours": ft.TextField(value=entry.get("hours", ""), **FIELD_KWARGS),
            "lang": ft.Dropdown(
                value=entry.get("caption_lang") or "-",
                options=[
                    ft.DropdownOption(key=k or "-", text=v) for k, v in post_map.LANGS.items()
                ],
                dense=True,
                width=W_LANG - 20,
                text_size=13,
                **kw_dd,
            ),
            "direct": {
                site: ft.Checkbox(
                    label=get_string(f"post_direct_{site}"),
                    value=site in p.post_direct,
                    active_color=COLORS["sidebar"],
                )
                for site in POST_SITES
            },
            "direct_was": list(p.post_direct),
            "note": ft.Text("", size=12, color=COLORS["text_sub"]),
        }
        rows[p.name] = row
        show_check(p.name, post_map.check_result(p.name))
        if (post_map.check_result(p.name) or {}).get("running"):
            threading.Thread(target=watch, args=(p.name,), daemon=True).start()

        profile_cell = ft.Column(
            spacing=2,
            tight=True,
            controls=[
                ft.Text(p.name, size=14, font_family=FONT_SEMIBOLD, color=COLORS["text_main"]),
                ft.Text(
                    get_string("post_map_auto", targets=", ".join(targets))
                    if targets
                    else get_string("post_map_auto_off"),
                    size=12,
                    color=COLORS["text_sub"] if targets else COLORS["text_dim"],
                ),
                row["off"],
                ft.TextButton(
                    get_string("post_map_check"),
                    icon=ft.Icons.VERIFIED_USER_OUTLINED,
                    style=ft.ButtonStyle(
                        color=COLORS["sidebar"], padding=ft.Padding.symmetric(horizontal=4)
                    ),
                    on_click=lambda e, n=p.name: start_check(e, n),
                ),
                row["warning"],
                row["check_box"],
            ],
        )
        rows1[p.name] = ft.DataRow(
            cells=[
                _cell(profile_cell, 0, sizer1, 0),
                *[
                    _cell(row["cells"][plat], 0, sizer1, 1 + n)
                    for n, plat in enumerate(CHANNEL_COLUMNS)
                ],
                _cell(row["per_day"], 0, sizer1, 1 + n_plat),
                _cell(row["hours"], 0, sizer1, 2 + n_plat),
                _cell(row["lang"], 0, sizer1, 3 + n_plat),
            ]
        )

        def direct_changed(_: object, name: str = p.name) -> None:
            rows[name]["note"].value = direct_note(name)
            page.update()

        for cb in row["direct"].values():
            cb.on_change = direct_changed
        row["note"].value = direct_note(p.name)
        rows2[p.name] = ft.DataRow(
            cells=[
                _cell(
                    ft.Text(p.name, size=14, font_family=FONT_SEMIBOLD, color=COLORS["text_main"]),
                    0,
                    sizer2,
                    0,
                ),
                _cell(
                    ft.Text(
                        get_string("post_map_has_proxy")
                        if p.proxy
                        else get_string("no_proxy_short"),
                        size=12.5,
                        color=COLORS["text_main"] if p.proxy else COLORS["text_dim"],
                    ),
                    0,
                    sizer2,
                    1,
                ),
                _cell(
                    ft.Row(spacing=4, wrap=True, controls=list(row["direct"].values())),
                    0,
                    sizer2,
                    2,
                ),
                _cell(row["note"], 0, sizer2, 3),
            ]
        )

    # ---------- filter ----------

    def apply_filter(_: object = None) -> None:
        q = query()
        shown = [p.name for p in ordered if q in p.name.lower()]
        table1.rows = [rows1[n] for n in shown]
        table2.rows = [rows2[n] for n in shown]
        render_stats()
        if _ is not None:
            page.update()

    search = ft.TextField(
        hint_text=get_string("post_map_filter"),
        prefix_icon=ft.Icons.SEARCH,
        width=320,
        on_change=apply_filter,
        **FIELD_KWARGS,
    )
    state["rebrands"] = post_map.rebrands()
    rerender()
    apply_filter()
    if any(show_rebrand(pl, k, v, b) for pl, k, v, b in rebrand_views):
        poll_rebrands()

    def sheet(hint: str, table: ft.DataTable, empty: ft.Control | None = None) -> ft.Control:
        """A tab: its hint, then the table, scrolling both ways. The sideways scroll wraps the vertical one, so its
        bar sits at the bottom of the visible area (not under the last row) and the far right columns can always be
        reached: drag that bar or Shift + mouse wheel."""
        return ft.Column(
            expand=True,
            spacing=8,
            controls=[
                ft.Container(
                    padding=ft.Padding.only(top=10),
                    content=ft.Text(
                        hint + "  " + get_string("post_map_col_resize_hint"),
                        size=12.5,
                        color=COLORS["text_sub"],
                    ),
                ),
                ft.Row(
                    expand=True,
                    scroll=ft.ScrollMode.ALWAYS,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        ft.Column(
                            scroll=ft.ScrollMode.AUTO,
                            controls=[table, *([empty] if empty else [])],
                        )
                    ],
                ),
            ],
        )

    # ---------- tab 4: auto-approve rules by topic / tag (saved with the table) ----------

    sizer4 = ColumnSizer("rules", W_RULE)
    rule_heads = (
        ("post_map_auto_col_id", None),
        ("post_map_auto_col_label", None),
        ("post_map_auto_col_profile", None),
        ("post_map_auto_col_match", "post_map_auto_col_match_hint"),
        ("post_map_auto_col_exclude", "post_map_auto_col_exclude_hint"),
        ("post_map_auto_col_min", "post_map_auto_col_min_hint"),
        ("post_map_auto_col_on", None),
        ("", None),
    )
    table4 = _table(
        [
            _column(
                get_string(label) if label else "",
                W_RULE[k],
                get_string(hint) if hint else None,
                sizer=sizer4,
                k=k,
            )
            for k, (label, hint) in enumerate(rule_heads)
        ]
    )
    sizer4.table = table4
    rules_empty = ft.Text(get_string("post_map_auto_none"), size=12.5, color=COLORS["text_dim"])

    def render_rules() -> None:
        table4.rows = [r["row"] for r in rule_rows]
        rules_empty.visible = not rule_rows

    def rule_row(rule: dict) -> None:
        r: dict = {
            "id": rule.get("id", ""),
            "label": ft.TextField(value=rule.get("label", ""), **FIELD_KWARGS),
            "profile": ft.Dropdown(
                value=rule.get("profile") or "*",
                options=[ft.DropdownOption(key="*", text=get_string("post_map_auto_all"))]
                + [ft.DropdownOption(key=n, text=n) for n in names],
                dense=True,
                width=W_RULE[2] - 20,
                text_size=13,
                **kw_dd,
            ),
            "match": ft.TextField(
                value=", ".join(rule.get("match") or []),
                hint_text="long-tam*, #tag",
                multiline=True,
                min_lines=1,
                max_lines=3,
                **FIELD_KWARGS,
            ),
            "exclude": ft.TextField(
                value=", ".join(rule.get("exclude") or []),
                hint_text="*-review",
                **FIELD_KWARGS,
            ),
            "min": ft.TextField(
                value=str(rule.get("min", post_map.AUTO_MIN_DEFAULT)),
                keyboard_type=ft.KeyboardType.NUMBER,
                **FIELD_KWARGS,
            ),
            "on": ft.Checkbox(value=bool(rule.get("on", True)), active_color=COLORS["sidebar"]),
        }

        def drop(_: object) -> None:
            rule_rows.remove(r)
            render_rules()
            page.update()

        r["id_text"] = ft.Text(
            r["id"] or "—",
            size=13,
            font_family=FONT_DATA,
            color=COLORS["text_main"] if r["id"] else COLORS["text_dim"],
        )
        r["row"] = ft.DataRow(
            cells=[
                *[
                    _cell(r[name], 0, sizer4, k)
                    for k, name in enumerate(
                        ("id_text", "label", "profile", "match", "exclude", "min", "on")
                    )
                ],
                _cell(
                    _mini(
                        ft.Icons.DELETE_OUTLINE,
                        get_string("post_map_auto_remove"),
                        drop,
                        COLORS["text_sub"],
                    ),
                    0,
                    sizer4,
                    7,
                ),
            ]
        )
        rule_rows.append(r)

    def add_rule(_: object) -> None:
        rule_row({"profile": "*", "min": post_map.AUTO_MIN_DEFAULT, "on": True})
        render_rules()
        page.update()

    def collect_rules() -> list[dict]:
        return [
            {
                "id": r["id"],
                "label": (r["label"].value or "").strip(),
                "profile": r["profile"].value or "*",
                "match": r["match"].value or "",
                "exclude": r["exclude"].value or "",
                "min": (r["min"].value or "").strip() or post_map.AUTO_MIN_DEFAULT,
                "on": bool(r["on"].value),
            }
            for r in rule_rows
        ]

    for rule in state["cfg"].auto_rules:
        rule_row(rule)
    render_rules()
    known_topics = sorted(set(state["cfg"].tags.labels.values()), key=str.lower)
    rules_footer = ft.Column(
        spacing=6,
        tight=True,
        controls=[
            rules_empty,
            ft.TextButton(
                get_string("post_map_auto_add"),
                icon=ft.Icons.ADD,
                style=ft.ButtonStyle(color=COLORS["sidebar"]),
                on_click=add_rule,
            ),
            ft.Text(
                get_string("post_map_auto_known", topics=", ".join(known_topics[:30])),
                size=12,
                color=COLORS["text_dim"],
                visible=bool(known_topics),
                selectable=True,
            ),
        ],
    )

    no_profile = ft.Text(get_string("post_map_none"), size=12.5, color=COLORS["text_dim"])
    tabs = ft.Tabs(
        length=4,
        selected_index=0,
        expand=True,
        content=ft.Column(
            expand=True,
            spacing=0,
            controls=[
                ft.TabBar(
                    tabs=[
                        ft.Tab(label=get_string("post_map_tab_channels")),
                        ft.Tab(label=get_string("post_map_tab_proxy")),
                        ft.Tab(label=get_string("post_map_tab_stats")),
                        ft.Tab(label=get_string("post_map_tab_auto")),
                    ],
                    label_color=COLORS["text_main"],
                    unselected_label_color=COLORS["text_dim"],
                    indicator_color=COLORS["sidebar"],
                    divider_color=COLORS["card_border"],
                    label_text_style=ft.TextStyle(font_family=FONT_SEMIBOLD, size=13.5),
                    unselected_label_text_style=ft.TextStyle(size=13.5),
                ),
                ft.TabBarView(
                    expand=True,
                    controls=[
                        sheet(
                            get_string("post_map_tab_channels_hint"),
                            table1,
                            None if rows else no_profile,
                        ),
                        sheet(get_string("post_map_tab_proxy_hint"), table2),
                        sheet(get_string("post_map_tab_stats_hint"), table3, stats_empty),
                        sheet(get_string("post_map_tab_auto_hint"), table4, rules_footer),
                    ],
                ),
            ],
        ),
    )

    # ---------- collect and save ----------

    def collect_settings() -> dict[str, dict]:
        return {
            n: {
                "max_per_day": (r["per_day"].value or "0").strip() or "0",
                "hours": r["hours"].value or "",
                "caption_lang": "" if (r["lang"].value or "-") == "-" else r["lang"].value,
            }
            for n, r in rows.items()
        }

    def collect_routes() -> dict[str, dict[str, list]]:
        out: dict[str, dict[str, list]] = {}
        for source, chosen in picks.items():
            out[source] = {}
            for platform in post_map.PLATFORMS:
                items: list = []
                for p in chosen[platform]:
                    if not p["holder"]:  # typed by hand: save_table finds who holds it
                        items.append(p["key"])
                        continue
                    item = {"key": p["key"], "holder": p["holder"]}
                    if platform == "fanpage" and page_names.get(p["key"]):
                        item["name"] = page_names[p["key"]]
                    items.append(item)
                out[source][platform] = items
        return out

    # ---------- size: normal, maximized (small margins), full (covers the app window) ----------

    body = ft.Container(
        content=ft.Column(
            expand=True,
            spacing=6,
            controls=[
                ft.Row(
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[search, ft.Container(expand=True), error],
                ),
                tabs,
            ],
        ),
    )
    prev_resize = page.on_resize

    def apply_size() -> None:
        width, height = page.width or 1400, page.height or 860
        if state["full"]:  # edge to edge over the app window; the app window itself is untouched
            dlg.inset_padding = ft.Padding.all(0)
            dlg.shape = ft.RoundedRectangleBorder(radius=0)
            body.width = max(600, int(width - 48))
            body.height = max(360, int(height - 170))
        elif state["max"]:
            dlg.inset_padding = ft.Padding.all(8)
            dlg.shape = ft.RoundedRectangleBorder(radius=12)
            body.width = max(600, int(width - 16 - 48))
            body.height = max(360, int(height - 16 - 180))
        else:
            dlg.inset_padding = None
            dlg.shape = ft.RoundedRectangleBorder(radius=12)
            body.width = max(820, int(width - 140))
            body.height = max(420, int(height - 300))
        max_btn.icon = ft.Icons.CLOSE_FULLSCREEN if state["max"] else ft.Icons.OPEN_IN_FULL
        max_btn.content = get_string("post_map_restore" if state["max"] else "post_map_maximize")
        full_btn.icon = ft.Icons.FULLSCREEN_EXIT if state["full"] else ft.Icons.FULLSCREEN
        full_btn.content = get_string(
            "post_map_fullscreen_exit" if state["full"] else "post_map_fullscreen"
        )

    def on_resize(e: object) -> None:
        if state["open"]:
            apply_size()
            page.update()
        if callable(prev_resize):
            prev_resize(e)

    def toggle_max(_: object) -> None:
        state["max"], state["full"] = not state["max"], False
        apply_size()
        page.update()

    def toggle_full(_: object) -> None:
        state["full"], state["max"] = not state["full"], False
        apply_size()
        page.update()

    max_btn = ft.TextButton(
        get_string("post_map_maximize"),
        icon=ft.Icons.OPEN_IN_FULL,
        tooltip=get_string("post_map_maximize_hint"),
        style=ft.ButtonStyle(color=COLORS["sidebar"]),
        on_click=toggle_max,
    )
    full_btn = ft.TextButton(
        get_string("post_map_fullscreen"),
        icon=ft.Icons.FULLSCREEN,
        tooltip=get_string("post_map_fullscreen_hint"),
        style=ft.ButtonStyle(color=COLORS["sidebar"]),
        on_click=toggle_full,
    )

    def close(_: object = None) -> None:
        state["open"] = False
        page.on_resize = prev_resize
        page.pop_dialog()

    def on_save(_: ft.ControlEvent) -> None:
        error.visible = False
        try:
            save_table()
        except post_map.PostMapError as e:
            error.value = str(e)
            error.visible = True
            page.update()
            return
        for name, r in rows.items():
            now = [site for site, cb in r["direct"].items() if cb.value]
            if now != r["direct_was"]:
                pm.set_auto_post(name, post_direct=now)
                log(get_string("post_map_direct_saved", name=name))
        done = get_string("post_map_saved")
        log(done)
        close()
        page.show_dialog(ft.SnackBar(ft.Text(done)))

    dlg = ft.AlertDialog(
        modal=True,
        bgcolor=COLORS["card_bg"],
        shape=ft.RoundedRectangleBorder(radius=12),
        title_padding=ft.Padding.only(left=24, right=24, top=22, bottom=0),
        content_padding=ft.Padding.only(left=24, right=24, top=4, bottom=8),
        actions_padding=ft.Padding.only(left=24, right=24, top=8, bottom=20),
        title=ft.Row(
            vertical_alignment=ft.CrossAxisAlignment.START,
            controls=[
                ft.Column(
                    spacing=4,
                    tight=True,
                    expand=True,
                    controls=[
                        ft.Text(
                            get_string("post_map_title"),
                            size=19,
                            font_family=FONT_BOLD,
                            color=COLORS["text_main"],
                        ),
                        ft.Text(
                            get_string("post_map_sub", path=state["cfg"].file),
                            size=13,
                            color=COLORS["text_sub"],
                            selectable=True,
                        ),
                    ],
                ),
                ft.Icon(
                    ft.Icons.INFO_OUTLINE,
                    size=18,
                    color=COLORS["text_sub"],
                    tooltip=get_string("post_map_explain"),
                ),
                max_btn,
                full_btn,
            ],
        ),
        content=body,
        actions=[
            ft.TextButton(
                get_string("cancel"),
                style=ft.ButtonStyle(color=COLORS["text_sub"]),
                on_click=close,
            ),
            ft.Button(
                get_string("save_changes"), icon=ft.Icons.SAVE, style=ACCENT_STYLE, on_click=on_save
            ),
        ],
    )
    apply_size()
    page.on_resize = on_resize
    page.show_dialog(dlg)
