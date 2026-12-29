"""Small allowlist of editable schedules. Never accept YAML or actions from members."""

import json
import re
from copy import deepcopy

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
CLOCK = r"(?:[01]\d|2[0-3]):[0-5]\d"
COLORS = {
    "Warm": [255, 179, 107],
    "White": [255, 255, 255],
    "Blue": [91, 156, 255],
    "Pink": [255, 107, 169],
}


def require(test):
    if not test:
        raise ValueError("Unsupported or changed routine")


def days(v):
    require(
        type(v) is list
        and 1 <= len(v) <= 7
        and all(d in DAYS for d in v)
        and len(set(v)) == len(v)
    )


def targets(seq):
    ids = []
    for action in seq:
        if "delay" in action:
            continue
        v = action["target"]["entity_id"]
        ids.extend(v if isinstance(v, list) else [v])
    require(
        0 < len(ids) <= 128
        and all(re.fullmatch(r"(light|cover|switch)\.[a-z0-9_]+", k) for k in ids)
    )
    return set(ids)


def managed(hass, c, x):
    kind = c["id"].split("_")[1]
    cover = kind == "cover"
    require(
        set(x)
        == {"ids", "when", "time", "days", "power", "level", "color", "minutes", "fade"}
    )
    ids = x["ids"]
    require(type(ids) is list and 1 <= len(ids) <= 64 and len(ids) == len(set(ids)))
    days(x["days"])
    require(
        re.fullmatch(CLOCK, x["time"]) and x["when"] in ("Time", "Sunrise", "Sunset")
    )
    require(x["power"] in ("Turn on", "Turn off") and x["color"] in ("Keep", *COLORS))
    level = x["level"]
    fade = x["fade"]
    minutes = x["minutes"]
    require(
        all(type(n) is int for n in (level, fade, minutes))
        and fade in (0, 5, 15, 30)
        and minutes in (0, 5, 15, 30, 60)
    )
    t = (
        {"trigger": "time", "at": x["time"] + ":00"}
        if x["when"] == "Time"
        else {"trigger": "sun", "event": x["when"].lower()}
    )
    seq = []
    if cover:
        require(
            level in (0, 25, 50, 75, 100)
            and all(
                re.fullmatch(r"cover\.[a-z0-9_]+", k)
                and hass.states.get(k).attributes.get("supported_features", 0)
                & {0: 2, 100: 1}.get(level, 4)
                for k in ids
            )
        )
        a = {
            "action": {0: "cover.close_cover", 100: "cover.open_cover"}.get(
                level, "cover.set_cover_position"
            ),
            "target": {"entity_id": ids},
        }
        if level % 100:
            a["data"] = {"position": level}
        seq.append(a)
    else:
        require(level in (10, 30, 70, 100))

        def append(on):
            for k in ids:
                require(re.fullmatch(r"(light|switch)\.[a-z0-9_]+", k))
                domain = k.split(".")[0]
                attrs = hass.states.get(k).attributes if domain == "light" else {}
                modes = set(attrs.get("supported_color_modes", []))
                data = {}
                if on and modes - {"unknown", "onoff"}:
                    data["brightness_pct"] = level
                    if (
                        modes & {"xy", "hs", "rgb", "rgbw", "rgbww"}
                        and x["color"] in COLORS
                    ):
                        data["rgb_color"] = COLORS[x["color"]]
                if fade and attrs.get("supported_features", 0) & 32:
                    data["transition"] = fade
                a = {
                    "action": domain + (".turn_on" if on else ".turn_off"),
                    "target": {"entity_id": [k]},
                    "continue_on_error": True,
                }
                if data:
                    a["data"] = data
                seq.append(a)

        append(x["power"] == "Turn on")
        if x["power"] == "Turn on" and minutes:
            seq.append({"delay": {"minutes": minutes}})
            append(False)
    return {
        "id": c["id"],
        "alias": c["alias"],
        "mode": "single",
        "description": json.dumps(
            {"owner": "One Stop Routines", "kind": kind, "x": x}, separators=(",", ":")
        ),
        "triggers": [t],
        "conditions": []
        if len(x["days"]) == 7
        else [{"condition": "time", "weekday": x["days"]}],
        "actions": seq,
    }


def is_owned(hass, c):
    if not re.fullmatch("osc_(light|cover)_[a-f0-9]{24}", c["id"]):
        return False
    x = json.loads(c["description"])["x"]
    require(managed(hass, c, x) == c)
    return True


def single(c, plural):
    v = c.get(plural, c.get(plural[:-1]))
    return v if isinstance(v, list) else [v]


def simple(c):
    require(
        set(c)
        <= {
            "id",
            "alias",
            "description",
            "mode",
            "triggers",
            "trigger",
            "actions",
            "action",
            "conditions",
            "condition",
        }
        and c.get("description", "") == ""
        and c.get("mode", "single") == "single"
    )
    for k in ("actions", "triggers", "conditions"):
        require(not (k in c and k[:-1] in c))
    require(c.get("conditions", c.get("condition", [])) == [])
    (t,) = single(c, "triggers")
    k = t.get("trigger", t.get("platform"))
    require(
        not ("trigger" in t and "platform" in t)
        and set(t)
        <= {"trigger", "platform", "at", "event", "offset", "weekday", "enabled", "id"}
        and type(t.get("enabled", True)) is bool
    )
    if k == "time":
        require(
            re.fullmatch(CLOCK + "(:00)?", t["at"])
            and "event" not in t
            and "offset" not in t
        )
        if "weekday" in t:
            days(t["weekday"])
    else:
        require(
            (
                k == "sun"
                and t["event"] in ("sunrise", "sunset")
                or k in ("sun.sunrise", "sun.sunset")
            )
            and not {"weekday", "at"} & t.keys()
            and re.fullmatch("[+-]?" + CLOCK + ":00", t.get("offset", "00:00:00"))
        )
    for a in single(c, "actions"):
        require(
            set(a) <= {"action", "service", "data", "target"}
            and not ("action" in a and "service" in a)
            and set(a["target"]) == {"entity_id"}
        )
        svc = a.get("action", a.get("service"))
        d = a.get("data", {})
        require(isinstance(d, dict))
        allowed = {
            "light.turn_on": {"brightness_pct", "transition", "rgb_color"},
            "light.turn_off": {"transition"},
            "switch.turn_on": set(),
            "switch.turn_off": set(),
            "cover.open_cover": set(),
            "cover.close_cover": set(),
            "cover.set_cover_position": {"position"},
        }
        require(
            set(d) <= allowed[svc]
            and all(i.startswith(svc.split(".")[0] + ".") for i in targets([a]))
        )
        for key, v in d.items():
            if key == "rgb_color":
                require(
                    isinstance(v, list)
                    and len(v) == 3
                    and all(type(n) is int and 0 <= n <= 255 for n in v)
                )
            else:
                require(
                    type(v) is int
                    and (1 if key == "brightness_pct" else 0)
                    <= v
                    <= (3600 if key == "transition" else 100)
                )
        if svc.endswith("set_cover_position"):
            require("position" in d)


def update(hass, c, owned, change):
    if owned:
        require(
            set(change) == {"x"}
            and change["x"]["ids"] == json.loads(c["description"])["x"]["ids"]
        )
        return managed(hass, c, change["x"])
    out = deepcopy(c)
    (t,) = single(out, "triggers")
    seq = single(out, "actions")
    require(set(change) <= {"at", "offset", "weekday", "values"})
    t.update({k: v for k, v in change.items() if k != "values"})
    if "values" in change:
        require(type(change["values"]) is list and len(change["values"]) == len(seq))
        for a, values in zip(seq, change["values"], strict=True):
            require(isinstance(values, dict))
            if not values:
                continue
            key = "action" if "action" in a else "service"
            if a[key].startswith("cover."):
                require(set(values) == {"position"} and type(values["position"]) is int)
                a[key] = {0: "cover.close_cover", 100: "cover.open_cover"}.get(
                    values["position"], "cover.set_cover_position"
                )
                a["data"] = values if values["position"] not in (0, 100) else {}
            else:
                require(set(values) <= set(a.get("data", {})) | {"brightness_pct"})
                a.setdefault("data", {}).update(values)
    simple(out)
    return out
