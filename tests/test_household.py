import json
import shutil
import tempfile
import unittest
from pathlib import Path

from homeassistant import bootstrap
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_READ_ONLY, GROUP_ID_USER
from homeassistant.runner import RuntimeConfig


class Household(unittest.IsolatedAsyncioTestCase):
    async def test_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree("custom_components", root / "custom_components")
            (root / "configuration.yaml").write_text(
                "homeassistant:\n  name: Sample\n  time_zone: UTC\n  country: US\n  latitude: 1\n  longitude: 1\n  elevation: 0\n  unit_system: metric\nautomation: !include automations.yaml\nwebsocket_api:\nhttp:\n  server_host: 127.0.0.1\n  server_port: 18391\n"
            )
            existing = {
                "id": "sample",
                "alias": "Example",
                "description": "",
                "triggers": [{"trigger": "time", "at": "08:00:00"}],
                "conditions": [],
                "actions": [
                    {
                        "action": "light.turn_on",
                        "target": {"entity_id": "light.example"},
                    }
                ],
            }
            x = {
                "ids": ["light.example"],
                "when": "Time",
                "time": "09:00",
                "days": ["mon"],
                "power": "Turn on",
                "level": 70,
                "color": "Keep",
                "minutes": 0,
                "fade": 0,
            }
            managed = {
                "id": "osc_light_" + "1" * 24,
                "alias": "Example managed",
                "mode": "single",
                "description": json.dumps(
                    {"owner": "One Stop Routines", "kind": "light", "x": x},
                    separators=(",", ":"),
                ),
                "triggers": [{"trigger": "time", "at": "09:00:00"}],
                "conditions": [{"condition": "time", "weekday": ["mon"]}],
                "actions": [
                    {
                        "action": "light.turn_on",
                        "target": {"entity_id": ["light.example"]},
                        "continue_on_error": True,
                    }
                ],
            }
            import yaml

            path = root / "automations.yaml"
            path.write_text(yaml.safe_dump([existing, managed], sort_keys=False))
            hass = await bootstrap.async_setup_hass(
                RuntimeConfig(config_dir=tmp, skip_pip=True)
            )
            try:
                await hass.async_start()
                await hass.async_block_till_done()
                hass.states.async_set(
                    "light.example", "off", {"supported_color_modes": ["onoff"]}
                )
                a, u, r = [
                    await hass.auth.async_create_user(group, group_ids=[group])
                    for group in [GROUP_ID_ADMIN, GROUP_ID_USER, GROUP_ID_READ_ONLY]
                ]
                self.assertFalse(u.is_admin)
                from homeassistant import config_entries

                flow = await hass.config_entries.flow.async_init(
                    "one_stop_routines", context={"source": config_entries.SOURCE_USER}
                )
                result = await hass.config_entries.flow.async_configure(
                    flow["flow_id"], {}
                )
                self.assertEqual(result["type"], "create_entry")
                await hass.async_block_till_done()
                service = hass.data["one_stop_routines"]
                import aiohttp
                from homeassistant.components import frontend

                endpoint = "/one_stop_routines/one-stop-cards.js?v=1.0.0"
                modules = hass.data[frontend.DATA_EXTRA_MODULE_URL]
                self.assertIn(endpoint, modules.urls)
                async with (
                    aiohttp.ClientSession() as session,
                    session.get("http://127.0.0.1:18391" + endpoint) as response,
                ):
                    self.assertEqual(response.status, 200)
                    self.assertEqual(
                        await response.read(),
                        Path(
                            "custom_components/one_stop_routines/one-stop-cards.js"
                        ).read_bytes(),
                    )
                entry_id = hass.config_entries.async_entries("one_stop_routines")[
                    0
                ].entry_id
                self.assertTrue(await hass.config_entries.async_unload(entry_id))
                self.assertNotIn(endpoint, modules.urls)
                await hass.config_entries.async_setup(entry_id)
                self.assertIn(endpoint, modules.urls)
                service = hass.data["one_stop_routines"]

                async def call(user, op="list", **args):
                    return await service.request(user, op, args)

                self.assertEqual(await call(r), [])
                rows = await call(u)
                self.assertEqual([v["config"]["id"] for v in rows], [managed["id"]])
                row = rows[0]
                with self.assertRaises(ValueError):
                    await call(u, "share", key="sample", shared=True)
                await call(a, "share", key="sample", shared=True, original=existing)
                items = await call(u)
                self.assertEqual(len(items), 2)
                item = next(v for v in items if v["config"]["id"] == "sample")
                args = {
                    "key": "sample",
                    "revision": item["revision"],
                    "changes": {"at": "10:00:00"},
                }
                with self.assertRaises(ValueError):
                    await call(r, "edit", **args)
                with self.assertRaises(ValueError):
                    await call(u, "edit", **{**args, "changes": {"actions": []}})
                await call(u, "edit", **args)
                with self.assertRaises(ValueError):
                    await call(u, "edit", **args)
                self.assertEqual(
                    yaml.safe_load(path.read_text())[0]["triggers"][0]["at"], "10:00:00"
                )
                await call(a, "share", key="sample", shared=False)
                self.assertEqual(len(await call(u)), 1)
                args = {"key": managed["id"], "revision": row["revision"]}
                with self.assertRaises(ValueError):
                    await call(
                        u, "edit", **args, changes={"x": dict(x, ids=["light.other"])}
                    )
                await call(u, "edit", **args, changes={"x": dict(x, time="11:00")})
                self.assertEqual(
                    yaml.safe_load(path.read_text())[1]["triggers"][0]["at"], "11:00:00"
                )
                self.assertEqual(len(await call(u)), 1)
            finally:
                await hass.async_stop(force=True)
