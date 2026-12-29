"""Verified local saves with a single confirmation for an entire export."""
import os
from pathlib import Path
import shutil
import tempfile


def confirm(parent, paths, library=None):
    from tkinter import messagebox
    if library and any(p.resolve().is_relative_to(Path(library).resolve()) for p in paths):
        raise ValueError("Choose a location outside the managed Library folder.")
    return messagebox.askyesno("Replace existing files?",
        "Replace these files?\n\n" + "\n".join(str(p) for p in paths),
        icon="warning", default="no", parent=parent)


def signature(path):
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def write_files(files, approve=None):
    """Stage and verify all bytes first. On a write error roll back earlier replacements."""
    files = {Path(p):payload for p,payload in files.items()}
    before = {p:signature(p) for p in files}
    existing = [p for p in files if before[p] is not None]
    if existing:
        if approve is None:
            raise FileExistsError(f"{existing[0]} already exists.")
        if any(not p.is_file() or p.is_symlink() for p in existing):
            raise ValueError("Choose a regular file for replacement.")
        if not approve(existing):
            return False
    staged, backups, done = {}, {}, []
    try:
        for path,data in files.items():
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
                staged[path] = Path(f.name)
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            if staged[path].read_bytes()!=data:
                raise OSError("Staged file failed readback.")
            if path in existing:
                with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
                    backups[path] = Path(f.name)
                shutil.copy2(path,backups[path])
        for path,data in files.items():
            if signature(path)!=before[path]:
                raise OSError(f"{path.name} changed while saving. Try again.")
            if path in backups:
                os.replace(staged[path],path)
            elif os.name=="nt":
                os.rename(staged[path],path)  # Windows refuses an existing target.
            else:
                os.link(staged[path],path)
            done.append(path)
            if path.read_bytes()!=data:
                raise OSError(f"Readback failed for {path.name}.")
        return True
    except OSError as error:
        recovery = []
        for path in reversed(done):
            old = backups.pop(path,None)
            try:
                if old:
                    os.replace(old,path)
                else:
                    path.unlink(missing_ok=True)
            except OSError:
                recovery.append(str(old or path))
        if recovery:
            raise OSError("Check recovery files at " + ", ".join(recovery)) from error
        raise
    finally:
        for temp in (*staged.values(),*backups.values()):
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
