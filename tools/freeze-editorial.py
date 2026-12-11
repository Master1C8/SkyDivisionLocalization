#!/usr/bin/env python3
"""Freeze the independent-review packet with source and runtime provenance."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import runpy
import shutil
import tempfile


ROOT = Path(__file__).resolve().parent.parent
EDIT = runpy.run_path(str(ROOT / "tools/prepare-editorial.py"))
CHECK = runpy.run_path(str(ROOT / "tools/check-text.py"))
STATEMENTS = runpy.run_path(str(ROOT / "tools/inventory.py"))["statements"]
sha256, json_bytes, corpus_hash = (EDIT[k] for k in ("sha256", "json_bytes", "corpus_hash"))
read_json = CHECK["read_json"]


def locations(rows):
    result = defaultdict(dict)
    for key in rows:
        path, line, column = key.rsplit(":", 2)
        result[path][int(line), int(column) - 1] = key
    return result


def topology(autorun, inventory, by_path):
    paths = {item["path"]: item["sha256"] for item in
             [*inventory["files"], *inventory["framework_files"]]}
    statements, groups, menu_siblings = {}, defaultdict(list), defaultdict(list)
    for path, coordinates in sorted(by_path.items()):
        source = autorun / path if path.startswith("renpy/common/") else autorun / "game" / path
        raw = source.read_bytes()
        if sha256(raw) != paths[path]:
            raise ValueError(f"Source changed: {path}")
        lines = raw.decode("utf-8").splitlines()
        stack = []
        clauses = {}
        for tokens in STATEMENTS(raw):
            line, indent = tokens[0].start
            while stack and stack[-1][0] >= indent:
                stack.pop()
            block = tuple(entry[1] for entry in stack)
            start = (block, indent)
            keyword = tokens[0].string
            is_header = tokens[-1].string == ":"
            for token in tokens:
                key = coordinates.get(token.start)
                if key is None:
                    continue
                dependencies = sorted({ref for _, _, refs in stack for ref in refs})
                statements[key] = {
                    "path": path,
                    "firstLine": line,
                    "statement": "\n".join(lines[line - 1:tokens[-1].end[0]]),
                    "containingStatements": [{"line": n, "text": lines[n - 1]} for n in dependencies],
                }
                groups[path, block].append((line, key))
                if is_header and token is tokens[0] and stack:
                    header = stack[-1][1]
                    if lines[header - 1].lstrip().startswith("menu"):
                        menu_siblings[path, header].append(key)
            if is_header:
                sibling_headers = clauses.get(start, []) if keyword in {"elif", "else"} else []
                refs = [*sibling_headers, line]
                clauses[start] = refs
                stack.append((indent, line, refs))
    missing = {key for coordinates in by_path.values() for key in coordinates.values()} - statements.keys()
    if missing:
        raise ValueError(f"{len(missing)} visible IDs have no source statement: {', '.join(sorted(missing)[:12])}")
    return statements, groups, menu_siblings


def dependencies(source, before, after, changed, bindings, scenes, spec, groups, menus):
    order = list(source)
    component = {name: set() for name in ("context", "repetitions", "glossary-referents",
                                         "runtime-bindings", "mandatory-regressions")}
    for rows in groups.values():
        for index, (line, key) in enumerate(rows):
            if key in changed:
                component["context"].update(other for pos, other in rows[max(index-1, 0):index+2]
                                            if abs(pos - line) <= 24)
    for options in menus.values():
        if changed & set(options):
            component["runtime-bindings"].update(options)

    for lookup in (lambda key: source[key]["text"], before.__getitem__, after.__getitem__):
        values = {lookup(key) for key in changed}
        component["repetitions"].update(key for key in order if lookup(key) in values)
    native = {row["id"]: row["renpy_id"] for row in bindings["bindings"]}

    def binding(key):
        record = source[key]
        if record["kind"] in CHECK["BOUND_AS_STRING"]:
            return "string", record.get("key", record["text"])
        return ("say", native[key]) if key in native else None

    keys = {binding(key) for key in changed} - {None}
    component["runtime-bindings"].update(key for key in order if binding(key) in keys)
    concept_sets = {}
    for name, concept in spec["concepts"].items():
        picked = set(concept.get("ids", []))
        if "sourcePattern" in concept:
            pattern = re.compile(concept["sourcePattern"], re.IGNORECASE)
            window = concept.get("lineRange")
            for key, row in source.items():
                path, line, _ = key.rsplit(":", 2)
                if (concept.get("sourcePath", path) == path
                        and (window is None or window[0] <= int(line) <= window[1])
                        and (not concept.get("kinds") or row["kind"] in concept["kinds"])
                        and (not concept.get("restrictSpeakers") or row.get("speaker") in concept["restrictSpeakers"])
                        and (pattern.search(row["text"]) or row.get("speaker") in concept.get("includeSpeakers", []))):
                    picked.add(key)
        if not picked <= source.keys():
            raise ValueError(f"Unknown IDs in concept {name}: {picked - source.keys()}")
        if not set(concept["anchors"]) <= picked:
            raise ValueError(f"Selector misses required anchors for {name}: {set(concept['anchors']) - picked}")
        if picked & changed:
            component["glossary-referents"].update(picked)
            concept_sets[name] = [key for key in order if key in picked]

    reg = spec["regression"]
    mandatory = set(reg["exactIds"])
    mandatory.update(key for case in scenes["cases"] for key in case.get("visibleIds", []))
    patterns = [re.compile(p, re.IGNORECASE) for p in reg["sourcePatterns"]]
    mandatory.update(key for key, row in source.items()
                     if row["kind"] in reg["allKinds"] or row.get("speaker") in reg["allSpeakers"]
                     or any(pattern.search(row["text"]) for pattern in patterns))
    if not mandatory <= source.keys():
        raise ValueError(f"Unknown regression IDs: {mandatory - source.keys()}")
    component["mandatory-regressions"] = mandatory
    return component, concept_sets, native


def freeze(app, inventory_path, bindings_path, prepared, output, previous=()):
    inventory, bindings = read_json(inventory_path), read_json(bindings_path)
    changes_path = prepared / "changes.json"
    plan = read_json(changes_path)
    for name, path in [("sourceInventorySHA256", inventory_path), ("nativeBindingsSHA256", bindings_path)]:
        if sha256(path.read_bytes()) != plan[name]:
            raise ValueError(f"Changed frozen input: {path}")
    source = {row["id"]: row for row in inventory["visible"]}
    draft_files = EDIT["first_draft"](ROOT, plan["firstDraftCorpusSHA256"])
    before = {k: v for name, raw in draft_files.items() if name[0].isdigit()
              for k, v in json.loads(raw).items()}
    after = {k: v for f in (prepared / "ru").glob("[0-9]*.json") for k, v in read_json(f).items()}
    if corpus_hash({f.name: f.read_bytes() for f in (prepared / "ru").glob("*.json")}) != plan["resultCorpusSHA256"]:
        raise ValueError(f"Changed corpus at {prepared / 'ru'}")
    changed = {key for key in source if before[key] != after[key]}
    if (changed != plan["changes"].keys()
            or any(before[key] != item["before"] or after[key] != item["text"]
                   for key, item in plan["changes"].items())):
        raise ValueError("The authored diff does not match the adjudication")
    scene_path = ROOT / "data/special-scenes.json"
    spec_path = ROOT / "data/editorial/dependencies-01.json"
    scenes, spec = read_json(scene_path), read_json(spec_path)
    delta_fields = {}
    invalidated = corrected = old_closure = set()
    if previous:
        previous_locale, previous_review = previous
        previous_files = {f.name: f.read_bytes() for f in previous_locale.glob("*.json")}
        old_manifest = (previous_review / "manifest.json").read_bytes()
        old_ids = (previous_review / "closure-ids.txt").read_bytes()
        if (corpus_hash(previous_files) != plan["previousCorpusSHA256"]
                or sha256(old_manifest) != plan["previousClosureSHA256"]
                or sha256(old_ids) != json.loads(old_manifest)["fileSHA256"]["closure-ids.txt"]):
            raise ValueError("Previous review data differs from the recorded delta baseline")
        previous_text = {k: v for name, text in previous_files.items() if name[0].isdigit()
                         for k, v in json.loads(text).items()}
        corrected = {key for key in source if previous_text[key] != after[key]}
        if corrected != set(plan["correctedIds"]):
            raise ValueError("Delta IDs differ from the corrections applied to the previous corpus")
        old_closure = set(old_ids.decode("utf-8").splitlines())
        invalidated = set(plan["explicitInvalidations"])
        if not invalidated <= source.keys():
            raise ValueError(f"Invalidated IDs absent from source: {invalidated - source.keys()}")
        delta_spec = ROOT / "data/editorial/dependencies-02.json"
        spec["concepts"].update(read_json(delta_spec)["concepts"])
        delta_fields = {"previousClosureSHA256": sha256(old_manifest),
                        "previousCorpusSHA256": plan["previousCorpusSHA256"],
                        "deltaSpecificationSHA256": sha256(delta_spec.read_bytes())}
    elif "previousClosureSHA256" in plan:
        raise ValueError("The corrected candidate requires its previous review inputs")
    context, groups, menus = topology(app / "Contents/Resources/autorun", inventory, locations(source))
    component, concept_sets, native = dependencies(source, before, after, changed | corrected, bindings,
                                                    scenes, spec, groups, menus)
    closure = changed.union(corrected, invalidated, *component.values())
    order = list(source)
    rows = [{**source[key], "before": before[key], "after": after[key], "nativeId": native.get(key)}
            for key in order if key in closure]
    protected = {row["id"]: row for row in inventory["protected"]}
    protected_ids = {key for case in scenes["cases"] for key in case.get("protectedIds", [])}
    protected_rows = [row for key, row in protected.items() if key in protected_ids]
    if len(protected_rows) != len(protected_ids):
        raise ValueError(f"Unknown protected IDs: {protected_ids - protected.keys()}")

    def id_bytes(ids):
        return "".join(key + "\n" for key in order if key in ids).encode("utf-8")

    files = {name + "-ids.txt": id_bytes(ids) for name, ids in
             {"changed": changed, "closure": closure, **component}.items()}
    files.update({
        "review-rows.json": json_bytes(rows),
        "concept-ids.json": json_bytes(concept_sets),
        "runtime-context.json": json_bytes({
            "statements": {key: context[key] for key in order if key in closure},
            "protected": protected_rows,
        }),
        "display-mappings.json": (prepared / "ru/display-mappings.json").read_bytes(),
    })
    if previous:
        new = closure - old_closure
        removed = old_closure - closure
        reopened = invalidated & old_closure
        review_ids = corrected | new | reopened
        files.update({name + "-ids.txt": id_bytes(ids) for name, ids in {
            "corrected": corrected, "new-dependency": new, "removed-dependency": removed,
            "explicitly-invalidated": reopened, "delta-review": review_ids,
        }.items()})
        files["delta-review-rows.json"] = json_bytes([
            {**row, "before": previous_text[row["id"]]} for row in rows if row["id"] in review_ids
        ])
        delta_fields["deltaCounts"] = {"corrected": len(corrected), "new": len(new), "removed": len(removed),
                                      "explicitlyInvalidated": len(reopened), "review": len(review_ids)}
    manifest = {
        "sourceInventorySHA256": plan["sourceInventorySHA256"],
        "nativeBindingsSHA256": plan["nativeBindingsSHA256"],
        "glossarySHA256": plan["glossarySHA256"],
        "firstDraftCorpusSHA256": plan["firstDraftCorpusSHA256"],
        "resultCorpusSHA256": plan["resultCorpusSHA256"],
        "adjudicatedChangesSHA256": sha256(changes_path.read_bytes()),
        "dependencySpecificationSHA256": sha256(spec_path.read_bytes()),
        "sidecarSHA256": {path: sha256((ROOT / path).read_bytes()) for path in spec["regression"]["sidecarEvidence"]},
        "counts": {"changed": len(changed), "closure": len(closure), **{k: len(v) for k, v in component.items()}},
        "newline": "LF with final newline",
        "fileSHA256": {name: sha256(content) for name, content in sorted(files.items())},
        "independentReview": "pending",
        **delta_fields,
    }
    files["manifest.json"] = json_bytes(manifest)
    temporary = Path(tempfile.mkdtemp(prefix=".freeze-", dir=output.parent))
    try:
        for name, content in files.items():
            (temporary / name).write_bytes(content)
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
        temporary.rename(output)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    print(json.dumps(manifest["counts"]))
    if previous:
        print(json.dumps(delta_fields["deltaCounts"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("app", "inventory", "bindings", "prepared", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--previous", nargs=2, metavar=("LOCALE", "CLOSURE"), type=Path, default=())
    args = parser.parse_args()
    try:
        freeze(args.app, args.inventory, args.bindings, args.prepared, args.output, args.previous)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
