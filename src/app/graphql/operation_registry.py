"""Trusted (persisted) operations registry.

The manifest maps SHA-256 hashes to canonical operation documents.  In
production only manifest operations execute; arbitrary query text is
rejected before parsing.  The manifest is generated at development time and
shipped inside the deployment artifact (see docs/graphql/persisted-operations.md).
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class TrustedOperation:
    name: str
    document: str
    sha256: str


class OperationRegistry:
    def __init__(self, operations: dict[str, TrustedOperation]) -> None:
        self._by_hash = operations
        self.known_names = frozenset(op.name for op in operations.values())

    @classmethod
    def load(cls, manifest_path: Path) -> OperationRegistry:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        operations: dict[str, TrustedOperation] = {}
        for entry in raw["operations"]:
            document = entry["document"]
            digest = hashlib.sha256(document.encode()).hexdigest()
            if digest != entry["sha256"]:
                raise ValueError(
                    f"manifest hash mismatch for operation {entry['name']!r}: "
                    f"expected {entry['sha256']}, computed {digest}"
                )
            operations[digest] = TrustedOperation(
                name=entry["name"], document=document, sha256=digest
            )
        return cls(operations)

    @classmethod
    def empty(cls) -> OperationRegistry:
        return cls({})

    def get(self, sha256: str) -> TrustedOperation | None:
        return self._by_hash.get(sha256)

    def __len__(self) -> int:
        return len(self._by_hash)
