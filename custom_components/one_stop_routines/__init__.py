"""Local household editing of authorized Home Assistant schedules."""

import asyncio
import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path

import yaml
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import frontend, websocket_api
from homeassistant.components.automation.config import async_validate_config_item
from homeassistant.components.http import StaticPathConfig
from homeassistant.config import AUTOMATION_CONFIG_PATH
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration
from homeassistant.util.file import write_utf8_file_atomic

from .rules import is_owned, require, simple, single, targets, update

DOMAIN = "one_stop_routines"


def revision(c):
    return hashlib.sha256(
        json.dumps(c, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def read(path):
    require(path.is_file() and not path.is_symlink())
    raw = path.read_bytes()
    text = raw.decode()
    require(
        not any(
            isinstance(
                t,
                (yaml.tokens.TagToken, yaml.tokens.AliasToken, yaml.tokens.AnchorToken),
            )
            for t in yaml.scan(text)
        )
    )
    items = yaml.safe_load(text) or []
    require(isinstance(items, list) and all(isinstance(c, dict) for c in items))
    ids = [c["id"] for c in items if "id" in c]
    require(len(set(ids)) == len(ids))
    return raw, items


def replace(path, raw, items, index, new):
    # Only rewrite the selected block, never serialize the rest of the file.
    text = raw.decode()
    tree = yaml.compose(text, Loader=yaml.SafeLoader)
    require(
        isinstance(tree, yaml.SequenceNode)
        and not tree.flow_style
        and tree.start_mark.column == 0
    )
    starts = [v.start_mark.index for v in tree.value]
    start = starts[index]
    end = starts[index + 1] if index + 1 < len(starts) else len(text)
    require(
        text[start - 2 : start] == "- "
        and (end == len(text) or text[end - 2 : end] == "- ")
    )
    if index + 1 < len(starts):
        end -= 2
    result = (
        text[: start - 2]
        + yaml.safe_dump([new], sort_keys=False, allow_unicode=True)
        + text[end:]
    )
    expected = items.copy()
    expected[index] = new
    require(
        yaml.safe_load(result) == expected
        and not path.is_symlink()
        and path.read_bytes() == raw
    )
    write_utf8_file_atomic(str(path), result, private=True)
    require(path.read_bytes() == result.encode())


class Household:
    def __init__(self, hass, entry):
        self.hass = hass
        self.lock = asyncio.Lock()
        self.store = Store(hass, 1, DOMAIN + "." + entry.entry_id)
        self.path = Path(hass.config.path(AUTOMATION_CONFIG_PATH))
        self.shared = {}

    async def persist(self, shares):
        await self.store.async_save(shares)
        self.shared = shares

    def inspect(self, user, c, states):
        key = c["id"]
        require(isinstance(key, str) and re.fullmatch("[a-zA-Z0-9_-]+", key))
        st = states[key]
        require(
            st.state in ("on", "off")
            and user.permissions.check_entity(st.entity_id, POLICY_READ)
        )
        owned = is_owned(self.hass, c)
        if not owned:
            simple(c)
        ids = targets(single(c, "actions"))
        for entity in ids:
            require(
                self.hass.states.get(entity)
                and all(
                    user.permissions.check_entity(entity, p)
                    for p in (POLICY_READ, POLICY_CONTROL)
                )
            )
        rev = revision(c)
        shared = self.shared.get(key) == rev
        require(user.is_admin or owned or shared)
        return {
            "config": c,
            "revision": rev,
            "shared": shared,
            "owned": owned,
            "entity": st.entity_id,
            "state": st.state,
        }

    async def request(self, user, op, args):
        async with self.lock:
            h = self.hass
            require(
                h.data.get(DOMAIN) is self
                and user.is_active
                and not user.system_generated
            )
            key = args.get("key")
            shares = self.shared.copy()
            if op == "share":
                require(
                    user.is_admin
                    and type(args["shared"]) is bool
                    and isinstance(key, str)
                )
                if not args["shared"]:
                    shares.pop(key, None)
                    await self.persist(shares)
                    return True
            raw, items = await h.async_add_executor_job(read, self.path)
            states = {
                s.attributes.get("id"): s for s in h.states.async_all("automation")
            }
            if op == "list":
                rows = []
                for c in items:
                    try:
                        rows.append(self.inspect(user, c, states))
                    except (
                        ValueError,
                        TypeError,
                        KeyError,
                        AttributeError,
                        IndexError,
                    ):
                        continue
                return rows
            require(op in ("share", "edit") and isinstance(key, str))
            indices = [i for i, c in enumerate(items) if c.get("id") == key]
            require(len(indices) == 1)
            i = indices[0]
            c = items[i]
            row = self.inspect(user, c, states)
            if op == "share":
                require(not row["owned"] and args["original"] == c)
                shares[key] = row["revision"]
                await self.persist(shares)
                return True
            require(
                args["revision"] == row["revision"]
                and isinstance(args["changes"], dict)
            )
            new = update(h, c, row["owned"], args["changes"])
            require(new != c)
            await async_validate_config_item(h, key, deepcopy(new))
            st = h.states.get(row["entity"])
            require(
                st
                and st.attributes.get("id") == key
                and st.state == row["state"]
                and st.attributes.get("current") == 0
            )
            require(h.data.get(DOMAIN) is self and user.is_active)
            self.inspect(user, c, {key: st})
            await h.async_add_executor_job(replace, self.path, raw, items, i, new)
            await h.services.async_call(
                "automation", "reload", {"id": key}, blocking=True
            )
            require(h.states.get(row["entity"]).state == row["state"])
            if not row["owned"]:
                shares[key] = revision(new)
                await self.persist(shares)
            return True


@websocket_api.websocket_command({"type": DOMAIN + "/request", "op": str, "args": dict})
@websocket_api.async_response
async def handle(hass, connection, msg):
    try:
        result = await hass.data[DOMAIN].request(
            connection.user, msg["op"], msg["args"]
        )
    except Exception:  # noqa: BLE001 - return a uniform error without exposing private data
        connection.send_error(
            msg["id"],
            "not_confirmed",
            "Unavailable, changed or not permitted. Reopen and verify before retrying.",
        )
        return
    connection.send_result(msg["id"], result)


async def async_setup(hass, config):
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                "/one_stop_routines/one-stop-cards.js",
                str(Path(__file__).with_name("one-stop-cards.js")),
                False,
            )
        ]
    )
    websocket_api.async_register_command(hass, handle)
    return True


async def async_setup_entry(hass, entry):
    service = Household(hass, entry)
    service.shared = await service.store.async_load() or {}
    version = (await async_get_integration(hass, DOMAIN)).version
    url = f"/one_stop_routines/one-stop-cards.js?v={version}"
    frontend.add_extra_js_url(hass, url)
    entry.async_on_unload(lambda: frontend.remove_extra_js_url(hass, url))
    hass.data[DOMAIN] = service
    return True


async def async_unload_entry(hass, entry):
    async with hass.data[DOMAIN].lock:
        hass.data.pop(DOMAIN)
    return True


async def async_remove_entry(hass, entry):
    await Household(hass, entry).store.async_remove()
