import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))

import outliers  # noqa: E402
import pipeline  # noqa: E402
import research  # noqa: E402
import writer  # noqa: E402

NOW = datetime(2026, 12, 25, tzinfo=timezone.utc)


def vid(code, views, days, creator="a"):
    return outliers.Video(creator, "instagram", f"https://x/{code}", code, "cap", NOW - timedelta(days=days), views, 10, 1)


class Scoring(unittest.TestCase):
    def test_outlier_against_median_of_others(self):
        vids = [vid(f"v{i}", 10000, 3 + i) for i in range(6)] + [vid("big", 40000, 5)]
        res = outliers.score_creator(vids, NOW)
        self.assertEqual([s.video.short_code for s in res.outliers], ["big"])
        self.assertAlmostEqual(res.outliers[0].score, 4.0)

    def test_one_viral_video_does_not_hide_the_next(self):
        vids = [vid(f"v{i}", 10000, 3 + i) for i in range(6)] + [vid("huge", 1_000_000, 5), vid("big", 35000, 6)]
        codes = {s.video.short_code for s in outliers.score_creator(vids, NOW).outliers}
        self.assertEqual(codes, {"huge", "big"})

    def test_too_new_and_too_old_are_left_out(self):
        vids = [vid(f"v{i}", 10000, 3 + i) for i in range(6)] + [vid("new", 90000, 1), vid("old", 90000, 45)]
        res = outliers.score_creator(vids, NOW)
        self.assertEqual(res.outliers, [])
        self.assertEqual(res.too_new, 1)

    def test_not_enough_videos_is_reported_not_guessed(self):
        res = outliers.score_creator([vid(f"v{i}", 10000, 3 + i) for i in range(3)], NOW)
        self.assertIn("not enough videos", res.skipped_reason)
        self.assertEqual(res.scored, [])

    def test_duplicate_rows_count_once_with_newest_views(self):
        vids = [vid(f"v{i}", 10000, 3 + i) for i in range(6)] + [vid("dup", 30000, 4), vid("dup", 31000, 4)]
        res = outliers.score_creator(vids, NOW)
        self.assertEqual(len(res.scored), 7)
        self.assertEqual(res.outliers[0].video.views, 31000)

    def test_apify_row_mapping_skips_unusable_rows(self):
        ok = {"url": "u", "ownerUsername": "a", "timestamp": "2026-12-20T10:00:00.000Z", "videoPlayCount": 5}
        self.assertIsNotNone(outliers.video_from_apify(ok))
        self.assertIsNone(outliers.video_from_apify({**ok, "videoPlayCount": None}))
        self.assertIsNone(outliers.video_from_apify({**ok, "timestamp": "not a date"}))
        self.assertEqual(outliers.video_from_apify({**ok, "videoPlayCount": None, "videoViewCount": 7}).views, 7)

    def test_threshold_from_settings(self):
        vids = [vid(f"v{i}", 10000, 3 + i) for i in range(6)] + [vid("b", 25000, 5)]
        self.assertEqual(outliers.score_creator(vids, NOW).outliers, [])
        self.assertEqual(len(outliers.score_creator(vids, NOW, {"outlier_threshold": 2}).outliers), 1)


class Citations(unittest.TestCase):
    studies = [{"pmid": "123"}, {"pmid": "456"}]

    def test_pass_when_all_claims_cite_returned_studies(self):
        self.assertEqual(research.check_citations({"claims": [{"claim": "x", "pmid": "123"}]}, self.studies), [])

    def test_flags_unknown_or_missing_source(self):
        p = research.check_citations({"claims": [{"claim": "x", "pmid": "999"}, {"claim": "y", "pmid": ""}]}, self.studies)
        self.assertEqual(len(p), 2)

    def test_flags_empty_claims_list(self):
        self.assertEqual(len(research.check_citations({"claims": []}, self.studies)), 1)

    def test_shape_check(self):
        good = {"verbal_hooks": ["a", "b", "c"], "script": "s", "caption": "c", "cta": "x"}
        self.assertEqual(writer.check_shape(good), [])
        self.assertTrue(writer.check_shape({**good, "verbal_hooks": ["a"]}))
        self.assertTrue(writer.check_shape({**good, "verbal_hooks": ["a", "b", "word " * 16]}))

    def test_prompt_lists_only_given_studies(self):
        item = {"creator": "a", "platform": "instagram", "views": 1000, "score": 4.0, "caption": "c", "transcript": ""}
        p = writer.build_prompt("voice", item, [{"pmid": "123", "title": "T", "journal": "J", "year": "2024"}])
        self.assertIn("PMID 123", p)
        self.assertIn("<voice_profile>", p)

    def test_schema_is_strict(self):
        self.assertFalse(writer.SCRIPT_SCHEMA["additionalProperties"])
        self.assertIn("claims", writer.SCRIPT_SCHEMA["required"])


class EndToEnd(unittest.TestCase):
    def test_sample_run(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            rc = pipeline.main(["scan", "--offline", str(ROOT / "samples/apify"), "--today", "2026-12-25",
                                "--creators", str(ROOT / "config/creators.csv"), "--out", d])
            self.assertEqual(rc, 0)
            ideas = json.loads((out / "ideas.json").read_text())
            self.assertEqual([i["short_code"] for i in ideas], ["GCSX0", "LLSX0", "MMSX0"])
            report = (out / "outlier-report.md").read_text()
            self.assertIn("1 too new to score yet", report)
            self.assertIn("1 scraped rows had no views", report)
            rc = pipeline.main(["script", "--ideas", str(out / "ideas.json"), "--approve", str(ROOT / "samples/approved.txt"),
                                "--research", str(ROOT / "samples/pubmed/research.json"),
                                "--mock-ai", str(ROOT / "samples/mock-ai"), "--out", d])
            self.assertEqual(rc, 0)
            board = (out / "board-after-scripts.csv").read_text()
            self.assertIn("Scripted", board)
            self.assertIn("Needs review", board)
            self.assertIn("SAMPLE-999", board)

    def test_paused_creator_is_not_scanned(self):
        names = [c["username"] for c in pipeline.load_creators(ROOT / "config/creators.csv")]
        self.assertNotIn("paused.creator.sample", names)


class ScraperQuirks(unittest.TestCase):
    ROW = {"ownerUsername": "coach", "url": "https://www.instagram.com/reel/ABC/", "timestamp": "2026-12-01T10:00:00Z",
           "videoPlayCount": 1000, "likesCount": 50, "commentsCount": 5}

    def test_hidden_like_count_is_not_negative(self):
        v = outliers.video_from_apify({**self.ROW, "likesCount": -1})
        self.assertEqual(v.likes, 0)
        self.assertGreaterEqual(v.engagement_rate, 0)

    def test_counts_sent_as_text_with_commas(self):
        v = outliers.video_from_apify({**self.ROW, "videoPlayCount": "12,500", "commentsCount": "1,020"})
        self.assertEqual((v.views, v.comments), (12500, 1020))

    def test_short_and_decimal_counts(self):
        v = outliers.video_from_apify({**self.ROW, "videoPlayCount": "1.2M", "likesCount": "12.5K",
                                       "commentsCount": "340.0"})
        self.assertEqual((v.views, v.likes, v.comments), (1_200_000, 12_500, 340))
        self.assertIsNone(outliers.video_from_apify({**self.ROW, "videoPlayCount": "n/a"}))

    def test_timestamps_sent_as_text(self):
        want = datetime(2024, 12, 1, 10, tzinfo=timezone.utc)
        for value in ("1733047200", "1733047200000", "2024-12-01 10:00:00 UTC"):
            self.assertEqual(outliers.parse_time(value), want, value)

    def test_epoch_milliseconds_and_bad_timestamps(self):
        ms = int(datetime(2026, 12, 1, 10, tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(outliers.parse_time(ms), datetime(2026, 12, 1, 10, tzinfo=timezone.utc))
        self.assertIsNone(outliers.parse_time(10**20))
        self.assertIsNone(outliers.parse_time(True))


class CreatorsAndApify(unittest.TestCase):
    def test_creators_sheet_accepts_at_names_and_yes(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "creators.csv"
            f.write_text("\ufeffusername,platform,niche,active\n@coach.one,instagram,x,yes\n"
                         "coach.two,instagram,x,FALSE\ncoach.three,instagram,x,\n,instagram,x,TRUE\n",
                         encoding="utf-8")
            names = [c["username"] for c in pipeline.load_creators(f)]
        self.assertEqual(names, ["coach.one", "coach.three"])

    def test_creators_sheet_saved_from_excel_on_windows(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "creators.csv"
            f.write_bytes("username,platform,niche,active\nnutri.josé,instagram,café science,TRUE\n".encode("cp1252"))
            self.assertEqual([c["username"] for c in pipeline.load_creators(f)], ["nutri.josé"])

    def test_apify_token_goes_in_a_header_and_errors_are_readable(self):
        import urllib.error
        from unittest import mock

        seen = {}

        def fake_urlopen(req, timeout):
            seen["url"], seen["auth"] = req.full_url, req.get_header("Authorization")
            raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)

        with mock.patch.object(pipeline.urllib.request, "urlopen", fake_urlopen):
            with self.assertRaises(pipeline.ApifyError) as ctx:
                pipeline.fetch_apify(["coach"], 5, "secret-token")
        self.assertNotIn("secret-token", seen["url"])
        self.assertEqual(seen["auth"], "Bearer secret-token")
        self.assertIn("check APIFY_TOKEN", str(ctx.exception))
        self.assertNotIn("secret-token", str(ctx.exception))


class ReportTable(unittest.TestCase):
    def test_caption_with_line_break_pipe_and_brackets_stays_in_its_cell(self):
        link = pipeline._md_link("Day 3 | CGM test\n[part 2]", "https://www.instagram.com/reel/A(1)/")
        self.assertEqual(link, "[Day 3 \\| CGM test \\[part 2\\]](https://www.instagram.com/reel/A%281%29/)")
        self.assertNotIn("\n", link)


class ScriptStepFailures(unittest.TestCase):
    def test_one_failed_idea_goes_to_review_and_the_others_still_get_scripts(self):
        samples = ROOT / "samples"
        ideas = json.loads((samples / "ideas.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as d:
            mock = Path(d)
            (mock / "GCSX0.json").write_text((samples / "mock-ai" / "GCSX0.json").read_text(encoding="utf-8"),
                                            encoding="utf-8")  # no saved reply for LLSX0
            rows = pipeline.script_ideas(ideas, {"GCSX0", "LLSX0"}, "", research.load_saved(
                samples / "pubmed" / "research.json"), mock)
        by_code = {r["short_code"]: r for r in rows}
        self.assertEqual(by_code["LLSX0"]["Stage"], "Needs review")
        self.assertIn("script step failed: FileNotFoundError", by_code["LLSX0"]["Script check"])
        self.assertIn(by_code["GCSX0"]["Stage"], ("Scripted", "Needs review"))
        self.assertTrue(by_code["GCSX0"]["Script"])


if __name__ == "__main__":
    unittest.main()
