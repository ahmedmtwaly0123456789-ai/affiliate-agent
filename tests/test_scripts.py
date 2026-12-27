import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_articles
import common
import draft_article
import monitor_products
import update_article
import weekly_report
import discover_products
import generate_and_publish
import content_quality
import seo_agent
import audience_agent
import ab_hooks
import affiliate_networks
import agent_runtime
import safety_controls
import knowledge_engine
import evidence_registry
import webhook_security
import agent_eval
import experiment_engine


class AffiliateScriptsTests(unittest.TestCase):
    def test_publish_guard_blocks_duplicate_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            with unittest.mock.patch.object(safety_controls, "STATE_PATH", Path(tmp) / "state.json"):
                allowed, key, reason = safety_controls.claim_publish("same text", "web")
                self.assertTrue(allowed)
                self.assertEqual(reason, "")
                allowed2, key2, reason2 = safety_controls.claim_publish("same text", "web")
                self.assertFalse(allowed2)
                self.assertEqual(key, key2)
                self.assertIn("Duplicate", reason2)

    def test_experiment_promotion_requires_samples(self):
        experiment = {
            "control": {"successes": 2, "trials": 30},
            "variant": {"successes": 5, "trials": 30},
        }
        self.assertEqual(experiment_engine.evaluate_experiment(experiment), "collecting")

    def test_experiment_rollback_when_variant_is_worse(self):
        experiment = {
            "control": {"successes": 20, "trials": 100},
            "variant": {"successes": 10, "trials": 100},
        }
        self.assertEqual(experiment_engine.evaluate_experiment(experiment), "rollback")

    def test_knowledge_engine_signatures(self):
        failure = {
            "reason": "quality_gate_failed",
            "checks": {
                "disclosure": {"passed": False},
                "single_cta": {"passed": True},
            },
        }
        self.assertEqual(
            knowledge_engine.signature(failure),
            "quality_gate_failed|disclosure",
        )

    def test_evidence_registry_requires_evidence(self):
        with self.assertRaises(ValueError):
            evidence_registry.register_claim(
                claim="Claim",
                source_url="",
                source_title="",
                published_at="",
                evidence_excerpt="",
            )

    def test_webhook_security_rejects_private_target(self):
        ok, reason = webhook_security.validate_target("https://127.0.0.1/hook")
        self.assertFalse(ok)
        self.assertIn("Private", reason)

    def test_platform_policy_requires_visible_disclosure(self):
        ok, reason = content_quality.check_platform_policy(
            "هذا منشور تسويقي",
            "tiktok",
        )
        self.assertFalse(ok)
        self.assertIn("TikTok", reason)

    def test_evidence_freshness_status(self):
        self.assertEqual(evidence_registry.freshness_status(""), "unknown")
        self.assertEqual(evidence_registry.freshness_status("invalid"), "invalid")

    def test_agent_eval_fixture_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            with unittest.mock.patch.object(
                agent_eval,
                "load_cases",
                return_value=[
                    {"id": "denied", "agent": "affiliate-testing", "tool": "publish", "expected": "denied"}
                ],
            ), unittest.mock.patch.object(
                agent_eval,
                "REPORT_PATH",
                Path(tmp) / "agent_eval_report.json",
            ), unittest.mock.patch(
                "agent_runtime.execute_tool",
                return_value={"status": "denied"},
            ):
                report = agent_eval.run_evals()
        self.assertEqual(report["passed"], 1)
    def test_impact_normalization_needs_tracking_link(self):
        entry = {"Id": "123_456", "Name": "Demo Tool", "Url": "https://x.sjv.io/c/1/2/3", "CurrentPrice": "49", "Currency": "USD",
                 "Description": "<p>Great</p>", "Manufacturer": "Acme"}
        item = affiliate_networks.normalize_impact_entry(entry)
        self.assertEqual((item["network"], item["product_id"], item["price_display"]), ("impact", "123_456", "$49"))
        self.assertNotIn("<", item["description"])
        self.assertIsNone(affiliate_networks.normalize_impact_entry({**entry, "Url": "http://insecure.example"}))
        self.assertIsNone(affiliate_networks.normalize_impact_entry({"Name": "x"}))

    def test_cj_normalization_needs_link_and_advertiser(self):
        entry = {"id": "p1", "title": "Course", "link": "https://www.anrdoezrs.net/click-1", "advertiserId": "99",
                 "price": {"amount": 19.5, "currency": "USD"}}
        item = affiliate_networks.normalize_cj_entry(entry)
        self.assertEqual((item["network"], item["product_id"], item["price_display"]), ("cj", "99:p1", "$19.50"))
        self.assertIsNone(affiliate_networks.normalize_cj_entry({**entry, "advertiserId": ""}))

    def test_discovery_keywords_rotate(self):
        first = affiliate_networks.discovery_settings(0)["keywords"]
        later = affiliate_networks.discovery_settings(1)["keywords"]
        self.assertEqual(len(first), 2)
        self.assertNotEqual(first, later)

    def test_agent_runtime_permission_denies_unknown_tool(self):
        result = agent_runtime.execute_tool(
            "publish",
            agent="affiliate-testing",
        )
        self.assertEqual(result["status"], "denied")

    def test_agent_runtime_fallback_tool_is_allowed(self):
        with unittest.mock.patch.object(
            agent_runtime,
            "execute_command",
            return_value={"status": "passed", "exit_code": 0},
        ) as execute_command:
            result = agent_runtime.execute_tool(
                "run_tests",
                agent="affiliate-testing",
            )
        self.assertEqual(result["status"], "passed")
        self.assertEqual(execute_command.call_count, 3)

    def test_mcp_tool_declarations_are_valid(self):
        declarations = agent_runtime.tool_declarations()
        names = [item["name"] for item in declarations]
        self.assertIn("delegate", names)
        self.assertIn("run_tests", names)
    def test_audience_fallback_avoids_guarantees(self):
        persona = audience_agent.build_persona({
            "name": "Demo",
            "category": "software",
            "description": "Tool",
            "pro": "Useful",
            "con": "Costs money",
        })
        self.assertIn("مضمون", " ".join(persona["avoid"]))

    def test_ab_hook_scoring_penalizes_guarantees(self):
        safe = ab_hooks.score_hook("كيف تختار أداة مناسبة؟")
        unsafe = ab_hooks.score_hook("ربح مضمون 100%")
        self.assertGreater(safe, unsafe)
    def test_quality_gate_passes_disclosure_and_single_cta(self):
        result = content_quality.quality_gate(
            "إفصاح واضح\nاضغط هنا\nhttps://example.com/go/demo",
            {"url": "https://example.com"},
            "https://example.com/go/demo",
            check_link=False,
        )
        self.assertTrue(result["passed"])

    def test_quality_gate_rejects_prohibited_claim(self):
        result = content_quality.quality_gate(
            "إفصاح واضح\nهذا المنتج يضمن الربح السريع\nhttps://example.com/go/demo",
            {"url": "https://example.com"},
            "https://example.com/go/demo",
            check_link=False,
        )
        self.assertFalse(result["passed"])

    def test_seo_agent_fallback_analysis(self):
        with unittest.mock.patch.dict(seo_agent.os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            analysis = seo_agent.analyze_niche("digital marketing")
        self.assertIn("digital", analysis["keywords"][0].lower())
        self.assertGreaterEqual(analysis["score"], 0)
    def test_normalize_catalog_legacy_list(self):
        legacy = [{"id": "x-1", "product_id": "111", "name": "Legacy", "priority": 1.4, "url": "https://t.example/1"}]
        norm = common.normalize_catalog(legacy, affiliate_id="aff123")
        self.assertEqual(norm["version"], 2)
        self.assertEqual(len(norm["items"]), 1)
        self.assertEqual(len(norm["items"]), 1)
        self.assertTrue(norm["items"][0]["active"])

    def test_normalize_catalog_v2_dict(self):
        data = common.load_catalog()
        self.assertEqual(data["version"], 2)
        for item in data["items"]:
            self.assertIn("dynamic_score", item)
            self.assertIn("url", item)

    def test_discovery_keeps_only_new_checked_items(self):
        normalized = {"id": "im-1", "product_id": "1", "network": "impact", "source": "impact_api", "name": "Tool",
                      "name_en": "Tool", "category": "software", "lang": "en", "price_display": "$9", "commission_pct": 0,
                      "description": "d", "url": "https://t.example/1", "priority": 1.1, "tags": []}
        catalog = {"version": 2, "items": []}
        with unittest.mock.patch.object(discover_products, "load_catalog", return_value=catalog), \
             unittest.mock.patch.object(discover_products, "collect", return_value=[normalized, normalized]), \
             unittest.mock.patch.object(discover_products, "check_url", return_value=True), \
             unittest.mock.patch.object(discover_products, "enrich", return_value={}), \
             unittest.mock.patch.object(discover_products, "save_catalog") as save:
            discover_products.main()
        self.assertEqual(len(catalog["items"]), 1)
        self.assertEqual(catalog["items"][0]["category"], "software")
        save.assert_called_once()

    def test_pick_next_product_rotates(self):
        items = [
            {"id": "a", "name": "A", "active": True, "dynamic_score": 2.0},
            {"id": "b", "name": "B", "active": True, "dynamic_score": 1.5},
        ]
        first = generate_and_publish.pick_next_product(items, [])
        self.assertEqual(first["id"], "a")
        second = generate_and_publish.pick_next_product(items, [{"product_id": "a"}])
        self.assertEqual(second["id"], "b")

    def test_build_template_post_includes_disclosure_and_link(self):
        product = {
            "id": "fit-1",
            "name": "برنامج تجريبي",
            "price_display": "$49",
            "pro": "عملي",
            "con": "بالإنجليزية",
            "description": "وصف قصير",
        }
        text = generate_and_publish.build_template_post(
            product, "https://example.vercel.app/api/r?id=fit-1&ch=tg_channel", "ترشيح اليوم"
        )
        self.assertIn("إفصاح", text)
        self.assertIn("https://example.vercel.app/api/r?id=fit-1&ch=tg_channel", text)

    def test_apply_site_url_makes_links_absolute(self):
        with tempfile.TemporaryDirectory() as tmp:
            public = Path(tmp)
            (public / "robots.txt").write_text("Sitemap: /sitemap.xml\n", encoding="utf-8")
            (public / "index.html").write_text('<meta property="og:image" content="/assets/hero.jpg" />', encoding="utf-8")
            common.apply_site_url("https://example.com", public)
            self.assertIn("Sitemap: https://example.com/sitemap.xml", (public / "robots.txt").read_text(encoding="utf-8"))
            self.assertIn('content="https://example.com/assets/hero.jpg"', (public / "index.html").read_text(encoding="utf-8"))

    def test_short_article_is_published_without_review_marker(self):
        topic = {"slug": "a-review", "question": "سؤال؟", "source_url": "https://example.org", "link": "https://example.org/go"}
        draft = draft_article.render_draft(topic, "## الخلاصة\n- <script>x</script>")
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / "src", Path(tmp) / "out"
            src.mkdir()
            (src / "a-review.md").write_text(draft, encoding="utf-8")
            self.assertEqual(len(build_articles.build(src, out, set())), 1)
            page = (out / "a-review.html").read_text(encoding="utf-8")
            self.assertNotIn("<script>", page)
            self.assertIn("https://example.org/go", page)

    def test_monitor_detects_price_change(self):
        self.assertEqual(monitor_products.extract_prices("now $49 or 37,00 €"), ["$49", "37,00€"])
        old = {"reachable": True, "prices": ["$49"]}
        self.assertIsNone(monitor_products.compare(old, dict(old)))
        self.assertIsNotNone(monitor_products.compare(old, {"reachable": True, "prices": ["$59"]}))

    def test_extras_wait_for_reviewed_articles(self):
        data = {"topics": [{"slug": "one", "english": True}], "comparisons": [{"slug": "vs", "question": "q", "articles": ["one", "two"]}]}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "one.md").write_text(draft_article.REVIEW_MARKER, encoding="utf-8")
            self.assertIsNone(draft_article.next_extra(data, folder, set()))
            (folder / "one.md").write_text("reviewed", encoding="utf-8")
            self.assertEqual(draft_article.next_extra(data, folder, set())[0]["slug"], "one-en")
            (folder / "two.md").write_text("reviewed", encoding="utf-8")
            self.assertEqual(draft_article.next_extra(data, folder, {"one-en"})[0]["slug"], "vs")

    def test_update_keeps_owner_opinion(self):
        article = "---\ntitle: t\n---\n\nold price\n\n## رأيي وتجربتي\n\nmine\n"
        out = update_article.merge_update(article, "new price\n\n## رأيي وتجربتي\nfake")
        self.assertIn("new price", out)
        self.assertIn("mine", out)
        self.assertNotIn("fake", out)
        self.assertNotIn("old price", out)

    def test_title_test_needs_enough_clicks(self):
        few = [{"ch": "article", "sub": "x.a"}] * 10
        self.assertIn("لا فائز", weekly_report.title_results(few)[0])
        many = [{"ch": "article", "sub": "x.a"}] * 150 + [{"ch": "article", "sub": "x.b"}] * 50
        self.assertIn("الأصلي", weekly_report.title_results(many)[0].split("—")[1])


if __name__ == "__main__":
    unittest.main()
