"""Public discovery metadata and crawler endpoints for the bilingual portfolio."""

import json
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse
from django.utils.html import strip_tags
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_safe

from .content import CONTENT, DEFAULT_LANG
from .models import Post, Project

LANGUAGES = ("fa", "en")
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
XHTML_NS = "http://www.w3.org/1999/xhtml"
GITHUB_PROFILE = "https://github.com/Milad-mj22"


def absolute_url(path):
    """Use the public origin, not request Host/proxy headers."""
    return settings.SEO_SITE_ORIGIN.rstrip("/") + path


def localized_urls(view, **kwargs):
    return {
        lang: absolute_url(reverse(view, kwargs={**kwargs, "lang": lang}))
        for lang in LANGUAGES
    }


def profile_page_schema(lang, urls, site_settings):
    content = CONTENT[lang]
    other = "en" if lang == "fa" else "fa"

    same_as = [GITHUB_PROFILE]
    # Only public social links already exposed by the portfolio. Never include
    # contact records, account information, phone numbers, or email addresses.
    for field in ("linkedin", "github", "instagram"):
        url = getattr(site_settings, field, "")
        if url:
            parts = urlsplit(url)
            if parts.scheme in ("https", "http") and parts.netloc and url not in same_as:
                same_as.append(url)

    return {
        "@context": "https://schema.org",
        "@type": "ProfilePage",
        "@id": urls[lang] + "#profile",
        "url": urls[lang],
        "name": content["title"],
        "inLanguage": lang,
        "mainEntity": {
            "@type": "Person",
            "@id": absolute_url("/#person"),
            "name": content["name"],
            "alternateName": CONTENT[other]["name"],
            "description": content["hero"]["text"],
            "jobTitle": (
                "توسعه‌دهنده نرم‌افزار و هوش مصنوعی"
                if lang == "fa" else CONTENT["en"]["hero"]["line2"]
            ),
            "url": urls[lang],
            "sameAs": same_as,
            "knowsAbout": [name for name, _ in content["skills"]],
        },
    }


def json_for_script(value):
    # Prevent values (including admin-editable links) from ending the script
    # element. JSON is not HTML; escaping as entities would invalidate it.
    encoded = json.dumps(value, ensure_ascii=False)
    return mark_safe(encoded.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def page_metadata(lang, view, kwargs, site_settings, *, pdf_mode=False):
    urls = localized_urls(view, **kwargs)
    metadata = {
        "canonical": urls[lang],
        "alternates": [
            *urls.items(),
            ("x-default", urls[DEFAULT_LANG]),
        ],
        "noindex": pdf_mode,
    }
    if view == "portfolio:home" and not pdf_mode:
        metadata["schema"] = json_for_script(profile_page_schema(lang, urls, site_settings))
    return metadata


@require_safe
def robots_txt(request):
    rules = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin/",
        "Disallow: /contact/",
        "Disallow: /theme/",
        "Disallow: /fa/pdf/",
        "Disallow: /en/pdf/",
        "",
        f"Sitemap: {absolute_url(reverse('portfolio:sitemap'))}",
    ]
    return HttpResponse("\n".join(rules) + "\n", content_type="text/plain; charset=utf-8")


def public_page_groups():
    for view in ("portfolio:home", "portfolio:projects_list", "portfolio:blog"):
        yield localized_urls(view)
    for slug in Project.objects.filter(published=True).values_list("slug", flat=True):
        yield localized_urls("portfolio:project", slug=slug)
    for slug in Post.objects.filter(published=True).values_list("slug", flat=True):
        yield localized_urls("portfolio:post", slug=slug)


@require_safe
def sitemap_xml(request):
    root = ET.Element("urlset", {"xmlns": SITEMAP_NS, "xmlns:xhtml": XHTML_NS})
    for urls in public_page_groups():
        for lang in LANGUAGES:
            entry = ET.SubElement(root, "url")
            ET.SubElement(entry, "loc").text = urls[lang]
            for alternate, url in (*urls.items(), ("x-default", urls[DEFAULT_LANG])):
                ET.SubElement(entry, "xhtml:link", {
                    "rel": "alternate", "hreflang": alternate, "href": url,
                })
    return HttpResponse(
        ET.tostring(root, encoding="utf-8", xml_declaration=True),
        content_type="application/xml; charset=utf-8",
    )


def _markdown_label(value):
    return " ".join(strip_tags(value).split()).replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


@require_safe
def llms_txt(request):
    """Optional, lightweight directory of the public portfolio content."""
    lines = [
        f"# {CONTENT['en']['name']} / {CONTENT['fa']['name']}",
        "",
        f"> {CONTENT['en']['hero']['text']}",
        "",
        f"{CONTENT['fa']['hero']['text']}",
        "",
        "## Portfolio",
        f"- [English portfolio]({localized_urls('portfolio:home')['en']})",
        f"- [رزومه فارسی]({localized_urls('portfolio:home')['fa']})",
        f"- [GitHub profile]({GITHUB_PROFILE})",
        "",
        "## Published projects",
    ]
    for project in Project.objects.filter(published=True):
        urls = localized_urls("portfolio:project", slug=project.slug)
        lines.append(
            f"- [{_markdown_label(project.tr('title', 'en'))}]({urls['en']})"
            f" | [فارسی]({urls['fa']})"
        )
    lines.extend(["", "## Published articles"])
    for post in Post.objects.filter(published=True):
        urls = localized_urls("portfolio:post", slug=post.slug)
        lines.append(
            f"- [{_markdown_label(post.tr('title', 'en'))}]({urls['en']})"
            f" | [فارسی]({urls['fa']})"
        )
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")
