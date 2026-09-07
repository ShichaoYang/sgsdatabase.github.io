import unittest
from catalogue import canonical_general, fields, file_identity, merge_records, valid_image
from wiki_client import WikiClient


def row(server, skin="龙腾虎跃", general="关羽", artist="画师甲", url="https://example.com/a.png", sha="one"):
    return {"serverCode": server, "pageName": skin + "*" + general, "skinName": skin,
            "generalName": general, "canonicalGeneral": general, "quality": "史诗", "artist": artist,
            "faction": "蜀", "isDefaultSkin": False, "releaseDate": "2025-01-02T00:00:00Z",
            "images": [{"url": url, "fileName": skin + "-" + general + "-静态.png", "sha1": sha,
                        "width": 574, "height": 761, "uploadedAt": "2025-02-03T00:00:00Z",
                        "serverCode": server, "sourceUrl": "https://example.com/source"}],
            "sourceUrl": "https://example.com/source"}


class CatalogueTests(unittest.TestCase):
    def test_nested_template_fields_do_not_leak_dialogue(self):
        data, _ = fields("{{皮肤|皮肤名=测试|画师=[[画师甲]]|台词={{台词|画师=不应混入|内容=杀}}|品质=史诗}}")
        self.assertEqual(data["画师"], "画师甲")
        self.assertEqual(data["品质"], "史诗")

    def test_divine_and_demonic_identities_stay_distinct(self):
        known = {"刘备", "关羽", "赵云", "神赵云", "魔关羽", "乐进"}
        self.assertEqual(canonical_general("威刘备", known), "刘备")
        self.assertEqual(canonical_general("神赵云", known), "神赵云")
        self.assertEqual(canonical_general("魔关羽", known), "魔关羽")
        self.assertEqual(canonical_general("乐进", known), "乐进")

    def test_classic_forms_remain_distinct(self):
        known = {"势魏延", "魏延", "曹操"}
        self.assertEqual(file_identity("势魏延-使命成功形态-经典形象.jpg", known), ("经典形象（使命成功形态）", "势魏延", True))
        self.assertEqual(file_identity("曹操-界限突破-经典形象.png", known), ("界限突破", "曹操", True))

    def test_no_portraits_or_upload_placeholders(self):
        for name in ("点击上传.png", "关羽-头像.png", "关羽-动态.gif"):
            self.assertFalse(valid_image({"name": name, "width": 500, "height": 700, "url": "https://example.com/a.png"}))

    def test_skin_template_comments_and_multiform_variants(self):
        for name in ("皮肤<!-- 说明 -->", "皮肤/多形态", "皮肤/测试"):
            data, templates = fields("{{" + name + "|皮肤名=狂志吞天|所属武将=势魏延|画师=张克}}")
            self.assertIn("皮肤", templates)
            self.assertEqual(data["画师"], "张克")

    def test_irregular_static_filenames(self):
        known = {"神郭嘉", "势太史慈", "徐氏", "孙策", "姜维"}
        for name, expected in [
            ("倚星折月-神郭嘉(至臻)-静态.jpg", ("倚星折月", "神郭嘉", False)),
            ("义凌万象-势太史慈-双戟.jpg", ("义凌万象", "势太史慈", False)),
            ("战场绝版-徐氏-静态(S19).png", ("战场绝版", "徐氏", False)),
            ("傲凌绝顶-孙策-主公-经典形象.png", ("傲凌绝顶", "孙策", False)),
            ("姜维（守卫剑阁2026-形态1）-经典形象.png", ("经典形象（守卫剑阁2026-形态1）", "姜维", True)),
        ]:
            self.assertEqual(file_identity(name, known), expected)

    def test_merge_preserves_servers_and_art_variants(self):
        merged = merge_records([row("sgs"), row("msgs"), row("sgsol", artist="画师乙", sha="two", url="https://example.com/b.png")])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["serverCodes"], ["sgs", "msgs", "sgsol"])
        self.assertEqual(len(merged[0]["sources"]), 3)
        self.assertEqual(len(merged[0]["images"]), 2)
        self.assertEqual(merged[0]["artists"], ["画师乙", "画师甲"])

    def test_namesake_skins_on_different_generals_are_not_merged(self):
        self.assertEqual(len(merge_records([row("sgs"), row("msgs", general="神关羽")])), 2)

    def test_image_continuation_keeps_all_pages_and_aliases(self):
        class FakeWiki(WikiClient):
            def __init__(self):
                super().__init__("sgs", delay=0)
                self.calls = []

            def get(self, **params):
                self.calls.append(params)
                if len(self.calls) == 1:
                    return {"continue": {"continue": "||", "imcontinue": "42|second"},
                            "query": {"redirects": [{"from": "Alias", "to": "Skin"}],
                                      "pages": [{"title": "Skin", "revisions": [{"slots": {"main": {"content": "raw"}}, "timestamp": "2025-01-01", "revid": 42}], "images": [{"title": "文件:one.png"}]}]}}
                return {"query": {"pages": [{"title": "Skin", "images": [{"title": "文件:two.png"}]}]}}
        wiki = FakeWiki()
        snapshot = wiki.pages(["Skin", "Alias"])
        self.assertEqual(wiki.calls[1]["imcontinue"], "42|second")
        self.assertEqual(snapshot["aliases"]["Alias"], "Skin")
        self.assertEqual(snapshot["pages"]["Skin"]["images"], ["文件:one.png", "文件:two.png"])
        self.assertEqual(snapshot["pages"]["Skin"]["raw"], "raw")


if __name__ == "__main__":
    unittest.main()
