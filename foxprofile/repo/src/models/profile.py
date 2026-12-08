from dataclasses import asdict, dataclass, field

# Browser engines a profile can run on. A profile keeps its engine for life:
# the two keep incompatible browser data in the same directory.
ENGINES = ("camoufox", "chrome")
VIDEO_DELIVERY = ("link", "chat")
# Muse2Tele: posting sites whose traffic can skip the profile's proxy (post_bypass.SITE_DOMAINS).
POST_SITES = ("fanpage", "tiktok", "youtube")


def post_sites(raw: object) -> list[str]:
    """Known posting sites from a list, in POST_SITES order, without duplicates."""
    items = raw if isinstance(raw, list | tuple | set) else []
    return [s for s in POST_SITES if s in items]


@dataclass
class Profile:
    name: str
    proxy: str | None = None
    os_type: str = "windows"
    # None = follow the proxy's exit IP (Camoufox geoip); set to pin a value.
    timezone: str | None = None
    locale: str | None = None
    engine: str = "camoufox"
    # Muse2Tele: cho phep social_post tu dong dang bai len fanpage Facebook / TikTok /
    # kenh YouTube bang tai khoan da dang nhap trong profile nay.
    auto_post_fanpage: bool = False
    auto_post_tiktok: bool = False
    auto_post_youtube: bool = False
    # Khi tick tu dong dang: Muse gui video cho chu bang "link" (link Google Drive neu Muse
    # da ket noi Drive, khong thi link tai tam; bot hien nut Dang / Tu choi) hay "chat"
    # (dinh kem video vao tin nhu thuong).
    video_delivery: str = "link"
    # Muse2Tele: cac trang dang bai di THANG bang IP may tinh (khong qua proxy cua profile): "fanpage" (Facebook),
    # "tiktok", "youtube" (ca phien Google). Mac dinh ca 3; trang khong co trong danh sach va moi trang khac (Muse...)
    # van qua proxy. Kenh dang nhap o profile nay luon dang bang IP nay, du video den tu profile nao (Bang dang bai).
    post_direct: list[str] = field(default_factory=lambda: list(POST_SITES))
    # Muse2Tele: them domain di thang bang IP may tinh (ngoai proxy), cach nhau dau phay; ap dung ca khi
    # post_direct rong. Vd "example.com, cdn.example.net" (phu ca www.example.com...).
    proxy_bypass: str = ""

    def __post_init__(self) -> None:
        self.post_direct = post_sites(self.post_direct)

    @property
    def auto_post_proxy(self) -> bool:
        """Every posting site goes through the proxy (the old single tick)."""
        return not self.post_direct

    def to_dict(self) -> dict:
        return asdict(self)
