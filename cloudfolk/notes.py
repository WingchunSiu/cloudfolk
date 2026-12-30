"""Owner-curated Markdown on the control Volume, loaded afresh at claim time."""

import json
import os
import re
from uuid import UUID

HEADER = "<!-- cloudfolk "


def read_notes(root):
    result = []
    for path in (root / "memory").glob("*.md"):
        header, _, text = path.read_text(encoding="utf-8").partition("\n")
        meta = json.loads(header.removeprefix(HEADER).removesuffix(" -->"))
        result.append(dict(id=path.stem, text=text.strip(), **meta))
    return sorted(result, key=lambda note: (-note["updated"], note["id"]))


def edit(root, action, body, now, commit, conflict):
    folder = root / "memory"
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / (str(UUID(body["id"])) + ".md")
    notes = read_notes(root)
    old = next((n for n in notes if n["id"] == path.stem), None)
    if body["revision"] != (old["revision"] if old else 0):
        raise conflict("Memory changed. Reopen Memory to see the latest version.")
    if action == "forget":
        if old:
            path.unlink()
    else:
        if not old and len(notes) >= 100:
            raise conflict("Remove a note first. Memory holds up to 100 notes.")
        if body["pinned"] and sum(n["pinned"] for n in notes if n != old) >= 3:
            raise conflict("You can pin up to three memories.")
        meta = dict(pinned=body["pinned"], updated=now, revision=body["revision"] + 1)
        tmp = path.with_suffix(".next")
        tmp.write_text(
            HEADER + json.dumps(meta) + " -->\n" + body["text"] + "\n", encoding="utf-8"
        )
        os.replace(tmp, path)
    commit()
    return read_notes(root)


def terms(text):
    text = text.casefold()
    words = set(re.findall(r"[a-z0-9][a-z0-9_.+-]{1,}", text))
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        words.update(run[i : i + 2] for i in range(len(run) - 1))
    return words - {
        "the",
        "what",
        "about",
        "can",
        "you",
        "and",
        "are",
        "for",
        "my",
        "is",
        "to",
        "in",
        "of",
        "怎么",
        "什么",
        "一下",
        "一个",
        "我们",
    }


def recall(notes, prompt):
    query = terms(prompt)

    def rank(n):
        return (n["pinned"], len(terms(n["text"]) & query), n["updated"])

    chosen = []
    for note in sorted(notes, key=rank, reverse=True):
        pinned, score, _ = rank(note)
        if pinned or score:
            chosen.append(note)
        if len(chosen) >= 5:
            break
    return chosen
