"""Звірка списків файлів між джерельним і цільовим торрентами."""

from __future__ import annotations


def _normalize(files: list[tuple[str, int]], ignore_root: bool) -> list[tuple[str, int]]:
    norm = [(p.replace("\\", "/").strip("/"), int(s)) for p, s in files]

    if ignore_root and norm:
        roots = {p.split("/", 1)[0] for p, _ in norm}
        if len(roots) == 1:
            stripped: list[tuple[str, int]] = []
            for path, size in norm:
                if "/" in path:
                    stripped.append((path.split("/", 1)[1], size))
                else:
                    stripped.append((path, size))
            norm = stripped

    return sorted(norm)


def signature(files: list[tuple[str, int]], ignore_root: bool = True) -> tuple:
    """Канонічний відбиток вмісту торрента (нормалізований список файлів)."""
    return tuple(_normalize(files, ignore_root))


def files_equal(
    source_files: list[tuple[str, int]],
    candidate_files: list[tuple[str, int]],
    ignore_root: bool = True,
    compare_sizes: bool = True,
) -> bool:
    if compare_sizes:
        return _normalize(source_files, ignore_root) == _normalize(candidate_files, ignore_root)

    src = sorted(p for p, _ in _normalize(source_files, ignore_root))
    cand = sorted(p for p, _ in _normalize(candidate_files, ignore_root))
    return src == cand
