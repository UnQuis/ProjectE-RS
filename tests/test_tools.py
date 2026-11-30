import json
import tempfile
import unittest
from pathlib import Path

from tools.check_gameplay import parse_emc, parse_recipes
from tools.check_resources import unique_object, validate_emc_map, validate_recipe
from tools.check_manifest import validate as validate_manifest


class ResourceChecks(unittest.TestCase):
    def test_duplicate_json_keys_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            unique_object([("id", "minecraft:stone"), ("id", "minecraft:dirt")])

    def test_emc_map_rejects_negative_and_malformed_values(self):
        errors = validate_emc_map({
            "values": {"minecraft:stone": -1, "bad id": 2}, "remove": [],
        }, Path("emc.json"))
        self.assertEqual(len(errors), 2)

    def test_shaped_recipe_requires_matching_key(self):
        errors = validate_recipe({
            "type": "minecraft:crafting_shaped", "pattern": ["AA", " B"],
            "key": {"A": {"item": "minecraft:stone"}},
            "result": {"id": "projecte:dark_matter", "count": 1},
        }, Path("recipe.json"))
        self.assertTrue(any("key mismatch" in error for error in errors))

    def test_shapeless_recipe_accepts_item_and_tag_ingredients(self):
        errors = validate_recipe({
            "type": "minecraft:crafting_shapeless",
            "ingredients": [{"item": "minecraft:stone"}, {"tag": "minecraft:logs"}],
            "result": {"id": "projecte:alchemical_coal"},
        }, Path("recipe.json"))
        self.assertEqual(errors, [])


class GameplayChecks(unittest.TestCase):
    def test_emc_parser_reads_canonical_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "src/emc.rs"
            path.parent.mkdir(parents=True)
            path.write_text(
                'const CANONICAL_VALUES: &[(&str, u64)] = &[\n'
                '    ("minecraft:stone", 1),\n'
                '    ("projecte:dark_matter", 16_384),\n'
                '];\n'
            )
            values, errors = parse_emc(root)
        self.assertEqual(errors, [])
        self.assertEqual(values, {
            "minecraft:stone": 1, "projecte:dark_matter": 16384,
        })

    def test_emc_parser_rejects_invalid_ids_and_non_positive_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "src/emc.rs"
            path.parent.mkdir(parents=True)
            path.write_text(
                'const CANONICAL_VALUES: &[(&str, u64)] = &[\n'
                '    ("bad id", 1),\n'
                '    ("minecraft:stone", 0),\n'
                '];\n'
            )
            _, errors = parse_emc(root)
        self.assertTrue(any("invalid EMC item id" in error for error in errors))
        self.assertTrue(any("must be positive" in error for error in errors))

    def test_recipe_parser_checks_pattern_key_and_catalogue(self):
        source = """
            const STONE: &str = "minecraft:stone";
            const DIRT: &str = "minecraft:dirt";
            const TABLE: &str = "projecte:table";
            const CATALYST_RECIPES: &[&str] = &["table"];
            const SHAPED: &[ShapedRecipe] = &[
                ShapedRecipe {
                    name: "table", pattern: ["SSS", "SDS", "SSS"],
                    key: &[('S', STONE), ('D', DIRT)], result: TABLE, count: 1,
                },
            ];
        """
        recipes, errors, catalysts = parse_recipes(source)
        self.assertEqual(errors, [])
        self.assertEqual(catalysts, ["table"])
        self.assertEqual(recipes[0]["result"], "projecte:table")


class ManifestChecks(unittest.TestCase):
    def test_manifest_workflow_and_cargo_pin_must_match(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ".github/workflows").mkdir(parents=True)
            (root / ".horizon/sdk/api/crates/horizon-mod-api").mkdir(parents=True)
            revision, mixins = "a" * 40, "c" * 40
            (root / "horizon-mod.toml").write_text(
                'id="projecte"\nversion="0.1.0"\napi="0.2"\n'
                '[native]\ngame="26.3"\nhorizon="' + revision + '"\n'
                'mixins="' + mixins + '"\n'
            )
            compatible = {
                "horizon_revision": revision,
                "horizon_mixins_revision": mixins,
                "mixin_schema": 6,
            }
            (root / "compatibility.json").write_text(json.dumps(compatible))
            (root / "Cargo.toml").write_text(
                '[package]\nname="mod-projecte"\nversion="0.1.0"\n'
                '[dependencies]\nmod_api={package="horizon-mod-api",'
                'path=".horizon/sdk/api/crates/horizon-mod-api"}\n'
            )
            workflow = root / ".github/workflows/rust.yml"
            workflow.write_text(
                'revision=$(python3 -c "horizon-mod.toml")\n'
                'releases/download/sdk-' + revision + '/api-source.tar.xz\n'
            )
            self.assertEqual(validate_manifest(root), [])
            compatible["horizon_revision"] = "b" * 40
            (root / "compatibility.json").write_text(json.dumps(compatible))
            self.assertTrue(any(
                "horizon_revision" in error for error in validate_manifest(root)
            ))


if __name__ == "__main__":
    unittest.main()
