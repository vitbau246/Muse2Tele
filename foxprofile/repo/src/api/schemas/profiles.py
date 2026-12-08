from typing import Literal

from pydantic import BaseModel, Field

PostSite = Literal["fanpage", "tiktok", "youtube"]


class ProfileCreate(BaseModel):
    name: str
    proxy: str | None = None
    os_type: str = "windows"
    timezone: str | None = Field(
        None, description="IANA timezone, e.g. Asia/Ho_Chi_Minh. Unset = follow the IP"
    )
    locale: str | None = Field(
        None, description="language-REGION, e.g. vi-VN. Unset = follow the IP"
    )
    engine: str = Field(
        "camoufox",
        description="camoufox (Firefox) or chrome (experimental, fingerprint-chromium). "
        "Fixed once the profile is created",
    )
    auto_post_fanpage: bool = Field(False, description="Auto-post to the Facebook page(s) logged in here")
    auto_post_tiktok: bool = Field(False, description="Auto-post to the TikTok account logged in here")
    auto_post_youtube: bool = Field(False, description="Auto-post to the YouTube channel logged in here")
    video_delivery: Literal["link", "chat"] = Field(
        "link",
        description='How the Muse sends videos while auto-post is on: "link" (Drive or temporary '
        'link, with Post / Reject buttons) or "chat" (attached in the chat)',
    )
    auto_post_proxy: bool = Field(
        False,
        description="Posting sites (Facebook, TikTok, YouTube / Google) also go through the profile's proxy. "
        "False (default): they use the computer's own IP while every other site keeps the proxy. "
        "Applies from the next browser start. Ignored when post_direct is given",
    )
    post_direct: list[PostSite] | None = Field(
        None,
        description='Posting sites that skip the proxy: any of "fanpage", "tiktok", "youtube" (YouTube covers the '
        "whole Google session). Default: all three. Applies from the next browser start",
    )
    proxy_bypass: str = Field(
        "",
        description="Extra domains that skip the proxy and use the computer's own IP, comma separated "
        '(e.g. "example.com, cdn.example.net"; subdomains included). Applies from the next browser start',
    )


class ProfileUpdate(BaseModel):
    """All fields optional — only supplied fields are changed."""

    name: str | None = None
    proxy: str | None = None
    os_type: str | None = None
    timezone: str | None = Field(None, description='"" switches back to automatic')
    locale: str | None = Field(None, description='"" switches back to automatic')
    engine: str | None = Field(None, description="Cannot be changed; only the current value")
    auto_post_fanpage: bool | None = None
    auto_post_tiktok: bool | None = None
    auto_post_youtube: bool | None = None
    video_delivery: Literal["link", "chat"] | None = None
    auto_post_proxy: bool | None = None
    post_direct: list[PostSite] | None = None
    proxy_bypass: str | None = None


class ProfileResponse(BaseModel):
    name: str
    proxy: str | None
    os_type: str
    timezone: str | None = None
    locale: str | None = None
    engine: str = "camoufox"
    auto_post_fanpage: bool = False
    auto_post_tiktok: bool = False
    auto_post_youtube: bool = False
    video_delivery: str = "link"
    auto_post_proxy: bool = False
    post_direct: list[str] = Field(default_factory=list, description="Posting sites that skip the proxy")
    proxy_bypass: str = ""
    data_dir: str
    is_running: bool


class ProfileListResponse(BaseModel):
    profiles: list[ProfileResponse]
    total: int


class DataDirResponse(BaseModel):
    name: str
    data_dir: str
    exists: bool


class ExportRequest(BaseModel):
    export_dir: str
    include_data: bool = True


class ExportResponse(BaseModel):
    success: bool
    zip_path: str | None = None
    error: str | None = None


class CloneRequest(BaseModel):
    name: str = Field(description="Name of the new profile")
    include_data: bool = Field(
        True, description="Copy the browser data too (cookies, logins, open tabs)"
    )
    new_fingerprint: bool = Field(
        True, description="Give the clone its own fingerprint instead of the source's"
    )


class ImportRequest(BaseModel):
    zip_path: str
    overwrite: bool = False


class ImportResponse(BaseModel):
    success: bool
    profile_name: str | None = None
    error: str | None = None


class CookieImportRequest(BaseModel):
    """Cookies as JSON (Cookie-Editor / EditThisCookie / Playwright) or Netscape text."""

    content: str


class CookieImportResponse(BaseModel):
    success: bool
    imported: int = 0
    error: str | None = None


class FingerprintResponse(BaseModel):
    name: str
    exists: bool
    os: str | None = None
    platform: str | None = None
    screen: str | None = None
    hardware_concurrency: int | None = None
