"""Find byte-identical extras within one inventory while preserving one copy."""

import hashlib
import os
from collections import defaultdict

from .file_preview import ChangedFile, check_entry, inventory_path, open_regular

MAX_FILES = 500
MAX_BYTES = 512 * 1024**2


def duplicate_paths(root, files):
    sizes = defaultdict(list)
    for item in files:
        sizes[item["size_bytes"]].append(item)
    by_hash = {}
    duplicates = {}
    budget = MAX_BYTES
    inspected = 0
    partial = False
    for entries in sizes.values():
        if len(entries) < 2:
            continue
        for item in sorted(entries, key=lambda entry: (entry["modified_at"], entry["path"])):
            if inspected >= MAX_FILES or item["size_bytes"] > budget:
                partial = True
                continue
            inspected += 1
            budget -= item["size_bytes"]
            try:
                with open_regular(inventory_path(root, item["path"])) as source:
                    check_entry(os.fstat(source.fileno()), item)
                    digest = hashlib.sha256()
                    remaining = item["size_bytes"]
                    while remaining:
                        block = source.read(min(1024 * 1024, remaining))
                        if not block:
                            raise ChangedFile
                        remaining -= len(block)
                        digest.update(block)
                    check_entry(os.fstat(source.fileno()), item)
            except (OSError, ChangedFile):
                partial = True
                continue
            key = (item["size_bytes"], digest.digest())
            original = by_hash.setdefault(key, item["path"])
            if original != item["path"]:
                duplicates[item["path"]] = original
    return duplicates, partial
