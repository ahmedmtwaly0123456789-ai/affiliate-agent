import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import social_publisher as sp


class SocialImageTests(unittest.TestCase):
    post = {"id": "post-fit-1-202601011000", "product_name": "Demo", "product_id": "fit-1"}

    def test_product_image_wins_and_needs_https(self):
        self.assertEqual(sp.choose_image(self.post, {"image_url": "https://cdn.example/a.jpg"}), ("https://cdn.example/a.jpg", "product"))
        with mock.patch.object(sp, "make_post_image", return_value=""), mock.patch.dict(sp.os.environ, {"META_MEDIA_URL": ""}):
            self.assertEqual(sp.choose_image(self.post, {"image_url": "http://insecure.example/a.jpg"}), ("", "none"))

    def test_drawn_image_waits_until_it_is_online(self):
        url = "https://site.example/assets/social/x.png"
        with mock.patch.object(sp, "make_post_image", return_value=url):
            self.assertEqual(sp.choose_image(self.post, {}, live=lambda _u: False), ("", "waiting"))
            self.assertEqual(sp.choose_image(self.post, {}, live=lambda _u: True), (url, "generated"))

    def test_fixed_image_is_the_last_resort(self):
        with mock.patch.object(sp, "make_post_image", return_value=""), mock.patch.dict(sp.os.environ, {"META_MEDIA_URL": "https://x.example/f.jpg"}):
            self.assertEqual(sp.choose_image(self.post, {}), ("https://x.example/f.jpg", "fixed"))

    def test_image_is_drawn_for_the_post(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(sp, "SOCIAL_DIR", Path(tmp)), \
             mock.patch.dict(sp.os.environ, {"SITE_BASE_URL": "https://site.example/"}), \
             mock.patch("og_images.make_image", return_value=True) as draw:
            url = sp.make_post_image(self.post, {"price_display": "$49"})
        self.assertEqual(url, "https://site.example/assets/social/post-fit-1-202601011000.png")
        self.assertEqual(draw.call_args[0][0], "Demo - $49")
        self.assertEqual(draw.call_args[0][2], "en")


if __name__ == "__main__":
    unittest.main()
