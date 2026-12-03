"""D34.29: preview displays actual D18 branches, not a fictional linear plan."""
from __future__ import annotations

from copy import deepcopy
from unittest import TestCase

from runtime.charge.programs.research_program_schema import (
    validate_research_program,
)
from runtime.ui.telegram.research_program_preview import (
    preview_research_program,
)
from tests.test_d34_post_normal_function_branch import (
    conditional_original_post_normal,
)
from tests.test_d34_research_program_browser import simple_doc


class BranchAwareProgramPreview(TestCase):
    def test_function_after_model_normal_shows_two_real_programme_branches(self):
        pinned=validate_research_program(conditional_original_post_normal())
        display=preview_research_program(pinned)
        self.assertIn("Ветвь по умолчанию",display)
        self.assertIn(
            "Диагностика → Штатный заряд 1 → Анализ 1 → Итог",display)
        self.assertIn("Ветви по результатам анализа",display)
        self.assertIn(
            "не подтверждена достаточная функция после заряда",display)
        self.assertIn(
            "DESULF → Отдых 1 → Анализ 2 → Штатный заряд 2 → Отдых 2 → Итог",
            display)
        self.assertNotIn(
            "Анализ 1 → DESULF",display.split("Ветви по результатам анализа")[0])
        self.assertIn("Это варианты исполнения, а не все обязательные этапы",
                      display)
        self.assertNotIn("Выбор метода не разрешает включение оборудования.",
                         display)

    def test_linear_programme_has_one_route_not_fake_alternatives(self):
        doc=validate_research_program(simple_doc("ordinary","battery-a"))
        display=preview_research_program(doc)
        self.assertIn("Диагностика → Анализ → Итог",display)
        self.assertIn("Развилок нет.",display)

    def test_callback_render_escapes_all_user_controlled_labels(self):
        doc=validate_research_program(simple_doc("ordinary","battery-a"))
        doc["id"]="<script>&bad"
        doc["purpose"]="<unsafe>&value"
        display=preview_research_program(doc)
        self.assertIn("&lt;script&gt;&amp;bad",display)
        self.assertIn("&lt;unsafe&gt;&amp;value",display)
        self.assertNotIn("<script>",display)
        self.assertNotIn("<unsafe>",display)

    def test_repeated_fallback_route_bounded_without_inventing_ending(self):
        doc=validate_research_program(simple_doc("loop","battery-a"))
        doc["stages"][1]["transitions"]=[{"to":"review"}]
        rendered=preview_research_program(doc)
        self.assertIn("Анализ → ↻",rendered)
        self.assertNotIn("Анализ → Итог",rendered)

    def test_unknown_branch_still_displays_condition_without_claiming_result(self):
        doc=validate_research_program(simple_doc("branch","battery-a"))
        doc["stages"][1]["transitions"]=[
            {"to":"review","when":{
                "field":"voltage_v","source":"native_rd",
                "op":"gte","value":12.5,"max_gap_s":5.,
            }},
            {"to":"disposition"},
        ]
        rendered=preview_research_program(doc)
        self.assertIn("опубликованное условие",rendered)
        self.assertIn("↳ Анализ → Итог",rendered)
        self.assertIn("Ветвь по умолчанию",rendered)

    def test_does_not_mutate_original_pinned_programme(self):
        doc=validate_research_program(conditional_original_post_normal())
        saved=deepcopy(doc)
        preview_research_program(doc)
        self.assertEqual(doc,saved)


if __name__=="__main__":
    import unittest
    unittest.main()
