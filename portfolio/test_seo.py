import json
import re
from xml.etree import ElementTree as ET

from django.test import TestCase, override_settings

from .content import CONTENT
from .models import Post, Project, SiteSettings
from .seo import GITHUB_PROFILE, SITEMAP_NS, XHTML_NS, json_for_script

ORIGIN = "https://mykaman.ir"


@override_settings(SEO_SITE_ORIGIN=ORIGIN)
class SeoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.project = Project.objects.create(
            slug="seo-test-project", published=True,
            title_en="Public Test Project", title_fa="پروژه آزمایشی",
            desc_en="Public Description", desc_fa="توضیحات عمومی",
        )
        cls.draft_project = Project.objects.create(
            slug="seo-test-draft", published=False, title_en="Private draft",
            desc_en="Private content",
        )
        cls.post = Post.objects.create(
            slug="seo-test-article", published=True,
            title_en="Public Test Article", title_fa="مقاله آزمایشی",
            body_en="Public content", body_fa="متن عمومی",
        )
        cls.draft_post = Post.objects.create(
            slug="seo-test-hidden", published=False,
            title_en="Private article", body_en="Private content",
        )

    def test_robots_allows_public_pages_and_advertises_sitemap(self):
        response = self.client.get("/robots.txt", HTTP_USER_AGENT="OAI-SearchBot")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("text/plain"))
        self.assertContains(response, "User-agent: *")
        self.assertContains(response, "Allow: /")
        self.assertContains(response, "Disallow: /admin/")
        self.assertContains(response, f"Sitemap: {ORIGIN}/sitemap.xml")
        self.assertNotContains(response, "Disallow: /\n")

    def test_sitemap_only_lists_live_public_pages_and_reciprocal_languages(self):
        response = self.client.get("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("application/xml"))
        root = ET.fromstring(response.content)
        ns = {"s": SITEMAP_NS, "x": XHTML_NS}
        entries = root.findall("s:url", ns)
        locations = {u.findtext("s:loc", namespaces=ns) for u in entries}
        self.assertEqual(len(entries), len(locations))
        for suffix in ("", "projects/", "blog/", f"projects/{self.project.slug}/", f"blog/{self.post.slug}/"):
            fa, en = (f"{ORIGIN}/{lang}/{suffix}" for lang in ("fa", "en"))
            self.assertIn(fa, locations)
            self.assertIn(en, locations)
            for location in (fa, en):
                node = next(u for u in entries if u.findtext("s:loc", namespaces=ns) == location)
                links = {link.attrib["hreflang"]: link.attrib["href"] for link in node.findall("x:link", ns)}
                self.assertEqual(links, {"fa": fa, "en": en, "x-default": fa})
                self.assertEqual(self.client.get(location.removeprefix(ORIGIN)).status_code, 200)

        for url in locations:
            self.assertNotIn("admin/", url)
            self.assertNotIn("/pdf/", url)
            self.assertNotIn(self.draft_project.slug, url)
            self.assertNotIn(self.draft_post.slug, url)

    def test_canonical_and_alternates_for_every_public_view(self):
        for suffix in ("", "projects/", "blog/", f"projects/{self.project.slug}/", f"blog/{self.post.slug}/"):
            for lang in ("fa", "en"):
                page = self.client.get(f"/{lang}/{suffix}?utm_source=test", HTTP_HOST="untrusted.example")
                self.assertEqual(page.status_code, 200)
                self.assertContains(page, f'<link rel="canonical" href="{ORIGIN}/{lang}/{suffix}">')
                self.assertContains(page, f'hreflang="fa" href="{ORIGIN}/fa/{suffix}"')
                self.assertContains(page, f'hreflang="en" href="{ORIGIN}/en/{suffix}"')
                self.assertContains(page, f'hreflang="x-default" href="{ORIGIN}/fa/{suffix}"')

    def test_profile_schema_bilingual_and_private_fields_excluded(self):
        SiteSettings.objects.all().delete()
        SiteSettings.objects.create(phone="9876543210", email="secret@example.test")
        person_ids = []
        for lang, other in (("fa", "en"), ("en", "fa")):
            response = self.client.get(f"/{lang}/")
            data = json.loads(re.search(
                r'<script type="application/ld\+json">(.*?)</script>',
                response.content.decode(), re.S,
            ).group(1))
            self.assertEqual(data["@type"], "ProfilePage")
            person = data["mainEntity"]
            self.assertEqual(person["@type"], "Person")
            self.assertEqual(person["name"], CONTENT[lang]["name"])
            self.assertEqual(person["alternateName"], CONTENT[other]["name"])
            self.assertIn(GITHUB_PROFILE, person["sameAs"])
            person_ids.append(person["@id"])
            self.assertNotIn("email", person)
            self.assertNotIn("telephone", person)
            self.assertNotIn("secret@example.test", json.dumps(data))
        self.assertEqual(person_ids[0], person_ids[1])
        detail = self.client.get(f"/fa/projects/{self.project.slug}/")
        self.assertNotContains(detail, 'type="application/ld+json"')

    def test_json_for_script_prevents_script_injection_and_round_trips(self):
        value = {"name": "</script><script>alert(1)</script>&"}
        encoded = json_for_script(value)
        self.assertNotIn("<", encoded)
        self.assertEqual(json.loads(encoded), value)

    def test_pdf_preview_is_not_indexable_and_canonical_is_clean(self):
        response = self.client.get("/fa/?pdf=1")
        self.assertContains(response, 'content="noindex, follow"')
        self.assertContains(response, f'<link rel="canonical" href="{ORIGIN}/fa/">')
        self.assertNotContains(response, 'type="application/ld+json"')

    def test_llms_only_links_public_content(self):
        response = self.client.get("/llms.txt")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, CONTENT["en"]["name"])
        self.assertContains(response, f"{ORIGIN}/en/projects/{self.project.slug}/")
        self.assertContains(response, f"{ORIGIN}/fa/blog/{self.post.slug}/")
        self.assertNotContains(response, self.draft_project.slug)
        self.assertNotContains(response, self.draft_post.slug)
