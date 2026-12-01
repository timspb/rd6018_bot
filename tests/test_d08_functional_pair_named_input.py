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
Заряд до: synthetic:charge-before
Отдых до: synthetic:rest-before
Завершение подготовки до: 2026-11-19T12:00:00Z
Значение после: 49
Погрешность после: 1
Дата после: 2026-11-25T12:00:00Z
Температура после: 25
Источник после: test:after
Протокол после: да
Заряд после: synthetic:charge-after
Отдых после: synthetic:rest-after
Завершение подготовки после: 2026-11-24T12:00:00Z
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

    def test_capacity_requires_independent_charge_and_rest_witnesses(self):
        for changed in (
            FORM.replace("Заряд до: synthetic:charge-before\n", ""),
            FORM.replace("Отдых после: synthetic:rest-after\n", ""),
            FORM.replace("Заряд после: synthetic:charge-after", "Заряд после: synthetic:charge-before"),
            FORM.replace("Завершение подготовки до: 2026-11-19T12:00:00Z",
                         "Завершение подготовки до: 2026-11-21T12:00:00Z"),
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                parse_named_functional_pair(changed, now_s=NOW)

    def test_duplicate_missing_and_unknown_fields_refused(self):
        for changed in (
            FORM.replace("method:C20-complete", "..."),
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

    async def test_known_battery_id_returns_prefilled_blank_copyable_worksheet(self):
        from runtime.ui.telegram.functional_pair_worksheet import render_registered_pair_worksheet
        template=render_registered_pair_worksheet("functional-72")
        self.assertIn("/battery_pair\n",template)
        self.assertIn("\u0410\u041a\u0411: functional-72",template)
        self.assertIn("\u0417\u043d\u0430\u0447\u0435\u043d\u0438\u0435 \u0434\u043e: ...",template)
        self.assertNotIn("2026-11-20T12:00:00Z",template)
        answer=AsyncMock()
        await self.handler(SimpleNamespace(text="/battery_pair functional-72",
                                           answer=answer))
        self.assertEqual(answer.await_args.args[0],template)
        self.assertIsNone(await latest_service_review("functional-72"))
        self.assertEqual(self.app.hass.writes,[])
        self.app.charge_controller.is_active=True
        another=AsyncMock()
        await self.handler(SimpleNamespace(text="/battery_pair functional-72",
                                           answer=another))
        self.assertEqual(another.await_args.args[0],template)

    async def test_unknown_battery_never_exposes_unverified_template(self):
        answer=AsyncMock()
        await self.handler(SimpleNamespace(text="/battery_pair not-registered",
                                           answer=answer))
        self.assertIn("\u0410\u041a\u0411",answer.await_args.args[0])
        self.assertNotIn("/battery_pair\n",answer.await_args.args[0])
        self.assertIsNone(await latest_service_review("functional-72"))

    async def test_existing_battery_selection_can_supply_id_without_persistence(self):
        fake=SimpleNamespace(identity=self.battery)
        answer=AsyncMock()
        with patch("runtime.ui.telegram.battery_selection.selected_battery_for_user",
                   return_value=fake):
            await self.handler(SimpleNamespace(text="/battery_pair",
                from_user=SimpleNamespace(id=20),answer=answer))
        self.assertIn("\u0410\u041a\u0411: functional-72",answer.await_args.args[0])
        self.assertIsNone(await latest_service_review("functional-72"))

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
