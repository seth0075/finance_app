import ipaddress
import json
import re
import socket
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup

MAX_PAGE_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 5


def _web_url(value):
    parts = urlsplit(value.strip())
    if (
        parts.scheme.lower() not in {"http", "https"}
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
    ):
        raise ValueError("Enter a valid http or https product link.")
    try:
        port = parts.port
    except ValueError as exc:
        raise ValueError("Enter a valid product link.") from exc
    expected_port = 80 if parts.scheme.lower() == "http" else 443
    if port not in (None, expected_port):
        raise ValueError("Only standard web links on ports 80 and 443 are supported.")
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc, parts.path or "/", parts.query, "")
    )


def _public_web_url(value):
    url = _web_url(value)
    parts = urlsplit(url)
    hostname = parts.hostname
    try:
        addresses = {
            result[4][0]
            for result in socket.getaddrinfo(
                hostname,
                parts.port or (443 if parts.scheme == "https" else 80),
                type=socket.SOCK_STREAM,
            )
        }
    except socket.gaierror as exc:
        raise ValueError("The product website could not be reached.") from exc
    if not addresses or any(
        not ipaddress.ip_address(address).is_global for address in addresses
    ):
        raise ValueError("Product links must point to a public website.")
    return url


def _read_page(url):
    current_url = url
    with httpx.Client(
        timeout=httpx.Timeout(8.0, connect=3.0),
        follow_redirects=False,
        trust_env=False,
        headers={
            "User-Agent": "PersonalDashboardWishlist/1.0",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
    ) as client:
        for redirect_count in range(MAX_REDIRECTS + 1):
            current_url = _public_web_url(current_url)
            with client.stream("GET", current_url) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location or redirect_count == MAX_REDIRECTS:
                        raise ValueError("The product page redirected too many times.")
                    current_url = urljoin(current_url, location)
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").lower()
                if (
                    "text/html" not in content_type
                    and "application/xhtml+xml" not in content_type
                ):
                    raise ValueError("The product link did not return a web page.")
                chunks = []
                total = 0
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > MAX_PAGE_BYTES:
                        raise ValueError("The product page is too large to read.")
                    chunks.append(chunk)
                return (
                    b"".join(chunks).decode(
                        response.encoding or "utf-8", errors="replace"
                    ),
                    current_url,
                )
    raise ValueError("The product page could not be read.")


def _meta(soup, *keys):
    for key in keys:
        tag = soup.find("meta", attrs={"property": key}) or soup.find(
            "meta", attrs={"name": key}
        )
        if tag and tag.get("content"):
            return tag["content"].strip()
    return ""


def _itemprop(soup, key):
    tag = soup.find(attrs={"itemprop": key})
    if not tag:
        return ""
    return (
        tag.get("content")
        or tag.get("value")
        or tag.get_text(" ", strip=True)
    ).strip()


def _product_nodes(value):
    if isinstance(value, list):
        for item in value:
            yield from _product_nodes(item)
    elif isinstance(value, dict):
        types = value.get("@type", [])
        if isinstance(types, str):
            types = [types]
        if "Product" in types:
            yield value
        if "@graph" in value:
            yield from _product_nodes(value["@graph"])


def _first_value(value):
    if isinstance(value, list):
        return _first_value(value[0]) if value else ""
    if isinstance(value, dict):
        return value.get("url") or value.get("contentUrl") or ""
    return value if isinstance(value, str) else ""


def _offer_value(product, key):
    offers = product.get("offers", {})
    if isinstance(offers, list):
        offers = offers[0] if offers else {}
    if not isinstance(offers, dict):
        return ""
    value = offers.get(key, "")
    if not value and key == "price":
        value = offers.get("lowPrice", "")
    return str(value).strip() if value is not None else ""


def _amazon_details(soup, hostname):
    title = soup.select_one("#productTitle")
    name = title.get_text(" ", strip=True) if title else ""

    price = ""
    price_text = ""
    price_selectors = (
        "#priceToPay .a-offscreen",
        "#corePriceDisplay_desktop_feature_div .a-offscreen",
        "#corePrice_feature_div .a-offscreen",
        "#priceblock_ourprice",
        "#priceblock_dealprice",
        "#price_inside_buybox",
    )
    for selector in price_selectors:
        tag = soup.select_one(selector)
        if not tag:
            continue
        price_text = tag.get("content") or tag.get_text(" ", strip=True)
        match = re.search(r"(?<!\d)\d[\d,]*(?:\.\d{1,2})?", price_text)
        if match:
            price = match.group().replace(",", "")
            break

    currency = ""
    compact_price = price_text.replace(" ", "").upper()
    if "CA$" in compact_price or "C$" in compact_price:
        currency = "CAD"
    elif "AU$" in compact_price or "A$" in compact_price:
        currency = "AUD"
    elif "£" in compact_price:
        currency = "GBP"
    elif "€" in compact_price:
        currency = "EUR"
    elif "¥" in compact_price:
        currency = "JPY"
    elif "$" in compact_price:
        currency = "USD"
    else:
        currency_by_domain = {
            "amazon.ca": "CAD",
            "amazon.co.uk": "GBP",
            "amazon.com.au": "AUD",
            "amazon.de": "EUR",
            "amazon.fr": "EUR",
            "amazon.it": "EUR",
            "amazon.es": "EUR",
            "amazon.co.jp": "JPY",
            "amazon.in": "INR",
        }
        currency = next(
            (
                value
                for domain, value in currency_by_domain.items()
                if hostname == domain or hostname.endswith(f".{domain}")
            ),
            "",
        )

    image = soup.select_one("#landingImage, #imgTagWrapperId img")
    photo_url = ""
    if image:
        photo_url = image.get("data-old-hires", "")
        dynamic_images = image.get("data-a-dynamic-image", "")
        if not photo_url and dynamic_images:
            try:
                options = json.loads(dynamic_images)
            except json.JSONDecodeError:
                options = {}
            if isinstance(options, dict) and options:
                photo_url = max(
                    options.items(),
                    key=lambda option: (
                        option[1][0] * option[1][1]
                        if isinstance(option[1], list)
                        and len(option[1]) >= 2
                        and all(isinstance(size, (int, float)) for size in option[1][:2])
                        else 0
                    ),
                )[0]
        photo_url = photo_url or image.get("src", "")

    return {"name": name, "price": price, "currency": currency, "photoUrl": photo_url}


def _ebay_details(soup):
    title = soup.select_one(
        "#itemTitle, .x-item-title__mainTitle, h1[itemprop='name']"
    )
    name = title.get_text(" ", strip=True) if title else ""
    name = re.sub(r"^Details about\s*", "", name, flags=re.IGNORECASE).strip()

    price = ""
    price_text = ""
    price_selectors = (
        "#prcIsum",
        "#mm-saleDscPrc",
        "#x-msku__price",
        ".x-price-primary .ux-textspans",
        "[itemprop='price']",
    )
    for selector in price_selectors:
        tag = soup.select_one(selector)
        if not tag:
            continue
        price_text = tag.get("content") or tag.get_text(" ", strip=True)
        match = re.search(r"(?<!\d)\d[\d,]*(?:\.\d{1,2})?", price_text)
        if match:
            price = match.group().replace(",", "")
            break

    currency_tag = soup.find(attrs={"itemprop": "priceCurrency"})
    currency = currency_tag.get("content", "") if currency_tag else ""
    compact_price = price_text.replace(" ", "").upper()
    if "CA$" in compact_price or "C$" in compact_price:
        currency = "CAD"
    elif "AU$" in compact_price or "A$" in compact_price:
        currency = "AUD"
    elif "£" in compact_price:
        currency = "GBP"
    elif "€" in compact_price:
        currency = "EUR"
    elif "$" in compact_price:
        currency = currency or "USD"

    image = soup.select_one(
        "#icImg, .ux-image-carousel-item img, [data-testid='ux-image-carousel-item'] img"
    )
    photo_url = ""
    if image:
        photo_url = (
            image.get("data-zoom-src")
            or image.get("data-src")
            or image.get("src")
            or ""
        )
    return {"name": name, "price": price, "currency": currency, "photoUrl": photo_url}


def extract_product(url):
    page_html, final_url = _read_page(url)
    soup = BeautifulSoup(page_html, "html.parser")
    hostname = (urlsplit(final_url).hostname or "").lower()
    is_amazon = "amazon" in hostname.split(".")
    is_ebay = "ebay" in hostname.split(".")
    is_amiami = "amiami" in hostname.split(".")
    amazon_details = _amazon_details(soup, hostname) if is_amazon else {}
    ebay_details = _ebay_details(soup) if is_ebay else {}
    products = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            products.extend(_product_nodes(json.loads(script.string or script.get_text())))
        except (json.JSONDecodeError, TypeError):
            continue
    product = products[0] if products else {}

    name = (
        (amazon_details.get("name", "") if is_amazon else "")
        or (ebay_details.get("name", "") if is_ebay else "")
        or _meta(soup, "og:title", "twitter:title")
        or str(product.get("name", "")).strip()
        or _itemprop(soup, "name")
        or (soup.title.get_text(" ", strip=True) if soup.title else "")
    )
    if is_amazon and name.strip().casefold() in {"amazon", "amazon.com"}:
        name = ""
    if is_ebay and name.strip().casefold() in {"ebay", "ebay.com"}:
        name = ""
    if is_amiami and name.strip().casefold() == "amiami [character & hobby shop]":
        name = ""
    price = (
        (amazon_details.get("price", "") if is_amazon else "")
        or (ebay_details.get("price", "") if is_ebay else "")
        or _meta(soup, "product:price:amount", "og:price:amount")
        or _itemprop(soup, "price")
    )
    currency = (
        (amazon_details.get("currency", "") if is_amazon else "")
        or (ebay_details.get("currency", "") if is_ebay else "")
        or _meta(soup, "product:price:currency", "og:price:currency")
        or _itemprop(soup, "priceCurrency")
    )
    if not price and product:
        price = _offer_value(product, "price")
        currency = currency or _offer_value(product, "priceCurrency")
    image = (
        (amazon_details.get("photoUrl", "") if is_amazon else "")
        or (ebay_details.get("photoUrl", "") if is_ebay else "")
        or _meta(soup, "og:image", "og:image:secure_url", "twitter:image")
        or _first_value(product.get("image", ""))
        or _itemprop(soup, "image")
    )
    photo_url = urljoin(final_url, image) if image else ""
    if photo_url:
        try:
            photo_url = _web_url(photo_url)
        except ValueError:
            photo_url = ""
    if is_amazon and not any((name, price, photo_url)):
        raise ValueError(
            "Amazon did not return product details for automatic lookup. Enter them manually."
        )
    if is_amiami and not any((name, price, photo_url)):
        raise ValueError(
            "AmiAmi did not return product details for automatic lookup. Enter them manually."
        )
    if is_ebay and not any((name, price, photo_url)):
        raise ValueError(
            "eBay did not return product details for automatic lookup. Enter them manually."
        )
    return {
        "name": name[:200],
        "price": price,
        "currency": currency.upper()[:3] if currency else "USD",
        "photoUrl": photo_url,
        "productUrl": final_url,
    }
