from pathlib import Path

import pytest

from ai_toolkit.harness.builtin import calculator
from ai_toolkit.harness.capabilities import (
    BUILTIN,
    FILES,
    Capability,
    Context,
    assemble,
)


def names(capabilities: tuple[Capability, ...], context: Context) -> list[str]:
    return [s.name for s in assemble(capabilities, context).registry.specs()]


def test_files_capability_exists_only_with_a_folder(tmp_path: Path) -> None:
    assert names(BUILTIN, Context()) == ["calculator"]
    assert names(BUILTIN, Context(files_dir=tmp_path)) == [
        "calculator",
        "read_file",
        "read_document",
    ]


def test_capability_without_permission_is_refused() -> None:
    sender = Capability(
        "mailer", "Envoie un e-mail.", lambda _: [calculator], permissions=frozenset({"actions"})
    )

    assembly = assemble([sender], Context())

    assert assembly.refused == ["mailer"]
    assert assembly.registry.specs() == []


def test_allowed_permissions_can_be_widened_explicitly() -> None:
    sender = Capability(
        "mailer", "Envoie un e-mail.", lambda _: [calculator], permissions=frozenset({"actions"})
    )

    assembly = assemble([sender], Context(), allowed=frozenset({"actions"}))

    assert assembly.refused == []


def test_capability_says_which_files_it_handles() -> None:
    assert FILES.handles("text/plain")
    assert FILES.handles("application/json")
    assert not FILES.handles("application/pdf")


def test_two_capabilities_cannot_give_the_same_tool() -> None:
    twin = Capability("twin", "Doublon.", lambda _: [calculator])

    with pytest.raises(ValueError, match="double"):
        assemble([*BUILTIN, twin], Context())


def test_assembly_says_which_tool_reads_a_file_type(tmp_path: Path) -> None:
    with_folder = assemble(BUILTIN, Context(files_dir=tmp_path))

    assert with_folder.tools_for("text/plain") == ["read_file"]
    assert with_folder.tools_for("application/pdf") == ["read_document"]
    assert with_folder.tools_for("image/png") == []  # aucune capacité ne lit les images
    assert assemble(BUILTIN, Context()).tools_for("text/plain") == []  # pas de dossier
