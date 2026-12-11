#!/usr/bin/env python3
"""Reproduce the first adjudicated Russian corpus in a new review directory."""

import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import tempfile


ROOT = Path(__file__).resolve().parent.parent


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def corpus_hash(files):
    hasher = hashlib.sha256()
    for name, content in sorted(files.items()):
        hasher.update(name.encode("utf-8") + b"\0" + content)
    return hasher.hexdigest()


def restore_first_draft(files, reverse, expected):
    if corpus_hash(files) != reverse["acceptedCorpusSHA256"]:
        raise ValueError("The canonical files differ from the accepted review candidate")
    restored = dict(files)
    for name, old_texts in reverse["previousByBatch"].items():
        if not name[0].isdigit() or not name.endswith(".json") or not old_texts:
            raise ValueError(f"Invalid reverse-draft batch: {name}")
        batch = json.loads(files[name])
        for key, text in old_texts.items():
            if key not in batch or batch[key] == text:
                raise ValueError(f"Invalid reverse-draft entry: {key}")
            batch[key] = text
        restored[name] = json_bytes(batch)
    if reverse["firstDraftCorpusSHA256"] != expected or corpus_hash(restored) != expected:
        raise ValueError("First-draft reconstruction differs from the semantic-review input")
    return restored


def first_draft(root, expected):
    files = {p.name: p.read_bytes() for p in (root / "locales/ru").glob("*.json")}
    if corpus_hash(files) == expected:
        return files
    archive = root / "data/editorial/first-draft-reverse.json"
    return restore_first_draft(files, json.loads(archive.read_bytes()), expected)


def collect_proposals(root, decisions, digest_keys):
    proposals, receipt_hashes = {}, {}
    for receipt in sorted((root / "data/editorial").glob("semantic-*.json")):
        raw = receipt.read_bytes()
        receipt_hashes[receipt.name] = sha256(raw)
        data = json.loads(raw)
        for key in digest_keys:
            if data[key] != decisions[key]:
                raise ValueError(f"{receipt.name}: mismatched {key}")
        for packet in data["packets"]:
            for finding in packet["findings"]:
                stable_id = finding["id"]
                if stable_id in proposals:
                    raise ValueError(f"Proposal repeated: {stable_id}")
                proposals[stable_id] = {
                    "text": finding["proposed"], "reason": finding["reason"],
                    "receipt": receipt.name,
                }
    if len(proposals) != decisions["reviewedProposals"]:
        raise ValueError("The adjudication does not cover the recorded proposal set")
    revisions, additions, dismissals = (decisions[key] for key in (
        "revisions", "additionalFindings", "dismissals"))
    if (decisions["defaultDecision"] != "accept"
            or not revisions.keys() <= proposals.keys()
            or not dismissals.keys() <= proposals.keys()
            or additions.keys() & proposals.keys()
            or revisions.keys() & dismissals.keys()):
        raise ValueError("The adjudication contains overlapping or unknown decisions")
    accepted = {}
    for stable_id, finding in proposals.items():
        if stable_id not in dismissals:
            accepted[stable_id] = {**finding, **revisions.get(stable_id, {})}
    accepted.update(additions)
    return accepted, receipt_hashes


def apply_findings(draft_files, accepted, json_object):
    files, changes = dict(draft_files), {}
    for name in sorted(draft_files):
        if not name[0].isdigit():
            continue
        original = json.loads(draft_files[name], object_pairs_hook=json_object)
        changed = original.keys() & accepted.keys()
        if not changed:
            continue
        edited = dict(original)
        for stable_id in original:
            if stable_id not in changed:
                continue
            finding = accepted[stable_id]
            if not finding["text"].strip() or not finding["reason"] or finding["text"] == original[stable_id]:
                raise ValueError(f"{stable_id}: ineffective or unexplained correction")
            edited[stable_id] = finding["text"]
            changes[stable_id] = {"batch": name, "before": original[stable_id], **finding}
        files[name] = json_bytes(edited)
    if accepted.keys() != changes.keys():
        raise ValueError("Adjudication references missing draft IDs")
    return files, changes


def independent_corrections(root, candidate_digest, read_json):
    editorial = root / "data/editorial"
    decisions_path = editorial / "decisions-02.json"
    decisions = read_json(decisions_path)
    report_path = editorial / "independent-01.json"
    report = read_json(report_path)
    closure_path = editorial / "closure-01.json"
    if (sha256(report_path.read_bytes()) != decisions["independentReportSHA256"]
            or sha256(closure_path.read_bytes()) != decisions["previousClosureSHA256"]
            or report["closureManifestSHA256"] != decisions["previousClosureSHA256"]
            or report["candidateCorpusSHA256"] != candidate_digest):
        raise ValueError("Independent report does not match the frozen first pass")
    findings = {f["id"]: f for f in report["findings"]}
    if (len(report["findings"]) != len(findings) or len(findings) != decisions["reviewedFindings"]
            or decisions["defaultDecision"] != "accept"
            or not decisions["revisions"].keys() <= findings.keys()
            or not decisions["dismissals"].keys() <= findings.keys()
            or decisions["revisions"].keys() & decisions["dismissals"].keys()):
        raise ValueError("Invalid independent-review adjudication")
    corrections = {
        key: {"text": row["replacement"], "reason": row["reason"], "receipt": report_path.name,
              **decisions["revisions"].get(key, {})}
        for key, row in findings.items() if key not in decisions["dismissals"]
    }
    return corrections, {
        "previousCorpusSHA256": candidate_digest,
        "previousClosureSHA256": report["closureManifestSHA256"],
        "independentReportSHA256": decisions["independentReportSHA256"],
        "deltaDecisionsSHA256": sha256(decisions_path.read_bytes()),
        "explicitInvalidations": decisions["explicitInvalidations"],
    }


def prepare(root, inventory, bindings, output, include_independent=False):
    tools = root / "tools"
    decision_path = root / "data/editorial/decisions-01.json"
    checker = runpy.run_path(str(tools / "check-text.py"))
    read_json = checker["read_json"]
    decisions = read_json(decision_path)
    pins = ("sourceInventorySHA256", "nativeBindingsSHA256", "glossarySHA256",
            "firstDraftCorpusSHA256")
    for path, key in ((inventory, "sourceInventorySHA256"), (bindings, "nativeBindingsSHA256")):
        if sha256(path.read_bytes()) != decisions[key]:
            raise ValueError(f"{path}: mismatched {key}")
    draft_files = first_draft(root, decisions["firstDraftCorpusSHA256"])
    runpy.run_path(str(tools / "check-review-progress.py"))["verify"](inventory, bindings, root, draft_files)
    source_order = [row["id"] for row in read_json(inventory)["visible"]]
    accepted, receipts = collect_proposals(root, decisions, pins)
    files, changes = apply_findings(draft_files, accepted, checker["json_object"])
    delta = {}
    if include_independent:
        corrections, delta = independent_corrections(root, corpus_hash(files), read_json)
        before = {key: value for name in draft_files if name[0].isdigit()
                  for key, value in json.loads(draft_files[name]).items()}
        for key, correction in corrections.items():
            existing = accepted[key]["text"] if key in accepted else before[key]
            if correction["text"] == existing:
                raise ValueError(f"Ineffective independent correction: {key}")
            if correction["text"] == before[key]:
                accepted.pop(key)
            else:
                accepted[key] = correction
        delta["correctedIds"] = [key for key in source_order if key in corrections]
        files, changes = apply_findings(draft_files, accepted, checker["json_object"])
    if not changes.keys() <= set(source_order):
        raise ValueError("Adjudication references missing source IDs")
    manifest = {
        **{key: decisions[key] for key in pins},
        "decisionsSHA256": sha256(decision_path.read_bytes()),
        "semanticReceiptSHA256": receipts,
        "resultCorpusSHA256": corpus_hash(files),
        "changes": {stable_id: changes[stable_id] for stable_id in source_order if stable_id in changes},
        **delta,
    }
    temporary = Path(tempfile.mkdtemp(prefix=".prepare-", dir=output.parent))
    try:
        locale = temporary / "ru"
        locale.mkdir()
        for name, content in files.items():
            (locale / name).write_bytes(content)
        scene = read_json(root / "data/special-scenes.json")
        result = checker["validate"](read_json(inventory), list(locale.glob("[0-9]*.json")), scene)
        if set(result) != set(source_order):
            raise ValueError("The prepared corpus has incomplete source coverage")
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
        (temporary / "changes.json").write_bytes(json_bytes(manifest))
        temporary.rename(output)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    print(f"Prepared {len(changes)} changed rows, corpus SHA-256 {manifest['resultCorpusSHA256']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("bindings", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--include-independent", action="store_true")
    args = parser.parse_args()
    try:
        prepare(ROOT, args.inventory, args.bindings, args.output, args.include_independent)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
