"""Build a registry's index.json from its extension manifests.

Registry repo layout:
    quick_picks.json                 {"Web Developer": ["javascript", ...], ...}
    extensions/<id>/manifest.json    one folder per extension
    index.json                       generated: everything Py Design Studio needs in one download

Used by Py Design Studio's Extension Creator ("Add to Registry Folder") and copied into the
registry repo as tools/build_index.py, so it has no Qt dependency.
"""
import datetime
import json
import os

try:
    from pycode.extensions.manifest import CATEGORIES, SCHEMA, validate
except ImportError:  # running standalone inside the registry repo
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from manifest import CATEGORIES, SCHEMA, validate  # type: ignore


def build_index(folder: str, name: str = "Py Design Studio Official Extensions",
                publisher: str = "Wolfman-OG") -> tuple[dict, list[str]]:
    """Read every manifest under folder/extensions, write folder/index.json.
    Returns (index, problems)."""
    problems = []
    extensions = []
    ext_dir = os.path.join(folder, "extensions")
    for entry in sorted(os.listdir(ext_dir)) if os.path.isdir(ext_dir) else []:
        path = os.path.join(ext_dir, entry, "manifest.json")
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                manifest = json.load(fh)
        except (OSError, ValueError) as exc:
            problems.append(f"{entry}: can't read manifest ({exc})")
            continue
        errors = validate(manifest)
        if manifest.get("id") != entry:
            errors.append(f"folder name '{entry}' must match id '{manifest.get('id')}'")
        if errors:
            problems.append(f"{entry}: " + "; ".join(errors))
            continue
        extensions.append(manifest)

    ids = {m["id"] for m in extensions}
    for m in extensions:
        for dep in m.get("dependencies", []):
            if dep not in ids:
                problems.append(f"{m['id']}: dependency '{dep}' is not in the registry")

    quick_picks = {}
    qp_path = os.path.join(folder, "quick_picks.json")
    if os.path.isfile(qp_path):
        with open(qp_path, encoding="utf-8") as fh:
            for pick, members in json.load(fh).items():
                missing = [i for i in members if i not in ids]
                if missing:
                    problems.append(f"quick pick '{pick}': unknown ids {missing}")
                quick_picks[pick] = [i for i in members if i in ids]

    order = {c: i for i, c in enumerate(CATEGORIES)}
    extensions.sort(key=lambda m: (order.get(m["category"], 99), m["name"].lower()))
    index = {
        "schema": SCHEMA,
        "name": name,
        "publisher": publisher,
        "updated": datetime.date.today().isoformat(),
        "quick_picks": quick_picks,
        "extensions": extensions,
    }
    with open(os.path.join(folder, "index.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(index, fh, indent=2)
        fh.write("\n")
    return index, problems


def add_manifest(folder: str, manifest: dict) -> tuple[str, list[str]]:
    """Write extensions/<id>/manifest.json into a registry folder and rebuild index.json."""
    target_dir = os.path.join(folder, "extensions", manifest["id"])
    os.makedirs(target_dir, exist_ok=True)
    target = os.path.join(target_dir, "manifest.json")
    with open(target, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=2)
        fh.write("\n")
    _, problems = build_index(folder)
    return target, problems


if __name__ == "__main__":
    import sys
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    index, problems = build_index(root)
    print(f"index.json written with {len(index['extensions'])} extensions")
    for p in problems:
        print("WARNING:", p)
    sys.exit(1 if problems else 0)
