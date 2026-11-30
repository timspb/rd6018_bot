"""Readable Telegram functional pair worksheet using one canonical review writer."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from pathlib import Path
import tempfile
import unittest

import database
from battery_registry import init_battery_registry, upsert_battery, latest_service_review
from pb_domain import BatteryIdentity, BatteryChemistry
from application.functional_pair_named_input import WORKSHEET_HELP, parse_named_functional_pair
from tests.test_d08_functional_pair_operator import NOW, parsed, _Router


FORM = """АКБ: functional-72
Показатель: ёмкость
Метод: method:C20-complete
Подготовка: prep:standard
Значение до: 40
Погрешность до: 1
Дата до: 2026-11-20T12:00:00Z
Температура до: 25
Источник до: test:before
Протокол до: да
Значение после: 49
Погрешность после: 1
Дата после: 2026-11-25T12:00:00Z
Температура после: 25
Источник после: test:after
Протокол после: да
Завершение обслуживания: 2026-11-22T12:00:00Z
Источник обслуживания: treatment:finish
Минимальный прирост: 3
Порог пригодности: 45
Допуск температуры: 2
Основание оценки: reviewer:operator1"""


class NamedPairTests(unittest.TestCase):
    def test_scientific_evidence_equal_to_canonical_legacy_input(self):
        self.assertEqual(parse_named_functional_pair(FORM, now_s=NOW), parsed())
        self.assertIn("Показатель: ёмкость", WORKSHEET_HELP)
        self.assertNotIn("|", WORKSHEET_HELP)

    def test_duplicate_missing_and_unknown_fields_refused(self):
        for changed in (
            FORM + "\nАКБ: other",
            FORM.replace("Метод: method:C20-complete\n", ""),
            FORM.replace("Показатель: ёмкость", "Показатель: unknown"),
            FORM.replace("Протокол до: да", "Протокол до: maybe"),
            FORM.replace("Источник после: test:after", "Источник после: -"),
            FORM.replace("Дата после: 2026-11-25T12:00:00Z",
                         "Дата после: 2026-12-05T12:00:00Z"),
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                parse_named_functional_pair(changed, now_s=NOW)


class NamedPairTelegramTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.folder = tempfile.TemporaryDirectory()
        self.old = database.DB_PATH
        database.DB_PATH = str(Path(self.folder.name) / "battery.db")
        await init_battery_registry()
        self.battery = BatteryIdentity("functional-72", BatteryChemistry.EFB,
                                       72., "Maker", "Model")
        await upsert_battery(self.battery, updated_at=1000.)
        from runtime.ui.telegram.functional_pair_route import install_functional_pair_route
        self.app = SimpleNamespace(
            router=_Router(),
            charge_controller=SimpleNamespace(is_active=False),
            _check_chat_and_respond=AsyncMock(return_value=True),
            hass=SimpleNamespace(writes=[]),
        )
        install_functional_pair_route(self.app)
        self.handler = self.app.router.handlers["_record_functional_pair"]

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH = self.old
        self.folder.cleanup()

    async def test_real_route_accepts_multiline_form_without_json(self):
        help_answer = AsyncMock()
        await self.handler(SimpleNamespace(text="/battery_pair", answer=help_answer))
        self.assertIn("Заполните бланк", help_answer.await_args.args[0])
        answer = AsyncMock()
        with patch("runtime.ui.telegram.functional_pair_route.time.time", return_value=NOW):
            await self.handler(SimpleNamespace(text="/battery_pair\n" + FORM,
                                               answer=answer))
        self.assertIn("SUPPORTED", answer.await_args.args[0])
        current = await latest_service_review("functional-72")
        self.assertEqual(current.evidence.functional_comparison, parsed())
        self.assertEqual(self.app.hass.writes, [])
        again = AsyncMock()
        with patch("runtime.ui.telegram.functional_pair_route.time.time", return_value=NOW + 1):
            await self.handler(SimpleNamespace(text="/battery_pair\n" + FORM,
                                               answer=again))
        self.assertEqual((await latest_service_review("functional-72")).review_id,
                         current.review_id)


if __name__ == "__main__":
    unittest.main()
