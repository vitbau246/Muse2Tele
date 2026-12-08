import contextlib
import threading
from collections.abc import Callable

import flet as ft

from ...core.strings import get_string
from ...interfaces.protocols import IProxyService
from ...models.profile import POST_SITES, Profile
from ...services.browser.post_bypass import parse_domains
from ...services.proxy.geo_check import GeoCheckResult, check_geo
from ...utils.validation import (
    validate_locale,
    validate_profile_name,
    validate_proxy_format,
    validate_timezone,
)
from ..theme.colors import COLORS, FONT_BOLD, FONT_DATA, FONT_SEMIBOLD
from ..theme.page import build_engine_dropdown, build_os_dropdown
from ..theme.styles import ACCENT_STYLE, DLG_FIELD_KWARGS, OUTLINE_STYLE


def open_profile_dialog(
    page: ft.Page,
    proxy_service: IProxyService,
    on_save: Callable[..., str | None],
    profile: Profile | None = None,
) -> None:
    is_edit = profile is not None
    title = get_string("edit_profile") if is_edit else get_string("create_new_profile")
    subtitle = (
        get_string("editing_profile", name=profile.name)
        if profile is not None
        else get_string("configure_identity")
    )
    save_label = get_string("save_changes") if is_edit else get_string("create_profile_btn")
    save_icon = ft.Icons.SAVE if is_edit else ft.Icons.ADD

    name_field = ft.TextField(
        value=profile.name if profile is not None else "",
        hint_text="" if profile is not None else get_string("enter_profile_name"),
        **DLG_FIELD_KWARGS,
    )
    proxy_field = ft.TextField(
        value=(profile.proxy or "") if profile is not None else "",
        hint_text="socks5://user:pass@host:port",
        text_style=_DATA,
        **DLG_FIELD_KWARGS,
    )
    os_dropdown = build_os_dropdown(
        profile.os_type if profile is not None else "windows",
    )
    os_dropdown.expand = 2
    # Fixed once created: the engines keep incompatible browser data.
    engine_dropdown = build_engine_dropdown(
        profile.engine if profile is not None else "camoufox",
        disabled=is_edit,
    )
    engine_dropdown.expand = 3
    engine_note = ft.Container(
        visible=engine_dropdown.value == "chrome" and not is_edit,
        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        border_radius=8,
        bgcolor=_WARN_TINT,
        content=ft.Row(
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.START,
            controls=[
                ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, size=16, color=COLORS["warning"]),
                ft.Text(
                    get_string("engine_chrome_note"),
                    size=12.5,
                    color=COLORS["warn_text"],
                    expand=True,
                ),
            ],
        ),
    )

    def on_engine_change(_: ft.ControlEvent) -> None:
        engine_note.visible = engine_dropdown.value == "chrome" and not is_edit
        page.update()

    engine_dropdown.on_select = on_engine_change
    timezone_field = ft.TextField(
        value=(profile.timezone or "") if profile is not None else "",
        hint_text="Asia/Ho_Chi_Minh",
        text_style=_DATA,
        **DLG_FIELD_KWARGS,
    )
    locale_field = ft.TextField(
        value=(profile.locale or "") if profile is not None else "",
        hint_text="vi-VN",
        text_style=_DATA,
        **DLG_FIELD_KWARGS,
    )
    fanpage_cb = ft.Checkbox(
        label=get_string("auto_post_fanpage"),
        value=profile.auto_post_fanpage if profile is not None else False,
        active_color=COLORS["sidebar"],
    )
    tiktok_cb = ft.Checkbox(
        label=get_string("auto_post_tiktok"),
        value=profile.auto_post_tiktok if profile is not None else False,
        active_color=COLORS["sidebar"],
    )
    youtube_cb = ft.Checkbox(
        label=get_string("auto_post_youtube"),
        value=profile.auto_post_youtube if profile is not None else False,
        active_color=COLORS["sidebar"],
    )
    chat_cb = ft.Checkbox(
        label=get_string("video_delivery_chat"),
        value=profile is not None and profile.video_delivery == "chat",
        active_color=COLORS["sidebar"],
    )
    direct = list(profile.post_direct) if profile is not None else list(POST_SITES)
    direct_cbs = {
        site: ft.Checkbox(
            label=get_string(f"post_direct_{site}"),
            value=site in direct,
            active_color=COLORS["sidebar"],
        )
        for site in POST_SITES
    }
    bypass_field = ft.TextField(
        value=profile.proxy_bypass if profile is not None else "",
        hint_text="example.com, cdn.example.net",
        text_style=_DATA,
        **DLG_FIELD_KWARGS,
    )
    bypass_error = ft.Text("", size=12, color=COLORS["error"], visible=False)
    geo_error = ft.Text("", size=12, color=COLORS["error"], visible=False)
    # The Check IP report is the only part that can grow; it scrolls on its own
    # so the dialog keeps its height on short windows.
    geo_result = ft.Column(spacing=4, visible=False, scroll=ft.ScrollMode.AUTO)
    name_error = ft.Text("", size=12, color=COLORS["error"], visible=False)
    proxy_error = ft.Text("", size=12, color=COLORS["error"], visible=False)
    check_btn = ft.OutlinedButton(
        get_string("check_proxy"),
        icon=ft.Icons.WIFI_FIND,
        height=38,
        style=OUTLINE_STYLE,
    )

    ip_btn = ft.OutlinedButton(
        get_string("check_ip"),
        icon=ft.Icons.PUBLIC,
        height=38,
        style=OUTLINE_STYLE,
    )
    ip_btn.on_click = lambda _: _do_ip_check(
        page, proxy_field, timezone_field, locale_field, geo_result, ip_btn
    )

    check_btn.on_click = lambda _: _do_proxy_check(
        page,
        proxy_field,
        proxy_error,
        check_btn,
        proxy_service,
    )

    def on_submit(_: ft.ControlEvent) -> None:
        name = (name_field.value or "").strip()
        proxy = (proxy_field.value or "").strip()
        os_type = os_dropdown.value or "windows"
        engine = engine_dropdown.value or "camoufox"
        timezone = (timezone_field.value or "").strip()
        locale = (locale_field.value or "").strip()
        name_error.visible = proxy_error.visible = geo_error.visible = bypass_error.visible = False

        valid_name, name_err = validate_profile_name(name)
        if not valid_name:
            name_error.value = name_err
            name_error.visible = True
            page.update()
            return

        valid_proxy, proxy_err = validate_proxy_format(proxy)
        if not valid_proxy:
            proxy_error.value = proxy_err
            proxy_error.visible = True
            page.update()
            return

        for validate, value in ((validate_timezone, timezone), (validate_locale, locale)):
            valid, geo_err = validate(value)
            if not valid:
                geo_error.value = geo_err
                geo_error.visible = True
                page.update()
                return

        bypass_domains, bypass_bad = parse_domains(bypass_field.value)
        if bypass_bad:
            bypass_error.value = get_string(
                "proxy_bypass_invalid", items=", ".join(bypass_bad)[:120]
            )
            bypass_error.visible = True
            page.update()
            return

        error = on_save(
            name,
            proxy,
            os_type,
            timezone,
            locale,
            engine,
            bool(fanpage_cb.value),
            bool(tiktok_cb.value),
            bool(youtube_cb.value),
            "chat" if chat_cb.value else "link",
            [site for site, cb in direct_cbs.items() if cb.value],
            ", ".join(bypass_domains),
        )
        if error:
            name_error.value = error
            name_error.visible = True
            page.update()
        else:
            page.pop_dialog()

    engine_dropdown.label = None
    os_dropdown.label = None
    for dropdown in (engine_dropdown, os_dropdown):
        # Text fields keep Material's 48px height so rows of fields and
        # dropdowns (which cannot go below 48px) line up.
        dropdown.text_size = 14
    body, max_btn = _resizable_body(page)
    dlg = ft.AlertDialog(
        modal=True,
        # Short windows: the whole dialog scrolls (the last fields used to be pushed out of view)
        scrollable=True,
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
                        ft.Text(title, size=19, font_family=FONT_BOLD, color=COLORS["text_main"]),
                        ft.Text(subtitle, size=13.5, color=COLORS["text_sub"]),
                    ],
                ),
                max_btn,
            ],
        ),
        content=body,
    )
    body.content = ft.Column(
        tight=True,
        spacing=4,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[
            _field(get_string("profile_name"), name_field),
            name_error,
            ft.Row(
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Container(
                        expand=3,
                        content=_field(
                            get_string("browser_engine"),
                            engine_dropdown,
                            get_string("engine_locked") if is_edit else None,
                        ),
                    ),
                    ft.Container(
                        expand=2,
                        content=_field(get_string("operating_system"), os_dropdown),
                    ),
                ],
            ),
            engine_note,
            _field(get_string("proxy_optional"), proxy_field, get_string("proxy_format_hint")),
            ft.Row(spacing=8, controls=[check_btn, ip_btn]),
            proxy_error,
            ft.Row(
                spacing=12,
                controls=[
                    ft.Container(
                        expand=3,
                        content=_field(get_string("timezone_optional"), timezone_field),
                    ),
                    ft.Container(
                        expand=2,
                        content=_field(get_string("locale_optional"), locale_field),
                    ),
                ],
            ),
            ft.Text(get_string("geo_follow_hint"), size=12, color=COLORS["text_dim"]),
            geo_error,
            geo_result,
            _auto_post_section(fanpage_cb, tiktok_cb, youtube_cb, chat_cb, direct_cbs),
            _field(get_string("proxy_bypass"), bypass_field, get_string("proxy_bypass_hint")),
            bypass_error,
        ],
    )
    dlg.actions = [
        ft.TextButton(
            get_string("cancel"),
            style=ft.ButtonStyle(color=COLORS["text_sub"]),
            on_click=lambda _: page.pop_dialog(),
        ),
        ft.Button(
            save_label,
            icon=save_icon,
            style=ACCENT_STYLE,
            on_click=on_submit,
        ),
    ]
    body.content.scroll = ft.ScrollMode.AUTO if _MAXIMIZED["on"] else None
    page.show_dialog(dlg)


DIALOG_WIDTH = 600
_MAXIMIZED = {"on": False}  # remembered for the next dialog while the app runs


def _resizable_body(page: ft.Page) -> tuple[ft.Container, ft.IconButton]:
    """Dialog body plus a maximize / restore button for the title row.

    Maximized: nearly the window's width and height, the content scrolls inside."""
    body = ft.Container(width=DIALOG_WIDTH)
    btn = ft.IconButton(icon_size=20, icon_color=COLORS["text_sub"])

    def apply(on: bool) -> None:
        _MAXIMIZED["on"] = on
        if on:
            body.width = max(DIALOG_WIDTH, int((page.width or 1280) - 160))
            body.height = max(300, int((page.height or 800) - 240))
        else:
            body.width, body.height = DIALOG_WIDTH, None
        # Maximized: fixed height, so the column scrolls. Normal: the (scrollable) dialog scrolls; a scrolling
        # column inside an unbounded height would make Flutter fail.
        if isinstance(body.content, ft.Column):
            body.content.scroll = ft.ScrollMode.AUTO if on else None
        btn.icon = ft.Icons.FULLSCREEN_EXIT if on else ft.Icons.FULLSCREEN
        btn.tooltip = get_string("modal_restore" if on else "modal_maximize")

    def toggle(_: ft.ControlEvent) -> None:
        apply(not _MAXIMIZED["on"])
        page.update()

    btn.on_click = toggle
    apply(_MAXIMIZED["on"])
    return body, btn


_DATA = ft.TextStyle(font_family=FONT_DATA, size=13)
_WARN_TINT = COLORS["warn_tint"]


def _auto_post_section(
    fanpage_cb: ft.Checkbox,
    tiktok_cb: ft.Checkbox,
    youtube_cb: ft.Checkbox,
    chat_cb: ft.Checkbox,
    direct_cbs: dict[str, ft.Checkbox],
) -> ft.Container:
    """Ticks for Muse2Tele's social_post, set apart from the browser identity above."""
    return ft.Container(
        margin=ft.Margin.only(top=14),
        padding=ft.Padding.only(left=12, right=12, top=10, bottom=8),
        border_radius=8,
        border=ft.Border.all(1, COLORS["card_border"]),
        bgcolor=COLORS["bg"],
        content=ft.Column(
            spacing=2,
            tight=True,
            controls=[
                ft.Text(
                    get_string("auto_post_title"),
                    size=12.5,
                    font_family=FONT_SEMIBOLD,
                    color=COLORS["text_sub"],
                ),
                fanpage_cb,
                tiktok_cb,
                youtube_cb,
                ft.Text(get_string("auto_post_hint"), size=12, color=COLORS["text_dim"]),
                chat_cb,
                ft.Text(get_string("video_delivery_hint"), size=12, color=COLORS["text_dim"]),
                ft.Text(
                    get_string("post_direct"),
                    size=12.5,
                    font_family=FONT_SEMIBOLD,
                    color=COLORS["text_sub"],
                ),
                ft.Row(wrap=True, spacing=4, run_spacing=0, controls=list(direct_cbs.values())),
                ft.Text(get_string("post_direct_hint"), size=12, color=COLORS["text_dim"]),
            ],
        ),
    )


def _field(label: str, control: ft.Control, hint: str | None = None) -> ft.Column:
    """A label set above its field, with an optional hint below, as in the web panel."""
    return ft.Column(
        spacing=6,
        tight=True,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[
            ft.Container(
                padding=ft.Padding.only(top=10),
                content=ft.Text(
                    label, size=12.5, font_family=FONT_SEMIBOLD, color=COLORS["text_sub"]
                ),
            ),
            control,
            *([ft.Text(hint, size=12, color=COLORS["text_dim"])] if hint else []),
        ],
    )


def _do_proxy_check(
    page: ft.Page,
    proxy_field: ft.TextField,
    proxy_error: ft.Text,
    check_btn: ft.OutlinedButton,
    proxy_service: IProxyService,
) -> None:
    proxy = (proxy_field.value or "").strip()
    if not proxy:
        proxy_error.value = get_string("enter_proxy_to_check")
        proxy_error.color = COLORS["warning"]
        proxy_error.visible = True
        page.update()
        return

    check_btn.content = ft.Text(get_string("proxy_checking"))
    check_btn.disabled = True
    proxy_error.visible = False
    page.update()

    def do_check() -> None:
        success, message = proxy_service.check_proxy_sync(proxy)
        check_btn.content = ft.Text(get_string("check_proxy"))
        check_btn.disabled = False
        proxy_error.value = message
        proxy_error.color = COLORS["success"] if success else COLORS["error"]
        proxy_error.visible = True
        with contextlib.suppress(Exception):
            page.update()

    threading.Thread(target=do_check, daemon=True).start()


def _do_ip_check(
    page: ft.Page,
    proxy_field: ft.TextField,
    timezone_field: ft.TextField,
    locale_field: ft.TextField,
    geo_result: ft.Column,
    ip_btn: ft.OutlinedButton,
) -> None:
    proxy = (proxy_field.value or "").strip()
    timezone = (timezone_field.value or "").strip()
    locale = (locale_field.value or "").strip()
    for validate, value in (
        (validate_proxy_format, proxy),
        (validate_timezone, timezone),
        (validate_locale, locale),
    ):
        valid, err = validate(value)
        if not valid:
            geo_result.controls = [ft.Text(err, size=12, color=COLORS["error"])]
            geo_result.visible = True
            page.update()
            return

    ip_btn.content = ft.Text(get_string("ip_checking"))
    ip_btn.disabled = True
    geo_result.visible = False
    page.update()

    def use_locale(value: str) -> None:
        locale_field.value = value
        page.update()

    def do_check() -> None:
        try:
            result = check_geo(proxy or None, timezone or None, locale or None)
            geo_result.controls = _geo_lines(result, use_locale)
            geo_result.height = min(160, 22 * len(geo_result.controls))
        except Exception as e:
            geo_result.controls = [
                ft.Text(get_string("geo_check_failed", error=e), size=12, color=COLORS["error"])
            ]
        ip_btn.content = ft.Text(get_string("check_ip"))
        ip_btn.disabled = False
        geo_result.visible = True
        with contextlib.suppress(Exception):
            page.update()

    threading.Thread(target=do_check, daemon=True).start()


def _geo_lines(result: GeoCheckResult, use_locale: Callable[[str], None]) -> list[ft.Control]:
    def line(text: str, color: str = COLORS["text_sub"]) -> ft.Text:
        return ft.Text(text, size=12, color=color, selectable=True)

    if result.exit_ip is None:
        return [line(get_string("geo_check_failed", error=result.error), COLORS["error"])]

    mode = {True: get_string("geo_pinned"), False: get_string("geo_auto")}
    lines: list[ft.Control] = [
        line(
            get_string("geo_exit", ip=result.exit_ip, country=result.country or "?"),
            COLORS["text_main"],
        ),
        line(
            get_string(
                "geo_timezone", value=result.timezone or "?", mode=mode[result.timezone_pinned]
            )
        ),
        line(
            get_string(
                "geo_locale",
                value=result.locale or f"~{result.suggested_locale or '?'}",
                mode=mode[True] if result.locale_pinned else get_string("geo_locale_random"),
            )
        ),
    ]
    for s in result.sources:
        if s.error:
            lines.append(
                line(
                    get_string("geo_source_error", source=s.source, error=s.error),
                    COLORS["text_dim"],
                )
            )
        else:
            lines.append(
                line(
                    get_string(
                        "geo_source",
                        source=s.source,
                        ip=s.ip or "?",
                        country=s.country or "?",
                        city=s.city or "",
                        timezone=s.timezone or "-",
                    ),
                    COLORS["text_dim"],
                )
            )
    if result.error:
        lines.append(line(result.error, COLORS["error"]))
    for w in result.warnings:
        lines.append(line(f"\u26a0 {w.message}", COLORS["warning"]))
    if not result.warnings and not result.error:
        lines.append(line(f"\u2713 {get_string('geo_all_good')}", COLORS["success"]))
    if result.suggested_locale and not result.locale_pinned:
        lines.append(
            ft.TextButton(
                get_string("geo_use_suggested", value=result.suggested_locale),
                on_click=lambda _, v=result.suggested_locale: use_locale(v),
            )
        )
    return lines
