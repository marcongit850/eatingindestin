#!/usr/bin/env python3
"""Build the Eating in Destin static site from data/*.csv.

Edit the CSVs, then run: python3 scripts/build.py
"""

from __future__ import annotations

import csv
import html
import json
import os
import re
import shutil
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlencode

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CONFIG = json.loads((ROOT / "site.config.json").read_text(encoding="utf-8"))
ORIGIN = os.environ.get("SITE_ORIGIN", CONFIG["origin"]).rstrip("/")
SHARE_IMAGE = "/images/og-destin-harbor.jpg"
SHARE_ALT = "Fishing boats in Destin Harbor with shrimp, oysters, and fresh fish on the dock."
# Local homepage hero for Destin Harbor.
HERO_IMAGE = "/images/hero-beachside-dining.jpg"
HERO_WEBP = "/images/hero-beachside-dining.webp"
HERO_ALT = "Fishing boats in Destin Harbor with a spread of shrimp, oysters, and fresh fish."

# Approved GA4 measurement ID. The shared layout is the only place that emits it.
GA_MEASUREMENT_ID = "G-ZW0KS7V7QV"

# Display order for area lists. Keep this sequence; it is not a geographic sort.
AREA_ORDER = [
    "miramar-beach",
    "sandestin",
    "grand-boulevard",
    "destin-commons",
    "mid-destin",
    "destin-harbor",
    "crystal-beach",
    "okaloosa-island",
]

SHORT_NAMES = {
    "miramar-beach": "Miramar Beach",
    "sandestin": "Sandestin",
    "grand-boulevard": "Grand Boulevard",
    "destin-commons": "Destin Commons",
    "mid-destin": "Mid-Destin",
    "destin-harbor": "Destin Harbor",
    "crystal-beach": "Crystal Beach",
    "okaloosa-island": "Okaloosa Island",
}

FALLBACK_COPY = {
    "miramar-beach": "Beach restaurants along Scenic Gulf Drive, Silver Sands, and US 98.",
    "sandestin": "Baytowne Wharf, the marina, and the resort hotels, with waterfront dining inside Sandestin.",
    "grand-boulevard": "The Sandestin town center north of the bay, with sit-down restaurants around the square.",
    "destin-commons": "The open-air shopping center in Destin, with casual dining along the commons and Commons Drive.",
    "mid-destin": "The US 98 stretch through Destin, with everyday restaurants between the harbor and Sandestin.",
    "destin-harbor": "HarborWalk Village and the Destin Harbor docks, with seafood houses on the water.",
    "crystal-beach": "Along Scenic 98, including Henderson Beach and the gulf-front inns.",
    "okaloosa-island": "Seafood houses on Santa Rosa Boulevard and at the pier.",
}

MEAL_ORDER = ["Breakfast", "Lunch", "Dinner", "Desserts", "Drinks"]
HOME_PRICE_ORDER = ["$", "$$", "$$$", "$$$$"]

# Curated list. Names are matched loosely (apostrophes and a trailing s)
# so the published row is tagged without adding a column to the CSV export.
LAURENS_FAVORITES = (
    ("The Melting Pot", ("melting pot",)),
    # The pub only. McGuire's Sushi is a separate room and is not a favorite.
    ("McGuire's", ("mcguires irish",)),
    ("Seagar's", ("seagar", "seagars")),
    ("Ruth's Chris", ("ruths chris", "ruth chris", "ruth kris")),
)

# None publishes every PUBLISHED row in data/restaurants.csv.
# Set this to a list of slugs only when a design sample is needed again.
SAMPLE_SLUGS = None

# Per-page title and meta description. Open Graph and Twitter tags copy these.
# The visible heading and the page body stay on the normal template.
SEO_OVERRIDES = {
    "/restaurants/bricktop-s-grand-boulevard/": {
        "title": "Bricktop's Destin at Grand Boulevard: Hours and Reservations",
        "description": (
            "Bricktop's in Miramar Beach at Grand Boulevard. "
            "Hours, reservations, location and photos before you go."
        ),
        "h1": "Bricktop's Destin at Grand Boulevard",
    },
    "/guides/baytowne-wharf-restaurants/": {
        "title": "Baytowne Wharf Restaurants: Where to Eat in Sandestin (2026 Guide)",
        "description": (
            "Every restaurant at Baytowne Wharf in Sandestin, from casual bites to date night spots, "
            "with hours and local picks."
        ),
    },
    "/areas/grand-boulevard/": {
        "title": "Grand Boulevard Restaurants in Sandestin | Eating in Destin",
        "description": "Every restaurant at Grand Boulevard Destin, including Bricktop's. Hours and maps.",
    },
}
BRAND_SUFFIX = " | Eating in Destin"
ROBOTS_INDEX = "index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1"
SISTER_ORIGIN = "https://www.eatingon30a.com"
EXACT_DESCRIPTIONS = {item["description"] for item in SEO_OVERRIDES.values()}


def seo_override(path: str) -> dict:
    return SEO_OVERRIDES.get(path, {})

# The Wix export's detail photo for Stinky's is a multi-megabyte PNG.
# The cover now comes from the supplied photo set. The logo stays a local file.
LOCAL_WIX_FILES = {
    "de29ed_1a5c50c91a154838816cc7ea7b48a6c6~mv2.png": "/images/restaurants/stinkys-fish-camp-dune-allen-beach/01.jpg",
    "de29ed_29920b8a7db54505a77b6a647ed4a343~mv2.jpg": "/images/restaurants/stinkys-fish-camp-logo.jpg",
}

PHOTO_DIR = ROOT / "images" / "restaurants"
AREA_PHOTO_DIR = ROOT / "images" / "areas"
PHOTO_EXTS = (".jpg", ".jpeg", ".webp", ".png")

ABOUT = (
    "Eating in Destin is a restaurant guide for Destin and Miramar Beach. "
    "Find breakfast, lunch, and dinner, "
    "with the address, the hours, and a feel for the place."
)
ABOUT_LEAD = (
    "Eating in Destin is your guide to dining in Destin and Miramar Beach. "
    "Discover breakfast, lunch, and dinner, with restaurant locations, hours, and a sense of what to expect before you go."
)
ABOUT_TOWNS = (
    "Explore the areas along this stretch of the Emerald Coast, including Miramar Beach, Sandestin, Grand Boulevard, "
    "Destin Commons, Mid-Destin, Destin Harbor, and Crystal Beach."
)
ABOUT_STORY = (
    (
        "Eating in Destin is backed by more than 20 years of experience in publishing, local marketing, and promotional products. "
        "Over the years, our team has produced entertainment guides, restaurant and dining directories, apartment guides, community maps, and other local publications designed to connect people with the businesses and places around them."
    ),
    (
        "That experience is now being brought to Eating in Destin, and the site is already gaining momentum. "
        "Local vacation rental and property management companies are beginning to share Eating in Destin with their guests, while social media is helping introduce the site to more locals and visitors looking for places to eat in the Destin area."
    ),
    (
        "Our goal is simple: build a useful, accurate, and easy-to-navigate dining resource that benefits visitors, locals, restaurants, and the businesses that serve the Destin community."
    ),
)
PRINT_GUIDES = (
    "Looking ahead, we\u2019ll also be launching a printed version of the \"Eating In\" guides in 2027, "
    "bringing the same curated experience into a high-quality physical format you can bring along."
)
DECAL_IMAGE = "/images/about-decal-destin.png"
DECAL_WEBP = "/images/about-decal-destin.webp"
DECAL_ALT = "Circular Eating in Destin window decal that reads Proudly listed on Eating in Destin."
DECAL_SUBJECT = "Free window decal"
LISTING_PAGE = "/list-your-restaurant/"
LISTING_ROLES = (
    ("owner", "Owner"),
    ("manager", "Manager"),
    ("marketing", "Marketing"),
    ("other", "Other"),
)
LISTING_MEALS = ("Breakfast", "Brunch", "Lunch", "Dinner", "Late night")
LISTING_PRICES = ("$", "$$", "$$$", "$$$$")
LISTING_AMENITIES = (
    ("outdoor", "Outdoor dining", ""),
    ("waterfront", "Waterfront", ""),
    ("bar", "Bar Scene", ""),
    ("happyDrinks", "Happy hour (drinks)", ""),
    ("happyFood", "Happy hour (food)", ""),
    ("reservations", "Reservations", ""),
    ("kids", "Kid friendly", ""),
    ("groups", "Groups of 12+", ""),
    ("music", "Live music", "Seasonal / subject to change."),
)
LISTING_HEADING = "List or Update your restaurant"
LISTING_TITLE = f"{LISTING_HEADING} | Eating in Destin"
LISTING_DESCRIPTION = (
    "Add or update a restaurant listing in the Destin area. "
    "Hours, cuisine, amenities, and photos for Destin and Miramar Beach."
)
PRINT_COVERS = (
    {
        "jpg": "/images/guides/eating-in-destin-spring-summer-2027.jpg",
        "webp": "/images/guides/eating-in-destin-spring-summer-2027.webp",
        "width": 1024,
        "height": 1536,
        "alt": (
            "Spring/Summer 2027 cover of Eating in Destin, with oysters, fish tacos, "
            "and cocktails on a table at Destin Harbor."
        ),
    },
    {
        "jpg": "/images/guides/eating-on-30a-spring-summer-2027.jpg",
        "webp": "/images/guides/eating-on-30a-spring-summer-2027.webp",
        "width": 1024,
        "height": 1536,
        "alt": (
            "Spring/Summer 2027 cover of Eating on 30A, with seared scallops "
            "in front of white beach houses along the Gulf."
        ),
    },
)
TOWNS = (
    "The areas in the guide are Miramar Beach, Sandestin, Grand Boulevard, Destin Commons, "
    "Mid-Destin, Destin Harbor, and Crystal Beach."
)


def e(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def list_update_href(name: str, slug: str) -> str:
    """Full listing form with this restaurant ready to update."""
    query = urlencode(
        {
            "intent": "update",
            "restaurant": name,
            "listing": f"{ORIGIN}/restaurants/{slug}/",
        }
    )
    return f"{LISTING_PAGE}?{query}"


def decal_contact_href() -> str:
    """Contact URL for a restaurant asking for the free window decal."""
    return "/contact/?" + urlencode({"subject": DECAL_SUBJECT})


def slugify(value: str) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return text or "restaurant"


# Old Wix paths that still contain "&" (for example aj's-seafood-&-oyster-bar).
# Only a live listing is recorded, so a deleted restaurant with the same shape 404s.
AMP_REDIRECTS: dict[str, str] = {}
AMP_REDIRECT_CONFLICTS: set[str] = set()


def amp_aliases(row: dict) -> list[str]:
    aliases = []
    item = clean_text(row.get("Restaurants (Item)"))
    tail = unquote(item.rstrip("/").split("/")[-1]) if item else ""
    raw = clean_text(row.get("slug"))
    for alias in (tail, raw):
        if alias and "&" in alias and alias not in aliases:
            aliases.append(alias)
    return aliases


def note_amp_redirect(alias: str, slug: str) -> None:
    if alias == slug or alias in AMP_REDIRECT_CONFLICTS:
        return
    current = AMP_REDIRECTS.get(alias)
    if current and current != slug:
        AMP_REDIRECTS.pop(alias, None)
        AMP_REDIRECT_CONFLICTS.add(alias)
        return
    AMP_REDIRECTS[alias] = slug


# Old Wix paths for restaurants that are still published. The value is the live slug.
# A path that is not in this map and not a live page is listed in REMOVED_SLUGS.
LEGACY_REDIRECTS: dict[str, str] = {}
REMOVED_SLUGS: list[str] = []


def item_tail(row: dict) -> str:
    item = clean_text(row.get("Restaurants (Item)"))
    return unquote(item.rstrip("/").split("/")[-1]) if item else ""


def ascii_alias(value: str) -> str:
    """Slug form of an old path, when it differs from the path itself."""
    if not value:
        return ""
    alias = slugify(value)
    if not alias or alias == "restaurant" or alias == value:
        return ""
    return alias


def build_route_maps(live_slugs: set[str]) -> None:
    """301 old paths of live restaurants. 410 paths whose listing is already gone.

    Blank published rows stay in the CSV. They are not pages. Two live restaurants
    that claim one old path are left alone so the worker can 404 that path.
    """
    LEGACY_REDIRECTS.clear()
    conflicts: set[str] = set()
    removed: set[str] = set()

    def add_redirect(alias: str, slug: str) -> None:
        if not alias or alias == slug or alias in live_slugs or alias in conflicts:
            return
        if "&" in alias:
            return
        if "/" in alias or len(alias) > 180:
            return
        current = LEGACY_REDIRECTS.get(alias)
        if current and current != slug:
            LEGACY_REDIRECTS.pop(alias, None)
            conflicts.add(alias)
            return
        LEGACY_REDIRECTS[alias] = slug

    def add_removed(alias: str) -> None:
        if not alias or alias in live_slugs or "/" in alias or len(alias) > 180:
            return
        removed.add(alias)

    for row in load_rows(DATA / "restaurants.csv"):
        status = clean_text(row.get("Status"))
        name = clean_text(row.get("Restaurant Name"))
        tail = item_tail(row)
        raw = clean_text(row.get("slug"))
        folded = slugify(raw) if raw else ""
        if status == "PUBLISHED" and name:
            live = raw if raw in live_slugs else folded if folded in live_slugs else ""
            if not live:
                continue
            add_redirect(tail, live)
            add_redirect(ascii_alias(tail), live)
            continue
        for alias in (tail, raw, ascii_alias(tail), ascii_alias(raw)):
            add_removed(alias)

    # Search Console still has the shorter form of this removed Wix path.
    if "mi-casita-mexican-grill" in removed:
        add_removed("mi-casita")

    for alias in list(removed):
        if alias in LEGACY_REDIRECTS or alias in AMP_REDIRECTS or alias in conflicts or alias in live_slugs:
            removed.discard(alias)
    for alias in conflicts:
        removed.discard(alias)
    assign_cross_site_redirects(removed, live_slugs)
    REMOVED_SLUGS[:] = sorted(removed)


def straight_slug(value: str) -> str:
    return (value or "").replace("\u2019", "'").replace("\u2018", "'").replace("`", "'")


def compact_slug(value: str) -> str:
    """Compare old paths and live slugs when & , and, and apostrophes differ."""
    text = straight_slug(value).replace("&", " and ").replace("+", " and ").replace("'", "")
    return slugify(text).replace("-and-", "-")


def sister_catalog() -> dict:
    return json.loads((DATA / "sister-catalog.json").read_text(encoding="utf-8"))


def sister_scores(alias: str, restaurants: list[dict]) -> list[tuple[int, str]]:
    key = compact_slug(alias)
    if len(key) < 3:
        return []
    scored = []
    for item in restaurants:
        slug_c = compact_slug(item["slug"])
        name_c = compact_slug(item["name"])
        if slug_c == key or name_c == key:
            scored.append((100, item["slug"]))
        elif len(key) >= 6 and slug_c.startswith(key + "-"):
            scored.append((80, item["slug"]))
        elif name_c and len(name_c) >= 8 and key.startswith(name_c + "-"):
            scored.append((70, item["slug"]))
    return scored


def choose_sister_slug(scored: list[tuple[int, str]]) -> str | None:
    if not scored:
        return None
    best = max(score for score, _slug in scored)
    # 70 means the old path names a specific closed branch of a chain. Do not guess which live branch.
    if best < 80:
        return None
    slugs = sorted({slug for score, slug in scored if score == best})
    if len(slugs) == 1:
        return slugs[0]
    return None


def looks_like_30a(alias: str) -> bool:
    key = compact_slug(alias)
    tokens = (
        "30a",
        "seagrove",
        "grayton",
        "rosemary",
        "seaside",
        "watercolor",
        "inlet-beach",
        "alys",
        "dune-allen",
        "watersound",
        "seacrest",
        "gulf-place",
        "blue-mountain",
    )
    return any(token in key for token in tokens)


def destin_listing_for(alias: str, live_slugs: set[str]) -> str | None:
    """The one live Destin slug an old path still names, when the prefix is unique."""
    key = compact_slug(alias)
    parts = [part for part in key.split("-") if part]
    for length in range(len(parts), 1, -1):
        prefix = "-".join(parts[:length])
        if len(prefix) < 8:
            continue
        hits = [
            slug
            for slug in live_slugs
            if compact_slug(slug) == prefix or compact_slug(slug).startswith(prefix + "-")
        ]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            return None
    return None


# Old Wix paths that now belong on Eating on 30A. Values are absolute URLs.
SISTER_REDIRECTS: dict[str, str] = {}
LOCATION_REDIRECTS: dict[str, str] = {}
SISTER_UNMAPPED: list[str] = []
# Eating on 30A has no page for these names. A directory redirect would be a soft 404.
DIRECTORY_FALLBACK_BLOCK = {"vue-on-30a"}


def assign_cross_site_redirects(removed: set[str], live_slugs: set[str]) -> None:
    """301 a removed path to Eating on 30A, or to the one live Destin listing it still names."""
    SISTER_REDIRECTS.clear()
    LOCATION_REDIRECTS.clear()
    SISTER_UNMAPPED.clear()
    catalog = sister_catalog()
    origin = (catalog.get("origin") or SISTER_ORIGIN).rstrip("/")
    restaurants = catalog["restaurants"]
    known = {item["slug"] for item in restaurants}
    directory = f"{origin}/restaurants/"
    areas_index = f"{origin}/areas/"
    for area in catalog["areas"]:
        if area:
            LOCATION_REDIRECTS[area] = f"{origin}/areas/{area}/"
    LOCATION_REDIRECTS["all-of-30a"] = areas_index
    claimed: set[str] = set()
    for alias in sorted(removed):
        if alias in LEGACY_REDIRECTS or alias in AMP_REDIRECTS:
            continue
        scored = sister_scores(alias, restaurants)
        chosen = choose_sister_slug(scored)
        target = ""
        if chosen and chosen in known:
            target = f"{origin}/restaurants/{chosen}/"
        elif scored or looks_like_30a(alias):
            if straight_slug(alias) in DIRECTORY_FALLBACK_BLOCK:
                SISTER_UNMAPPED.append(alias)
                continue
            target = directory
        else:
            destin = destin_listing_for(alias, live_slugs)
            if (
                destin
                and "&" not in alias
                and "/" not in alias
                and alias != destin
                and alias not in live_slugs
                and len(alias) <= 180
                and LEGACY_REDIRECTS.get(alias) in {None, destin}
            ):
                LEGACY_REDIRECTS[alias] = destin
                claimed.add(alias)
            else:
                SISTER_UNMAPPED.append(alias)
            continue
        if not target.startswith(f"{origin}/"):
            continue
        SISTER_REDIRECTS[straight_slug(alias)] = target
        claimed.add(alias)
    for alias in claimed:
        removed.discard(alias)


def parse_list(raw: str) -> list[str]:
    raw = (raw or "").strip()
    if not raw:
        return []
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return [raw]
    if isinstance(value, list):
        items = [str(item).strip() for item in value]
    elif isinstance(value, str):
        items = [value.strip()]
    else:
        items = []
    return [item for item in items if item and item.upper() != "TBD"]


def is_yes(raw: str) -> bool:
    return any(item.lower() in {"yes", "occasional"} for item in parse_list(raw))


def reservation_state(raw: str) -> str:
    """yes, no, or blank. In Review and empty stay blank so titles do not guess."""
    items = [item.lower() for item in parse_list(raw)]
    if any(item in {"yes", "occasional"} for item in items):
        return "yes"
    if any(item == "no" for item in items):
        return "no"
    return ""


def fold_name(name: str) -> str:
    text = unicodedata.normalize("NFKD", name or "")
    for mark in ("'", "’", "‘", "`"):
        text = text.replace(mark, "")
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def token_matches(token: str, alias: str) -> bool:
    return token == alias or token == f"{alias}s" or alias == f"{token}s"


def phrase_matches(name: str, alias: str) -> bool:
    tokens = fold_name(name).split()
    wanted = fold_name(alias).split()
    if not wanted or len(wanted) > len(tokens):
        return False
    width = len(wanted)
    for start in range(len(tokens) - width + 1):
        window = tokens[start : start + width]
        if all(token_matches(token, want) for token, want in zip(window, wanted)):
            return True
    return False


def laurens_favorite_label(name: str) -> str | None:
    hits = [label for label, aliases in LAURENS_FAVORITES if any(phrase_matches(name, alias) for alias in aliases)]
    if len(hits) > 1:
        raise SystemExit(f"{name} matches more than one Lauren's favorite: {', '.join(hits)}")
    return hits[0] if hits else None


def assert_laurens_favorites(restaurants: list[dict]) -> None:
    found: dict[str, list[str]] = {label: [] for label, _aliases in LAURENS_FAVORITES}
    for restaurant in restaurants:
        label = laurens_favorite_label(restaurant["name"])
        if restaurant["laurensFavorite"] != (label is not None):
            raise SystemExit(f"Lauren's favorite flag drifted for {restaurant['name']}")
        if label:
            found[label].append(restaurant["name"])
    problems = [f"{label} matched {names or 'nothing'}" for label, names in found.items() if len(names) != 1]
    if problems:
        raise SystemExit("Lauren's favorites must match exactly one listing each: " + "; ".join(problems))


def clean_text(raw: str) -> str:
    return re.sub(r"\s+", " ", (raw or "").replace("\u00a0", " ")).strip()


def clean_hours(raw: str) -> str:
    text = clean_text(raw)
    if not text or not re.search(r"\d", text):
        return ""
    return text


def parse_address(raw: str) -> dict:
    empty = {"formatted": "", "lat": None, "lng": None, "postal": "", "street": "", "region": "FL", "city": ""}
    raw = (raw or "").strip()
    if not raw:
        return empty
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        empty["formatted"] = raw
        return empty
    if not isinstance(data, dict):
        return empty
    loc = data.get("location") or {}
    street = data.get("streetAddress") or {}
    number = clean_text(street.get("number") or "")
    name = clean_text(street.get("name") or "")
    apt = clean_text(street.get("apt") or "")
    line = " ".join(part for part in (number, name) if part)
    if apt:
        line = f"{line}, {apt}" if line else apt
    lat = loc.get("latitude")
    lng = loc.get("longitude")
    try:
        lat = float(lat) if lat not in (None, "") else None
        lng = float(lng) if lng not in (None, "") else None
    except (TypeError, ValueError):
        lat = lng = None
    return {
        "formatted": clean_text(data.get("formatted") or ""),
        "lat": lat,
        "lng": lng,
        "postal": clean_text(data.get("postalCode") or ""),
        "street": line,
        "region": clean_text(data.get("subdivision") or "") or "FL",
        "city": clean_text(data.get("city") or ""),
    }


PHOTO_FRAMES = ("01", "02", "03", "04", "05")


def local_listing_photo(slug: str) -> str | None:
    """Use images/restaurants/<slug>.<ext> when someone drops a single cover in that folder."""
    for ext in PHOTO_EXTS:
        if (PHOTO_DIR / f"{slug}{ext}").is_file():
            return f"/images/restaurants/{slug}{ext}"
    return None


def listing_photos(slug: str) -> list[str]:
    """Photos for one listing, in frame order. 01 is the cover; the rest follow it in the gallery."""
    folder = PHOTO_DIR / slug
    found: list[str] = []
    if folder.is_dir():
        for stem in PHOTO_FRAMES:
            for ext in PHOTO_EXTS:
                if (folder / f"{stem}{ext}").is_file():
                    found.append(f"/images/restaurants/{slug}/{stem}{ext}")
                    break
    if found:
        return found
    single = local_listing_photo(slug)
    return [single] if single else []


def local_area_photo(slug: str) -> str | None:
    """Town card photo dropped in images/areas/<slug>.<ext>."""
    for ext in PHOTO_EXTS:
        if (AREA_PHOTO_DIR / f"{slug}{ext}").is_file():
            return f"/images/areas/{slug}{ext}"
    return None


def area_photo(slug: str, raw: str) -> str | None:
    """CSV image first, then a local file named for the town slug."""
    raw = (raw or "").strip()
    if raw.startswith("/images/"):
        if (ROOT / raw.lstrip("/")).is_file():
            return raw
    remote = wix_to_url(raw, 1200, 800)
    if remote:
        return remote
    return local_area_photo(slug)


def wix_to_url(raw: str, width: int, height: int) -> str | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    if raw.startswith("/images/"):
        if (ROOT / raw.lstrip("/")).is_file():
            return raw
        return None
    if raw.startswith(("http://", "https://")):
        return raw
    match = re.match(r"wix:image://v1/([^/#]+)/([^#]*)", raw)
    if not match:
        return None
    file_id, name = match.group(1), unquote(match.group(2))
    if "heart" in name.lower() and "shape" in name.lower():
        return None
    if file_id in LOCAL_WIX_FILES:
        return LOCAL_WIX_FILES[file_id]
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", name) or "photo.jpg"
    return (
        f"https://static.wixstatic.com/media/{file_id}/v1/fill/"
        f"w_{width},h_{height},al_c,q_75,enc_auto/{safe}"
    )


def tel_href(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:
        return f"tel:+1{digits}"
    if len(digits) == 11 and digits.startswith("1"):
        return f"tel:+{digits}"
    return f"tel:{digits}" if digits else ""


def website_href(raw: str) -> str:
    raw = clean_text(raw)
    if not raw:
        return ""
    if raw.startswith(("http://", "https://")):
        return raw
    return "https://" + raw


def social_href(raw: str) -> str:
    """Drop the Wix FBML placeholder. It is not a restaurant profile."""
    url = website_href(raw)
    lowered = url.lower()
    if "facebook.com/2008/fbml" in lowered or lowered.rstrip("/").endswith("facebook.com/2008"):
        return ""
    return url


def restaurant_website_anchor(url: str) -> str:
    """The restaurant's own site. External, so it opens in a new tab."""
    host = re.sub(r"^www\.", "", re.sub(r"^https?://", "", url).split("/")[0])
    return f'<a href="{e(url)}" target="_blank" rel="noopener noreferrer">{e(host)}</a>'


def tone_for(cuisines: list[str], foods: list[str], category: str) -> str:
    blob = " ".join(cuisines + foods + [category]).lower()
    if any(word in blob for word in ("coffee", "cafe", "donut")):
        return "coffee"
    if any(word in blob for word in ("dessert", "ice cream", "chocolate", "sweet")):
        return "sweet"
    if "pizza" in blob or "italian" in blob:
        return "italian"
    if "sushi" in blob or "japanese" in blob:
        return "sushi"
    if any(word in blob for word in ("seafood", "oyster", "fish")):
        return "seafood"
    if "burger" in blob:
        return "burger"
    if any(word in blob for word in ("mexican", "taco", "latin")):
        return "spice"
    if any(word in blob for word in ("wine", "bar")):
        return "wine"
    return "gulf"


def snippet(text: str, limit: int = 150) -> str:
    text = clean_text(text)
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(".,;:") + "…"


def ymd(value: str) -> str:
    value = (value or "").strip()
    return value[:10] if re.match(r"\d{4}-\d{2}-\d{2}", value) else ""


def load_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def unique_slug(base: str, used: set[str]) -> str:
    slug = base or "restaurant"
    if slug not in used:
        used.add(slug)
        return slug
    number = 2
    while f"{slug}-{number}" in used:
        number += 1
    slug = f"{slug}-{number}"
    used.add(slug)
    return slug


def load_restaurants() -> list[dict]:
    used: set[str] = set()
    restaurants = []
    AMP_REDIRECTS.clear()
    AMP_REDIRECT_CONFLICTS.clear()
    for row in load_rows(DATA / "restaurants.csv"):
        if clean_text(row.get("Status")) != "PUBLISHED":
            continue
        name = clean_text(row.get("Restaurant Name"))
        # The export includes published stub rows carried over with no name or area.
        # Those rows are not listings, so the guide skips them.
        if not name:
            continue
        area_slug = slugify(row.get("map_area_slug") or row.get("map_area") or "destin")
        given = clean_text(row.get("slug"))
        if given:
            base = slugify(given)
        else:
            item = clean_text(row.get("Restaurants (Item)"))
            tail = unquote(item.rstrip("/").split("/")[-1]) if item else ""
            base = slugify(tail) if tail else slugify(f"{name}-{area_slug}")
        slug = unique_slug(base, used)
        if "&" in slug:
            raise SystemExit(f"Live restaurant slug still contains &: {slug}")
        for alias in amp_aliases(row):
            note_amp_redirect(alias, slug)
        address = parse_address(row.get("address") or "")
        cuisines = parse_list(row.get("Cuisine Type"))
        meals = parse_list(row.get("Meal Type"))
        foods = parse_list(row.get("Food Type"))
        vibes = parse_list(row.get("Vibe"))
        categories = parse_list(row.get("Category"))
        category = categories[0] if categories else ""
        area = clean_text(row.get("map_area")) or SHORT_NAMES.get(area_slug, area_slug)
        subarea = clean_text(row.get("subarea"))
        notes = clean_text(row.get("notes"))
        phone = clean_text(row.get("phone"))
        list_image = wix_to_url(row.get("List Image") or "", 960, 600)
        detail_image = wix_to_url(row.get("Detail Image") or "", 1400, 780)
        logo = wix_to_url(row.get("Logo") or "", 400, 300)
        photos = listing_photos(slug)
        dropped = photos[0] if photos else None
        card_image = dropped or list_image or detail_image
        hero_image = dropped or detail_image or list_image
        search = " ".join(
            [
                name,
                area,
                subarea,
                clean_text(row.get("location_label")),
                " ".join(cuisines),
                " ".join(meals),
                " ".join(foods),
                category,
                notes,
                clean_text(row.get("Search Terms")),
                clean_text(row.get("price")),
            ]
        ).lower()
        restaurants.append(
            {
                "slug": slug,
                "name": name,
                "area": area,
                "areaSlug": area_slug,
                "subarea": subarea,
                "label": clean_text(row.get("location_label")),
                "address": address["formatted"],
                "street": address["street"],
                "postal": address["postal"],
                "region": address["region"],
                "city": address["city"],
                "lat": address["lat"],
                "lng": address["lng"],
                "phone": phone,
                "tel": tel_href(phone),
                "website": website_href(row.get("website") or ""),
                "price": clean_text(row.get("price")),
                "notes": notes,
                "hours": clean_hours(row.get("hours") or ""),
                "cuisines": cuisines,
                "meals": meals,
                "foods": foods,
                "vibes": vibes,
                "category": category,
                "outdoor": is_yes(row.get("Outdoor Dining")),
                "waterfront": is_yes(row.get("Waterfront")),
                "bar": is_yes(row.get("Bar Scene")),
                "kids": is_yes(row.get("Kid Friendly")),
                "music": is_yes(row.get("Live Music")),
                "laurensFavorite": laurens_favorite_label(name) is not None,
                "happyDrinks": is_yes(row.get("Happy Hour (drinks)")),
                "happyFood": is_yes(row.get("Happy Hour (food)")),
                "reservations": is_yes(row.get("Reservations")),
                "reservationState": reservation_state(row.get("Reservations")),
                "groups": is_yes(row.get("Groups of 12")),
                "facebook": social_href(row.get("Facebook URL") or ""),
                "instagram": website_href(row.get("Instagram") or ""),
                "cardImage": card_image,
                "heroImage": hero_image,
                "photos": photos,
                "logo": logo,
                "tone": tone_for(cuisines, foods, category),
                "search": search,
                "updated": ymd(row.get("Updated Date") or ""),
            }
        )
    restaurants.sort(key=lambda item: item["name"].lower())
    assert_laurens_favorites(restaurants)
    assign_title_context(restaurants)
    build_route_maps({item["slug"] for item in restaurants})
    return restaurants


def published_restaurants() -> list[dict]:
    """Listings that should appear on the site. The shell uses SAMPLE_SLUGS."""
    restaurants = load_restaurants()
    if not SAMPLE_SLUGS:
        return restaurants
    by_slug = {restaurant["slug"]: restaurant for restaurant in restaurants}
    missing = [slug for slug in SAMPLE_SLUGS if slug not in by_slug]
    if missing:
        raise SystemExit("Sample slugs missing from data/restaurants.csv: " + ", ".join(missing))
    return [by_slug[slug] for slug in SAMPLE_SLUGS]


def sample_banner() -> str:
    if not SAMPLE_SLUGS:
        return ""
    return (
        '<p class="sample-banner">Design preview. These pages use a sample of listings so the look and filters can be approved. '
        "The full restaurant CSV stays in the project and is not on the site yet.</p>"
    )


def load_areas(restaurants: list[dict]) -> list[dict]:
    by_slug: dict[str, dict] = {}
    for row in load_rows(DATA / "locations.csv"):
        if clean_text(row.get("Status")) not in {"", "PUBLISHED"}:
            continue
        slug = slugify(row.get("area_slug") or "")
        if not slug or slug == "30a":
            continue
        by_slug[slug] = {
            "slug": slug,
            "name": SHORT_NAMES.get(slug) or clean_text(row.get("area_name")).title(),
            "fullName": "",
            "description": clean_text(row.get("description")) or FALLBACK_COPY.get(slug, ""),
            "image": area_photo(slug, row.get("Location Image") or ""),
        }
    for slug, copy in FALLBACK_COPY.items():
        by_slug.setdefault(
            slug,
            {
                "slug": slug,
                "name": SHORT_NAMES.get(slug, slug),
                "fullName": "",
                "description": copy,
                "image": None,
            },
        )
    counts: dict[str, int] = {}
    full_names: dict[str, str] = {}
    for restaurant in restaurants:
        counts[restaurant["areaSlug"]] = counts.get(restaurant["areaSlug"], 0) + 1
        full_names.setdefault(restaurant["areaSlug"], restaurant["area"])
        if restaurant["areaSlug"] not in by_slug:
            by_slug[restaurant["areaSlug"]] = {
                "slug": restaurant["areaSlug"],
                "name": SHORT_NAMES.get(restaurant["areaSlug"], restaurant["area"]),
                "fullName": restaurant["area"],
                "description": FALLBACK_COPY.get(restaurant["areaSlug"], ""),
                "image": None,
            }
    ordered = []
    seen = set()
    for slug in AREA_ORDER + sorted(by_slug):
        if slug in seen or slug not in by_slug or counts.get(slug, 0) == 0:
            continue
        seen.add(slug)
        area = by_slug[slug]
        area["fullName"] = full_names.get(slug, area["name"])
        area["name"] = SHORT_NAMES.get(slug, area["fullName"])
        area["count"] = counts[slug]
        if not area.get("image"):
            area["image"] = local_area_photo(slug)
        ordered.append(area)
    return ordered


def hero_image() -> str | None:
    if (ROOT / HERO_IMAGE.lstrip("/")).is_file():
        return HERO_IMAGE
    for row in load_rows(DATA / "locations.csv"):
        if slugify(row.get("area_slug") or "") == "destin":
            return wix_to_url(row.get("Location Image") or "", 1800, 1200)
    return None


def hero_markup(hero: str | None) -> tuple[str, str]:
    if not hero:
        return "", SHARE_ALT
    alt = HERO_ALT if hero == HERO_IMAGE else SHARE_ALT
    width, height = 1800, 1200
    if hero.startswith("/"):
        info = local_image_info(ROOT / hero.lstrip("/"))
        if info:
            width, height = info[0], info[1]
    img = (
        f'<img class="hero-photo" src="{e(hero)}" alt="{e(alt)}" width="{width}" height="{height}">'
    )
    if hero == HERO_IMAGE and (ROOT / HERO_WEBP.lstrip("/")).is_file():
        img = f'<picture><source srcset="{e(HERO_WEBP)}" type="image/webp">{img}</picture>'
    return img, alt


MONOGRAM_SKIP = {"the", "and", "at", "of", "a", "an", "by", "for", "on", "in"}


def shot_label(restaurant: dict) -> str:
    if restaurant["foods"]:
        return restaurant["foods"][0]
    if restaurant["cuisines"]:
        return restaurant["cuisines"][0]
    return restaurant["area"]


def monogram(name: str) -> str:
    cleaned = (name or "").replace("’", "").replace("'", "").replace("&", " ")
    words = [word for word in re.findall(r"[A-Za-z0-9]+", cleaned) if word.lower() not in MONOGRAM_SKIP]
    if not words:
        words = re.findall(r"[A-Za-z0-9]+", name or "") or ["E"]
    return "".join(word[0] for word in words[:2]).upper()


def placeholder(tone: str, label: str, name: str = "", hidden: bool = False) -> str:
    mark = monogram(name or label)
    flag = " hidden" if hidden else ""
    return (
        f'<div class="ph" data-tone="{e(tone)}"{flag}>'
        f'<span class="mono" aria-hidden="true">{e(mark)}</span>'
        f'<span class="ph-label">{e(label)}</span></div>'
    )


GALLERY_WINDOW = 4


def gallery_count_label(end: int, total: int) -> str:
    """Counter under the 2×2 window. `end` is the last photo number currently in view."""
    count = max(0, int(total))
    shown = min(count, max(0, int(end)))
    noun = "photo" if count == 1 else "photos"
    return f"{shown} of {count} {noun}"


def gallery_arrow(step: int) -> str:
    """Chevron beside the grid. Hidden until the page script binds paging."""
    label = "Previous photos" if step < 0 else "Next photos"
    path = "M14.5 5.5 8 12l6.5 6.5" if step < 0 else "M9.5 5.5 16 12l-6.5 6.5"
    return (
        f'<button type="button" class="profile-gallery-arrow" data-gallery-step="{step}" '
        f'aria-label="{label}" hidden>'
        '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
        f'<path d="{path}" fill="none" stroke="currentColor" stroke-width="1.75" '
        'stroke-linecap="round" stroke-linejoin="round"></path></svg></button>'
    )


def profile_gallery(restaurant: dict) -> str:
    """2×2 photo window for a restaurant page. Area pages and guides keep the hero."""
    photos = list(restaurant.get("photos") or [])
    hero = restaurant.get("heroImage")
    if hero and hero not in photos:
        photos.insert(0, hero)
    if not photos:
        return (
            '<div class="profile-hero">'
            f'{media_block(None, photo_alt(restaurant), restaurant["tone"], shot_label(restaurant), name=restaurant["name"])}'
            "</div>"
        )
    alt = photo_alt(restaurant)
    total = len(photos)
    cells = []
    for index, src in enumerate(photos):
        hidden = " hidden" if index >= GALLERY_WINDOW else ""
        loading = "eager" if index < GALLERY_WINDOW else "lazy"
        cells.append(
            f'<div class="profile-gallery-cell"{hidden}>'
            f'<img src="{e(src)}" alt="{e(alt)}" loading="{loading}"{img_size(src)}>'
            "</div>"
        )
    prev_arrow = gallery_arrow(-1) if total > GALLERY_WINDOW else ""
    next_arrow = gallery_arrow(1) if total > GALLERY_WINDOW else ""
    count = gallery_count_label(min(GALLERY_WINDOW, total), total)
    return (
        f'<section class="profile-gallery" data-total="{total}" aria-label="Photos">'
        '<div class="profile-gallery-frame">'
        f"{prev_arrow}"
        f'<div class="profile-gallery-grid" data-count="{total}">{"".join(cells)}</div>'
        f"{next_arrow}"
        "</div>"
        f'<p class="profile-gallery-count" aria-live="polite">{count}</p>'
        "</section>"
    )


def media_block(image: str | None, alt: str, tone: str, label: str, eager: bool = False, name: str = "") -> str:
    mark_name = name or alt
    if not image:
        return placeholder(tone, label, mark_name)
    loading = "eager" if eager else "lazy"
    return (
        f'<img src="{e(image)}" alt="{e(alt)}" loading="{loading}"{img_size(image)} '
        'onerror="var p=this.parentElement;this.remove();var f=p&&p.querySelector(\'.ph\');if(f)f.hidden=false">'
        f"{placeholder(tone, label, mark_name, hidden=True)}"
    )


def place_area(restaurant: dict) -> str:
    """Same area string the listing save bar sends."""
    return restaurant["label"] or restaurant["area"]


def card(restaurant: dict, heading: str = "h2") -> str:
    meals = " · ".join(restaurant["meals"])
    cuisines = ", ".join(restaurant["cuisines"])
    bits = [bit for bit in (restaurant["price"], cuisines, meals) if bit]
    label = shot_label(restaurant)
    area_line = restaurant["area"]
    if restaurant["subarea"]:
        area_line += f" · {restaurant['subarea']}"
    yes_no = lambda flag: "yes" if flag else "no"
    attrs = " ".join(
        [
            f'data-area="{e(restaurant["areaSlug"])}"',
            f'data-meals="{e("|".join(restaurant["meals"]))}"',
            f'data-cuisines="{e("|".join(restaurant["cuisines"]))}"',
            f'data-price="{e(restaurant["price"])}"',
            f'data-outdoor="{yes_no(restaurant["outdoor"])}"',
            f'data-waterfront="{yes_no(restaurant["waterfront"])}"',
            f'data-bar="{yes_no(restaurant["bar"])}"',
            f'data-kids="{yes_no(restaurant["kids"])}"',
            f'data-music="{yes_no(restaurant["music"])}"',
            f'data-laurens="{yes_no(restaurant["laurensFavorite"])}"',
            f'data-reservations="{yes_no(restaurant["reservations"])}"',
            f'data-groups="{yes_no(restaurant["groups"])}"',
            f'data-happyfood="{yes_no(restaurant["happyFood"])}"',
            f'data-happydrinks="{yes_no(restaurant["happyDrinks"])}"',
            f'data-search="{e(restaurant["search"])}"',
            f'data-slug="{e(restaurant["slug"])}"',
            f'data-name="{e(restaurant["name"])}"',
            f'data-place-area="{e(place_area(restaurant))}"',
        ]
    )
    note = snippet(restaurant["notes"])
    note_html = f'<p class="note">{e(note)}</p>' if note else ""
    return (
        f'<article id="r-{e(restaurant["slug"])}" class="card card-place" {attrs}>'
        f'<div class="card-media">{media_block(restaurant["cardImage"], photo_alt(restaurant), restaurant["tone"], label, name=restaurant["name"])}</div>'
        f'<a class="card-link" href="/restaurants/{e(restaurant["slug"])}/">'
        f'<div class="card-body"><p class="card-area">{e(area_line)}</p>'
        f'<{heading}>{e(restaurant["name"])}</{heading}>'
        f'<p class="meta">{e(" · ".join(bits))}</p>{note_html}</div></a></article>'
    )


def photo_alt(restaurant: dict) -> str:
    return f"{restaurant['name']} in {restaurant['area']}, Destin"


def oxford(items: list[str]) -> str:
    items = [clean_text(item) for item in items if clean_text(item)]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + ", and " + items[-1]


def sentence(text: str) -> str:
    text = clean_text(text).rstrip(".")
    return f"{text}." if text else ""


def within_meta(text: str) -> str | None:
    """Search snippets stay in the range the rest of the guide already uses."""
    text = clean_text(text)
    if 110 <= len(text) <= 160 and "Destin" in text:
        return text
    return None


def without_menu_claims(text: str) -> str:
    """Drop menu wording from a meta description. Listings do not publish a menu."""
    text = re.sub(r",?\s+\band\s+a\s+kid['’]s\s+menu\b", "", text, flags=re.I)
    text = re.sub(r",?\s+\band\s+a\s+kids['’]?\s+menu\b", "", text, flags=re.I)
    text = re.sub(r"\ba\s+late-night\s+menu\b", "late night", text, flags=re.I)
    text = re.sub(r"\blate-night\s+menu\b", "late night", text, flags=re.I)
    text = re.sub(r"\bmenus\b", "", text, flags=re.I)
    text = re.sub(r"\bmenu\b", "", text, flags=re.I)
    text = re.sub(r"\bGulf of Mexico\b", "Gulf of America", text, flags=re.I)
    text = re.sub(r"\s{2,}", " ", text)
    text = re.sub(r"\s+([,.;:])", r"\1", text)
    text = re.sub(r"\(\s*\)", "", text)
    return clean_text(text)


BROAD_PLACES = {
    "destin",
    "miramar beach",
    "sandestin",
    "grand boulevard",
    "destin commons",
    "mid-destin",
    "crystal beach",
    "destin harbor",
}


def label_parts(label: str) -> tuple[str, str]:
    label = clean_text(label)
    if "|" not in label:
        return label, ""
    left, right = [clean_text(part) for part in label.split("|", 1)]
    return left, right


def is_road(text: str) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in ("us 98", "scenic", "highway", "drive", "old 98", "hwy"))


def place_in_name(name: str, place: str) -> bool:
    return bool(place) and place.lower() in name.lower()


def mentions_destin(text: str) -> bool:
    return re.search(r"\bDestin\b", text) is not None


def heading_cue(restaurant: dict) -> str:
    """Neighborhood, road, or city from the listing. Nothing is invented."""
    name = restaurant["name"]
    area = restaurant["area"]
    city = restaurant["city"] or "Destin"
    left, right = label_parts(restaurant["label"])

    def fresh(part: str) -> bool:
        if not part or place_in_name(name, part):
            return False
        return part.lower() not in {area.lower(), city.lower(), "destin"}

    if area and not place_in_name(name, area):
        if city.lower() == "destin" and "destin" not in area.lower() and "destin" not in name.lower():
            return f"{area}, Destin"
        if (
            city.lower() not in {area.lower(), "destin"}
            and city.lower() not in area.lower()
            and not place_in_name(name, city)
        ):
            return f"{area}, {city}"
        return area
    for part in (left, right):
        if fresh(part):
            return part
    if not place_in_name(name, "Destin") and not place_in_name(name, city):
        if "destin" in city.lower():
            return city
        return f"{city}, Destin"
    if "destin" not in name.lower():
        return "Destin"
    return "Destin"


def cue_lead(cue: str) -> str:
    return "on" if is_road(cue.split(",")[0]) else "in"


def destin_place(name: str, place: str, city: str) -> str:
    """Keep a real Destin cue in the meta description, including Miramar and Sandestin."""
    if mentions_destin(f"{name} {place}"):
        return place
    if city.lower() == "destin":
        return f"{place} in Destin"
    return f"{place}, near Destin"


def readable_label(label: str) -> str:
    """Turn 'Area | Spot' into a phrase. Roads use on; a broader place uses in."""
    left, right = label_parts(label)
    if not left or not right:
        return label.replace(" | ", ", ")
    if is_road(right):
        return f"{left} on {right}"
    if is_road(left):
        return f"{right} on {left}"
    if right.lower() in BROAD_PLACES:
        return f"{left} in {right}"
    if left.lower() in BROAD_PLACES:
        return f"{right} in {left}"
    return f"{left}, {right}"


def readable_note(restaurant: dict) -> str:
    """The listing note, with the pipe in a location label turned into plain words."""
    note = restaurant["notes"]
    label = clean_text(restaurant["label"])
    if label and label in note:
        note = note.replace(label, readable_label(label))
    elif " | " in note:
        note = note.replace(" | ", ", ")
    return sentence(note)


# Grammar and labels that do not add a fact beyond the chips and the facts sidebar.
_STORY_FILLER = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "of", "and", "or", "to", "for", "in", "on", "at", "by", "with", "from", "as",
    "its", "it", "this", "that", "these", "those", "their", "they", "you", "your",
    "serves", "serve", "serving", "served", "has", "have", "offers", "offering", "offer",
    "food", "foods", "cuisine", "cuisines", "restaurant", "restaurants", "cafe",
    "dining", "room", "shop", "shops", "menu", "daily", "open", "opened", "hours",
    "hour", "closed", "phone", "address", "listed", "listing", "marked",
}
_STORY_DAYS = {
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
}


def _story_tokens(*blobs: str) -> set[str]:
    tokens: set[str] = set()
    for blob in blobs:
        tokens.update(re.findall(r"[a-z0-9]+", (blob or "").lower()))
    return tokens


def story_paragraph(restaurant: dict) -> str:
    """The listing note, unless every word only repeats chips or the facts sidebar.

    A place name that is not the address, the area, or a chip stays. The restaurant
    name does not count: it is already the page heading.
    """
    note = readable_note(restaurant)
    if not note:
        return ""
    known = set(_STORY_FILLER) | set(_STORY_DAYS)
    known |= _story_tokens(
        restaurant["name"],
        restaurant["address"],
        restaurant["street"],
        restaurant["city"],
        restaurant["area"],
        restaurant["phone"],
        restaurant["hours"],
        restaurant["category"],
        restaurant["price"],
    )
    for key in ("cuisines", "meals", "foods", "vibes"):
        known |= _story_tokens(*restaurant[key])
    if restaurant["outdoor"]:
        known.update(("outdoor", "patio"))
    if restaurant["kids"]:
        known.update(("kid", "kids", "friendly"))
    if restaurant["music"]:
        known.update(("live", "music"))
    if restaurant["reservations"]:
        known.update(("reservation", "reservations", "reserve"))
    if restaurant["groups"]:
        known.update(("group", "groups"))
    if restaurant["happyDrinks"] or restaurant["happyFood"]:
        known.update(("happy",))
    if restaurant["happyDrinks"]:
        known.add("drinks")
    if restaurant["laurensFavorite"]:
        known.update(("lauren", "laurens", "favorite", "favorites"))
    for word in re.findall(r"[A-Za-z0-9']+", note):
        token = word.lower().replace("'", "")
        if token.isdigit() or token in known:
            continue
        if len(token) > 3 and token.endswith("s") and token[:-1] in known:
            continue
        return note
    return ""


def listing_story(restaurant: dict) -> str:
    """One description paragraph. Facts already shown as chips or sidebar stay off the page."""
    note = story_paragraph(restaurant)
    if not note:
        return ""
    return f"<p>{e(note)}</p>"


def meta_tails(restaurant: dict) -> list[str]:
    """Extra sentences that stay inside the listing. Used only to land the snippet length."""
    street = restaurant["street"]
    tails = [f"Address: {street}."]
    if restaurant["hours"]:
        tails.append("Hours, the address, and a map are on this page.")
        tails.append(f"Address: {street}. Hours are on this page.")
    tails.append(f"Address: {street}. The phone number and a map are on this page.")
    tails.append("The address, phone number, and map are on this page, on the Destin coast in Florida.")
    return tails


def listing_description(restaurant: dict) -> str:
    """Unique snippet: restaurant name, a real local cue, and facts from the listing."""
    name = restaurant["name"]
    city = restaurant["city"] or "Destin"
    place = destin_place(name, f"{cue_lead(heading_cue(restaurant))} {heading_cue(restaurant)}", city)
    cuisine = oxford(restaurant["cuisines"][:2])
    meals = oxford([meal.lower() for meal in restaurant["meals"][:3]])
    street = restaurant["street"]
    note = readable_note(restaurant)
    leads = []
    if note and mentions_destin(note):
        leads.append(note)
    if note and not mentions_destin(f"{note} {name}"):
        leads.append(f"{note} On the Destin coast in Florida.")
    leads.extend(
        [
            f"{name}, {place}, serves {cuisine} for {meals}.",
            f"{name}, {place}, serves {restaurant['cuisines'][0]}.",
            f"{name}, {place}.",
            f"{name} is at {street}, {place}.",
        ]
    )
    options = []
    for lead in leads:
        options.append(lead)
        for tail in meta_tails(restaurant):
            if street and street in lead and street in tail:
                continue
            options.append(f"{lead} {tail}")
    for option in options:
        fitted = within_meta(option)
        if not fitted or fitted in USED_DESCRIPTIONS:
            continue
        cleaned = without_menu_claims(fitted)
        if cleaned != fitted:
            cleaned = within_meta(cleaned)
            if not cleaned or cleaned in USED_DESCRIPTIONS:
                continue
            return cleaned
        return fitted
    raise SystemExit(f"meta description out of range for {restaurant['slug']}")


# Shopping centers and villages already stored on a listing. Roads are not centers.
TITLE_CENTERS = (
    "HarborWalk Village",
    "The Market Shops",
    "Destin Commons",
    "Grand Boulevard",
    "Baytowne Wharf",
    "Silver Sands",
    "Market Shops",
)
# Longer place names first so "Destin Commons" is removed before "Destin".
TITLE_PLACE_SUFFIXES = (
    "destin commons",
    "grand boulevard",
    "miramar beach",
    "santa rosa beach",
    "destin harbor",
    "silver sands",
    "harborwalk village",
    "the market shops",
    "market shops",
    "baytowne wharf",
    "crystal beach",
    "mid destin",
    "emerald coast",
    "sandestin",
    "destin",
)
# Prefer a full ending near 60 characters. 70 is the hard cap shared with claim_title.
TITLE_SOFT_MAX = 65
TITLE_HARD_MAX = 70


def phrase_in(text: str, phrase: str) -> bool:
    if not text or not phrase:
        return False
    return re.search(rf"(?<![\w]){re.escape(phrase)}(?![\w])", text, re.IGNORECASE) is not None


def listing_town(restaurant: dict) -> str:
    """Town for the title. Sandestin and Miramar Beach come from the listing's own area."""
    area = restaurant["areaSlug"]
    city = restaurant["city"] or ""
    if area in {"sandestin", "grand-boulevard"}:
        return "Sandestin"
    if area == "miramar-beach" or city == "Miramar Beach":
        return "Miramar Beach"
    if city:
        return city
    return "Destin"


def listing_center(restaurant: dict) -> str:
    """A plaza or center named on the listing. Nothing is inferred from the street."""
    label = restaurant.get("label") or ""
    for center in TITLE_CENTERS:
        if phrase_in(label, center):
            return center
    area = restaurant.get("area") or ""
    if area in {"Destin Commons", "Grand Boulevard"}:
        return area
    return ""


def brand_stem(name: str) -> str:
    """Restaurant name with a trailing town or center removed, for multi-location groups."""
    folded = fold_name(name)
    changed = True
    while changed and folded:
        changed = False
        for suffix in TITLE_PLACE_SUFFIXES:
            suffix_folded = fold_name(suffix)
            if folded == suffix_folded:
                folded = ""
                changed = True
                break
            tail = " " + suffix_folded
            if folded.endswith(tail):
                folded = folded[: -len(tail)].strip()
                changed = True
                break
    return folded or fold_name(name)


def assign_title_context(restaurants: list[dict]) -> None:
    """Town, and a center only when another location of the same place needs it."""
    groups: dict[str, list[dict]] = {}
    for restaurant in restaurants:
        groups.setdefault(brand_stem(restaurant["name"]), []).append(restaurant)
    for restaurant in restaurants:
        restaurant["titleTown"] = listing_town(restaurant)
        center = listing_center(restaurant)
        siblings = [
            item
            for item in groups.get(brand_stem(restaurant["name"]), [])
            if item["slug"] != restaurant["slug"]
        ]
        if center and siblings and not phrase_in(restaurant["name"], center):
            restaurant["titleCenter"] = center
        else:
            restaurant["titleCenter"] = ""


def title_endings(restaurant: dict) -> list[str]:
    """Most specific ending first. Hours is the last shortening, never Hours and Location."""
    meals = {meal.lower() for meal in restaurant["meals"]}
    if "breakfast" in meals:
        return ["Hours and Breakfast", "Breakfast", "Hours"]
    state = restaurant.get("reservationState") or ""
    if state == "no":
        return ["Hours and Walk-Ins Welcome", "Walk-Ins Welcome", "Walk-Ins", "Hours"]
    if state == "yes":
        return ["Hours and Reservations", "Reservations", "Hours"]
    cuisine = restaurant["cuisines"][0] if restaurant["cuisines"] else ""
    endings = []
    if cuisine:
        endings.append(f"{cuisine} and Hours")
        endings.append(cuisine)
    endings.append("Hours")
    return endings


def compose_listing_title(name: str, town: str, center: str, ending: str) -> str:
    """{Name}, {Town}: {ending}. Repeat the town only when the name does not already say it."""
    if center and phrase_in(name, center):
        center = ""
    if phrase_in(name, town) and center:
        head = f"{name} at {center}"
    elif phrase_in(name, town):
        head = name
    elif center:
        head = f"{name}, {town} at {center}"
    else:
        head = f"{name}, {town}"
    return clean_text(f"{head}: {ending}")


def restaurant_title(restaurant: dict) -> str:
    """Default listing title. A plaza is added only when it separates two locations and still fits."""
    name = restaurant["name"]
    town = restaurant.get("titleTown") or listing_town(restaurant)
    center = restaurant.get("titleCenter") or ""
    endings = title_endings(restaurant)
    specific = [ending for ending in endings if ending != "Hours"]

    def make(ending: str, use_center: bool) -> str | None:
        title = compose_listing_title(name, town, center if use_center else "", ending)
        if "Hours and Location" in title or not phrase_in(title, town):
            return None
        if not (20 <= len(title) <= TITLE_HARD_MAX) or title in USED_TITLES:
            return None
        return title

    def earliest(use_center: bool, limit: int) -> tuple[int, str] | None:
        if use_center and not center:
            return None
        for rank, ending in enumerate(specific):
            title = make(ending, use_center)
            if title and len(title) <= limit:
                return rank, title
        return None

    centered = earliest(True, TITLE_HARD_MAX)
    plain_soft = earliest(False, TITLE_SOFT_MAX)
    plain_hard = earliest(False, TITLE_HARD_MAX)
    # Keep the center when it does not force a vaguer ending than the plain title.
    if centered:
        rank, title = centered
        plain_rank = plain_soft[0] if plain_soft else None
        same_or_better = plain_rank is None or rank <= plain_rank
        stays_readable = len(title) <= TITLE_SOFT_MAX or plain_soft is None or (
            plain_rank is not None and rank < plain_rank
        )
        if same_or_better and stays_readable:
            return title
    if plain_soft:
        return plain_soft[1]
    if plain_hard:
        return plain_hard[1]
    if centered:
        return centered[1]
    for use_center in (False, True):
        title = make("Hours", use_center)
        if title:
            return title
    raise SystemExit(f"title out of range for {restaurant['slug']}")


def area_description(area: dict) -> str:
    name = area["fullName"]
    blurb = sentence(area["description"])
    if "Destin" in name:
        lead = f"Restaurants in {name}, Florida."
    else:
        lead = f"{name} restaurants on the Destin coast in Florida."
    count = area["count"]
    word = restaurant_count_word(count)
    options = [
        f"{lead} {blurb}",
        f"{lead} {count} {word}, with hours and addresses.",
        f"Find restaurants and food in {name}, Florida, on the Destin coast. {blurb}",
        lead,
    ]
    for option in options:
        fitted = within_meta(option)
        if fitted:
            return fitted
    raise SystemExit(f"area meta out of range for {area['slug']}")


DAY_CODES = {
    "mon": "Mo",
    "tue": "Tu",
    "wed": "We",
    "thu": "Th",
    "fri": "Fr",
    "sat": "Sa",
    "sun": "Su",
}


def clock_24(token: str, fallback_meridiem: str | None = None) -> str | None:
    """24-hour clock. A start time may omit AM/PM when the closing time has it."""
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(?:\s*(AM|PM))?", clean_text(token), re.I)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    meridiem = (match.group(3) or fallback_meridiem or "").upper()
    if meridiem not in {"AM", "PM"} or hour < 1 or hour > 12 or minute > 59:
        return None
    if meridiem == "AM":
        hour = 0 if hour == 12 else hour
    elif hour != 12:
        hour += 12
    return f"{hour:02d}:{minute:02d}"


def opening_hours(raw: str) -> list[str]:
    """Schema.org openingHours from the listing's own hours string. Skip anything we cannot parse."""
    text = clean_text(raw).replace("–", "-").replace("—", "-")
    if not text:
        return []
    slots = []
    for part in text.split(";"):
        part = part.strip()
        if not part:
            continue
        match = re.fullmatch(r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun):\s*(.+)", part)
        if not match:
            return []
        body = match.group(2).strip()
        if body.lower() == "closed":
            continue
        day = DAY_CODES[match.group(1).lower()]
        if body.lower() == "open 24 hours":
            slots.append(f"{day} 00:00-23:59")
            continue
        for piece in body.split(","):
            times = re.fullmatch(
                r"(\d{1,2}:\d{2}(?:\s*[AP]M)?)\s*-\s*(\d{1,2}:\d{2}\s*[AP]M)",
                piece.strip(),
                re.I,
            )
            if not times:
                return []
            end_meridiem = re.search(r"(AM|PM)\s*$", times.group(2), re.I)
            start = clock_24(times.group(1), end_meridiem.group(1) if end_meridiem else None)
            end = clock_24(times.group(2))
            if not start or not end:
                return []
            slots.append(f"{day} {start}-{end}")
    return slots


DAY_FULL = {
    "Mo": "Monday",
    "Tu": "Tuesday",
    "We": "Wednesday",
    "Th": "Thursday",
    "Fr": "Friday",
    "Sa": "Saturday",
    "Su": "Sunday",
}


def opening_hours_specification(raw: str) -> list[dict]:
    """Schema.org openingHoursSpecification from the same hours string as the page."""
    specs = []
    for slot in opening_hours(raw):
        day, times = slot.split(" ", 1)
        opens, closes = times.split("-", 1)
        specs.append(
            {
                "@type": "OpeningHoursSpecification",
                "dayOfWeek": f"https://schema.org/{DAY_FULL[day]}",
                "opens": opens,
                "closes": closes,
            }
        )
    return specs


def postal_address(restaurant: dict) -> dict:
    address = {
        "@type": "PostalAddress",
        "streetAddress": restaurant["street"] or restaurant["address"],
        "addressLocality": restaurant["city"] or restaurant["area"],
        "addressRegion": restaurant["region"] or "FL",
        "postalCode": restaurant["postal"],
        "addressCountry": "US",
    }
    return {key: value for key, value in address.items() if value}


def restaurant_schema(restaurant: dict, description: str) -> dict:
    """Restaurant and LocalBusiness facts taken from the listing. No hours, ratings, or reviews are invented."""
    page_url = f"{ORIGIN}/restaurants/{restaurant['slug']}/"
    schema = {
        "@type": ["Restaurant", "LocalBusiness"],
        "@id": page_url + "#restaurant",
        "name": restaurant["name"],
        "url": page_url,
        "description": description,
        "address": postal_address(restaurant),
        "containedInPlace": {
            "@type": "Place",
            "name": restaurant["area"],
            "url": f"{ORIGIN}/areas/{restaurant['areaSlug']}/",
        },
        "isPartOf": {"@id": ORIGIN + "/#website"},
    }
    if restaurant["cuisines"]:
        schema["servesCuisine"] = restaurant["cuisines"]
    if restaurant["price"]:
        schema["priceRange"] = restaurant["price"]
    if restaurant["phone"]:
        schema["telephone"] = restaurant["phone"]
    if restaurant["reservations"]:
        schema["acceptsReservations"] = True
    if restaurant["lat"] is not None and restaurant["lng"] is not None:
        schema["geo"] = {
            "@type": "GeoCoordinates",
            "latitude": restaurant["lat"],
            "longitude": restaurant["lng"],
        }
    image = restaurant["heroImage"] or restaurant.get("logo") or ""
    if image:
        schema["image"] = image if str(image).startswith(("http://", "https://")) else ORIGIN + image
    hours = opening_hours(restaurant["hours"])
    if hours:
        schema["openingHours"] = hours
    specification = opening_hours_specification(restaurant["hours"])
    if specification:
        schema["openingHoursSpecification"] = specification
    same_as = [url for url in (restaurant["website"], restaurant["instagram"], restaurant["facebook"]) if url]
    if same_as:
        schema["sameAs"] = same_as
    return schema


USED_TITLES: set[str] = set()
USED_DESCRIPTIONS: set[str] = set()


def fit_brand_title(title: str) -> str:
    """Drop the brand suffix when it would push the title past 60 characters."""
    title = clean_text(title)
    if title.endswith(BRAND_SUFFIX) and len(title) > 60:
        title = title[: -len(BRAND_SUFFIX)].rstrip()
    return title


def trim_meta(text: str) -> str:
    """Shorten a description that is over 160 characters to 150-155, without an ellipsis."""
    text = clean_text(text)
    if len(text) <= 160:
        return text
    cut = text[:155].rsplit(" ", 1)[0].rstrip(".,;:")
    if len(cut) < 150:
        cut = text[:155].rstrip(".,;: ")
    return cut


def claim_title(title: str) -> str:
    title = fit_brand_title(title)
    if not (20 <= len(title) <= 70):
        raise SystemExit(f"title length {len(title)}: {title}")
    if title in USED_TITLES:
        raise SystemExit(f"duplicate title: {title}")
    USED_TITLES.add(title)
    return title


def claim_description(description: str) -> str:
    description = clean_text(description)
    exact = description in EXACT_DESCRIPTIONS
    if not exact:
        description = trim_meta(description)
    long_enough = 110 <= len(description) <= 160
    exact_ok = exact and 50 <= len(description) <= 165
    if (not long_enough and not exact_ok) or (not exact and "Destin" not in description):
        raise SystemExit(f"description out of range ({len(description)}): {description}")
    if description in USED_DESCRIPTIONS:
        raise SystemExit(f"duplicate description: {description}")
    USED_DESCRIPTIONS.add(description)
    return description


def local_image_info(path: Path) -> tuple[int, int, str] | None:
    if not path.is_file():
        return None
    data = path.read_bytes()
    if data.startswith(b"\x89PNG") and len(data) >= 24:
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big"), "image/png"
    if data.startswith(b"<svg") or data.startswith(b"<?xml") or b"<svg" in data[:400]:
        text = data.decode("utf-8", errors="ignore")
        width = re.search(r'\bwidth="([\d.]+)"', text)
        height = re.search(r'\bheight="([\d.]+)"', text)
        if width and height:
            return int(float(width.group(1))), int(float(height.group(1))), "image/svg+xml"
        return None
    if data[:2] != b"\xff\xd8":
        return None
    index = 2
    while index < len(data) - 8:
        if data[index] != 0xFF:
            index += 1
            continue
        marker = data[index + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            height = int.from_bytes(data[index + 5 : index + 7], "big")
            width = int.from_bytes(data[index + 7 : index + 9], "big")
            return width, height, "image/jpeg"
        if marker in (0xD8, 0xD9):
            index += 2
            continue
        if index + 4 > len(data):
            break
        length = int.from_bytes(data[index + 2 : index + 4], "big")
        if length < 2:
            break
        index += 2 + length
    return None


def write_image_sizes() -> None:
    """Local image dimensions for the listing overlay. The Worker cannot measure files at request time."""
    sizes = {}
    images = ROOT / "images"
    if images.is_dir():
        for path in sorted(images.rglob("*")):
            if not path.is_file():
                continue
            info = local_image_info(path)
            if not info:
                continue
            sizes["/" + path.relative_to(ROOT).as_posix()] = {"width": info[0], "height": info[1]}
    write(DATA / "image-sizes.json", json.dumps(sizes, indent=2, sort_keys=True) + "\n")


def img_size(src: str) -> str:
    """Width and height attributes for a local image, when the file can be measured."""
    if not src or not src.startswith("/"):
        return ""
    info = local_image_info(ROOT / src.lstrip("/"))
    if not info:
        return ""
    return f' width="{info[0]}" height="{info[1]}"'


def image_facts(url: str | None) -> dict:
    src = url or SHARE_IMAGE
    absolute = src if src.startswith(("http://", "https://")) else ORIGIN + src
    facts = {"url": absolute}
    info = None
    if src.startswith("/"):
        info = local_image_info(ROOT / src.lstrip("/"))
    else:
        match = re.search(r"w_(\d+),h_(\d+)", src)
        if match:
            kind = "image/png" if ".png" in src.lower() else "image/jpeg"
            info = (int(match.group(1)), int(match.group(2)), kind)
    if info:
        facts["width"], facts["height"], facts["type"] = info
    return facts


def social_tags(
    title: str,
    description: str,
    canonical: str | None,
    image: str | None,
    image_alt: str,
    og_type: str = "website",
) -> str:
    facts = image_facts(image)
    alt = image_alt or SHARE_ALT
    tags = [
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(description)}">',
    ]
    if canonical:
        tags.append(f'<meta property="og:url" content="{e(canonical)}">')
    tags.append(f'<meta property="og:image" content="{e(facts["url"])}">')
    tags.append(f'<meta property="og:image:alt" content="{e(alt)}">')
    if "width" in facts:
        tags.append(f'<meta property="og:image:width" content="{facts["width"]}">')
        tags.append(f'<meta property="og:image:height" content="{facts["height"]}">')
        tags.append(f'<meta property="og:image:type" content="{facts["type"]}">')
    tags.extend(
        [
            f'<meta property="og:type" content="{e(og_type)}">',
            '<meta property="og:site_name" content="Eating in Destin">',
            '<meta property="og:locale" content="en_US">',
            '<meta name="twitter:card" content="summary_large_image">',
            f'<meta name="twitter:title" content="{e(title)}">',
            f'<meta name="twitter:description" content="{e(description)}">',
            f'<meta name="twitter:image" content="{e(facts["url"])}">',
            f'<meta name="twitter:image:alt" content="{e(alt)}">',
        ]
    )
    return "\n".join(tags) + "\n"


def breadcrumbs(crumbs: list[tuple[str, str]]) -> dict:
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": index, "name": name, "item": ORIGIN + path}
            for index, (name, path) in enumerate(crumbs, start=1)
        ],
    }


def crumb_nav(crumbs: list[tuple[str, str]]) -> str:
    parts = []
    last = len(crumbs) - 1
    for index, (name, path) in enumerate(crumbs):
        if index:
            parts.append(' <span aria-hidden="true">/</span> ')
        if index == last:
            parts.append(f'<span aria-current="page">{e(name)}</span>')
        else:
            parts.append(f'<a href="{e(path)}">{e(name)}</a>')
    return f'<nav class="crumbs" aria-label="Breadcrumb">{"".join(parts)}</nav>'


def area_link_nav(areas: list[dict], current: str = "", label: str = "Areas") -> str:
    links = []
    for area in areas:
        if area["slug"] == current:
            continue
        links.append(
            f'<a class="text-link" href="/areas/{e(area["slug"])}/">{e(area["fullName"])} restaurants</a>'
        )
    if not links:
        return ""
    return f'<nav class="section-links" aria-label="{e(label)}">{"".join(links)}</nav>'


def browse_by_area(areas: list[dict]) -> str:
    nav = area_link_nav(areas)
    if not nav:
        return ""
    return (
        '<section class="browse-areas" aria-labelledby="browse-areas-heading">'
        '<h2 id="browse-areas-heading">Browse by area</h2>'
        f"{nav}</section>"
    )


def view_switch(current: str) -> str:
    modes = (("listing", "List", "/restaurants/"), ("map", "Map", "/map/"))
    links = []
    for key, label, href in modes:
        klass = "button" if key == current else "button secondary"
        current_attr = ' aria-current="page"' if key == current else ""
        links.append(f'<a class="{klass}" href="{href}" data-view="{href}"{current_attr}>{label}</a>')
    script = (
        "<script>!function(){var q=location.search;if(!q)return;"
        "document.querySelectorAll('[data-view]').forEach(function(a){"
        "a.href=a.getAttribute('data-view')+q;});}();</script>"
    )
    return f'<nav class="view-switch" aria-label="List or map">{"".join(links)}</nav>{script}'


def graph(*nodes: dict) -> dict:
    return {"@context": "https://schema.org", "@graph": list(nodes)}


def ga_tag() -> str:
    """Standard GA4 gtag.js snippet for every page head."""
    mid = GA_MEASUREMENT_ID
    return (
        f'<script async src="https://www.googletagmanager.com/gtag/js?id={mid}"></script>\n'
        "<script>\n"
        "window.dataLayer = window.dataLayer || [];\n"
        "function gtag(){dataLayer.push(arguments);}\n"
        "gtag('js', new Date());\n"
        f"gtag('config', '{mid}');\n"
        "</script>\n"
    )


def organization_node() -> dict:
    # sameAs stays off. The repo has no Eating in Destin social profile, only restaurant links.
    return {
        "@type": "Organization",
        "@id": ORIGIN + "/#organization",
        "name": "Eating in Destin",
        "url": ORIGIN + "/",
        "logo": ORIGIN + "/images/eating-in-destin-logo.png",
        "description": ABOUT,
    }


def website_node(description: str = "") -> dict:
    return {
        "@type": "WebSite",
        "@id": ORIGIN + "/#website",
        "name": "Eating in Destin",
        "url": ORIGIN + "/",
        "description": description
        or (
            "Find restaurants and food in Destin and Miramar Beach, Florida, by meal, area, or cuisine, "
            "with a directory and a map of the coast."
        ),
        "inLanguage": "en",
        "publisher": {"@id": ORIGIN + "/#organization"},
        "potentialAction": {
            "@type": "SearchAction",
            "target": ORIGIN + "/restaurants/?q={search_term_string}",
            "query-input": "required name=search_term_string",
        },
    }


def inject_site_graph(extra_head: str) -> str:
    """Put Organization and WebSite on every indexable page that does not already include them."""
    if '"@type": "Organization"' in extra_head and '"@type": "WebSite"' in extra_head:
        return extra_head
    marker = '<script type="application/ld+json">'
    if marker not in extra_head:
        return json_ld(graph(organization_node(), website_node())) + extra_head
    start = extra_head.index(marker) + len(marker)
    end = extra_head.index("</script>", start)
    payload = json.loads(extra_head[start:end])
    nodes = payload.get("@graph")
    if not isinstance(nodes, list):
        return json_ld(graph(organization_node(), website_node())) + extra_head
    types = []
    for node in nodes:
        value = node.get("@type")
        types.extend(value if isinstance(value, list) else [value])
    prefix = []
    if "Organization" not in types:
        prefix.append(organization_node())
    if "WebSite" not in types:
        prefix.append(website_node())
    if not prefix:
        return extra_head
    payload["@graph"] = prefix + nodes
    return extra_head[:start] + json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c") + extra_head[end:]


def layout(
    title: str,
    description: str,
    path: str,
    active: str,
    body: str,
    extra_head: str = "",
    include_js: bool = True,
    image: str | None = None,
    image_alt: str = "",
    noindex: bool = False,
    extra_scripts: str = "",
    include_canonical: bool = True,
    og_type: str = "website",
) -> str:
    canonical = ORIGIN + path if include_canonical else None
    title = claim_title(title)
    description = claim_description(description)
    scripts = '<script src="/header.js"></script>\n<script src="/footer.js"></script>\n'
    if include_js:
        scripts += '<script type="module" src="/site.js"></script>'
    body_attr = ' class="home"' if active == "home" else ""
    banner = "" if active == "home" else sample_banner()
    robots = (
        '<meta name="robots" content="noindex">\n'
        if noindex
        else f'<meta name="robots" content="{ROBOTS_INDEX}">\n'
    )
    if not noindex:
        extra_head = inject_site_graph(extra_head)
    canonical_tag = f'<link rel="canonical" href="{e(canonical)}">\n' if canonical else ""
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        + ga_tag()
        + f"<title>{e(title)}</title>\n"
        f'<meta name="description" content="{e(description)}">\n'
        + canonical_tag
        + robots
        + social_tags(title, description, canonical, image, image_alt, og_type)
        + '<meta name="theme-color" content="#102825">\n'
        '<link rel="icon" href="/favicon.ico" sizes="any">\n'
        '<link rel="icon" href="/favicon.png" type="image/png" sizes="32x32">\n'
        '<link rel="icon" href="/images/eating-favicon-512.png" type="image/png" sizes="512x512">\n'
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">\n'
        '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
        '<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500;1,600&family=Outfit:wght@300;400;500&display=swap" rel="stylesheet">\n'
        '<link rel="stylesheet" href="/styles.css">\n'
        + extra_head
        + f"</head>\n<body{body_attr}>\n"
        + '<div id="site-header"></div>\n'
        + banner
        + '<main id="main">\n'
        + body
        + "</main>\n"
        + '<div id="site-footer"></div>\n'
        + scripts
        + extra_scripts
        + "\n</body>\n</html>\n"
    )


def json_ld(data: dict | list) -> str:
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return f'<script type="application/ld+json">{payload}</script>\n'


def area_names(areas: list[dict]) -> str:
    payload = {area["slug"]: area["fullName"] for area in areas}
    return json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")


def flag_check(name: str, label: str, *, hidden: bool = False) -> str:
    """Directory amenity checkbox. Waterfront and Bar Scene stay out of the way while unused."""
    hidden_attr = " hidden" if hidden else ""
    flag_attr = f' data-filter-flag="{e(name)}"' if name in {"waterfront", "bar"} else ""
    return (
        f'<label class="check"{flag_attr}{hidden_attr}>'
        f'<input type="checkbox" name="{e(name)}" value="yes"><span>{html.escape(label, quote=False)}</span></label>'
    )


def filter_form(areas: list[dict], cuisines: list[str], restaurants: list[dict], chips: bool = False) -> str:
    if chips:
        return chip_directory_form(areas, cuisines, restaurants)
    area_options = ['<option value="">All areas</option>']
    for area in areas:
        area_options.append(f'<option value="{e(area["slug"])}">{e(area["fullName"])}</option>')
    meal_options = ['<option value="">Any meal</option>']
    for meal in MEAL_ORDER:
        meal_options.append(f'<option value="{e(meal)}">{e(meal)}</option>')
    cuisine_options = ['<option value="">Any cuisine</option>']
    for cuisine in cuisines:
        cuisine_options.append(f'<option value="{e(cuisine)}">{e(cuisine)}</option>')
    used_prices = {restaurant["price"] for restaurant in restaurants if restaurant["price"] in HOME_PRICE_ORDER}
    price_boxes = []
    for price in HOME_PRICE_ORDER:
        if price in used_prices:
            price_boxes.append(
                f'<label class="check"><input type="checkbox" name="price" value="{e(price)}">{e(price)}</label>'
            )
    price_field = (
        '<div class="field" id="price"><span>Price</span>'
        f'<div class="checks" role="group" aria-label="Price">{"".join(price_boxes)}</div></div>'
    )
    waterfront_count = sum(1 for restaurant in restaurants if restaurant["waterfront"])
    bar_count = sum(1 for restaurant in restaurants if restaurant["bar"])
    checks = [
        flag_check("outdoor", "Outdoor dining"),
        flag_check("waterfront", "Waterfront", hidden=waterfront_count == 0),
        flag_check("bar", "Bar Scene", hidden=bar_count == 0),
        flag_check("kids", "Kid friendly"),
        flag_check("music", "Live music"),
        flag_check("reservations", "Takes reservations"),
        flag_check("groups", "Good for groups 12+"),
        flag_check("happyhour", "Happy hour"),
        flag_check("happyfood", "Happy hour food"),
        flag_check("happydrinks", "Happy hour drinks"),
        flag_check("laurens", "Lauren's Favorites"),
    ]
    return (
        '<form id="filters" class="filters" action="/restaurants/" method="get">'
        '<label class="field"><span>Search</span><input id="q" name="q" type="search" placeholder="Oysters, coffee, pizza"></label>'
        f'<label class="field"><span>Area</span><select id="area" name="area">{"".join(area_options)}</select></label>'
        f'<label class="field"><span>Meal</span><select id="meal" name="meal">{"".join(meal_options)}</select></label>'
        f'<label class="field"><span>Cuisine</span><select id="cuisine" name="cuisine">{"".join(cuisine_options)}</select></label>'
        f"{price_field}"
        f'<div class="checks">{"".join(checks)}</div>'
        '<div class="filter-actions"><button type="submit">Apply</button><a class="clear" href="/restaurants/">Clear</a></div>'
        "</form>"
        f'<script type="application/json" id="area-names">{area_names(areas)}</script>'
    )


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def catalog_record(restaurant: dict) -> dict:
    """Fields the admin can edit. SEO stays generated and is not stored here."""
    photos = list(restaurant.get("photos") or [])
    if not photos and restaurant.get("cardImage"):
        photos = [restaurant["cardImage"]]
    return {
        "slug": restaurant["slug"],
        "name": restaurant["name"],
        "area": restaurant["area"],
        "areaSlug": restaurant["areaSlug"],
        "subarea": restaurant["subarea"],
        "label": restaurant["label"],
        "address": restaurant["address"],
        "lat": restaurant["lat"],
        "lng": restaurant["lng"],
        "phone": restaurant["phone"],
        "website": restaurant["website"],
        "price": restaurant["price"],
        "notes": restaurant["notes"],
        "hours": restaurant["hours"],
        "cuisines": restaurant["cuisines"],
        "meals": restaurant["meals"],
        "foods": restaurant["foods"],
        "vibes": restaurant["vibes"],
        "category": restaurant["category"],
        "outdoor": restaurant["outdoor"],
        "waterfront": restaurant["waterfront"],
        "bar": restaurant["bar"],
        "kids": restaurant["kids"],
        "music": restaurant["music"],
        "laurensFavorite": restaurant["laurensFavorite"],
        "happyDrinks": restaurant["happyDrinks"],
        "happyFood": restaurant["happyFood"],
        "reservations": restaurant["reservations"],
        "groups": restaurant["groups"],
        "facebook": restaurant["facebook"],
        "instagram": restaurant["instagram"],
        "photos": [{"id": None, "src": src} for src in photos],
        "logo": restaurant["logo"],
        "search": restaurant["search"],
    }


def public_record(restaurant: dict) -> dict:
    return {
        "slug": restaurant["slug"],
        "name": restaurant["name"],
        "area": restaurant["area"],
        "areaSlug": restaurant["areaSlug"],
        "meals": restaurant["meals"],
        "cuisines": restaurant["cuisines"],
        "foods": restaurant["foods"],
        "price": restaurant["price"],
        "lat": restaurant["lat"],
        "lng": restaurant["lng"],
        "address": restaurant["address"],
        "phone": restaurant["phone"],
        "search": restaurant["search"],
        "outdoor": restaurant["outdoor"],
        "waterfront": restaurant["waterfront"],
        "bar": restaurant["bar"],
        "kids": restaurant["kids"],
        "music": restaurant["music"],
        "laurensFavorite": restaurant["laurensFavorite"],
        "reservations": restaurant["reservations"],
        "groups": restaurant["groups"],
        "happyFood": restaurant["happyFood"],
        "happyDrinks": restaurant["happyDrinks"],
        "image": restaurant["cardImage"],
        "placeArea": place_area(restaurant),
    }


def select_featured(restaurants: list[dict]) -> list[dict]:
    """Homepage cover order. Slugs live in site.config.json so a paid spot is a config edit."""
    by_slug = {item["slug"]: item for item in restaurants}
    slugs = CONFIG.get("featured") or []
    if not isinstance(slugs, list) or not slugs:
        fallback = next((item for item in restaurants if item["heroImage"] or item["cardImage"]), None)
        return [fallback] if fallback else []
    missing = [str(slug) for slug in slugs if str(slug) not in by_slug]
    if missing:
        raise SystemExit("featured slugs are not published listings: " + ", ".join(missing))
    if len(slugs) != len(set(slugs)):
        raise SystemExit("featured slugs must be unique")
    return [by_slug[str(slug)] for slug in slugs]


def cover_slot(feature: dict, hidden: bool, eager: bool) -> str:
    image = feature["heroImage"] or feature["cardImage"]
    meta = " · ".join(
        bit for bit in (feature["label"] or feature["area"], feature["price"], ", ".join(feature["cuisines"])) if bit
    )
    flag = " hidden" if hidden else ""
    return (
        f'<div class="cover" data-featured{flag}>'
        f'<a class="cover-media" href="/restaurants/{e(feature["slug"])}/">'
        f'{media_block(image, photo_alt(feature), feature["tone"], shot_label(feature), eager=eager, name=feature["name"])}'
        "</a><div class=\"cover-copy\">"
        '<p class="kicker">Featured</p>'
        f"<h2>{e(feature['name'])}</h2>"
        f'<p class="lede">{e(snippet(feature["notes"], 240))}</p>'
        f'<p class="meta">{e(meta)}</p>'
        f'<p><a class="text-link" href="/restaurants/{e(feature["slug"])}/">View restaurant</a></p>'
        "</div></div>"
    )


def featured_controls() -> str:
    """Prev/next sit on the photo. They stay hidden until the page script binds them."""
    left = (
        '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
        '<path d="M14.5 5.5 8 12l6.5 6.5" fill="none" stroke="currentColor" '
        'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"></path></svg>'
    )
    right = (
        '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
        '<path d="M9.5 5.5 16 12l-6.5 6.5" fill="none" stroke="currentColor" '
        'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"></path></svg>'
    )
    return (
        '<div class="cover-controls" hidden>'
        f'<button type="button" class="cover-arrow" data-featured-step="-1" aria-label="Previous featured">{left}</button>'
        f'<button type="button" class="cover-arrow" data-featured-step="1" aria-label="Next featured">{right}</button>'
        '<p class="sr-only" data-featured-status aria-live="polite"></p>'
        "</div>"
    )


def restaurant_count_word(count: int, label: bool = False) -> str:
    """Visitor noun for a restaurant count.

    Badges and other noun labels use a capital R ("7 Restaurants").
    Counts inside a sentence stay lowercase ("7 restaurants"), the same
    way the directory result line is written.
    """
    if count == 1:
        return "Restaurant" if label else "restaurant"
    return "Restaurants" if label else "restaurants"


FEATURED_ROTATION = (
    "<script>!function(){var nodes=document.querySelectorAll('#from-the-guide [data-featured]');"
    "if(nodes.length<2)return;var index=Math.floor(Date.now()/86400000)%nodes.length;"
    "for(var i=0;i<nodes.length;i++)nodes[i].hidden=i!==index;}();</script>"
)

HERO_CHEVRON = (
    '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="1.75" '
    'stroke-linecap="round" stroke-linejoin="round"></path></svg>'
)
HOME_MEAL_ORDER = ["Breakfast", "Brunch", "Lunch", "Dinner", "Desserts", "Late night", "Drinks"]
# Photos are from images/restaurants/. Each one is a listing in that category.
HOME_CATEGORIES = (
    ("Breakfast", "/restaurants/?meal=Breakfast", "/images/restaurants/another-broken-egg-cafe-grand-boulevard-grand-boulevard/01.jpg", "meal", "Breakfast"),
    ("Lunch", "/restaurants/?meal=Lunch", "/images/restaurants/the-back-porch-mid-destin/01.jpg", "meal", "Lunch"),
    ("Dinner", "/restaurants/?meal=Dinner", "/images/restaurants/harbor-docks-destin-harbor/01.jpg", "meal", "Dinner"),
    ("Desserts", "/restaurants/?meal=Desserts", "/images/restaurants/moo-la-la-ice-cream-and-desserts-sandestin/01.jpg", "meal", "Desserts"),
    ("Happy Hour", "/restaurants/?happyhour=yes", "/images/restaurants/brotula-s-seafood-house-and-steamer-destin-harbor/01.jpg", "happy", ""),
    ("Seafood", "/restaurants/?cuisine=Seafood", "/images/restaurants/aj-s-seafood-and-oyster-bar-destin-harbor/01.jpg", "cuisine", "Seafood"),
    ("Outdoor Dining", "/restaurants/?outdoor=yes", "/images/restaurants/beach-walk-cafe-crystal-beach/01.jpg", "outdoor", ""),
    ("Live Music", "/restaurants/?music=yes", "/images/restaurants/boshamps-seafood-and-oyster-house-destin-harbor/01.jpg", "music", ""),
)
HERO_FIELDS = (
    "outdoor", "music", "happyhour", "kids", "waterfront", "bar",
    "meal", "cuisine", "price", "reservations", "groups", "happyfood",
)


def category_count(restaurants: list[dict], kind: str, value: str = "") -> int:
    if kind == "meal":
        return sum(1 for restaurant in restaurants if value in restaurant["meals"])
    if kind == "cuisine":
        return sum(1 for restaurant in restaurants if value in restaurant["cuisines"])
    if kind == "happy":
        return sum(1 for restaurant in restaurants if restaurant["happyFood"] or restaurant["happyDrinks"])
    if kind == "outdoor":
        return sum(1 for restaurant in restaurants if restaurant["outdoor"])
    if kind == "music":
        return sum(1 for restaurant in restaurants if restaurant["music"])
    if kind == "waterfront":
        return sum(1 for restaurant in restaurants if restaurant["waterfront"])
    if kind == "bar":
        return sum(1 for restaurant in restaurants if restaurant["bar"])
    if kind == "kids":
        return sum(1 for restaurant in restaurants if restaurant["kids"])
    if kind == "reservations":
        return sum(1 for restaurant in restaurants if restaurant["reservations"])
    if kind == "groups":
        return sum(1 for restaurant in restaurants if restaurant["groups"])
    if kind == "happyfood":
        return sum(1 for restaurant in restaurants if restaurant["happyFood"])
    return 0


def hero_chip(label: str, param: str, value: str, *, group: str = "", count: int | None = None, hidden: bool = False, flag: bool = False) -> str:
    attrs = [
        'type="button"',
        'class="hero-chip"',
        "data-hero-chip",
        f'data-param="{e(param)}"',
        f'data-value="{e(value)}"',
        'aria-pressed="false"',
    ]
    if group:
        attrs.append(f'data-group="{e(group)}"')
    if flag:
        attrs.append(f'data-hero-flag="{e(param)}"')
    if hidden:
        attrs.append("hidden")
    count_html = f'<span class="hero-chip-count">{count}</span>' if count is not None else ""
    return f'<button {" ".join(attrs)}><span>{html.escape(label, quote=False)}</span>{count_html}</button>'


def hero_group(label: str, chips: list[str]) -> str:
    group_id = "hero-group-" + re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
    return (
        f'<div class="hero-group"><p class="hero-group-label" id="{group_id}">{e(label)}</p>'
        f'<div class="hero-chips" role="group" aria-labelledby="{group_id}">{"".join(chips)}</div></div>'
    )


DIRECTORY_CHIP_FIELDS = (
    "meal", "cuisine", "outdoor", "kids", "music", "laurens", "reservations",
    "groups", "happyfood", "happydrinks", "price", "waterfront", "bar", "happyhour",
)

DIRECTORY_CHIP_BOOT = (
    "<script>!function(){var form=document.getElementById('filters');if(!form)return;"
    "var params=new URLSearchParams(location.search);"
    "form.querySelectorAll('[data-hero-field]').forEach(function(input){input.disabled=true;input.value='';});"
    "function parts(key){var raw=params.getAll(key);var out=[];"
    "for(var i=0;i<raw.length;i++){var bits=raw[i].split(',');"
    "for(var j=0;j<bits.length;j++){var bit=bits[j].trim();if(bit)out.push(bit);}}return out;}"
    "var prices=[];"
    "form.querySelectorAll('[data-hero-chip]').forEach(function(chip){"
    "var key=chip.getAttribute('data-param');"
    "var value=chip.getAttribute('data-value')||'yes';"
    "var on=parts(key).indexOf(value)>=0;"
    "chip.setAttribute('aria-pressed',on?'true':'false');"
    "if(!on)return;"
    "if(key==='price'){prices.push(value);return;}"
    "var input=form.querySelector('[data-hero-field=\"'+key+'\"]');"
    "if(!input)return;input.disabled=false;input.value=value;"
    "});"
    "if(prices.length){var price=form.querySelector('[data-hero-field=\"price\"]');"
    "if(price){price.disabled=false;price.value=prices.join(',');}}"
    "var panel=form.querySelector('[data-hero-panel]');"
    "var toggle=form.querySelector('[data-hero-more]');"
    "if(panel&&toggle&&panel.querySelector('[aria-pressed=\"true\"]')){"
    "panel.hidden=false;toggle.setAttribute('aria-expanded','true');}"
    "}();</script>"
)


def chip_directory_form(areas: list[dict], cuisines: list[str], restaurants: list[dict]) -> str:
    """Restaurant directory filters, using the homepage chip control."""
    area_options = ['<option value="">All areas</option>']
    for area in areas:
        area_options.append(f'<option value="{e(area["slug"])}">{e(area["fullName"])}</option>')
    quick = (
        ("bar", "Bar Scene", "bar"),
        ("waterfront", "Waterfront", "waterfront"),
        ("outdoor", "Outdoor dining", "outdoor"),
        ("music", "Live music", "music"),
        ("happyhour", "Happy hour", "happy"),
        ("kids", "Kid friendly", "kids"),
    )
    quick_html = []
    for param, label, kind in quick:
        count = category_count(restaurants, kind)
        hide = param in {"bar", "waterfront"} and count == 0
        quick_html.append(hero_chip(label, param, "yes", hidden=hide, flag=param in {"bar", "waterfront"}))
    meals = []
    for meal in HOME_MEAL_ORDER:
        count = category_count(restaurants, "meal", meal)
        if meal not in MEAL_ORDER and count == 0:
            continue
        meals.append(hero_chip(meal, "meal", meal, group="meal", count=count or None))
    cuisine_counts: dict[str, int] = {}
    for restaurant in restaurants:
        for cuisine in restaurant["cuisines"]:
            cuisine_counts[cuisine] = cuisine_counts.get(cuisine, 0) + 1
    for cuisine in cuisines:
        cuisine_counts.setdefault(cuisine, 0)
    cuisine_chips = [
        hero_chip(cuisine, "cuisine", cuisine, group="cuisine")
        for cuisine in sorted(cuisine_counts, key=lambda name: (-cuisine_counts[name], name.lower()))
    ]
    used_prices = {restaurant["price"] for restaurant in restaurants if restaurant["price"] in HOME_PRICE_ORDER}
    prices = [
        hero_chip(price, "price", price, group="price")
        for price in HOME_PRICE_ORDER
        if price in used_prices
    ]
    good_for = [
        hero_chip("Takes reservations", "reservations", "yes"),
        hero_chip("Good for groups 12+", "groups", "yes"),
        hero_chip("Happy hour food", "happyfood", "yes"),
        hero_chip("Happy hour drinks", "happydrinks", "yes"),
        hero_chip("Lauren's Favorites", "laurens", "yes"),
    ]
    fields = "".join(
        f'<input type="hidden" name="{e(name)}" data-hero-field="{e(name)}" value="" disabled>'
        for name in DIRECTORY_CHIP_FIELDS
    )
    groups = [
        hero_group("Meal", meals),
        hero_group("Cuisine", cuisine_chips),
        hero_group("Price", prices) if prices else "",
        hero_group("Good for", good_for),
    ]
    return (
        '<form id="filters" class="filters filters-chips" action="/restaurants/" method="get">'
        '<div class="directory-search">'
        '<label class="field"><span>Search</span><input id="q" name="q" type="search" placeholder="Oysters, coffee, pizza"></label>'
        f'<label class="field"><span>Area</span><select id="area" name="area">{"".join(area_options)}</select></label>'
        "</div>"
        '<p class="hero-looking" id="directory-looking">What are you looking for?</p>'
        f'<div class="hero-chips" role="group" aria-labelledby="directory-looking">{"".join(quick_html)}</div>'
        '<div class="hero-search-tools">'
        '<button type="button" class="hero-more" data-hero-more aria-expanded="false" aria-controls="directory-more-panel">'
        f"More filters {HERO_CHEVRON}</button>"
        '<button type="button" class="hero-clear" data-hero-clear>Clear all</button></div>'
        '<div id="directory-more-panel" class="hero-more-panel" data-hero-panel hidden>'
        f'{"".join(groups)}'
        "</div>"
        f"{fields}</form>"
        f"{DIRECTORY_CHIP_BOOT}"
        f'<script type="application/json" id="area-names">{area_names(areas)}</script>'
    )


def hero_search(areas: list[dict], restaurants: list[dict]) -> str:
    """The one homepage search. Chips set the same query params as the directory."""
    area_options = ['<option value="">All areas</option>']
    for area in areas:
        area_options.append(f'<option value="{e(area["slug"])}">{e(area["fullName"])}</option>')
    quick = [
        ("bar", "Bar Scene", "bar"),
        ("waterfront", "Waterfront", "waterfront"),
        ("outdoor", "Outdoor Dining", "outdoor"),
        ("music", "Live Music", "music"),
        ("happyhour", "Happy Hour", "happy"),
        ("kids", "Kid Friendly", "kids"),
    ]
    quick_html = []
    for param, label, kind in quick:
        count = category_count(restaurants, kind)
        hide = param in {"bar", "waterfront"} and count == 0
        quick_html.append(hero_chip(label, param, "yes", hidden=hide, flag=param in {"bar", "waterfront"}))
    meals = []
    for meal in HOME_MEAL_ORDER:
        count = category_count(restaurants, "meal", meal)
        if count:
            meals.append(hero_chip(meal, "meal", meal, group="meal", count=count))
    cuisine_counts: dict[str, int] = {}
    for restaurant in restaurants:
        for cuisine in restaurant["cuisines"]:
            cuisine_counts[cuisine] = cuisine_counts.get(cuisine, 0) + 1
    cuisines = []
    for cuisine in sorted(cuisine_counts, key=lambda name: (-cuisine_counts[name], name.lower())):
        cuisines.append(hero_chip(cuisine, "cuisine", cuisine, group="cuisine"))
    prices = []
    used_prices = {restaurant["price"] for restaurant in restaurants if restaurant["price"] in HOME_PRICE_ORDER}
    for price in HOME_PRICE_ORDER:
        if price in used_prices:
            prices.append(hero_chip(price, "price", price, group="price"))
    good_for = [
        hero_chip("Reservations", "reservations", "yes"),
        hero_chip("Groups", "groups", "yes"),
        hero_chip("Happy hour food", "happyfood", "yes"),
    ]
    fields = "".join(
        f'<input type="hidden" name="{e(name)}" data-hero-field="{e(name)}" value="" disabled>'
        for name in HERO_FIELDS
    )
    return (
        '<form class="search-form" action="/restaurants/" method="get" data-hero-search>'
        '<div class="hero-search-row">'
        '<label class="field"><span class="sr-only">Search restaurants</span>'
        '<input name="q" type="search" placeholder="Oysters, coffee, the harbor…" autocomplete="off"></label>'
        '<button type="submit">Search</button></div>'
        '<label class="hero-town"><span class="sr-only">Area</span>'
        f'<select name="area">{"".join(area_options)}</select></label>'
        '<p class="hero-looking" id="hero-looking">What are you looking for?</p>'
        f'<div class="hero-chips" role="group" aria-labelledby="hero-looking">{"".join(quick_html)}</div>'
        '<div class="hero-search-tools">'
        '<button type="button" class="hero-more" data-hero-more aria-expanded="false" aria-controls="hero-more-panel">'
        f'More filters {HERO_CHEVRON}</button>'
        '<button type="button" class="hero-clear" data-hero-clear>Clear all</button></div>'
        '<div id="hero-more-panel" class="hero-more-panel" data-hero-panel hidden>'
        f"{hero_group('Meal', meals)}"
        f"{hero_group('Cuisine', cuisines)}"
        f"{hero_group('Price', prices)}"
        f"{hero_group('Good for', good_for)}"
        '<button type="submit" class="hero-show" data-hero-show>Show restaurants</button>'
        "</div>"
        '<p class="hero-empty" data-hero-empty hidden>No restaurants match.</p>'
        '<p class="sr-only" data-hero-status aria-live="polite"></p>'
        f"{fields}</form>"
    )


def home_categories(restaurants: list[dict]) -> str:
    items = []
    for name, href, image, kind, value in HOME_CATEGORIES:
        path = ROOT / image.lstrip("/")
        if not path.is_file():
            raise SystemExit(f"homepage category photo missing: {image}")
        slug = image.split("/images/restaurants/", 1)[1].rsplit("/", 1)[0]
        source = next((restaurant for restaurant in restaurants if restaurant["slug"] == slug), None)
        if not source:
            raise SystemExit(f"homepage category photo is not a listing: {image}")
        count = category_count(restaurants, kind, value)
        if count <= 0:
            raise SystemExit(f"homepage category has no restaurants: {name}")
        items.append(
            f'<a href="{e(href)}">'
            f'<img src="{e(image)}" alt="{e(photo_alt(source))}" loading="lazy"{img_size(image)}>'
            f'<span class="meal-copy"><span class="meal-name">{e(name)}</span>'
            f'<span class="meal-count">{count}</span></span></a>'
        )
    return f'<nav class="meal-index" aria-label="Browse by category">{"".join(items)}</nav>'


def build_home(restaurants: list[dict], areas: list[dict], hero: str | None) -> None:
    towns = []
    for area in areas:
        if area["image"]:
            photo = f'<img src="{e(area["image"])}" alt="{e(area["fullName"] + " in Destin")}" loading="lazy"{img_size(area["image"])}>'
        else:
            photo = placeholder("gulf", area["name"], area["name"])
        word = restaurant_count_word(area["count"], label=True)
        towns.append(
            f'<a class="town" href="/areas/{e(area["slug"])}/">'
            f'<span class="town-frame">{photo}</span>'
            f'<span class="town-copy"><strong>{e(area["name"])}</strong><small>{area["count"]} {word}</small></span>'
            "</a>"
        )
    featured = select_featured(restaurants)
    slots = "".join(
        cover_slot(feature, hidden=index != 0, eager=index == 0)
        for index, feature in enumerate(featured)
    )
    cover = ""
    if slots:
        controls = featured_controls() if len(featured) > 1 else ""
        cover = (
            '<section class="section cover-section" id="from-the-guide" aria-label="Featured">'
            '<div class="wrap cover-stage">'
            f"{controls}{slots}</div>{FEATURED_ROTATION}</section>"
        )
    hero_html, hero_alt = hero_markup(hero)
    body = (
        '<section class="hero">'
        f"{hero_html}"
        '<div class="hero-veil" aria-hidden="true"></div>'
        '<div class="hero-copy"><div class="wrap">'
        '<p class="issue-line">A restaurant guide for the Emerald Coast.</p>'
        '<p class="eyebrow">Destin · Miramar Beach</p>'
        "<h1>Where to eat<br> in Destin.</h1>"
        '<p class="lede">Find breakfast, lunch, and dinner in Destin and Miramar Beach.</p>'
        f"{hero_search(areas, restaurants)}"
        "</div></div></section>"
        f"{home_categories(restaurants)}"
        f"{cover}"
        '<section class="section band"><div class="wrap">'
        '<div class="section-head"><div><p class="kicker">Neighborhoods</p><h2>The areas</h2></div>'
        "<p>Each area has its own page of restaurants in Destin and Miramar Beach.</p></div>"
        f'<div class="town-grid">{"".join(towns)}</div>'
        '<p class="section-links"><a class="text-link" href="/areas/">Restaurant areas</a><a class="text-link" href="/map/">The map</a></p>'
        "</div></section>"
        '<section class="section"><div class="wrap essay-grid">'
        '<div><p class="kicker">The coast</p><h2>A guide for Destin and Miramar Beach.</h2></div>'
        f'<div><div class="prose"><p>{e(ABOUT)}</p>'
        "<p>Search for a restaurant by name, or browse food in "
        '<a href="/areas/miramar-beach/">Miramar Beach</a>, '
        '<a href="/areas/sandestin/">Sandestin</a>, '
        '<a href="/areas/destin-harbor/">Destin Harbor</a>, and the rest of Destin.</p>'
        '<p><a class="button" href="/restaurants/">Browse the directory</a></p></div>'
        '<p class="kicker">Guides</p>'
        '<p class="lede">Popular guides for a trip to Destin and Miramar Beach. Seafood, breakfast, and the rest of the list are on the guides page.</p>'
        '<p class="section-links"><a class="text-link" href="/guides/best-seafood-destin/">Best seafood in Destin</a>'
        '<a class="text-link" href="/guides/breakfast-destin/">Breakfast in Destin</a>'
        '<a class="text-link" href="/guides/">All guides</a></p></div>'
        "</div></section>"
    )
    description = (
        "Find restaurants and food in Destin and Miramar Beach, Florida, by meal, area, or cuisine, "
        "with a directory and a map of the coast."
    )
    extra = json_ld(
        graph(
            organization_node(),
            website_node(description),
            {
                "@type": "ItemList",
                "name": "Restaurant areas in Destin",
                "numberOfItems": len(areas),
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": index,
                        "name": area["fullName"],
                        "url": f"{ORIGIN}/areas/{area['slug']}/",
                    }
                    for index, area in enumerate(areas, start=1)
                ],
            },
        )
    )
    write(
        ROOT / "index.html",
        layout(
            "Eating in Destin | Restaurants and food in Destin, FL",
            description,
            "/",
            "home",
            body,
            extra,
            image=hero,
            image_alt=hero_alt,
        ),
    )


def directory_video_tour() -> str:
    """Portrait clip for the restaurants index. Poster until play, then stop returns to the poster."""
    return (
        '<figure class="video-tour" aria-label="Video tour">'
        '<div class="video-tour-frame">'
        '<video id="video-tour" controls playsinline preload="none" '
        'poster="/images/eating-in-destin-tour-poster.jpg" width="540" height="960">'
        '<source src="/videos/eating-in-destin-tour.mp4" type="video/mp4">'
        "</video>"
        '<img class="video-tour-poster" src="/images/eating-in-destin-tour-poster.jpg" alt="Video tour" width="540" height="960">'
        '<button type="button" class="video-tour-control" hidden>'
        '<svg class="video-tour-icon video-tour-icon-play" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
        '<path fill="currentColor" d="M9 6.5v11l9-5.5-9-5.5z"/>'
        "</svg>"
        '<svg class="video-tour-icon video-tour-icon-stop" viewBox="0 0 24 24" aria-hidden="true" focusable="false" hidden>'
        '<path fill="currentColor" d="M7 7h10v10H7z"/>'
        "</svg>"
        '<span class="sr-only">Play video tour</span>'
        "</button></div>"
        "<script>\n"
        "!function(){\n"
        '  var root=document.querySelector(".video-tour");\n'
        "  if(!root)return;\n"
        '  var video=root.querySelector("video");\n'
        '  var button=root.querySelector(".video-tour-control");\n'
        '  var label=button&&button.querySelector(".sr-only");\n'
        '  var playIcon=root.querySelector(".video-tour-icon-play");\n'
        '  var stopIcon=root.querySelector(".video-tour-icon-stop");\n'
        "  if(!video||!button||!label||!playIcon||!stopIcon)return;\n"
        "  var token=0;\n"
        "  function setPlaying(on){\n"
        '    button.setAttribute("aria-pressed",on?"true":"false");\n'
        '    label.textContent=on?"Stop video tour":"Play video tour";\n'
        "    playIcon.hidden=on;\n"
        "    stopIcon.hidden=!on;\n"
        "  }\n"
        "  function showPoster(){\n"
        "    video.pause();\n"
        "    try{video.currentTime=0;}catch(err){}\n"
        '    root.classList.remove("is-playing");\n'
        "    setPlaying(false);\n"
        "  }\n"
        "  function start(){\n"
        "    var mine=++token;\n"
        "    video.muted=false;\n"
        "    setPlaying(true);\n"
        "    var pending=video.play();\n"
        "    if(pending&&pending.then){\n"
        "      pending.then(function(){if(mine!==token)showPoster();}).catch(function(){if(mine===token)showPoster();});\n"
        "    }\n"
        "  }\n"
        '  button.addEventListener("click",function(){\n'
        "    if(video.paused||video.ended)start();\n"
        "    else{token+=1;showPoster();}\n"
        "  });\n"
        '  video.addEventListener("playing",function(){\n'
        '    if(!video.paused&&!video.ended)root.classList.add("is-playing");\n'
        "  });\n"
        '  video.addEventListener("ended",function(){token+=1;showPoster();});\n'
        '  video.removeAttribute("controls");\n'
        '  root.classList.add("is-ready");\n'
        "  button.hidden=false;\n"
        "  setPlaying(false);\n"
        "}();\n"
        "</script></figure>"
    )


def build_directory(restaurants: list[dict], areas: list[dict], cuisines: list[str]) -> None:
    pending = (
        "<script>!function(){var p=new URLSearchParams(location.search);"
        "['meal','area','cuisine','q','outdoor','kids','music','laurens','reservations','groups','happyfood','happydrinks','price','waterfront','bar','happyhour'].some(function(k){return p.get(k)})"
        "&&document.documentElement.classList.add('js-filter')}();</script>\n"
    )
    cards = "".join(card(restaurant) for restaurant in restaurants)
    body = (
        '<div class="wrap page-intro">'
        '<div class="directory-intro">'
        f"{directory_video_tour()}"
        f'{crumb_nav([("Home", "/"), ("Restaurants", "/restaurants/")])}'
        '<p class="kicker">Directory</p>'
        '<h1 id="listing-title">Restaurants in Destin</h1>'
        '<p class="lede">Food in Destin and Miramar Beach, Florida. Filter by area, meal, or a few words.</p>'
        "</div>"
        f'{view_switch("listing")}'
        f"{filter_form(areas, cuisines, restaurants, chips=True)}"
        f'<p id="result-count" class="count" aria-live="polite">{len(restaurants)} restaurants</p>'
        f'<p id="empty" class="empty" hidden>No restaurants match. <a href="/restaurants/">Clear the filters</a>.</p>'
        f'<div id="cards" class="card-grid">{cards}</div>'
        f"{browse_by_area(areas)}</div>"
    )
    extra = pending + json_ld(
        graph(
            {
                "@type": "CollectionPage",
                "@id": ORIGIN + "/restaurants/#page",
                "name": "Restaurants in Destin",
                "url": ORIGIN + "/restaurants/",
                "isPartOf": {"@id": ORIGIN + "/#website"},
                "description": (
                    f"Restaurants in Destin and Miramar Beach, Florida. "
                    f"Search all {len(restaurants)} listings for food by area, meal, and cuisine, with hours and addresses."
                ),
            },
            {
                "@type": "ItemList",
                "name": "Restaurants in Destin",
                "numberOfItems": len(restaurants),
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": index,
                        "name": restaurant["name"],
                        "url": f"{ORIGIN}/restaurants/{restaurant['slug']}/",
                    }
                    for index, restaurant in enumerate(restaurants, start=1)
                ],
            },
            breadcrumbs([("Home", "/"), ("Restaurants", "/restaurants/")]),
        )
    )
    write(
        ROOT / "restaurants" / "index.html",
        layout(
            "Restaurants in Destin, FL | Eating in Destin",
            (
                f"Restaurants in Destin and Miramar Beach, Florida. "
                f"Search all {len(restaurants)} listings for food by area, meal, and cuisine, with hours and addresses."
            ),
            "/restaurants/",
            "restaurants",
            body,
            extra,
        ),
    )


def fact(label: str, value: str) -> str:
    if not value:
        return ""
    return f"<div><dt>{e(label)}</dt><dd>{value}</dd></div>"


def build_detail(restaurant: dict, restaurants: list[dict]) -> None:
    """Single restaurant profile template. Every listing page is rendered here."""
    chips = []
    for meal in restaurant["meals"]:
        chips.append(f'<li><a href="/restaurants/?meal={e(meal)}">{e(meal)}</a></li>')
    for cuisine in restaurant["cuisines"]:
        chips.append(f'<li><a href="/restaurants/?cuisine={e(cuisine)}">{e(cuisine)}</a></li>')
    if restaurant["price"]:
        chips.append(f'<li>{e(restaurant["price"])}</li>')
    for label, flag in (
        ("Outdoor dining", restaurant["outdoor"]),
        ("Waterfront", restaurant["waterfront"]),
        ("Bar Scene", restaurant["bar"]),
        ("Kid friendly", restaurant["kids"]),
        ("Live music*", restaurant["music"]),
        ("Lauren's Favorites", restaurant["laurensFavorite"]),
        ("Happy hour drinks", restaurant["happyDrinks"]),
        ("Happy hour food", restaurant["happyFood"]),
        ("Takes reservations", restaurant["reservations"]),
        ("Good for groups 12+", restaurant["groups"]),
    ):
        if flag:
            chips.append(f"<li>{e(label)}</li>")
    phone = f'<a href="{e(restaurant["tel"])}">{e(restaurant["phone"])}</a>' if restaurant["tel"] else ""
    website = restaurant_website_anchor(restaurant["website"]) if restaurant["website"] else ""
    directions = ""
    if restaurant["lat"] is not None and restaurant["lng"] is not None:
        directions = (
            f'<a href="https://www.openstreetmap.org/?mlat={restaurant["lat"]}&amp;mlon={restaurant["lng"]}'
            f'#map=17/{restaurant["lat"]}/{restaurant["lng"]}">View map</a>'
        )
    socials = []
    if restaurant["instagram"]:
        socials.append(f'<a href="{e(restaurant["instagram"])}" rel="noopener noreferrer">Instagram</a>')
    if restaurant["facebook"]:
        socials.append(f'<a href="{e(restaurant["facebook"])}" rel="noopener noreferrer">Facebook</a>')
    facts = "".join(
        [
            fact("Hours", e(restaurant["hours"]) if restaurant["hours"] else "Hours not listed"),
            fact("Phone", phone),
            fact("Website", website),
            fact("Address", e(restaurant["address"])),
            fact("Directions", directions),
            fact("Food", e(", ".join(restaurant["foods"]))),
            fact("Vibe", e(", ".join(restaurant["vibes"]))),
            fact("Category", e(restaurant["category"])),
            fact("Also", " · ".join(socials)),
        ]
    )
    logo = (
        f'<img class="logo" src="{e(restaurant["logo"])}" alt="{e(restaurant["name"])} logo"{img_size(restaurant["logo"])}>'
        if restaurant["logo"]
        else ""
    )
    nearby = [
        other
        for other in restaurants
        if other["areaSlug"] == restaurant["areaSlug"] and other["slug"] != restaurant["slug"]
    ][:4]
    nearby_html = "".join(
        (
            f'<a class="map-hit" href="/restaurants/{e(other["slug"])}/">'
            f'<strong>{e(other["name"])}</strong>'
            f'<span>{e(other["price"])}</span></a>'
        )
        for other in nearby
    )
    map_html = ""
    if restaurant["lat"] is not None and restaurant["lng"] is not None:
        map_html = (
            f'<div id="detail-map" data-lat="{restaurant["lat"]}" data-lng="{restaurant["lng"]}" '
            f'data-name="{e(restaurant["name"])}" data-slug="{e(restaurant["slug"])}" '
            f'data-area="{e(restaurant["area"])}" data-address="{e(restaurant["address"])}" '
            f'data-image="{e(restaurant["heroImage"] or "")}" role="region" aria-label="Map"></div>'
            '<link rel="stylesheet" href="/vendor/leaflet/leaflet.css">'
            '<script src="/vendor/leaflet/leaflet.js"></script>'
        )
    area_href = f'/restaurants/?area={restaurant["areaSlug"]}'
    area_page = f'/areas/{restaurant["areaSlug"]}/'
    area_line = restaurant["label"] or restaurant["area"]
    price_bit = f' · {e(restaurant["price"])}' if restaurant["price"] else ""
    category_bit = f' · {e(restaurant["category"])}' if restaurant["category"] else ""
    map_block = f'<div class="wrap profile-map">{map_html}</div>' if map_html else ""
    claim_link = (
        '<p class="listing-claim">'
        f'<a href="{e(list_update_href(restaurant["name"], restaurant["slug"]))}">Update this listing</a>'
        ' <span aria-hidden="true">/</span> '
        f'<a href="{LISTING_PAGE}">List your restaurant</a>'
        "</p>"
    )
    more = (
        f'<section class="wrap more"><h2>Also in {e(restaurant["area"])}</h2>'
        f'<div class="map-list">{nearby_html}</div>'
        f'<p><a class="text-link" href="{e(area_page)}">All restaurants in {e(restaurant["area"])}</a></p>'
        f"{claim_link}</section>"
    )
    profile_crumbs = [
        ("Home", "/"),
        ("Restaurants", "/restaurants/"),
        (restaurant["area"], area_page),
        (restaurant["name"], f"/restaurants/{restaurant['slug']}/"),
    ]
    body = (
        '<article class="profile">'
        f"{profile_gallery(restaurant)}"
        '<div class="wrap profile-head">'
        f"{crumb_nav(profile_crumbs)}"
        f'<p class="eyebrow"><a href="{e(area_href)}">{e(area_line)}</a>{price_bit}{category_bit}</p>'
        f"<h1>{e(seo_override(f'/restaurants/{restaurant["slug"]}/').get('h1') or restaurant['name'])}</h1>"
        f'<ul class="chips">{"".join(chips)}</ul>'
        + (
            '<p class="music-note">Live music is seasonal and subject to change — confirm with the restaurant.</p>'
            if restaurant["music"]
            else ""
        )
        + "</div>"
        + '<div class="wrap profile-grid">'
        f'<div class="prose profile-story">{listing_story(restaurant)}</div>'
        f"<aside>{logo}<dl class=\"facts\">{facts}</dl></aside>"
        "</div>"
        f"{map_block}{more}"
        "</article>"
    )
    description = listing_description(restaurant)
    path = f'/restaurants/{restaurant["slug"]}/'
    override = seo_override(path)
    page_description = override.get("description") or description
    title = override.get("title") or restaurant_title(restaurant)
    extra = json_ld(graph(restaurant_schema(restaurant, description), breadcrumbs(profile_crumbs)))
    write(
        ROOT / "restaurants" / restaurant["slug"] / "index.html",
        layout(
            title,
            page_description,
            path,
            "restaurants",
            body,
            extra,
            image=restaurant["heroImage"],
            image_alt=photo_alt(restaurant) if restaurant["heroImage"] else SHARE_ALT,
            og_type="restaurant.restaurant",
        ),
    )


def build_map(areas: list[dict], cuisines: list[str], restaurants: list[dict]) -> None:
    body = (
        '<div class="wrap page-intro">'
        f'{crumb_nav([("Home", "/"), ("Map", "/map/")])}'
        '<p class="kicker">The map</p>'
        '<h1 id="listing-title">Around Destin</h1>'
        "<p class=\"lede\">Explore restaurants and food on the map of Destin and Miramar Beach. Tap a pin to see the restaurant name, street address, and full profile.</p>"
        + view_switch("map")
        + filter_form(areas, cuisines, restaurants).replace('action="/restaurants/"', 'action="/map/"').replace('href="/restaurants/"', 'href="/map/"')
        + '<p id="result-count" class="count">Loading the map…</p>'
        '<p id="map-note" class="empty" hidden></p>'
        '<div class="map-layout"><div id="map" role="region" aria-label="Restaurant map"></div>'
        '<div id="map-list" class="map-list"></div></div></div>'
    )
    extra = (
        '<link rel="stylesheet" href="/vendor/leaflet/leaflet.css">\n'
        '<script src="/vendor/leaflet/leaflet.js"></script>\n'
        + json_ld(
            graph(
                {
                    "@type": "WebPage",
                    "@id": ORIGIN + "/map/#page",
                    "name": "Restaurant map of Destin",
                    "url": ORIGIN + "/map/",
                    "isPartOf": {"@id": ORIGIN + "/#website"},
                    "description": "Map of restaurants and food in Destin and Miramar Beach, Florida.",
                },
                breadcrumbs([("Home", "/"), ("Map", "/map/")]),
            )
        )
    )
    write(
        ROOT / "map" / "index.html",
        layout(
            "Restaurant map of Destin | Eating in Destin",
            "Map of restaurants and food in Destin and Miramar Beach, Florida, using each listing’s address on OpenStreetMap.",
            "/map/",
            "map",
            body,
            extra,
        ),
    )


def build_areas(areas: list[dict], restaurants: list[dict]) -> None:
    cards = []
    for area in areas:
        photo = (
            f'<img src="{e(area["image"])}" alt="{e(area["fullName"] + " in Destin")}" loading="lazy"{img_size(area["image"])}>'
            if area["image"]
            else placeholder("gulf", area["name"], area["name"])
        )
        word = restaurant_count_word(area["count"], label=True)
        cards.append(
            f'<a class="town" href="/areas/{e(area["slug"])}/"><span class="town-frame">{photo}</span>'
            f'<span class="town-copy"><strong>{e(area["fullName"])}</strong><small>{area["count"]} {word}</small></span></a>'
        )
    body = (
        '<div class="wrap page-intro">'
        f'{crumb_nav([("Home", "/"), ("Areas", "/areas/")])}'
        '<p class="kicker">Neighborhoods</p><h1>Restaurant areas in Destin</h1>'
        "<p class=\"lede\">Find restaurants in Destin, Florida, by area. "
        "Explore the neighborhoods in the guide, including Miramar Beach, Sandestin, Destin Harbor, and Crystal Beach.</p>"
        f'<div class="town-grid">{"".join(cards)}</div></div>'
    )
    areas_description = (
        "Restaurant areas in Destin and Miramar Beach, Florida, including Miramar Beach, Sandestin, "
        "Destin Harbor, Destin Commons, and Crystal Beach."
    )
    write(
        ROOT / "areas" / "index.html",
        layout(
            "Restaurant areas in Destin, FL | Eating in Destin",
            areas_description,
            "/areas/",
            "areas",
            body,
            json_ld(
                graph(
                    {
                        "@type": "CollectionPage",
                        "name": "Restaurant areas in Destin",
                        "url": ORIGIN + "/areas/",
                        "description": areas_description,
                        "isPartOf": {"@id": ORIGIN + "/#website"},
                    },
                    {
                        "@type": "ItemList",
                        "name": "Restaurant areas in Destin",
                        "numberOfItems": len(areas),
                        "itemListElement": [
                            {
                                "@type": "ListItem",
                                "position": index,
                                "name": area["fullName"],
                                "url": f"{ORIGIN}/areas/{area['slug']}/",
                            }
                            for index, area in enumerate(areas, start=1)
                        ],
                    },
                    breadcrumbs([("Home", "/"), ("Areas", "/areas/")]),
                )
            ),
        ),
    )
    for area in areas:
        group = [restaurant for restaurant in restaurants if restaurant["areaSlug"] == area["slug"]]
        photo = ""
        if area["image"]:
            photo = f'<img src="{e(area["image"])}" alt="{e(area["fullName"])}" loading="eager"{img_size(area["image"])}>'
        name = area["fullName"]
        if "Destin" in name:
            food_line = f"Find restaurants and food in {name}, Florida."
        else:
            food_line = f"Find restaurants and food in {name}, on the Destin coast in Florida."
        lede = f"{sentence(area['description'])} {food_line}"
        area_crumbs = [
            ("Home", "/"),
            ("Areas", "/areas/"),
            (name, f"/areas/{area['slug']}/"),
        ]
        body = (
            '<article class="profile">'
            f'<div class="profile-hero">{photo or placeholder("gulf", area["name"], area["name"])}</div>'
            '<div class="wrap page-intro">'
            f"{crumb_nav(area_crumbs)}"
            f"<h1>Restaurants in {e(name)}</h1>"
            f'<p class="lede">{e(lede)}</p>'
            f'<p class="action-row"><a class="button" href="/restaurants/?area={e(area["slug"])}">Show {area["count"]} {restaurant_count_word(area["count"], label=True)}</a> '
            f'<a class="button secondary" href="/map/?area={e(area["slug"])}">Map this area</a></p>'
            f'<div class="card-grid">{"".join(card(restaurant, "h2") for restaurant in group)}</div>'
            f'{area_link_nav(areas, current=area["slug"], label="More areas")}'
            "</div></article>"
        )
        description = area_description(area)
        path = f'/areas/{area["slug"]}/'
        override = seo_override(path)
        page_description = override.get("description") or description
        title = override.get("title") or f"Restaurants in {name}, FL | Eating in Destin"
        write(
            ROOT / "areas" / area["slug"] / "index.html",
            layout(
                title,
                page_description,
                path,
                "areas",
                body,
                json_ld(
                    graph(
                        {
                            "@type": "CollectionPage",
                            "name": f"Restaurants in {name}",
                            "url": f'{ORIGIN}/areas/{area["slug"]}/',
                            "description": page_description,
                            "isPartOf": {"@id": ORIGIN + "/#website"},
                        },
                        {
                            "@type": "ItemList",
                            "name": f'Restaurants in {area["fullName"]}',
                            "numberOfItems": len(group),
                            "itemListElement": [
                                {
                                    "@type": "ListItem",
                                    "position": index,
                                    "name": restaurant["name"],
                                    "url": f"{ORIGIN}/restaurants/{restaurant['slug']}/",
                                }
                                for index, restaurant in enumerate(group, start=1)
                            ],
                        },
                        breadcrumbs(area_crumbs),
                    )
                ),
                image=area["image"],
                image_alt=f'{area["fullName"]} in Destin' if area["image"] else SHARE_ALT,
            ),
        )


def print_cover(cover: dict) -> str:
    return (
        "<figure>"
        f'<picture><source srcset="{e(cover["webp"])}" type="image/webp">'
        f'<img src="{e(cover["jpg"])}" width="{cover["width"]}" height="{cover["height"]}" '
        f'alt="{e(cover["alt"])}" loading="lazy" decoding="async">'
        "</picture></figure>"
    )


def window_decal_aside() -> str:
    return (
        '<aside class="window-decal" aria-labelledby="window-decal-heading">'
        "<picture>"
        f'<source srcset="{e(DECAL_WEBP)}" type="image/webp">'
        f'<img src="{e(DECAL_IMAGE)}" width="720" height="720" alt="{e(DECAL_ALT)}" decoding="async">'
        "</picture>"
        '<p class="kicker">For restaurants</p>'
        '<h2 id="window-decal-heading">Get a Free Window Decal</h2>'
        "<p>Own or manage a restaurant in the Destin area? "
        "We\u2019ll send you a free \u201cProudly Listed on Eating in Destin\u201d window decal "
        "to display at your restaurant.</p>"
        "<p>Just "
        f'<a class="text-link" href="{e(decal_contact_href())}">contact us</a> '
        "and we will personally drop one off!</p>"
        "<p>To add a restaurant or update a full listing, "
        f'<a class="text-link" href="{LISTING_PAGE}">list your restaurant</a>.</p>'
        "</aside>"
    )


def build_about() -> None:
    covers = "".join(print_cover(cover) for cover in PRINT_COVERS)
    body = (
        '<div class="wrap page-intro about-intro">'
        '<div class="prose about-copy">'
        f'{crumb_nav([("Home", "/"), ("About", "/about/")])}'
        '<p class="kicker">About</p>'
        "<h1>The Destin restaurant guide</h1>"
        f"<p>{e(ABOUT_LEAD)}</p>"
        f"<p>{e(ABOUT_TOWNS)}</p>"
        f'{"".join(f"<p>{e(paragraph)}</p>" for paragraph in ABOUT_STORY)}'
        '<p><a class="button" href="/restaurants/">See the restaurants</a></p>'
        "</div>"
        f"{window_decal_aside()}"
        '<div class="prose">'
        '<section class="print-guides" aria-labelledby="print-guides-heading">'
        '<h2 id="print-guides-heading">Coming in 2027</h2>'
        f"<p>{e(PRINT_GUIDES)}</p>"
        '<p>For information or to reserve your space, please '
        '<a class="text-link" href="/contact/">contact us</a>.</p>'
        f'<div class="print-covers">{covers}</div>'
        "</section></div></div>"
    )
    write(
        ROOT / "about" / "index.html",
        layout(
            "About the Eating in Destin restaurant guide",
            "Find breakfast, lunch, and dinner in Destin and Miramar Beach, Florida, including Destin Harbor, Crystal Beach, and Sandestin.",
            "/about/",
            "about",
            body,
            json_ld(
                graph(
                    {
                        "@type": "AboutPage",
                        "name": "About Eating in Destin",
                        "url": ORIGIN + "/about/",
                        "isPartOf": {"@id": ORIGIN + "/#website"},
                        "description": ABOUT,
                    },
                    breadcrumbs([("Home", "/"), ("About", "/about/")]),
                )
            ),
            include_js=False,
        ),
    )


def build_account_pages() -> None:
    """Sign-in and My places. noindex. GA4 still comes from layout()."""
    signin_title = "Sign in | Eating in Destin"
    signin_description = (
        "Sign in with an email link. One account works on Eating in Destin and Eating on 30A, for restaurants in Destin and Miramar Beach."
    )
    places_title = "My places | Eating in Destin"
    places_description = (
        "Favorites and places to try on Eating in Destin and Eating on 30A. Each save is labeled Destin or 30A so the guides stay separate."
    )
    signin = (
        '<div class="wrap page-intro account-page" data-account-page="signin">'
        f'{crumb_nav([("Home", "/"), ("Sign in", "/account/")])}'
        '<p class="kicker">One account</p>'
        '<h1 class="form-title">Sign in</h1>'
        '<p class="lede">The same account works on Eating on 30A and Eating in Destin.</p>'
        '<form class="account-form" action="/api/account/request" method="post" data-magic>'
        '<label><span>Email <abbr title="required">*</abbr></span>'
        '<input name="email" type="email" required maxlength="200" autocomplete="email" inputmode="email" placeholder="you@example.com"></label>'
        '<label class="account-optin">'
        '<input name="coupons30a" type="checkbox" value="yes">'
        "<span>Email me coupons and updates from Eating on 30A.</span>"
        "</label>"
        '<label class="account-optin">'
        '<input name="couponsDestin" type="checkbox" value="yes">'
        "<span>Email me coupons and updates from Eating in Destin.</span>"
        "</label>"
        '<p class="account-hint">Leave both unchecked if you only want the sign-in link.</p>'
        '<button type="submit">Email me a sign-in link</button>'
        '<p class="account-status" role="status" aria-live="polite"></p>'
        "</form>"
        '<div class="account-signed" data-signed hidden></div>'
        "</div>"
    )
    places = (
        '<div class="wrap page-intro account-page" data-account-page="places">'
        f'{crumb_nav([("Home", "/"), ("My places", "/my-places/")])}'
        '<p class="kicker">Your list</p>'
        '<h1 class="form-title">My places</h1>'
        "<p class=\"lede\">Favorites and places you want to try. Each card is labeled 30A or Destin, so the two guides stay separate.</p>"
        '<div class="account-tabs" role="tablist" aria-label="Saved places">'
        '<button type="button" role="tab" aria-selected="true" aria-controls="place-list" data-tab="favorite">Favorites</button>'
        '<button type="button" role="tab" aria-selected="false" aria-controls="place-list" data-tab="want">Want to try</button>'
        "</div>"
        '<div class="account-sites" role="group" aria-label="Which guide">'
        '<button type="button" data-site-filter="all" aria-pressed="true">All</button>'
        '<button type="button" data-site-filter="30a" aria-pressed="false">30A</button>'
        '<button type="button" data-site-filter="destin" aria-pressed="false">Destin</button>'
        "</div>"
        '<div id="place-list" class="place-list" data-places></div>'
        '<p class="account-status" data-places-status role="status" aria-live="polite"></p>'
        '<p class="place-privacy">Notes stay private on your account. Shown on My places for each saved restaurant (Favorites and Want to try).</p>'
        '<details class="places-coupons" data-places-coupons hidden>'
        "<summary>Coupons and updates</summary>"
        '<form class="account-form" action="/api/account/coupons" method="post" data-places-coupons-form>'
        '<p class="account-hint">This uses the email on your account.</p>'
        '<label class="account-optin">'
        '<input name="coupons30a" type="checkbox" value="yes">'
        "<span>Email me coupons and updates from Eating on 30A.</span>"
        "</label>"
        '<label class="account-optin">'
        '<input name="couponsDestin" type="checkbox" value="yes">'
        "<span>Email me coupons and updates from Eating in Destin.</span>"
        "</label>"
        '<button type="submit">Submit</button>'
        '<p class="account-status" data-coupons-status role="status" aria-live="polite"></p>'
        "</form>"
        "</details>"
        "</div>"
    )
    write(
        ROOT / "account" / "index.html",
        layout(
            signin_title,
            signin_description,
            "/account/",
            "account",
            signin,
            json_ld(
                graph(
                    {
                        "@type": "WebPage",
                        "name": "Sign in",
                        "description": signin_description,
                        "url": ORIGIN + "/account/",
                        "isPartOf": {"@id": ORIGIN + "/#website"},
                    },
                    breadcrumbs([("Home", "/"), ("Sign in", "/account/")]),
                )
            ),
            noindex=True,
            include_js=False,
        ),
    )
    write(
        ROOT / "my-places" / "index.html",
        layout(
            places_title,
            places_description,
            "/my-places/",
            "places",
            places,
            json_ld(
                graph(
                    {
                        "@type": "WebPage",
                        "name": "My places",
                        "description": places_description,
                        "url": ORIGIN + "/my-places/",
                        "isPartOf": {"@id": ORIGIN + "/#website"},
                    },
                    breadcrumbs([("Home", "/"), ("My places", "/my-places/")]),
                )
            ),
            noindex=True,
            include_js=False,
        ),
    )


def build_contact() -> None:
    body = (
        '<div class="wrap page-intro">'
        '<div class="prose">'
        f'{crumb_nav([("Home", "/"), ("Contact", "/contact/")])}'
        '<p class="kicker">Contact</p>'
        "<h1>Corrections and new listings</h1>"
        "<p>Restaurant hours, phone numbers, websites, and other details are listed on each restaurant page. "
        "If something needs to be updated, a restaurant has closed, or we’re missing a place you think should be included, let us know.</p>"
        "<p>Just include the restaurant name and what needs to be changed or added. "
        "We review every submission and can follow up using the email address you provide.</p>"
        "<p>For a new listing or a complete update, use the "
        f'<a class="text-link" href="{LISTING_PAGE}">restaurant listing form</a>. '
        "The form below is for a short note.</p></div>"
        '<form class="listing-form" action="/api/listing" method="post" data-listing>'
        '<div class="hp" aria-hidden="true"><label>Company <input name="company" type="text" tabindex="-1" autocomplete="off"></label></div>'
        "<label><span>Your name <abbr title=\"required\">*</abbr></span>"
        '<input name="name" type="text" required maxlength="120" autocomplete="name"></label>'
        "<label><span>Email <abbr title=\"required\">*</abbr></span>"
        '<input name="email" type="email" required maxlength="200" autocomplete="email" inputmode="email"></label>'
        "<label><span>Restaurant name</span>"
        '<input name="restaurant" type="text" maxlength="160" autocomplete="organization"></label>'
        "<fieldset><legend>Request type <abbr title=\"required\">*</abbr></legend>"
        '<label class="listing-choice"><input type="radio" name="type" value="update" required> <span>Update</span></label>'
        '<label class="listing-choice"><input type="radio" name="type" value="edit"> <span>Edit</span></label>'
        '<label class="listing-choice"><input type="radio" name="type" value="deletion"> <span>Deletion</span></label>'
        '<label class="listing-choice"><input type="radio" name="type" value="new"> <span>New listing</span></label>'
        '<label class="listing-choice"><input type="radio" name="type" value="other"> <span>Other</span></label>'
        "</fieldset>"
        "<label><span>Details <abbr title=\"required\">*</abbr></span>"
        '<textarea name="details" required maxlength="4000" rows="6"></textarea></label>'
        '<button type="submit">Submit</button>'
        '<p class="listing-status" role="status" aria-live="polite"></p>'
        "</form></div>"
    )
    write(
        ROOT / "contact" / "index.html",
        layout(
            "Contact Eating in Destin about a listing",
            "Request an update, edit, deletion, or new restaurant listing on the Eating in Destin guide for Destin and Miramar Beach.",
            "/contact/",
            "",
            body,
            json_ld(
                graph(
                    {
                        "@type": "ContactPage",
                        "name": "Contact Eating in Destin",
                        "url": ORIGIN + "/contact/",
                        "isPartOf": {"@id": ORIGIN + "/#website"},
                    },
                    breadcrumbs([("Home", "/"), ("Contact", "/contact/")]),
                )
            ),
            include_js=False,
            extra_scripts='<script src="/listing.js"></script>\n',
        ),
    )


def build_accessibility() -> None:
    body = (
        '<div class="wrap page-intro">'
        '<div class="prose">'
        f'{crumb_nav([("Home", "/"), ("Accessibility", "/accessibility/")])}'
        '<p class="kicker">Accessibility</p>'
        "<h1>Accessibility Statement</h1>"
        "<p>Eating in Destin is committed to making this website accessible to all visitors, "
        "including those who use assistive technologies. We aim to meet the Web Content "
        "Accessibility Guidelines (WCAG) 2.1 Level AA standard.</p>"
        "<h2>Our commitment</h2>"
        "<p>We work to ensure that the content and features on this site are perceivable, "
        "operable, understandable, and robust for everyone. This includes providing text "
        "alternatives for non-text content, sufficient color contrast, keyboard-accessible "
        "navigation, and clearly labeled interactive elements.</p>"
        "<h2>Known limitations</h2>"
        "<p>We are aware that some third-party components, such as the interactive restaurant "
        "map, may present accessibility challenges on certain devices or assistive technology "
        "combinations. We continue to improve these areas.</p>"
        "<h2>Feedback and assistance</h2>"
        "<p>If you encounter a barrier, need assistance accessing content, or would like to "
        "report an accessibility issue, please use our "
        '<a class="text-link" href="/contact/">contact form</a>. '
        "We review every message and will do our best to help.</p>"
        "<p>This statement was last updated December 24, 2026.</p>"
        "</div></div>"
    )
    write(
        ROOT / "accessibility" / "index.html",
        layout(
            "Accessibility | Eating in Destin",
            "Eating in Destin is committed to WCAG 2.1 Level AA accessibility. Contact us if you need assistance or want to report an issue.",
            "/accessibility/",
            "",
            body,
            json_ld(
                graph(
                    {
                        "@type": "WebPage",
                        "name": "Accessibility Statement",
                        "url": ORIGIN + "/accessibility/",
                        "isPartOf": {"@id": ORIGIN + "/#website"},
                        "description": "Eating in Destin accessibility statement and contact information.",
                    },
                    breadcrumbs([("Home", "/"), ("Accessibility", "/accessibility/")]),
                )
            ),
            include_js=False,
        ),
    )


def listing_star() -> str:
    return ' <abbr title="required">*</abbr>'


def listing_text(
    name: str,
    label: str,
    required: bool = False,
    input_type: str = "text",
    maxlength: int = 0,
    autocomplete: str = "",
    placeholder: str = "",
    extra: str = "",
) -> str:
    star = listing_star() if required else ""
    req = " required" if required else ""
    max_attr = f' maxlength="{maxlength}"' if maxlength else ""
    auto = f' autocomplete="{e(autocomplete)}"' if autocomplete else ""
    holder = f' placeholder="{e(placeholder)}"' if placeholder else ""
    return (
        f"<label><span>{label}{star}</span>"
        f'<input name="{e(name)}" type="{input_type}"{req}{max_attr}{auto}{holder}{extra}></label>'
    )


def listing_radios(name: str, legend: str, choices: list[tuple[str, str]], required: bool = False) -> str:
    star = listing_star() if required else ""
    bits = []
    for index, (value, label) in enumerate(choices):
        req = " required" if required and index == 0 else ""
        bits.append(
            '<label class="listing-choice">'
            f'<input type="radio" name="{e(name)}" value="{e(value)}"{req}> '
            f"<span>{e(label)}</span></label>"
        )
    return f"<fieldset><legend>{legend}{star}</legend>{''.join(bits)}</fieldset>"


def listing_checks(name: str, legend: str, choices: list[str], required: bool = False) -> str:
    star = listing_star() if required else ""
    bits = []
    for choice in choices:
        bits.append(
            '<label class="listing-choice">'
            f'<input type="checkbox" name="{e(name)}" value="{e(choice)}"> '
            f"<span>{e(choice)}</span></label>"
        )
    return f'<fieldset class="listing-checks"><legend>{legend}{star}</legend>{"".join(bits)}</fieldset>'


def listing_options_payload(areas: list[dict], cuisines: list[str], foods: list[str]) -> dict:
    return {
        "areas": [{"slug": area["slug"], "name": area["fullName"]} for area in areas],
        "roles": [{"value": value, "label": label} for value, label in LISTING_ROLES],
        "meals": list(LISTING_MEALS),
        "prices": list(LISTING_PRICES),
        "cuisines": list(cuisines),
        "foods": list(foods),
        "amenities": [
            {"name": name, "label": label, "note": note} for name, label, note in LISTING_AMENITIES
        ],
    }


def build_list_restaurant(areas: list[dict], cuisines: list[str], foods: list[str]) -> None:
    options = listing_options_payload(areas, cuisines, foods)
    write(DATA / "listing-options.json", json.dumps(options, indent=2) + "\n")
    area_options = ['<option value="">Choose an area</option>']
    for area in areas:
        area_options.append(f'<option value="{e(area["slug"])}">{e(area["fullName"])}</option>')
    amenities = []
    for name, label, note in LISTING_AMENITIES:
        legend = e(label) + ("*" if note else "")
        note_html = f'<p class="listing-note">{e(note)}</p>' if note else ""
        amenities.append(
            '<fieldset class="listing-yesno">'
            f"<legend>{legend}</legend>"
            f'<label class="listing-choice"><input type="radio" name="{e(name)}" value="yes"> <span>Yes</span></label>'
            f'<label class="listing-choice"><input type="radio" name="{e(name)}" value="no"> <span>No</span></label>'
            f"{note_html}</fieldset>"
        )
    body = (
        '<div class="wrap page-intro">\n'
        '<div class="prose">\n'
        f'{crumb_nav([("Home", "/"), (LISTING_HEADING, LISTING_PAGE)])}\n'
        '<p class="kicker">For restaurants</p>\n'
        f"<h1>{LISTING_HEADING}</h1>\n"
        "<p>Own or manage a restaurant in the Destin area? Use this form to add a new listing "
        "or to update one that is already on the site.</p>\n"
        "<p>We review every submission before it goes on the guide. For a short note, the "
        '<a class="text-link" href="/contact/">contact form</a> is enough.</p>\n'
        "</div>\n"
        f'<form class="listing-form listing-form-full" action="/api/list-restaurant" method="post" enctype="multipart/form-data" data-list-restaurant>\n'
        '<div class="hp" aria-hidden="true"><label>Company <input name="company" type="text" tabindex="-1" autocomplete="off"></label></div>\n'
        "<h2>About you</h2>\n"
        + listing_text("name", "Your name", required=True, maxlength=120, autocomplete="name")
        + "\n"
        + listing_radios("role", "Role", list(LISTING_ROLES))
        + "\n"
        + listing_text("email", "Email", required=True, input_type="email", maxlength=200, autocomplete="email", extra=' inputmode="email"')
        + "\n"
        + listing_text("yourPhone", "Phone", input_type="tel", maxlength=40, autocomplete="tel")
        + "\n"
        + listing_text("bestTime", "Best time to reach you", maxlength=120, placeholder="Weekday mornings")
        + "\n"
        "<h2>What is this for?</h2>\n"
        + listing_radios(
            "intent",
            "Request",
            [("new", "New listing"), ("update", "Update an existing listing")],
        )
        + "\n"
        '<div class="listing-existing" data-existing>\n'
        + listing_text("existing", "Current listing URL or restaurant name", maxlength=300, placeholder="Listing URL or exact restaurant name")
        + "\n</div>\n"
        "<h2>Basics</h2>\n"
        + listing_text("restaurant", "Restaurant name", maxlength=160, autocomplete="organization")
        + "\n"
        + '<label><span>Area / town</span>'
        + f'<select name="area">{"".join(area_options)}</select></label>\n'
        + listing_text("address", "Street address", maxlength=200, autocomplete="street-address")
        + "\n"
        + listing_text("phone", "Phone", input_type="tel", maxlength=40, autocomplete="tel")
        + "\n"
        + listing_text("website", "Website", input_type="url", maxlength=500, placeholder="https://")
        + "\n"
        + listing_radios("price", "Price range", [(price, price) for price in LISTING_PRICES])
        + "\n"
        + '<label><span>Short description / vibe</span>'
        + '<textarea name="description" maxlength="800" rows="4"></textarea></label>\n'
        "<h2>Hours</h2>\n"
        '<label><span>Hours</span>'
        '<textarea name="hours" maxlength="1000" rows="4" '
        'placeholder="11am to 10pm, or one line per day"></textarea></label>\n'
        '<p class="listing-note">Write the hours the way they should appear on the listing.</p>\n'
        + listing_text("seasonal", "Seasonal note", maxlength=300, placeholder="Optional")
        + "\n"
        "<h2>What they serve</h2>\n"
        + listing_checks("cuisines", "Cuisine types", cuisines)
        + "\n"
        + listing_checks("meals", "Meals", list(LISTING_MEALS))
        + "\n"
        + listing_checks("foods", "Food style", foods, required=False)
        + '\n<p class="listing-note">Food style is optional.</p>\n'
        "<h2>Amenities</h2>\n"
        '<p class="listing-note">Choose yes or no for each. Only yes is shown on the listing.</p>\n'
        + "".join(amenities)
        + "\n"
        "<h2>Social and media</h2>\n"
        '<div class="listing-social">\n'
        + listing_text("facebook", "Facebook URL", input_type="url", maxlength=500, placeholder="https://")
        + "\n"
        + listing_text("instagram", "Instagram", input_type="url", maxlength=500, placeholder="https://")
        + "\n"
        + listing_text("videoUrl", "Video URL", input_type="url", maxlength=500, placeholder="https://")
        + "\n</div>\n"
        '<div class="listing-uploads" data-uploads>\n'
        '<label class="listing-drop">'
        '<input name="photos" type="file" accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp" multiple>'
        "<span>Drop logos or pictures here</span>"
        "</label>\n"
        '<ul class="listing-file-names" data-file-names></ul>\n'
        "</div>\n"
        "<h2>Anything else</h2>\n"
        '<label><span>Notes</span><textarea name="notes" maxlength="2000" rows="5"></textarea></label>\n'
        '<label class="listing-choice listing-authorize">'
        '<input type="checkbox" name="authorized" value="yes"> '
        "<span>I am authorized to submit this information for the restaurant.</span></label>\n"
        '<button type="submit">Submit</button>\n'
        '<p class="listing-status" role="status" aria-live="polite"></p>\n'
        "</form></div>\n"
    )
    write(
        ROOT / "list-your-restaurant" / "index.html",
        layout(
            LISTING_TITLE,
            LISTING_DESCRIPTION,
            LISTING_PAGE,
            "",
            body,
            json_ld(
                graph(
                    {
                        "@type": "WebPage",
                        "name": LISTING_HEADING,
                        "url": ORIGIN + LISTING_PAGE,
                        "isPartOf": {"@id": ORIGIN + "/#website"},
                        "description": LISTING_DESCRIPTION,
                    },
                    breadcrumbs([("Home", "/"), (LISTING_HEADING, LISTING_PAGE)]),
                )
            ),
            include_js=False,
            extra_scripts='<script src="/list-restaurant.js"></script>\n',
        ),
    )


def build_404() -> None:
    body = (
        '<div class="wrap page-intro prose"><p class="kicker">Not found</p><h1>That page is not on the menu.</h1>'
        '<p>Try the restaurant directory or the map.</p>'
        '<p><a class="button" href="/restaurants/">Browse restaurants</a></p></div>'
    )
    write(
        ROOT / "404.html",
        layout(
            "Page not found | Eating in Destin",
            "That page is not on the Eating in Destin guide to restaurants in Destin and Miramar Beach, Florida. Try the directory.",
            "/404.html",
            "",
            body,
            json_ld(
                {
                    "@context": "https://schema.org",
                    "@type": "WebPage",
                    "name": "Page not found",
                    "isPartOf": {"@id": ORIGIN + "/#website"},
                }
            ),
            include_js=False,
            noindex=True,
            include_canonical=False,
        ),
    )


def newest_date(dates: list[str]) -> str:
    found = [date for date in dates if date]
    return max(found) if found else ""


def live_sitemap_slug(slug: str) -> bool:
    """Restaurant and area slugs that belong in the sitemap. Ampersands and blanks do not."""
    text = slug or ""
    return bool(text) and "&" not in text and "/" not in text


def build_sitemap(restaurants: list[dict], areas: list[dict], guides: list[dict]) -> None:
    # Unpublished and deleted rows never reach this list. A leftover "&" slug is
    # dropped here as well so the file cannot advertise a URL that should 404.
    live_restaurants = [restaurant for restaurant in restaurants if live_sitemap_slug(restaurant["slug"])]
    live_areas = [area for area in areas if live_sitemap_slug(area["slug"])]
    site_date = newest_date([restaurant["updated"] for restaurant in live_restaurants])
    urls = [
        ("/", site_date),
        ("/restaurants/", site_date),
        ("/map/", site_date),
        ("/areas/", site_date),
        ("/guides/", site_date),
        ("/about/", site_date),
        ("/contact/", site_date),
        ("/accessibility/", site_date),
        (LISTING_PAGE, site_date),
    ]
    for guide in guides:
        guide_date = newest_date(restaurant["updated"] for restaurant in guide["restaurants"])
        urls.append((guide["path"], guide_date or site_date))
    for area in live_areas:
        area_date = newest_date(
            restaurant["updated"] for restaurant in live_restaurants if restaurant["areaSlug"] == area["slug"]
        )
        urls.append((f"/areas/{area['slug']}/", area_date or site_date))
    for restaurant in live_restaurants:
        urls.append((f"/restaurants/{restaurant['slug']}/", restaurant["updated"]))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for path, updated in urls:
        lines.append("  <url>")
        lines.append(f"    <loc>{e(ORIGIN + path)}</loc>")
        if updated:
            lines.append(f"    <lastmod>{e(updated)}</lastmod>")
        lines.append("  </url>")
    lines.append("</urlset>")
    write(ROOT / "sitemap.xml", "\n".join(lines) + "\n")


def build_robots() -> None:
    agents = [
        "*",
        "Googlebot",
        "Bingbot",
        "GPTBot",
        "ChatGPT-User",
        "Google-Extended",
        "ClaudeBot",
        "anthropic-ai",
        "PerplexityBot",
        "Applebot-Extended",
        "Bytespider",
        "CCBot",
        "meta-externalagent",
        "FacebookBot",
    ]
    blocks = [
        f"# Public site: {ORIGIN}/",
        "# Search and AI crawlers may read this site.",
        f"# {ORIGIN}/llms.txt",
        f"# {ORIGIN}/llms-full.txt",
        "",
    ]
    blocks.extend(f"User-agent: {agent}\nAllow: /\n" for agent in agents)
    text = "\n".join(blocks) + f"\nSitemap: {ORIGIN}/sitemap.xml\n"
    write(ROOT / "robots.txt", text)


def build_llms(restaurants: list[dict], areas: list[dict], guides: list[dict]) -> None:
    lines = [
        "# Eating in Destin",
        "",
        "> Restaurant guide for Destin and Miramar Beach, Florida.",
        "",
        ABOUT,
        "",
        TOWNS,
        "",
        "Search by restaurant name, or look for restaurants and food in Destin, Miramar Beach, Sandestin, Destin Harbor, and nearby areas.",
        "",
        f"- [Home]({ORIGIN}/)",
        f"- [Restaurants]({ORIGIN}/restaurants/)",
        f"- [Map]({ORIGIN}/map/)",
        f"- [Areas]({ORIGIN}/areas/)",
        f"- [Guides]({ORIGIN}/guides/): Seafood, breakfast, coffee, areas, and favorites in Destin and Miramar Beach.",
        f"- [About]({ORIGIN}/about/): A restaurant guide for Destin and Miramar Beach.",
        f"- [Contact]({ORIGIN}/contact/): Send a correction, edit, deletion, or new listing.",
        f"- [List your restaurant]({ORIGIN}{LISTING_PAGE}): Send a new listing or a full update.",
        "",
        "## Areas",
        "",
    ]
    for area in areas:
        lines.append(f"- [{area['fullName']}]({ORIGIN}/areas/{area['slug']}/): {area['description']}")
    lines.extend(["", "## Guides", ""])
    for guide in guides:
        lines.append(f"- [{guide['h1']}]({ORIGIN}{guide['path']}): {guide['llms']}")
    lines.extend(
        [
            "",
            "## Restaurants",
            "",
        ]
    )
    for restaurant in restaurants:
        cuisine = ", ".join(restaurant["cuisines"][:3]) or "Restaurant"
        city = restaurant["city"] or "Destin"
        area = restaurant["area"]
        place = city if area.lower() == city.lower() else f"{area}, {city}"
        if "Destin" not in place:
            place = f"{place}, near Destin"
        lines.append(
            f"- [{restaurant['name']}]({ORIGIN}/restaurants/{restaurant['slug']}/): {cuisine} in {place}, Florida."
        )
    lines.extend(
        [
            "",
            "## Optional",
            "",
            f"- [Extended guide for language models]({ORIGIN}/llms-full.txt): The same pages, with a short note for each restaurant.",
            f"- [Sitemap]({ORIGIN}/sitemap.xml): Every public page on this site.",
        ]
    )
    write(ROOT / "llms.txt", "\n".join(lines) + "\n")
    full = [
        "# Eating in Destin",
        "",
        "> Restaurant guide for Destin and Miramar Beach, Florida.",
        "",
        ABOUT,
        "",
        "Each profile gives the street address and a map pin. A photograph appears when the listing has one.",
        "",
        f"- [Home]({ORIGIN}/)",
        f"- [Restaurants]({ORIGIN}/restaurants/)",
        f"- [Map]({ORIGIN}/map/)",
        f"- [Areas]({ORIGIN}/areas/)",
        f"- [Guides]({ORIGIN}/guides/)",
        f"- [About]({ORIGIN}/about/)",
        f"- [Contact]({ORIGIN}/contact/)",
        f"- [List your restaurant]({ORIGIN}{LISTING_PAGE})",
        f"- [Short index]({ORIGIN}/llms.txt)",
        f"- [Sitemap]({ORIGIN}/sitemap.xml)",
        "",
        "## Restaurants",
        "",
    ]
    for restaurant in restaurants:
        bits = ", ".join(restaurant["cuisines"]) or restaurant["category"] or "Restaurant"
        meals = ", ".join(restaurant["meals"])
        address = restaurant["address"] or restaurant["area"]
        full.append(
            f"- [{restaurant['name']}]({ORIGIN}/restaurants/{restaurant['slug']}/): {address}. {bits}; {meals}. {snippet(restaurant['notes'], 180)}"
        )
    full.extend(["", "## Areas", ""])
    for area in areas:
        full.append(f"- [{area['fullName']}]({ORIGIN}/areas/{area['slug']}/): {area['description']}")
    full.extend(["", "## Guides", ""])
    for guide in guides:
        full.append(f"- [{guide['h1']}]({ORIGIN}{guide['path']}): {guide['llms']}")
    write(ROOT / "llms-full.txt", "\n".join(full) + "\n")


def guide_picks(restaurants: list[dict], areas: list[dict]) -> list[dict]:
    import guides_build

    return guides_build.guide_picks(restaurants, areas)


def build_guides(restaurants: list[dict], areas: list[dict]) -> list[dict]:
    import guides_build

    return guides_build.build_guides(restaurants, areas)


def main() -> None:
    USED_TITLES.clear()
    USED_DESCRIPTIONS.clear()
    restaurants = published_restaurants()
    areas = load_areas(restaurants)
    hero = hero_image()
    cuisines = sorted({cuisine for restaurant in restaurants for cuisine in restaurant["cuisines"]})
    foods = sorted({food for restaurant in restaurants for food in restaurant["foods"]})
    shutil.rmtree(ROOT / "restaurants", ignore_errors=True)
    shutil.rmtree(ROOT / "areas", ignore_errors=True)
    write(DATA / "restaurants.json", json.dumps([public_record(item) for item in restaurants], indent=2) + "\n")
    write(DATA / "catalog.json", json.dumps([catalog_record(item) for item in restaurants], indent=2) + "\n")
    write(
        DATA / "locations.json",
        json.dumps(
            [
                {
                    "slug": area["slug"],
                    "name": area["fullName"],
                    "shortName": area["name"],
                    "description": area["description"],
                    "count": area["count"],
                    "image": area["image"],
                }
                for area in areas
            ],
            indent=2,
        )
        + "\n",
    )
    build_home(restaurants, areas, hero)
    build_directory(restaurants, areas, cuisines)
    for restaurant in restaurants:
        build_detail(restaurant, restaurants)
    build_map(areas, cuisines, restaurants)
    build_areas(areas, restaurants)
    guides = build_guides(restaurants, areas)
    build_about()
    build_contact()
    build_accessibility()
    build_account_pages()
    build_list_restaurant(areas, cuisines, foods)
    build_404()
    build_sitemap(restaurants, areas, guides)
    write(
        DATA / "amp-redirects.json",
        json.dumps(AMP_REDIRECTS, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
    )
    write(
        DATA / "legacy-redirects.json",
        json.dumps(LEGACY_REDIRECTS, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
    )
    write(
        DATA / "removed-slugs.json",
        json.dumps(REMOVED_SLUGS, indent=2, ensure_ascii=False) + "\n",
    )
    write(
        DATA / "sister-redirects.json",
        json.dumps(SISTER_REDIRECTS, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
    )
    write(
        DATA / "location-redirects.json",
        json.dumps(LOCATION_REDIRECTS, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
    )
    if SISTER_UNMAPPED:
        print(f"Unmapped removed slugs ({len(SISTER_UNMAPPED)}): {', '.join(SISTER_UNMAPPED)}")
    write_image_sizes()
    build_robots()
    build_llms(restaurants, areas, guides)
    photos = sum(1 for restaurant in restaurants if restaurant["cardImage"])
    print(
        f"Built {len(restaurants)} restaurants, {len(areas)} areas, {photos} photos, "
        f"{len(AMP_REDIRECTS)} ampersand redirects"
    )


if __name__ == "__main__":
    main()
