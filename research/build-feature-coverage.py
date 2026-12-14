"""Reconcile private inventory exports into a publishable feature register."""

import argparse
import collections
import hashlib
import json
import pathlib
import re
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "research/FEATURE_COVERAGE.json"
STARTUP = ROOT / "research/REFERENCE_CATALOG_STARTUP.json"
ONE_VISIBLE = ROOT / "research/ONE_LAB_VISIBLE_CATALOG.json"
ENTRY_POINTS = ROOT / "research/REFERENCE_ENTRY_POINTS.json"
INPUTS = (
    "REGISTRY_COVERAGE", "SCHEMA_COVERAGE", "UNRESOLVED_REGISTRATIONS",
    "EFFECTS_CATALOG", "RUNTIME_ROUTE_COVERAGE",
)
EVIDENCE = {
    "dex_entries": "research/REFERENCE_ENTRY_POINTS.json",
    "apk": "docs/verification/reference-task3.1-20261114.md",
    "registry": "docs/verification/reference-task3.2-20261114.md",
    "schemas": "docs/verification/reference-task3.3-20261114.md",
    "contracts": "research/SCHEMA_BEHAVIOR_CONTRACTS.md",
    "historical": "docs/verification/reference-task3.4-20261114.md",
    "november": "docs/verification/A51_TASK3_4_RESUME_20261115.md",
    "december": "docs/verification/A51_TASK3_4_20261212.md",
    "completion": "docs/verification/A51_TASK3_4_COMPLETION_20261212.md",
    "priority": "research/EFFECT_PARITY.md",
    "sf7b_previous": "TEST_REPORT.md",
    "catalog_startup": "docs/verification/A51_TASK3_5_CATALOG_20261212.md",
    "one_visible_catalog": "docs/verification/A51_TASK3_5_ONE_VISIBLE_20261212.md",
    "one_procedure_sweep": "docs/verification/A51_TASK3_5_ONE_PROCEDURES_20261213.md",
}
CATALOG = "core/src/main/kotlin/lab/sf7b/core/Catalog.kt"
EDITOR = "app/src/main/java/lab/sf7b/EditorModel.kt"
LIBRARY = "core/src/main/kotlin/lab/sf7b/core/ProjectFiles.kt"
CORE_TEST = "core/src/test/kotlin/lab/sf7b/core/ReferenceEffectsTest.kt"
GRAPHICS_TEST = "core/src/test/kotlin/lab/sf7b/core/GraphicsTest.kt"

# Only mappings with an explicit reference or an identifiable sf7b entry point.
PRIORITY = {
    "BreakDichotomic": ("patchwork_break", "Patchwork Break", "5.1"),
    "DichotomicBreak": ("patchwork_break", None, "5.1"),
    "ColorPickAngular": ("low_freq_banding", None, "5.2"),
    "LowFreqBanding": ("low_freq_banding", "Low Freq Banding", "5.2"),
    "MultiDistort": ("multi_distort", "Multi Distort", "5.3"),
    "PixelateDichotomic": ("random_pixelate", "Random Pixelate", "5.4"),
    "Bloom": ("bloom", "Bloom", "5.5"),
    "BloomSimple": ("bloom", None, "5.5"),
}
RUNTIME_LINKS = {
    ("onelab", "QuickSilver"): "one.effects.quicksilver",
    ("onelab", "CanvasCircleBrush"): "one.tools.drawing",
    ("onelab", "Bloom"): "one.effects.bloom-gate",
    ("glitch", "BreakDichotomic"): "glitch.effects.patchwork-break",
    ("glitch", "BlockFade"): "glitch.effects.block-fade",
    ("glitch", "HorizontalGradientGL"): "glitch.generator.horizontal-gradient",
}

# Reports supersede earlier previews and pending entries where outcomes were recorded.
UPDATES = {
    "one.tools.rotate": ("export", "december", "Rotate 90°: JPEG 1500×2000."),
    "one.tools.crop": ("export", "december", "Crop 1:1: после Confirm JPEG 1732×1732."),
    "one.tools.drawing": ("export", "completion", "Красный штрих, JPEG и побайтно одинаковый повторный экспорт из закладки."),
    "one.tools.shape": ("export", "completion", "Shape Circle подтверждён и сохранён как JPEG 2000×1500."),
    "one.tools.combine": ("export", "completion", "Белый Source 2, собственная двухцветная маска, JPEG с проверкой обеих половин."),
    "one.navigation.favorites": ("interaction", "completion", "Карусель открылась, из неё запущена кисть. Правила наполнения неизвестны."),
    "one.time.video-render": ("export", "december", "1032×774, H.264, 121 кадр, 30 fps, 4,033333 с. Все кадры декодированы."),
    "one.time.touch-recording-motion": ("export", "december", "Brightness изменился при записи; 2000×1500, 300 кадров, 30 fps, 10 с."),
    "one.bookmarks.portable": ("export", "completion", "CRC и вложенный исходный PNG совпали. Возврат закладки проверен в той же библиотеке."),
    "one.bookmarks.import-duplicate": ("interaction", "december", "Импорт того же .lab пропустил один дубликат."),
    "glitch.camera": ("unavailable", "completion", "Кнопка не открыла камеру. Системное разрешение CAMERA запрещено пользователем."),
    "glitch.share": ("interaction", "november", "Chooser открыт и закрыт без отправки."),
    "glitch.tools.crop": ("export", "december", "Поворот, Crop 1:1 и PNG RGBA 2000×2000."),
    "glitch.tools.eraser": ("export", "december", "Штрих крупной кистью по Grid. Alpha в PNG изменилась."),
    "glitch.tools.aoe": ("export", "december", "Big circle gradient и Brightness 66,97; PNG RGBA 2309×1732."),
    "glitch.bookmarks": ("interaction", "november", "Собственная закладка восстановлена и переименована. Manage открыт."),
    "glitch.time.video": ("export", "december", "Два контрольных кадра Contrast; H.264, 800×800, 121 кадр, 30 fps."),
    "glitch.time.frame": ("unavailable", "completion", "Gallery показал PNG, контрольный MP4 скрыт. Статический dev-кандидат."),
    "glitch.effects.navigation": ("interaction", "december", "Пройдены доступные группы и примеры из пакетов. Точный состав runtime не установлен."),
}
ADDITIONAL_ROUTES = {
    "one.navigation.sparkle": ("navigation", "Sparkle", "Условная группа вне стартового каталога",
                               "unknown", "dex_entries", "Статическая ветвь D1.d с 13 ссылками. Вход на A51 не проверен."),
    "one.effects.quicksilver": ("effect", "Quicksilver", "Distort → Free This Week", "export", "december", "Разовое предложение недели; JPEG 2000×1500."),
    "one.bookmarks.restore-clean-library": ("project", "Восстановление переносимой закладки", "Bookmarks → Import", "unknown", "completion", "Импорт .lab в чистом профиле без исходного URI не проверен."),
    "glitch.settings.bookmarks-ui": ("settings", "Video and Bookmarks UI", "Settings → Video and Bookmarks", "interaction", "december", "Переключатель проверен, возвращён в Deactivated."),
    "glitch.settings.aoe-ui": ("settings", "Area of effect UI", "Settings → Area of effect", "interaction", "december", "Переключатель проверен, возвращён в Deactivated."),
    "glitch.settings.save-format": ("settings", "Формат сохранения и рабочее разрешение", "Settings → Resolutions / Saved files", "interaction", "december", "Наблюдались 4 MP, PNG, Quick save выключен."),
    "glitch.output.batch": ("export", "Batch Process", "Overflow → Batch Process", "export", "december", "Patchwork Break пересчитан на Colors, PNG RGBA 2309×1732."),
    "glitch.navigation.preset-packs": ("navigation", "Preset Packs", "Overflow → Preset Packs", "interaction", "november", "Четыре пакета были доступны на исследованном mod."),
    "glitch.effects.patchwork-break": ("effect", "Patchwork Break", "Break → Patchwork Break", "export", "december", "Экспорт Grid с настройками по умолчанию и Batch на Colors."),
    "glitch.effects.block-fade": ("effect", "Block Fade", "Objects → Block Fade", "export", "december", "PNG RGBA 2309×1732 из предпросмотра."),
    "glitch.generator.horizontal-gradient": ("generator", "Horizontal Gradient", "START → Generate", "export", "december", "Непрозрачный черно-белый градиент PNG 2000×2000."),
}
ROUTE_IMPLEMENTATION = {
    "one.input.image": (EDITOR, "importImage", "4.1"),
    "glitch.load": (EDITOR, "importImage", "4.1"),
    "one.history.undo-redo": (EDITOR, "undo / redo", "4.5"),
    "glitch.history": (EDITOR, "undo / redo", "4.5"),
    "glitch.save": (EDITOR, "export", "4.4"),
    "one.output.jpeg-file": (EDITOR, "export PNG", "6.4"),
    "one.bookmarks.portable": (LIBRARY, "exportProject", "4.3"),
    "one.bookmarks.restore-clean-library": (LIBRARY, "importProject", "4.3"),
    "one.custom-effects": (EDITOR, "savePreset / applyPreset", "6.3"),
    "one.fonts.add": (EDITOR, "importFont", "6.4"),
    "one.tools.combine": ("core/src/main/kotlin/lab/sf7b/core/Renderer.kt", "applyNodeMask", "4.2"),
    "glitch.tools.aoe": ("core/src/main/kotlin/lab/sf7b/core/Renderer.kt", "applyNodeMask", "4.2"),
    "glitch.effects.patchwork-break": (CATALOG, "patchwork_break", "5.1"),
    "glitch.generator.horizontal-gradient": (CATALOG, "linear_gradient", "6.2"),
}
PRODUCT_REQUIREMENTS = {
    "import-color-alpha": ("Профили, EXIF, 16-bit, alpha и ошибка импорта", EDITOR, "importImage", "4.1"),
    "graph-source2-mask": ("Граф, ветви, второй источник, blend и маски", "core/src/main/kotlin/lab/sf7b/core/Renderer.kt", "Renderer", "4.2"),
    "project-isolation": ("Галерея, независимая копия, process death и перенос без внешних исходников", LIBRARY, "ProjectLibrary", "4.3"),
    "export-full-size": ("Полноразмерный экспорт, 15 слоёв, память и отмена", EDITOR, "export", "4.4"),
    "editor-history-isolation": ("Latest-wins, Apply/Cancel, Undo/Redo и фоновый рендер при смене проекта", EDITOR, "undo / redo", "4.5"),
    "ui-locales-themes": ("Русский и английский интерфейс, темы, доступность и числовой ввод", EDITOR, "tr", "8.1"),
}
TASK_TEMPLATES = {
    "effect": "Подтвердить точное соответствие ID, зависимости и параметры, реализовать или связать механизм и проверить результат на собственном входе.",
    "preset": "Установить доступность и цепочку набора, воспроизвести её собственными механизмами и сохранить переносимый контрольный проект.",
    "route": "Проверить наличие, входы, состояние, итог и обработку ошибок этого маршрута. Связать с реализацией и воспроизводимой проверкой, если применимо.",
    "time": "Закрепить режим, входы, время и форматы. Проверить локальный вывод и фактическую последовательность кадров.",
    "identity": "Проверить выбор альтернативы, её канонический механизм, видимость и условия. Связать с отдельным ID только при самостоятельном поведении.",
    "candidate": "Подтвердить пользовательский вход или связь с существующей строкой, прежде чем добавлять механизм в каталог реализации.",
}


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(compact(value).encode("utf-8")).hexdigest()


def stable_id(prefix, key):
    return f"{prefix}.{digest(key)[:20]}"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scalar(value):
    if isinstance(value, (int, float, bool)):
        return value
    return None


def names(values):
    """Keep short identifiers or UI labels, excluding bodies and resource content."""
    return [v for v in values if isinstance(v, str) and v and len(v) <= 120
            and not any(c in v for c in "(){}\r\n/\\")]


def ui_label(value):
    if isinstance(value, str) and 0 < len(value) <= 120 and not any(c in value for c in "{}\r\n"):
        return value
    return None


def range_fields(item):
    if isinstance(item, dict):
        bounds = {k: scalar(item.get(k)) for k in ("min", "max")}
        return bounds if any(x is not None for x in bounds.values()) else None
    return None


def one_parameter(param):
    units = param.get("units") or {}
    choices = param.get("choices") or {}
    entries = choices.get("entries", [])
    literal_choices = [{"value": scalar(row.get("value")), "label": ui_label(row.get("label"))}
                       for row in entries]
    return {
        "id": param["name"], "type": param.get("kind") or (param.get("type") or {}).get("kind"),
        "units": {k: scalar(v) if not isinstance(v, str) else ui_label(v) for k, v in units.items()
                  if k in ("status", "parameter_kind", "slider_scale", "stored", "display")},
        "range": {key: r for key in ("definitionRange", "standardRange", "idealRange")
                  if (r := range_fields(param.get(key))) is not None},
        "default": scalar(param.get("default")), "default_status": param.get("default_status"),
        "choices": literal_choices or None,
        "choice_status": choices.get("kind"),
        "tags": names(param.get("tags") or []),
        "context": [k for k in ("requires", "conversions", "randomSemantics", "transformDispatch", "userFonts")
                    if param.get(k) is not None],
    }


def glitch_parameter(p, selectors):
    variants = selectors.get(p.get("selector"), [])
    index = p.get("selector_variant")
    ref = variants[index] if isinstance(index, int) and 0 <= index < len(variants) else {}
    units = ref.get("units") or p.get("units") or {}
    defaults = [scalar(x.get("value")) for x in p.get("initial_defaults", [])]
    choices = ref.get("choices") or []
    labels = [next((label for item in c.get("arguments", []) if (label := ui_label(item))), None)
              for c in choices if isinstance(c, dict)]
    return {
        "id": p.get("argument") or p.get("selector"), "selector": p.get("selector"),
        "selector_variant": index, "type": ref.get("method"),
        "units": {k: units.get(k) for k in ("stored", "display")},
        "range": range_fields(ref.get("range")),
        "default": defaults or None, "default_status": p.get("default_status"),
        "choice_count": len(choices), "choice_labels": [label for label in labels if label],
        "choice_status": "static-selector" if choices else ("provider" if ref.get("choice_provider") else None),
        "gate": "pro-selector" if ref.get("pro_mode") else None,
        "condition_count": len(ref.get("conditions") or []),
    }


def sf7b_mapping(path=None, symbol=None, core=None):
    return {
        "status": "implementation-candidate" if path else "unmapped",
        "source": path, "symbol": symbol,
        "verification": {
            "core_test_source": core, "core_result": None,
            "android": None, "a51": None, "comparison": None,
        },
    }


def task(id_, template, step):
    return {"id": f"check:{id_}", "feature": id_, "template": template, "openspec": step, "status": "open"}


def route_type(raw):
    id_ = raw["id"]
    for token, label in (
        (".time.", "time"), (".settings.", "settings"), (".input.", "input"),
        (".output.", "export"), (".tools.", "tool"), (".history", "history"),
        (".bookmarks", "project"), (".projects", "project"), (".custom-effects", "preset"),
        (".palettes", "color"), (".fonts", "font"), (".navigation.", "navigation"),
    ):
        if token in id_:
            return label
    return {"glitch.load": "input", "glitch.camera": "input", "glitch.save": "export",
            "glitch.share": "export"}.get(id_, "navigation")


def build_routes(raw_routes):
    result = []
    for raw in raw_routes:
        archive_status = {"observed": "observed", "pending": "unknown", "blocked-gate": "access-gated"}[raw["status"]]
        status, evidence, observation = UPDATES.get(
            raw["id"], (archive_status, "historical", raw.get("observed_scope") or "Маршрут требует проверки.")
        )
        result.append((raw["id"], raw["app"], raw["label"], raw["entry"], route_type(raw),
                       status, evidence, observation, raw["status"]))
    for id_, (kind, label, entry, status, evidence, observation) in ADDITIONAL_ROUTES.items():
        result.append((id_, "onelab" if id_.startswith("one.") else "glitch", label, entry, kind,
                       status, evidence, observation, None))
    rows = []
    for id_, app, label, entry, kind, status, evidence, observation, original in result:
        path, symbol, step = ROUTE_IMPLEMENTATION.get(
            id_, (None, None, "7.1" if kind == "time" else "6.4")
        )
        access = {"access-gated": "license-gated", "unavailable": "unavailable-in-tested-route",
                  "unknown": "unknown"}.get(status, "observed-on-tested-variant")
        rows.append({
            "id": id_, "app": app, "kind": kind, "label": label, "ui": entry,
            "static": None, "runtime": status, "access": access, "parameters": None,
            "inputs": None, "observation": observation, "archive_status": original,
            "evidence": [evidence], "sf7b": sf7b_mapping(path, symbol),
            "task": task(id_, "time" if kind == "time" else "route", step),
        })
    return rows


def load_inputs(source):
    files = {name: source / f"{name}.json" for name in INPUTS}
    data = {n: json.loads(p.read_text(encoding="utf-8-sig")) for n, p in files.items()}
    return data, {n: {"sha256": sha(p), "schema": data[n].get("schema", data[n].get("schema_version"))}
                  for n, p in files.items()}


def build_startup_catalog(doc, snapshot):
    """Keep process initialization and visible selectors as different measurements."""
    groups = {g["id"]: g for g in doc["groups"]}
    slots = {r["id"]: r for r in doc["registrations"]}
    features = {f["id"]: f for f in doc["features"]}
    assert snapshot["schema"] == 1
    assert snapshot["one_apk_sha256"] == doc["apps"]["onelab"]["runtime"]["historical_installed_sha256"]
    assert snapshot["glitch_apk_sha256"] == doc["apps"]["glitch"]["sha256"]
    expected_one = [g["id"] for g in doc["groups"] if g["app"] == "onelab"]
    assert [g["group"] for g in snapshot["one_groups"]] == expected_one
    skipped = set(snapshot["one_unmatched_registration_ids"])
    assert len(skipped) == 1
    skipped_id, = skipped
    skipped_feature, = slots[skipped_id]["alternatives"]
    assert features[skipped_feature["feature"]]["class"].endswith(".CircleListPainter")
    one_ids = collections.defaultdict(set)
    one_groups = []
    for observed in snapshot["one_groups"]:
        group = groups[observed["group"]]
        assert group["label"] == observed["name"]
        rows = observed["initialized"]
        assert [row[0] for row in rows] == [id_ for id_ in group["registration_ids"] if id_ not in skipped]
        for id_, procedure_id in rows:
            assert procedure_id
            alternative, = slots[id_]["alternatives"]
            one_ids[procedure_id].add(alternative["feature"])
        one_groups.append({"group": group["id"], "observed_initializations": len(rows)})
    shared = [{"startup_id": k, "feature_ids": sorted(v)} for k, v in one_ids.items() if len(v) > 1]
    assert {item["startup_id"] for item in shared} == {"load-image"}
    assert len(one_ids) == 449 and sum(g["observed_initializations"] for g in one_groups) == 586

    indexes = snapshot["glitch_visible_menu_indexes"]
    assert indexes == [0, 1, 2, 3, 4, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 20]
    group_by_index = {i: group for group in groups.values() if group["app"] == "glitch"
                      and group["kind"] == "effect-group" for i in group["menu_indexes"]}
    glitch_groups = []
    checks = {row["index"]: row["labels"] for row in snapshot["glitch_selector_checks"]}
    for i in indexes:
        group = group_by_index[i]
        entries = [slots[id_] for id_ in group["registration_ids"]]
        kept = [slot for slot in entries if not slot["conditional_null"]]
        if i in checks:
            static_labels = [{features[a["feature"]]["label"] for a in slot["alternatives"]} for slot in kept]
            assert len(static_labels) == len(checks[i])
            assert all(observed in expected for observed, expected in zip(checks[i], static_labels, strict=True))
        glitch_groups.append({
            "menu_index": i, "group": group["id"], "selector_slots": len(kept),
            "slot_ids": [e["id"] for e in kept],
            "observed_selector_order": checks.get(i),
            "excluded_dev_slots": [e["id"] for e in entries if e["conditional_null"]],
        })
    glitch_total = sum(group["selector_slots"] for group in glitch_groups)
    assert glitch_total == 258
    return {
        "snapshot_sha256": sha(STARTUP),
        "evidence": "catalog_startup",
        "onelab": {
            "basis": "cold-start-registration-log",
            "initializations": 586, "distinct_procedure_ids": len(one_ids),
            "groups": one_groups, "unmatched_registration_ids": sorted(skipped),
            "shared_procedure_ids": shared, "visible_ui_denominator": None,
        },
        "glitch": {
            "basis": "observed-toolbar-and-static-selector-cardinality",
            "observed_groups": len(glitch_groups), "projected_builtin_selector_slots": glitch_total,
            "groups": glitch_groups, "excluded_menu_dev_indexes": [5, 18],
            "excluded_menu_separator_indexes": [6, 19], "unique_algorithm_denominator": None,
        },
    }


def build_one_visible_catalog(doc, startup, observed):
    assert observed["schema"] == 1 and observed["account"] == "FREE"
    assert observed["apk_sha256"] == startup["one_apk_sha256"]
    startup_groups = {g["name"]: g["initialized"] for g in startup["one_groups"]}
    slots = {r["id"]: r for r in doc["registrations"]}
    features = {f["id"]: f for f in doc["features"]}

    def placement(slot_id, procedure, label):
        alt, = slots[slot_id]["alternatives"]
        return {"registration": slot_id, "procedure": procedure, "feature": alt["feature"], "title": label}

    def reconcile_surfaces(surfaces):
        panes = []
        seen = collections.defaultdict(list)
        for surface in surfaces:
            group = surface["startup_group"]
            initialized = startup_groups[group]
            position_by_procedure = {pid: (i, slot) for i, (slot, pid) in enumerate(initialized)}
            assert len(position_by_procedure) == len(initialized)
            matched, positions = [], []
            for procedure, label, badge in surface["cards"]:
                index, slot_id = position_by_procedure[procedure]
                assert badge in ("unbadged", "PLUS", "PRO")
                row = dict(placement(slot_id, procedure, label), badge=badge)
                matched.append(row)
                positions.append(index)
                seen[(procedure, row["feature"])].append({"surface": group, "registration": slot_id})
            assert len(positions) == len(set(positions)), f"Repeated card in visible group: {group}"
            shown = set(positions)
            panes.append({
                "startup_group": group, "ui": surface["ui"], "visible_cards": matched,
                "matches_initialization_order": positions == sorted(positions),
                "not_seen_in_completed_carousel": [pid for i, (_, pid) in enumerate(initialized) if i not in shown],
            })
        assert len({p["startup_group"] for p in panes}) == len(panes)
        return panes, seen

    panes, seen = reconcile_surfaces(observed["preset_surfaces"])
    procedure_panes, procedure_seen = reconcile_surfaces(observed["procedure_surfaces"])
    assert len(panes) == 6
    procedure_groups = {p["startup_group"] for p in procedure_panes}
    expert_groups = observed["audited_expert_procedure_groups"]
    assert len(expert_groups) == len(set(expert_groups)) == 20
    assert set(expert_groups) <= procedure_groups and len(procedure_groups) == 28
    for group in procedure_groups - {"light", "blur", "drawing"}:
        digest = observed["evidence_sha256"][f"procedure-{group}-manifest"]
        assert len(digest) == 64 and len(bytes.fromhex(digest)) == 32
    expert_cards = [card for p in procedure_panes if p["startup_group"] in expert_groups
                    for card in p["visible_cards"]]
    duplicates = [
        {"procedure": pid, "feature": feature, "placements": places}
        for (pid, feature), places in sorted(seen.items()) if len(places) > 1
    ]

    checkpoints = []
    for check in observed["access_checks"]:
        pid = check["procedure"]
        slot_id, = [slot for slot, proc in startup_groups[check["startup_group"]] if proc == pid]
        link = placement(slot_id, pid, check["title"])
        panel, = [p for p in panes + procedure_panes if p["startup_group"] == check["startup_group"]]
        card, = [row for row in panel["visible_cards"] if row["procedure"] == pid]
        assert card["title"] == check["title"] and card["badge"] == check["badge"]
        checkpoints.append(dict(link, **{
            k: check[k] for k in ("startup_group", "badge", "outcome")
        }))

    base_classes = collections.defaultdict(set)
    for entries in startup_groups.values():
        for slot, pid in entries:
            alt, = slots[slot]["alternatives"]
            f = features[alt["feature"]]
            if f["type"] == "effect-type":
                base_classes[pid].add(f["class"])
    declaration_index = group_by(
        [r for r in doc["preset_declarations"] if not r["preview"] and r["label"]],
        lambda r: (r["owner_class"].removeprefix("L").removesuffix(";").replace("/", "."), r["label"].casefold()),
    )
    variant_declarations = []
    for variant in doc["variants"]:
        owners = base_classes[variant["base_id"]] | set(variant["target_class_candidates"])
        declaration, = [r for owner in sorted(owners)
                        for r in declaration_index.get((owner, variant["variant"].casefold()), [])]
        visible = any(feature == variant["feature"] for _, feature in seen)
        variant_declarations.append({
            "feature": variant["feature"], "base_procedure": variant["base_id"],
            "variant": variant["variant"], "declaration": declaration["id"],
            "seen_in_audited_preset_surfaces": visible,
        })
    assert len(variant_declarations) == 10
    badges = collections.Counter(card["badge"] for panel in panes for card in panel["visible_cards"])
    procedure_badges = collections.Counter(card["badge"] for panel in procedure_panes for card in panel["visible_cards"])
    omitted = []
    for panel in procedure_panes:
        group = panel["startup_group"]
        missing = set(panel["not_seen_in_completed_carousel"])
        for slot_id, pid in startup_groups[group]:
            if pid in missing:
                alternative, = slots[slot_id]["alternatives"]
                key = (pid, alternative["feature"])
                omitted.append({
                    "surface": group, "registration": slot_id, "procedure": pid,
                    "feature": key[1],
                    "visible_in_other_audited_surfaces": seen.get(key, []) + procedure_seen.get(key, []),
                })
    titles = collections.defaultdict(dict)
    for panel in panes + procedure_panes:
        for card in panel["visible_cards"]:
            key = "".join(c for c in card["title"].casefold() if c.isalnum())
            titles[key][card["feature"]] = {"title": card["title"], "procedure": card["procedure"],
                                            "feature": card["feature"]}
    marks = collections.defaultdict(set)
    for panel in panes + procedure_panes:
        for card in panel["visible_cards"]:
            marks[(card["procedure"], card["feature"])].add(card["badge"])
    assert all(len(values) == 1 for values in marks.values()), "Conflicting badges across FREE surfaces"
    assert len(expert_cards) == 258 and sum(procedure_badges.values()) == 351
    assert len(procedure_seen) == 302 and len(marks) == 361
    assert collections.Counter(map(len, procedure_seen.values())) == {1: 255, 2: 45, 3: 2}
    assert len(omitted) == 9 and all(row["visible_in_other_audited_surfaces"] for row in omitted)
    return {
        "snapshot_sha256": sha(ONE_VISIBLE), "evidence": "one_visible_catalog", "account": "FREE",
        "distinct_identities_across_audited_surfaces": len(marks),
        "repeated_procedure_placements": sum(procedure_badges.values()) - len(procedure_seen),
        "visible_preset_cards_in_audited_surfaces": sum(len(p["visible_cards"]) for p in panes),
        "distinct_matched_preset_identities": len(seen), "duplicate_references": duplicates,
        "preset_cards_by_badge": dict(badges), "preset_surfaces": panes,
        "procedure_surfaces": procedure_panes,
        "visible_procedure_cards_in_audited_surfaces": sum(procedure_badges.values()),
        "distinct_matched_procedure_identities": len(procedure_seen),
        "procedure_cards_by_badge": dict(procedure_badges),
        "audited_expert_procedure_groups": expert_groups,
        "expert_procedure_cards": len(expert_cards),
        "expert_procedure_identities": len({(c["procedure"], c["feature"]) for c in expert_cards}),
        "procedure_duplicate_references": [
            {"procedure": pid, "feature": feature, "placements": places}
            for (pid, feature), places in sorted(procedure_seen.items()) if len(places) > 1
        ],
        "cross_type_duplicate_references": [
            {"procedure": pid, "feature": feature, "placements": seen[(pid, feature)] + procedure_seen[(pid, feature)]}
            for pid, feature in sorted(seen.keys() & procedure_seen.keys())
        ],
        "same_title_different_ids": [list(group.values()) for _, group in sorted(titles.items()) if len(group) > 1],
        "initialized_but_omitted_from_procedure_surfaces": omitted,
        "access_checks": checkpoints,
        "named_variant_declarations": variant_declarations,
        "all_visible_procedure_denominator": None, "paid_execution_verified": False,
        "procedure_sweep_evidence": "one_procedure_sweep",
    }


def record_patchwork_check(doc):
    # Keep the Test/PanDichotomic namesake and the historical route snapshot separate.
    row = next(r for r in doc["features"] if r["id"] == "glitch.reg.74902c295e876b9d3101")
    assert row["class"].endswith(".BreakDichotomic") and row["sf7b"]["symbol"] == "patchwork_break"
    row["sf7b"].update(status="implemented-with-differences", verification={
        "core_test_source": "core/src/test/kotlin/lab/sf7b/core/PatchworkTest.kt",
        "core_result": "passed-v3", "android": "app/src/androidTest/java/lab/sf7b/PatchworkDeviceTest.kt",
        "a51": "docs/verification/A51_TASK5_1_PATCHWORK_20261214.md",
        "comparison": "research/PATCHWORK_DIFF.json",
    })


def record_banding_check(doc):
    ids = {"glitch.reg.4c417170ec36066f61db": ".ColorPickAngular",
           "onelab.reg.f489513b204bd93066e6": ".LowFreqBanding"}
    rows = {r["id"]: r for r in doc["features"]}
    for key, suffix in ids.items():
        row = rows[key]
        assert row["class"].endswith(suffix) and row["sf7b"]["symbol"] == "low_freq_banding"
        row["sf7b"].update(status="implemented-with-differences", verification={
            "core_test_source": "core/src/test/kotlin/lab/sf7b/core/BandingTest.kt",
            "core_result": "passed-v3", "android": "app/src/androidTest/java/lab/sf7b/BandingDeviceTest.kt",
            "a51": "docs/verification/A51_TASK5_2_BANDING_20261214.md",
            "comparison": "research/BANDING_DIFF.json",
        })


def build(source):
    data, inputs = load_inputs(source)
    reg, schemas, unresolved, inventory, runtime = (data[n] for n in INPUTS)
    assert reg["unresolved"] == unresolved["entries"] == []
    assert reg["apps"] == schemas["apps"] == inventory["apps"]
    registration_profiles = {r["registration_id"]: r for r in schemas["registrations"]}
    one_profiles = {p["class_name"]: p for p in schemas["onelab"]["native_classes"]}
    glitch_profiles = {p["class_name"]: p for p in schemas["glitch"]["profiles"]}
    inline = group_by(schemas["glitch"]["inline_profiles"], lambda p: (p["class_name"], p["label"]))
    selectors = group_by(schemas["glitch"]["selectors"], lambda p: p["id"])
    old_classes = {p["catalog_id"]: p for p in inventory["entries"]}
    assert len(old_classes) == len(inventory["entries"])
    assert {(p["app"], p["class_name"]) for p in inventory["entries"]} == {
        (p["app"], p["class_name"]) for p in reg["class_rows"]
    }
    profiles, registrations, features, groups = {}, [], {}, []
    routes = build_routes(runtime["routes"])
    route_ids = {row["id"] for row in routes}

    def profile_refs(app, target, binding):
        cls = target["class_name"]
        if app == "onelab":
            candidates = [(one_profiles[cls], one_parameter, None)] if cls in one_profiles else []
        else:
            matches = inline.get((cls, binding.get("label")), [])
            candidates = [(p, lambda v: glitch_parameter(v, selectors), i)
                          for i, p in enumerate(matches)]
            if not candidates and cls in glitch_profiles:
                candidates = [(glitch_profiles[cls], lambda v: glitch_parameter(v, selectors), None)]
        result = []
        for raw, translate, index in candidates:
            identity = [app, cls, index, raw.get("label")]
            id_ = stable_id("schema", identity)
            if id_ not in profiles:
                params = [translate(p) for p in raw.get("parameters", [])]
                profiles[id_] = {
                    "id": id_, "app": app, "class": cls, "label": raw.get("label"),
                    "source_ids": raw.get("ids", []), "inline_variant": index,
                    "status": raw.get("status", raw.get("graph_status")),
                    "inputs": [p["id"] for p in params if "sources" in p.get("tags", [])],
                    "parameters": params, "evidence": ["schemas"],
                }
            result.append(id_)
        return result

    for group in reg["groups"]:
        app = group["app"]
        groups.append({
            "id": group["id"], "app": app, "label": group["title"], "kind": group["kind"],
            "location": [group["method"], group["dex_code_unit"]],
            "menu_indexes": group["menu_indexes"], "preview_fields": (
                group["assigned_fields"] if app == "glitch" else []
            ), "registration_ids": [e["id"] for e in group["entries"]],
            "rea_evidence": group["evidence_id"],
        })
        for entry in group["entries"]:
            schema = registration_profiles[entry["id"]]
            assert schema["group"] == group["id"] and schema["app"] == app
            assert schema["conditional_null"] == entry["conditional_null"]
            alternatives = {a["construction"]: a for a in schema["alternatives"]}
            assert set(alternatives) == {a["construction"] for a in entry["alternatives"]}
            record = {"id": entry["id"], "group": group["id"], "index": entry["index"],
                      "role": entry["registration_role"], "conditional_null": entry["conditional_null"],
                      "alternatives": []}
            for target in entry["alternatives"]:
                binding = alternatives[target["construction"]]
                cls = target["class_name"]
                key = target["canonical_registration_key"]
                id_ = stable_id(f"{app}.reg", key)
                schema_ids = profile_refs(app, target, binding)
                record["alternatives"].append({
                    "feature": id_, "construction": target["construction"], "schema_refs": schema_ids,
                    "gate": binding.get("gate"), "wrapper_classes": [
                        w.get("class_name", w.get("kind")) for w in binding.get("wrappers", []) if isinstance(w, dict)
                    ],
                    "decorators": [d["method"] for d in target.get("decorators", [])],
                })
                short = cls.rsplit(".", 1)[-1]
                mapped_id, preferred_label, step = PRIORITY.get(short, (None, None, "6.2"))
                route = RUNTIME_LINKS.get((app, short))
                assert route is None or route in route_ids
                old = old_classes.get(target.get("prior_catalog_id"), {})
                label_sources = (
                    ("static-label", target.get("declared_label") or target.get("variant")),
                    ("constructor-argument", next((a["value"] for a in target.get("constructor_string_arguments", [])
                                                   if short in ("BasicSymmetryWithLocusGL", "ShapesGL")), None)),
                    ("factory-name", target.get("factory") if short == "Presets" else None),
                    ("weak-catalog-label", old.get("display_name_declared")),
                    ("behavior-contract-label", preferred_label), ("class-name", short),
                )
                label_basis, label = next((kind, value) for kind, value in label_sources if value)
                test = GRAPHICS_TEST if mapped_id in ("multi_distort", "bloom") else CORE_TEST
                row = features.setdefault(id_, {
                    "id": id_, "app": app, "label": label, "label_basis": label_basis, "class": cls,
                    "identity": key, "variant": target.get("variant"), "base_id": target.get("base_id"),
                    "type": target["kind"], "registration_ids": [], "roles": [], "schema_refs": [],
                    "ui": [], "runtime_route": route, "access": "unknown",
                    "behavior": {"status": "see-contract" if mapped_id else "unknown",
                                 "seed": None, "scale": None},
                    "evidence": ["registry", "schemas"] + (["priority", "contracts"] if mapped_id else []),
                    "sf7b": sf7b_mapping(CATALOG if mapped_id else None, mapped_id, test if mapped_id else None),
                    "task": task(id_, "effect", step),
                })
                assert row["identity"] == key and row["class"] == cls
                row["registration_ids"].append(entry["id"])
                for field, values in (("roles", [entry["registration_role"]]),
                                      ("schema_refs", schema_ids), ("ui", [group["title"]])):
                    row[field].extend(v for v in values if v not in row[field])
            registrations.append(record)

    by_id = {r["id"]: r for r in routes}
    for row in features.values():
        if row["type"] == "alias-variant":
            row["kind"] = "variant"
            row["task"] = task(row["id"], "identity", "6.1")
        elif row["roles"] == ["preset"]:
            row["kind"] = "preset"
            row["task"] = task(row["id"], "preset", "6.3")
        else:
            row["kind"] = "registered-effect"
        if row["runtime_route"]:
            route = by_id[row["runtime_route"]]
            row["access"] = route["access"]
            route.setdefault("feature_refs", []).append(row["id"])
            if route["kind"] == "effect":
                route["task"] = None
    assert len(registrations) == len(registration_profiles) == reg["summary"]["one_slots"] + reg["summary"]["glitch_constructor_slots"]

    by_row = {e["id"]: e for e in registrations}
    variants = []
    for raw in reg["variant_aliases"]:
        refs = [a["feature"] for a in by_row[raw["row"]]["alternatives"] if features[a["feature"]]["type"] == "alias-variant"]
        assert len(refs) == 1
        variants.append({"feature": refs[0], "registration": raw["row"],
                         "base_id": raw["base_id"], "variant": raw["variant"],
                         "target_class_candidates": raw["target_class_candidates"]})
    preset_declarations = build_preset_declarations(inventory)
    classes = build_class_rows(reg, by_row)
    apps = {
        "onelab": {**reg["apps"]["onelab"], "runtime": {
            "entitlement": "FREE", "historical_installed_sha256": reg["known_variants"]["one_installed_sha256"],
            "relation": "В исследовании 3.1 DEX совпали, resources.arsc отличалась.",
        }},
        "glitch": {**reg["apps"]["glitch"], "runtime": {
            "entitlement": "observed-mod", "official_upstream_authenticated": False,
            "relation": "Установленный APK совпадал с предоставленным в исследовании 3.1.",
        }},
    }
    assert all(r["app"] in apps for r in classes)
    source_summary = reg["summary"]
    output = {
        "schema_version": 2, "date_msk": "2026-12-14", "apps": apps,
        "input_manifests": inputs, "evidence_documents": EVIDENCE,
        "scope": {
            "static": "Версионные позиции каталога и сценарии. Вложенные варианты, альтернативы и проверки сохраняются отдельно.",
            "runtime": "Маршруты двух конкретных установок A51; состояние лицензии и локальные условия сохранены.",
            "unknown": "Знаменатели уникальных механизмов и реально доступного каталога неизвестны. Статические ссылки, вызовы фабрик и видимость не суммируются.",
            "payload": "Экспортируются метаданные подписей параметров. Тела графов, код, палитры и ресурсы оригиналов остаются в приватном архиве.",
        },
        "summary": {
            "selected_registration_slots": {app: sum(len(g["registration_ids"]) for g in groups if g["app"] == app) for app in apps},
            "constructor_groups": {app: sum(g["app"] == app for g in groups) for app in apps},
            "glitch_menu_slots": len(reg["glitch_menu"]),
            "conditional_null_slots": sum(r["conditional_null"] for r in registrations),
            "registration_alternatives": sum(len(r["alternatives"]) for r in registrations),
            "canonical_registration_identities": dict(collections.Counter(f["kind"] for f in features.values())),
            "reference_alias_sets": source_summary["alias_reference_sets"],
            "archived_class_candidates": source_summary["raw_class_candidates"],
            "named_preset_declarations": len(inventory["named_preset_constructions"]),
            "named_preset_previews": sum(len(p["sites"]) for p in preset_declarations if p["preview"]),
            "preset_declaration_identity_groups": len(preset_declarations),
            "archived_routes": len(runtime["routes"]), "documented_routes": len(routes),
            "runtime_routes_by_status": dict(collections.Counter(r["runtime"] for r in routes)),
            "unresolved_slots_in_selected_roots": len(reg["unresolved"]),
            "unique_algorithms_total": None, "runtime_feature_denominator": None,
        },
        "task_templates": TASK_TEMPLATES,
        "groups": groups, "glitch_menu": reg["glitch_menu"],
        "registrations": registrations, "features": sorted(features.values(), key=lambda r: r["id"]),
        "variants": variants, "reference_alias_sets": reg["aliases"],
        "class_candidates": classes, "preset_declarations": preset_declarations,
        "routes": routes, "parameter_profiles": sorted(profiles.values(), key=lambda p: p["id"]),
        "product_requirements": [
            {"id": f"sf7b.{id_}", "label": label, "sf7b": sf7b_mapping(path, symbol),
             "evidence": [], "task": task(f"sf7b.{id_}", "route", step)}
            for id_, (label, path, symbol, step) in PRODUCT_REQUIREMENTS.items()
        ],
        "registration_helpers": reg["registration_helpers"],
        "additional_constructions": [dict(row, route="glitch.tools.adjustments") for row in reg["additional_constructions"]],
        "unresolved_registrations": unresolved["entries"],
        "unresolved_scope": [
            {"id": "runtime.denominator", "task": "6.5", "question": "Какие единицы известного реестра реально доступны при каждой лицензии и конфигурации?"},
            {"id": "static.parameter-context", "task": "3.6", "question": "Условия, units, defaults и dispatch, для которых архив знает только вычисляемый или контекстный вид."},
            {"id": "runtime.portable-one", "task": "4.3", "question": "Восстановление в чистой библиотеке без исходного URI."},
        ],
    }
    output["startup_catalog"] = build_startup_catalog(output, json.loads(STARTUP.read_text(encoding="utf-8")))
    output["one_visible_catalog"] = build_one_visible_catalog(
        output, json.loads(STARTUP.read_text(encoding="utf-8")), json.loads(ONE_VISIBLE.read_text(encoding="utf-8"))
    )
    output["declaration_owners"], output["entry_audit"] = reconcile_entries(output)
    output.update(build_inventory(output))
    output["summary"]["known_scope_denominator"] = len(output["coverage_units"])
    record_patchwork_check(output)
    record_banding_check(output)
    validate(output)
    return output


def group_by(rows, key):
    groups = collections.defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    return groups


def build_preset_declarations(catalog):
    result = {}
    snapshot = json.loads(ENTRY_POINTS.read_text(encoding="utf8"))
    dex = {tuple(s[:3]): s for s in snapshot["sites"]}
    for row in catalog["named_preset_constructions"]:
        source = [row["class_name"], row["method"], row["dex_code_unit"]]
        _, _, _, label, mask, mode = dex[row["class_name"][1:-1].replace("/", "."), *source[1:]]
        assert mode == "named" and label == row["label"]
        preview = not bool(mask & 32)
        # Preserve the former key even for corrected archive flags.
        key = [row["class_name"], row["label"], row["is_preview"], digest(row["expression"])]
        id_ = stable_id("onelab.preset-declaration", key)
        item = result.setdefault(id_, {
            "id": id_, "app": "onelab", "owner_class": row["class_name"],
            "label": label, "preview": preview,
            "sites": [], "access": "unknown", "profile": "static-declaration",
            "evidence": ["registry"], "sf7b": sf7b_mapping(),
            "task": None if preview else task(id_, "preset", "6.3"),
        })
        assert item["preview"] == preview
        if preview != row["is_preview"]:
            item["archive_preview"] = row["is_preview"]
            item["evidence"] = ["registry", "dex_entries"]
        item["sites"].append(source)
    # Compare raw labels before publication filters can collapse different names to None.
    by_name = group_by(catalog["named_preset_constructions"], lambda r: (r["class_name"], r["label"]))
    repeats = [rows for rows in by_name.values() if len(rows) > 1]
    assert len(repeats) == 6 and all(len(rows) == 2 for rows in repeats)
    assert sum(digest(a["expression"]) == digest(b["expression"]) for a, b in repeats) == 3
    return sorted(result.values(), key=lambda r: r["id"])


def build_class_rows(reg, slots):
    result = []
    for raw in reg["class_rows"] + reg["supplemental_types"]:
        cls = raw["class_name"]
        refs = [r for r in raw["registered_rows"] if r in slots]
        auxiliary = [r for r in raw["registered_rows"] if r not in slots]
        app = raw.get("app") or ("glitch" if "com.ilixa.paplib" in cls or "com.ilixa.glitch" in cls else "onelab")
        id_ = stable_id(f"{app}.class", cls)
        kind = raw["classification"]
        result.append({
            "id": id_, "app": app, "class": cls, "classification": kind,
            "registration_ids": refs, "auxiliary_refs": auxiliary,
            "evidence": ["registry"],
            "task": task(id_, "candidate", "6.1") if not refs and not auxiliary
            and kind in ("effect-type", "preset-type") else None,
        })
    return sorted(result, key=lambda a: a["id"])


def reconcile_entries(doc):
    """Partition registrations and declaration groups without inferring execution."""
    slots = {r["id"]: r for r in doc["registrations"]}
    features = {r["id"]: r for r in doc["features"]}
    visible = doc["one_visible_catalog"]
    cards = [c for panel in visible["procedure_surfaces"] + visible["preset_surfaces"]
             for c in panel["visible_cards"]]
    badges = {c["feature"]: c["badge"] for c in cards}
    assert len(badges) == 361
    one = {i for i, f in features.items() if f["app"] == "onelab"}
    assert badges.keys() <= one
    outside = group_by(sorted(one - badges.keys()), lambda i: "+".join(features[i]["ui"]))

    def license_key(slot):
        alt, = slots[slot]["alternatives"]
        return ",".join(x for gate in alt["gate"] or [] for x in gate["license"]) or "none"

    by_gate = group_by(cards, lambda c: license_key(c["registration"]) + "/" + c["badge"])
    varying = [i for i in sorted(one) if len({license_key(s) for s in features[i]["registration_ids"]}) > 1]
    classes = {r["class"]: r for r in doc["class_candidates"] if r["app"] == "onelab"}
    owners = group_by(sorted(one), lambda i: features[i]["class"])
    variants = {v["declaration"]: v["feature"] for v in visible["named_variant_declarations"]}
    assert len(variants) == 10 and set(variants.values()) <= badges.keys()
    buckets = collections.defaultdict(list)
    links = []
    for owner, rows in sorted(group_by(doc["preset_declarations"], lambda r: r["owner_class"]).items()):
        assert owner.startswith("L") and owner.endswith(";")
        name = owner[1:-1].replace("/", ".")
        candidate = classes[name]
        refs = owners.get(name, [])
        assert len(refs) <= 1
        feature = refs[0] if refs else None
        assert set(candidate["registration_ids"]) == (set(features[feature]["registration_ids"]) if refs else set())
        state = ("visible-owner" if feature in badges else "other-registered-owner" if refs
                 else "unregistered-" + candidate["classification"])
        links.append({"owner_class": owner, "candidate": candidate["id"], "owner_feature": feature,
                      "status": state, "groups": len(rows), "sites": sum(len(r["sites"]) for r in rows)})
        for row in rows:
            assert all(s[0] == owner for s in row["sites"])
            if row["id"] in variants:
                assert feature and not row["preview"]
            bucket = ("preview" if row["preview"] else "linked-variant" if row["id"] in variants else state)
            buckets[bucket].append(row["id"])
    assert len(links) == 488
    assert len(buckets["linked-variant"]) == 10
    assert len(buckets["preview"]) == 108
    assert sum(map(len, buckets.values())) == 1651
    glitch = doc["startup_catalog"]["glitch"]
    menu = {m["index"]: m for m in doc["glitch_menu"]}
    active = {g["menu_index"]: g for g in glitch["groups"]}
    dev = set(glitch["excluded_menu_dev_indexes"])
    separators = set(glitch["excluded_menu_separator_indexes"])
    assert set(active) == set(range(21)) - dev - separators
    for i, m in menu.items():
        predicate = m.get("static_gate", {}).get("predicate")
        assert predicate == ("hasDev" if i in dev else "hasPresetPack" if 1 <= i <= 4 else None)
        kinds = [a["kind"] for a in m["values"]]
        expected = ["separator"] if i in separators else ["group-reference"] * (2 if i == 4 else 1)
        assert kinds == expected + (["conditional-null"] if predicate else [])
    main = [s for g in active.values() for s in g["slot_ids"]]
    excluded = [s for g in active.values() for s in g["excluded_dev_slots"]]
    groups = [g for g in doc["groups"] if g["app"] == "glitch"]
    dev_slots = [s for g in groups if dev.intersection(g["menu_indexes"]) for s in g["registration_ids"]]
    reserves = [g for g in groups if not g["menu_indexes"]]
    all_slots = main + excluded + dev_slots + [s for g in reserves for s in g["registration_ids"]]
    assert len(all_slots) == len(set(all_slots)) == 374
    assert set(all_slots) == {s for g in groups for s in g["registration_ids"]}

    def targets(ids):
        return [a["feature"] for s in ids for a in slots[s]["alternatives"]]

    projected = targets(main)
    assert len(set(projected)) == len(projected) == 259
    branch, = [s for s in main if len(slots[s]["alternatives"]) > 1]
    assert {features[i]["label"] for i in targets([branch])} == {"Fractal Solid"}
    pairs = []
    mirrors = []
    for reserve in reserves:
        primary, = [g for g in groups if g["menu_indexes"] and g["label"] == reserve["label"]]
        index, = primary["menu_indexes"]
        a, b = targets(reserve["registration_ids"]), targets(active[index]["slot_ids"])
        assert len(a) == len(b) == len(set(a)) == len(set(b))
        assert collections.Counter(features[i]["label"] for i in a) == collections.Counter(features[i]["label"] for i in b)
        assert (set(a).isdisjoint(b) if index == 4 else set(a) == set(b))
        if index == 4:
            for i in a:
                peer, = [j for j in b if features[j]["class"] == features[i]["class"]]
                assert features[i]["label"] == features[peer]["label"]
                assert features[i]["schema_refs"] and features[i]["schema_refs"] == features[peer]["schema_refs"]
                mirrors.append({"reserve": i, "primary": peer})
            assert len({m["primary"] for m in mirrors}) == len(mirrors) == 18
        else:
            assert a == b
        pairs.append({"reserve": reserve["id"], "menu_index": index, "primary": primary["id"],
                      "positions": len(a), "shared_ids": len(set(a) & set(b)), "same_order": a == b})
    assert sorted(p["menu_index"] for p in pairs) == [1, 2, 3, 4]
    assert set(targets(all_slots)) == features.keys() - one
    assert len(set(targets(all_slots)) - set(projected)) == 59
    assert len(excluded) == 7 and len(dev_slots) == 34
    assert len(set(main)) == 258 and all(features[i]["kind"] == "registered-effect" for i in targets([branch]))
    assert len({c["registration"] for c in cards}) == 441
    assert sum(len(r["sites"]) - 1 for r in doc["preset_declarations"]) == 3
    same_names = group_by([r for r in doc["preset_declarations"] if r["label"]],
                          lambda r: (r["owner_class"], r["label"]))
    namesakes = [[r["id"] for r in rows] for rows in same_names.values() if len(rows) > 1]
    assert len(namesakes) == 3
    return links, {
        "distinct_declarations_with_same_owner_and_label": namesakes,
        "repeated_declaration_sites": [r["id"] for r in doc["preset_declarations"] if len(r["sites"]) > 1],
        "one_visible_by_badge": dict(collections.Counter(badges.values())),
        "one_outside_audited_carousels": dict(outside),
        "one_license_vs_badge_slots": {k: [c["registration"] for c in v] for k, v in by_gate.items()},
        "one_multiple_license_contexts": varying,
        "declaration_partition": {k: len(v) for k, v in buckets.items()},
        "glitch_pp4_class_label_schema_matches": mirrors,
        "glitch_reserve_comparison": pairs, "glitch_dev_group_slots": dev_slots,
        "glitch_conditional_null_slots": excluded, "glitch_exclusive_slot": branch,
        "glitch_unambiguous_by_kind": dict(collections.Counter(features[i]["kind"] for i in projected
                                                            if i not in targets([branch]))),
        "glitch_outside_projection": sorted(set(targets(all_slots)) - set(projected)),
        "mixed_scope_one_visible_ids_plus_glitch_projected_slots": len(badges) + len(main),
        "routes_linked_to_registrations": [r["id"] for r in doc["routes"] if r.get("feature_refs")],
        "conditional_routes": {k: [r["id"] for r in doc["routes"] if r["runtime"] == k]
                               for k in ("unknown", "access-gated", "unavailable")},
    }



# The unit is a source-specific catalog choice or a workflow. Substeps, views,
# parameter values and alternate implementations stay testable under the parent.
WORKFLOWS = {
    "one": """
input.image input.restart
input.generator navigation.generate
output.save-dialog output.encoding output.resolution-upgrade output.jpeg-file
output.share
history.undo-redo
bookmarks bookmarks.manage
bookmarks.portable
bookmarks.import-duplicate bookmarks.restore-clean-library
custom-effects custom-effects.create
custom-effects.import
palettes palettes.edit
fonts fonts.add
menu settings.overview
settings.appearance
settings.ui-level
settings.menus
settings.gestures
settings.performance
settings.account
settings.about
time.video time.video-selection time.video-render
time.touch-recording time.touch-recording-motion
effects.navigation tools.basics tools.markup navigation.style navigation.transmogrify navigation.expert
navigation.search
navigation.favorites
navigation.weekly-promo
navigation.sparkle
projects""",
    "glitch": """
load
camera
history
save
share
menu settings.overview
tools.adjustments
tools.crop
tools.eraser
tools.aoe
bookmarks
time.video
time.frame
projects
custom-effects
palettes
fonts
effects.navigation navigation.preset-packs
settings.bookmarks-ui
settings.aoe-ui
settings.save-format
output.batch""",
}


def build_inventory(doc):
    dex = json.loads(ENTRY_POINTS.read_text(encoding="utf8"))
    startup = json.loads(STARTUP.read_text(encoding="utf8"))
    audit = doc["entry_audit"]
    features = {f["id"]: f for f in doc["features"]}
    routes = {r["id"]: r for r in doc["routes"]}
    slots = {s["id"]: s for s in doc["registrations"]}
    classes = {c["class"]: c for c in doc["class_candidates"] if c["app"] == "onelab"}
    owners = group_by([i for i, f in features.items() if f["app"] == "onelab"], lambda i: features[i]["class"])
    roots = {(m, pc) for m, pcs in dex["one_root_calls"].items() for pc in pcs}
    expected = {("m6.H2." + g["location"][0], g["location"][1]) for g in doc["groups"] if g["app"] == "onelab"}
    assert len(expected) == 51 and roots == expected | {
        ("m6.H2.D", 14), ("m6.H2.F", 14), ("com.google.android.gms.internal.measurement.D1.d", 181)}
    sparkle = []
    for cls in dex["sparkle"]:
        feature, = owners[cls]
        sparkle.append(feature)
    assert len(set(sparkle)) == len(sparkle) == 13
    assert not dex["glitch_group_calls"]
    candidates = {c["id"]: c for c in doc["class_candidates"] if c["task"]}
    refs = dex["external_class_refs"]
    assert len(candidates) == 525 and refs.keys() <= candidates.keys()
    adjustment, = doc["additional_constructions"]
    candidate_bins = collections.defaultdict(list)
    for i, row in candidates.items():
        if i not in refs:
            reason = "no-external-new-or-static-field"
        elif row["app"] == "onelab":
            assert not set(refs[i]).intersection(dex["one_root_calls"])
            reason = "outside-registration-roots"
        elif row["class"] == adjustment["class_name"]:
            assert adjustment["route"] in routes
            reason = adjustment["route"]
        else:
            assert all(".effect.groups." in m for m in refs[i])
            reason = "library-group-only"
        candidate_bins[reason].append(i)

    # The archive tracks expressions. The DEX also includes nonliteral calls
    # and factories. One factory body can expand to many variant inputs.
    archived = {(c[1:-1].replace("/", "."), m, pc): r for r in doc["preset_declarations"]
                for c, m, pc in r["sites"]}
    seen, extra = set(), []
    families = collections.defaultdict(list)
    for cls, method, pc, label, mask, source in dex["sites"]:
        key = cls, method, pc
        assert key not in seen
        seen.add(key)
        if key in archived:
            r = archived[key]
            assert source == "named" and r["label"] == label and r["preview"] == (not mask & 32)
        elif source == "named":
            extra.append((cls, method, pc, label, not mask & 32))
        if source == "named":
            families[cls].append((pc, not mask & 32))
        elif source == "map":
            assert key == ("m6.H2", "X", 89)
        else:
            assert source in {"combine-a", "combine-b", "poker"}
            calls = (dex["checks"]["poker_copy_and_calls"] if source == "poker"
                     else range(dex["checks"]["combine_inputs"][int(source == "combine-b")]))
            for index in calls:
                extra.append((cls, source, index, None, False))
                families[cls].append((index, False))
    assert archived.keys() <= seen and len(seen) == 1795 and len(extra) == 158
    for cls, pcs in dex["map_inputs"].items():
        assert cls not in families
        for pc in pcs:
            extra.append((cls, "map-input", pc, None, False))
            families[cls].append((pc, False))
    supplements = []
    for cls, method, index, label, preview in extra:
        key = [cls, method, index]
        ident = stable_id("onelab.variant-input", key)
        supplements.append({
            "id": ident, "app": "onelab", "owner": classes[cls]["id"], "source": key,
            "label": label, "preview": preview, "access": "unknown", "evidence": ["dex_entries"],
            "sf7b": sf7b_mapping(), "task": None if preview else task(ident, "preset", "6.3"),
        })
    assert len(supplements) == 203
    variants = []
    for cls, inputs in sorted(families.items()):
        previews = sum(preview for _, preview in inputs)
        # Arithmetic on source inputs only. A runtime list can be inherited,
        # assembled conditionally, or have duplicate keys.
        threshold = dex["checks"]["selector_thresholds_without_with_preview"][int(previews > 0)]
        variants.append({"owner": classes[cls]["id"], "direct_registrations": owners.get(cls, []),
                         "inputs": len(inputs), "preview_inputs": previews,
                         "meets_threshold_by_input_count": len(inputs) >= threshold})
    assert sum(r["inputs"] for r in variants) == len(archived) + len(supplements)

    # Each registration ID belongs to exactly one choice, including dev-only
    # entries. Branch-specific tasks are retained even when the choice is shared.
    aliases = {p["reserve"]: p["primary"] for p in audit["glitch_pp4_class_label_schema_matches"]}
    branch = slots[audit["glitch_exclusive_slot"]]
    first, second = [a["feature"] for a in branch["alternatives"]]
    aliases[second] = first
    assert len(aliases) == 19 and not aliases.keys() & set(aliases.values())
    choices = group_by(sorted(features), lambda i: aliases.get(i, i))
    assert len(choices) == 750
    units = {i: {"id": i, "app": features[i]["app"], "kind": "choice", "members": members,
                 "routes": []} for i, members in choices.items()}
    for route in routes.values():
        if route.get("feature_refs"):
            ident, = route["feature_refs"]
            units[aliases.get(ident, ident)]["routes"].append(route["id"])
    # Toolbar and editor paths exercise the same operation. This assignment
    # does not propagate a successful export to every underlying tool.
    tool_paths = {"adjust": "adjust", "rotate": "rotate", "crop": "crop", "eraser": "eraser",
                  "text": "text", "text-font": "text", "text-transform": "text",
                  "shape": "shape-circle", "combine": "blend-with-mask"}
    initialized = group_by([p for g in startup["one_groups"] for p in g["initialized"]], lambda p: p[1])
    for path, uid in tool_paths.items():
        ident, = {a["feature"] for slot, _ in initialized[uid] for a in slots[slot]["alternatives"]}
        units[ident]["routes"].append("one.tools." + path)
    for prefix, lines in WORKFLOWS.items():
        for line in lines.strip().splitlines():
            ids = [prefix + "." + name for name in line.split()]
            primary = ids[0]
            assert primary not in units
            units[primary] = {"id": primary, "app": routes[primary]["app"], "kind": "workflow",
                              "members": [], "routes": ids}
    assigned = [i for u in units.values() for i in u["routes"]]
    assert len(assigned) == len(set(assigned)) == len(routes) and set(assigned) == routes.keys()
    assert all(routes[i]["app"] == u["app"] for u in units.values() for i in u["routes"])
    assert all(features[i]["task"] for i in features)
    assert all(routes[i]["task"] or routes[i].get("feature_refs") for i in routes)
    # Observation means at least one real card or action, never inferred from
    # startup or from the selector size. Keep all subroute statuses independent.
    visible = doc["one_visible_catalog"]
    badges = {card["feature"]: card["badge"]
              for panel in visible["procedure_surfaces"] + visible["preset_surfaces"]
              for card in panel["visible_cards"]}
    ordered = {aliases.get(a["feature"], a["feature"])
               for g in doc["startup_catalog"]["glitch"]["groups"] if g["observed_selector_order"]
               for slot in g["slot_ids"] for a in slots[slot]["alternatives"]}
    assert len(ordered) == 29
    counts = collections.Counter()
    for ident, unit in units.items():
        statuses = sorted({routes[i]["runtime"] for i in unit["routes"]})
        card = ident in badges or ident in ordered
        unit["a51"] = {"card": card, "one_badge": badges.get(ident), "route_statuses": statuses}
        if card:
            tier = "card"
        elif set(statuses) & {"observed", "interaction", "export"}:
            tier = "route"
        elif set(statuses) & {"access-gated", "unavailable"}:
            tier = "blocked-route"
        else:
            tier = "no-direct-observation"
        counts[tier] += 1
    assert sum(counts.values()) == len(units) == 800
    summary = {
        "evidence_partition": dict(counts),
        "observed_card_or_route": counts["card"] + counts["route"],
        "unit": "app-specific catalog choice or workflow, including conditional and unconfirmed contracts",
        "by_app": {app: dict(collections.Counter(u["kind"] for u in units.values() if u["app"] == app))
                   for app in doc["apps"]},
        "total": len(units), "feature_ids": len(features), "route_ids": len(routes),
        "only_unknown_routes": [i for i, u in units.items() if u["kind"] == "workflow"
                                and all(routes[r]["runtime"] == "unknown" for r in u["routes"])],
        "dex_snapshot_sha256": sha(ENTRY_POINTS), "sparkle_feature_refs": sparkle,
        "candidate_partition": dict(candidate_bins), "variant_input_sites": len(archived) + len(extra),
        "selector_input_families": len(variants),
    }
    return {"coverage_units": list(units.values()), "coverage_basis": summary,
            "variant_inputs": supplements, "variant_families": variants}



def validate(doc):
    collections_by_key = ("groups", "registrations", "features", "class_candidates",
                          "preset_declarations", "routes", "parameter_profiles", "product_requirements", "variant_inputs")
    indexes = {key: {row["id"]: row for row in doc[key]} for key in collections_by_key}
    assert sum(map(len, indexes.values())) == sum(len(doc[k]) for k in collections_by_key)
    ids = [row_id for index in indexes.values() for row_id in index]
    assert len(ids) == len(set(ids)), "ID collision"
    assert doc["schema_version"] == 2
    stats = doc["summary"]
    groups, registrations, features = (indexes[k] for k in collections_by_key[:3])
    groups_by_app = collections.Counter(row["app"] for row in groups.values())
    slots_by_app = collections.Counter(groups[r["group"]]["app"] for r in registrations.values())
    assert groups_by_app == stats["constructor_groups"] == {"onelab": 51, "glitch": 24}
    assert slots_by_app == stats["selected_registration_slots"] == {"onelab": 587, "glitch": 374}
    assert [r["index"] for r in doc["glitch_menu"]] == list(range(21))
    assert len(doc["glitch_menu"]) == stats["glitch_menu_slots"]
    assert len(doc["reference_alias_sets"]) == stats["reference_alias_sets"] == 186
    assert len(doc["variants"]) == 10
    assert stats["runtime_feature_denominator"] is None and stats["unique_algorithms_total"] is None
    assert not doc["unresolved_registrations"] and stats["unresolved_slots_in_selected_roots"] == 0
    assert set(rid for g in groups.values() for rid in g["registration_ids"]) == registrations.keys()
    alias_keys = {r["identity"]: r for r in features.values()}
    assert len(alias_keys) == len(features)
    registered = collections.defaultdict(list)
    for row in registrations.values():
        assert groups[row["group"]]["registration_ids"][row["index"]] == row["id"]
        for alt in row["alternatives"]:
            feature = features[alt["feature"]]
            assert set(alt["schema_refs"]) <= indexes["parameter_profiles"].keys()
            registered[feature["id"]].append(row["id"])
    assert set(registered) == features.keys()
    for id_, row in features.items():
        assert row["registration_ids"] == registered[id_]
        assert row["runtime_route"] is None or row["runtime_route"] in indexes["routes"]
    for alias in doc["reference_alias_sets"]:
        assert set(alias["rows"]) == set(alias_keys[alias["canonical_registration_key"]]["registration_ids"])
    assert sum(map(len, registered.values())) == stats["registration_alternatives"] == 962
    assert sum(r["conditional_null"] for r in registrations.values()) == stats["conditional_null_slots"] == 7
    assert collections.Counter(r["kind"] for r in features.values()) == stats["canonical_registration_identities"]
    sites = [tuple(site) for row in doc["preset_declarations"] for site in row["sites"]]
    # Every group needs its own evidence. Moving both sites to a namesake
    # must fail even when global counts and the set of DEX offsets agree.
    assert all(row["sites"] for row in doc["preset_declarations"])
    assert len(sites) == len(set(sites)) == stats["named_preset_declarations"] == 1654
    assert sum(len(row["sites"]) for row in doc["preset_declarations"] if row["preview"]) == stats["named_preset_previews"] == 108
    assert len(doc["preset_declarations"]) == stats["preset_declaration_identity_groups"]
    assert len(indexes["class_candidates"]) == stats["archived_class_candidates"] + 5 == 1275
    for row in indexes["class_candidates"].values():
        assert set(row["registration_ids"]) <= registrations.keys()
    assert len([r for r in doc["routes"] if r["archive_status"] is not None]) == stats["archived_routes"] == 75
    assert len(doc["routes"]) == stats["documented_routes"]
    assert collections.Counter(r["runtime"] for r in doc["routes"]) == stats["runtime_routes_by_status"]
    tasks = set()
    for route in doc["routes"]:
        assert all(features[id_]["runtime_route"] == route["id"] for id_ in route.get("feature_refs", []))
    for key in ("features", "routes", "preset_declarations", "class_candidates", "product_requirements", "variant_inputs"):
        for row in doc[key]:
            assert set(row.get("evidence", [])) <= doc["evidence_documents"].keys()
            path = row.get("sf7b", {}).get("source")
            assert path is None or (ROOT / path).is_file()
            test_path = row.get("sf7b", {}).get("verification", {}).get("core_test_source")
            assert test_path is None or (ROOT / test_path).is_file()
            work = row["task"]
            if work:
                assert work["id"] not in tasks and work["feature"] == row["id"]
                assert work["template"] in doc["task_templates"] and work["status"] == "open"
                tasks.add(work["id"])
    for path in doc["evidence_documents"].values():
        assert (ROOT / path).is_file()
    snapshot = json.loads(STARTUP.read_text(encoding="utf-8"))
    assert doc["startup_catalog"] == build_startup_catalog(doc, snapshot)
    one_visible = json.loads(ONE_VISIBLE.read_text(encoding="utf-8"))
    assert doc["one_visible_catalog"] == build_one_visible_catalog(doc, snapshot, one_visible)
    assert (doc["declaration_owners"], doc["entry_audit"]) == reconcile_entries(doc)
    assert doc["summary"]["known_scope_denominator"] == len(doc["coverage_units"])
    for key, value in build_inventory(doc).items():
        assert doc[key] == value, key
    assert len(tasks) == 3125
    return len(tasks)


def encode(doc):
    """One indexed record per line keeps diffs readable without repeating schema data."""
    def value(value_):
        if isinstance(value_, list) and value_ and isinstance(value_[0], dict):
            return "[\n" + ",\n".join(f"    {compact(row)}" for row in value_) + "\n  ]"
        return compact(value_)
    return "{\n" + ",\n".join(f"  {compact(key)}: {value(val)}" for key, val in doc.items()) + "\n}\n"


def main():
    if not __debug__:
        sys.exit("Validation requires assertions. Disable Python optimization.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=pathlib.Path, help="directory with the private research tables")
    parser.add_argument("--write", action="store_true", help="regenerate the tracked JSON from --archive")
    args = parser.parse_args()
    if args.write and args.archive is None:
        parser.error("--write requires --archive")
    if args.archive is not None:
        expected = encode(build(args.archive))
        if args.write:
            OUTPUT.write_text(expected, encoding="utf-8", newline="\n")
        elif OUTPUT.read_text(encoding="utf-8") != expected:
            sys.exit("Published register differs from the reconciliation of the archive.")
    count = validate(json.loads(OUTPUT.read_text(encoding="utf-8")))
    print(f"Coverage register valid. Open feature tasks: {count}.")


if __name__ == "__main__":
    main()
