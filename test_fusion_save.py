from dataclasses import dataclass
import unittest
from fusion_save import BASE, ADDITIONAL, BUILD, VERSION, compatible_layout

@dataclass(frozen=True)
class Layout:
    taker_markers: tuple = BASE
    taker_list_count: int = 10

class FusionLayout(unittest.TestCase):
    def test_exact_layout_only(self):
        old = Layout()
        new = compatible_layout(old, 27, BUILD, VERSION)
        self.assertEqual(new.taker_markers, (*BASE, ADDITIONAL))
        self.assertEqual(old.taker_markers, BASE)
        self.assertEqual(new.taker_list_count, old.taker_list_count)

    def test_other_versions_builds_schemas_unchanged(self):
        old = Layout()
        for schema, build, version in [(26, BUILD, VERSION), (27, "other", VERSION), (27, BUILD, "0.24.0")]:
            self.assertIs(compatible_layout(old, schema, build, version), old)

    def test_changed_grammar_unchanged(self):
        for old in (Layout((b"other",)), Layout(BASE, 9), Layout((*BASE, ADDITIONAL))):
            self.assertIs(compatible_layout(old, 27, BUILD, VERSION), old)

if __name__ == "__main__":
    unittest.main()
