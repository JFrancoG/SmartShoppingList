"""Negative controls for the offline HTTPS and invitation rehearsal."""
from email.message import Message
import json
from pathlib import Path
import tempfile
import unittest

from archive import Blocked
from domains import Authority, Entrance, check_association, invitation


class DomainEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_candidate_cannot_receive_installed_credentials(self):
        candidate = Entrance(self.root, Authority(), "next.test")
        with self.assertRaisesRegex(Blocked, "credential origin"):
            candidate.api("me", "fixture")
        self.assertEqual(candidate.forwarded, 0)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_wrong_host_and_anonymous_page_cannot_receive_credentials(self):
        stable = Entrance(self.root, Authority(), "links.test")
        with self.assertRaisesRegex(Blocked, "credential origin"):
            stable.request("/v1/me", token="fixture", host="sandbox.test")
        with self.assertRaisesRegex(Blocked, "credential origin"):
            stable.request("/invite/anything", token="fixture")
        self.assertEqual(stable.forwarded, 0)

    def test_public_candidate_refuses_api_even_without_credentials(self):
        candidate = Entrance(self.root, Authority(), "next.test")
        candidate.request("/v1/me", 403)
        self.assertEqual(candidate.forwarded, 0)

    def test_extra_app_or_broader_path_invalidates_association(self):
        headers = Message()
        headers["Content-Type"] = "application/json"
        app = "NWN8JUE438.com.plusprojects.SmartShoppingList"
        for apps, path in (([app, "another.app"], "/invite/*"), ([app], "/*"), ([app], "/invite")):
            detail = {"appIDs": apps, "components": [{"/": path}]}
            with self.subTest(detail=detail), self.assertRaisesRegex(Blocked, "association"):
                check_association(headers, json.dumps({"applinks": {"details": [detail]}}))

    def test_link_must_match_origin_id_and_keep_secret_in_fragment(self):
        identifier = "abcdef01-0000-4000-8000-000000000001"
        link = "https://links.test/invite/" + identifier + "#token=" + "A" * 43
        for wrong in (link.replace("https:", "http:"), link.replace("links.", "sandbox."),
                      link.replace("000001", "000002"), link.replace("#", "?"),
                      link.replace("#", "?src=old#"), link[:-1]):
            with self.subTest(url=wrong), self.assertRaisesRegex(Blocked, "invitation URL"):
                invitation({"url": wrong, "invitation": {"id": identifier}})
