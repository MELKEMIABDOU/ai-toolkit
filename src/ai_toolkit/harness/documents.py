"""Lecture des documents (PDF, Word, Excel, PowerPoint…) avec MarkItDown.

La conversion tourne dans un processus séparé, avec un temps et une mémoire limités : un
fichier piégé peut faire planter ou bloquer ce processus, jamais l'agent (isolation légère).
"""

import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel, Field

from ai_toolkit.harness.tools import Tool

DOCUMENT_SUFFIXES = frozenset({".pdf", ".docx", ".pptx", ".xlsx", ".xls"})
DOCUMENT_TYPES = (
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.*",  # docx, pptx, xlsx
    "application/vnd.ms-excel",  # xls
)


class DocumentError(Exception):
    """Document illisible : format non pris en charge, fichier abîmé, trop long à convertir."""


def _limit_memory(megabytes: int) -> None:
    import resource  # Linux / WSL uniquement

    limit = megabytes * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def convert_document(path: Path, *, timeout: float = 30.0, memory_mb: int = 2048) -> str:
    """Convertit un document en texte (Markdown) dans un processus séparé."""
    try:
        done = subprocess.run(  # noqa: S603 : notre propre module, sans shell
            [sys.executable, "-I", "-m", "ai_toolkit.harness.documents", str(path)],
            capture_output=True,
            timeout=timeout,
            preexec_fn=lambda: _limit_memory(memory_mb),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise DocumentError(f"Conversion trop longue (plus de {timeout:.0f} s).") from exc
    if done.returncode != 0:
        reason = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise DocumentError(f"Document illisible : {reason[-1][:200] if reason else 'erreur'}")
    text = done.stdout.decode("utf-8", "replace")
    if "\x00" in text:  # MarkItDown renvoie le contenu brut d'un fichier qu'il ne comprend pas
        raise DocumentError("Document illisible : fichier abîmé ou format non reconnu.")
    return text


class ReadDocumentArgs(BaseModel):
    path: str = Field(description="Chemin du document, relatif au dossier de travail")
    part: int = Field(default=1, ge=1, description="Partie à lire (1 pour commencer)")


def make_read_document(
    root: Path, *, part_chars: int = 6_000, max_bytes: int = 10_000_000, timeout: float = 30.0
) -> Tool:
    """`read_document` ne lit QUE dans `root`, et renvoie le texte par parties."""
    base = root.resolve()
    cache: dict[tuple[Path, int, int], str] = {}  # (fichier, taille, date) -> texte

    def read_document(args: ReadDocumentArgs) -> str:
        target = (base / args.path).resolve()
        if not target.is_relative_to(base):
            raise PermissionError("Accès refusé : le fichier est hors du dossier de travail.")
        if not target.is_file():
            raise FileNotFoundError(f"Fichier introuvable : {args.path}")
        if target.suffix.lower() not in DOCUMENT_SUFFIXES:
            raise ValueError("Format non pris en charge : PDF, Word, Excel, PowerPoint seulement.")
        stat = target.stat()
        if stat.st_size > max_bytes:
            raise ValueError(f"Document trop gros ({max_bytes // 1_000_000} Mo au maximum).")
        key = (target, stat.st_size, stat.st_mtime_ns)
        if key not in cache:
            cache[key] = convert_document(target, timeout=timeout).strip()
        text = cache[key]
        if not text:
            return "Le document ne contient aucun texte lisible (peut-être une image scannée)."
        parts = max(1, -(-len(text) // part_chars))  # division arrondie vers le haut
        if args.part > parts:
            raise ValueError(f"Partie {args.part} inexistante : le document a {parts} partie(s).")
        start = (args.part - 1) * part_chars
        header = f"[{target.name} : partie {args.part} sur {parts}]"
        if args.part < parts:
            header += f" (pour la suite : part={args.part + 1})"
        return f"{header}\n{text[start : start + part_chars]}"

    return Tool(
        name="read_document",
        description=(
            "Lit un document PDF, Word (.docx), Excel (.xlsx, .xls) ou PowerPoint (.pptx) du "
            "dossier de travail et renvoie son texte, par parties. Pour les fichiers texte "
            "(.txt, .csv, .json), utiliser read_file."
        ),
        args_model=ReadDocumentArgs,
        func=read_document,
    )


def main() -> None:
    """Le processus séparé : convertit un fichier local et écrit le texte sur la sortie."""
    from markitdown import MarkItDown  # importé ici : seul le processus séparé le charge

    result = MarkItDown(enable_plugins=False).convert_local(sys.argv[1])
    sys.stdout.write(result.text_content)


if __name__ == "__main__":
    main()
