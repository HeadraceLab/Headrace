"""
ParallelScanner - parallel scanner

Scans files in parallel on a thread pool and provides a per-file scan result cache with an expiry time to speed up scanning; also tracks the file count, elapsed time and cache hits.
"""

import contextvars
import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Dict, Iterable, List, Set, Optional, Callable, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

from . import derived
from .languages import is_minified_js
from .repository_files import FILE_KINDS, read_repository_text
from .utils import (
    GUARD_DIR, cache_key, cache_write_root, ensure_cache_dir, error_reason, is_lexically_within, is_real_dir, name_key,
    record_signature_ok, safe_mkdir, sign_record, verified_dir, write_log, write_text_in_dir,
)

# Purpose tag for disk entry signatures: not interchangeable with the incremental cache's signatures
_SIGNATURE_PURPOSE = "headrace/file-cache/1"
# How many entries a scan writes at once (CacheBatches): before each write the files of the program are looked at again
# (derived.may_write_disk_caches), a look far dearer than the write of one entry
BATCH_ENTRIES = 200


@dataclass
class ScanStats:
    """Scan statistics"""
    total_files: int = 0
    scanned_files: int = 0
    skipped_files: int = 0
    total_time: float = 0
    scan_time: float = 0
    cache_hits: int = 0
    cache_misses: int = 0


class ParallelScanner:
    """Parallel scanner"""
    
    def __init__(self, project_path: Path, max_workers: int = 4):
        self.project_path = project_path
        self.max_workers = max_workers
        self._stats = ScanStats()
    
    def scan_files(self, files: List[str], scan_func: Callable, 
                   extensions: Set[str]) -> Dict:
        """Scan files in parallel
        
        Args:
            files: List of file paths
            scan_func: Scan function
            extensions: Set of file extensions
            
        Returns:
            Scan results
        """
        start_time = time.time()
        self._stats = ScanStats()
        
        # Filter files
        suffixes = tuple(extensions)
        valid_files = sorted({f for f in files if f.endswith(suffixes) and not is_minified_js(f)})
        self._stats.total_files = len(valid_files)
        
        # Scan in parallel
        results = {}
        # Up to one tree-sitter worker process per scan worker (HEADRACE_TREE_SITTER_WORKERS), so that the scan threads
        # do not wait on one worker; the extra workers end with the scan
        from .ts_worker import get_worker
        with get_worker().pool(self.max_workers), ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Each task runs in a copy of this call's context, so what it reads is said to the call's collector of
            # notes (result_notes; the lead's ruling A of 2026-12-18, condition 3) and its check operation and budget
            future_to_file = {
                executor.submit(contextvars.copy_context().run, scan_func, file_path): file_path
                for file_path in valid_files
            }
            
            for future in as_completed(future_to_file):
                file_path = future_to_file[future]
                try:
                    result = future.result()
                    if result:
                        results[file_path] = result
                        self._stats.scanned_files += 1
                    else:
                        self._stats.skipped_files += 1
                except Exception as e:
                    from .utils import write_log
                    write_log(f"parallel scan of {file_path} failed: {type(e).__name__}: {e}", "warning")
                    self._stats.skipped_files += 1
        
        self._stats.total_time = time.time() - start_time
        self._stats.scan_time = self._stats.total_time
        
        # Completion order is nondeterministic: return results sorted by path so the merged result does not depend on thread scheduling
        return {path: results[path] for path in sorted(results)}
    
    def get_stats(self) -> Dict:
        """Return scan statistics"""
        return {
            "total_files": self._stats.total_files,
            "scanned_files": self._stats.scanned_files,
            "skipped_files": self._stats.skipped_files,
            "total_time_ms": self._stats.total_time * 1000,
            "scan_time_ms": self._stats.scan_time * 1000,
            "files_per_second": self._stats.scanned_files / self._stats.scan_time if self._stats.scan_time > 0 else 0,
            "cache_hits": self._stats.cache_hits,
            "cache_misses": self._stats.cache_misses,
        }


class OptimizedCache:
    """Per-file scan result cache (memory + disk).

    Every entry carries a file fingerprint (mtime in nanoseconds and size); an entry whose fingerprint does not match is treated as stale;
    disk file names are the SHA-1 of the key, so a/b.py and a_b.py do not collide.
    Disk entries carry a signature made with the local key (covering the key, the fingerprint and the data), and only entries with a valid signature are trusted: entries shipped in the repository are not used even if their fingerprint is right;
    when the local key is unavailable, disk entries are neither written nor read, and only the memory cache is used,
    and so it is when no token of the program can be made, and once a write has found its files changed (derived).
    Each instance checks (and if needed creates) the cache directory once; after that every entry is read and written directly inside the checked directory (without following symlinks);
    when a checked directory disappears (for example, it was deleted), it is checked and created again.
    """
    
    def __init__(self, cache_dir: Path, ttl: int = 300, root: Optional[Path] = None):
        self.cache_dir = Path(cache_dir)
        self.ttl = ttl
        self._memory_cache: Dict[str, tuple] = {}  # key -> (data, timestamp, fingerprint)
        # Write root: no symlinks are allowed between it and the cache files. Uses root when given; when the cache is under <project>/.headrace
        # it is the project root; any other location was chosen explicitly by the caller, and the cache directory itself is the root (created together with its parents on first write).
        # The safe read/write functions are always given absolute paths (a relative path is relative to the current directory, as with open())
        self._abs_dir = Path(os.path.abspath(self.cache_dir))
        if root is not None and is_lexically_within(root, self._abs_dir):
            self._root = Path(os.path.abspath(root))
        else:
            self._root = cache_write_root(self._infer_root(self._abs_dir), self._abs_dir)
        self._write_warned = False
        self._write_dir: Optional[Path] = None  # Directory already checked and created (including the .gitignore marker)
        self._read_dir: Optional[Path] = None  # Directory already checked and readable
        self._read_checked = False  # Checked once before reading but the directory was missing or unsafe: not checked again until a successful write
    
    @staticmethod
    def _infer_root(cache_dir: Path) -> Optional[Path]:
        """When the cache directory looks like <project>/.headrace/cache/files, the project root is the parent of .headrace.
        Like cache_write_root, .headrace is recognized by name_key (NFC + casefold): on a case-insensitive file system
        .HEADRACE is .headrace, and must not be mistaken for a directory chosen explicitly by the caller just because it is spelled differently."""
        for parent in cache_dir.parents:
            if name_key(parent.name) == GUARD_DIR:
                return parent.parent
        return None
    
    def _cache_file(self, key: str) -> Path:
        return self.cache_dir / self._file_name(key)
    
    @staticmethod
    def _file_name(key: str) -> str:
        return hashlib.sha1(key.encode("utf-8")).hexdigest() + ".json"
    
    def _disk_dir_is_safe(self) -> bool:
        """The cache directory (and its parents up to the write root) are real directories, not symlinks"""
        return is_real_dir(self._root, self._abs_dir)
    
    def _readable_dir(self) -> Optional[Path]:
        """Cache directory for reading: the already-checked one; otherwise check once (creating nothing)"""
        # Parallel scan threads may run the first check at the same time: the check is idempotent, so no lock is taken
        directory = self._read_dir
        if directory is not None or self._read_checked:
            return directory
        try:
            directory = self._read_dir = verified_dir(self._root, self._abs_dir)
        except (OSError, ValueError):
            self._read_checked = True
        return directory
    
    def _writable_dir(self) -> Path:
        """Cache directory for writing: checked and created on first write (together with the .gitignore marker), then used directly"""
        directory = self._write_dir
        if directory is not None:
            return directory
        parent = self._abs_dir.parent
        if self._abs_dir.name == "files" and parent != self._root and is_lexically_within(self._root, parent):
            # <project>/.headrace/cache/files: the marker goes in cache/ so it also covers the incremental cache
            ensure_cache_dir(parent, root=self._root)
            directory = safe_mkdir(self._root, self._abs_dir)
        else:
            directory = ensure_cache_dir(self._abs_dir, root=self._root)
        self._write_dir = self._read_dir = directory
        return directory
    
    def _forget_dirs(self) -> None:
        """A checked directory has disappeared: check again"""
        self._write_dir = self._read_dir = None
        self._read_checked = False
    
    def get(self, key: str, fingerprint: Optional[list] = None) -> Optional[Dict]:
        """Return a cached entry; None when the fingerprint does not match"""
        entry = self._memory_cache.get(key)
        if entry is not None:
            data, timestamp, cached_fp = entry
            if time.time() - timestamp < self.ttl and cached_fp == fingerprint:
                return data
            self._memory_cache.pop(key, None)
        
        if not derived.may_use_disk_caches():
            return None
        directory = self._readable_dir()
        if directory is None:
            return None
        try:
            # Read without following symlinks
            stored = json.loads(read_repository_text(directory, self._file_name(key), FILE_KINDS["scan_cache"]))
        except (OSError, ValueError):
            return None
        if (isinstance(stored, dict) and stored.get("key") == key
                and stored.get("fingerprint") == fingerprint and "data" in stored
                and record_signature_ok(cache_key(), _SIGNATURE_PURPOSE, [key, fingerprint, stored["data"]],
                                        stored.get("sig"))):
            self._memory_cache[key] = (stored["data"], time.time(), fingerprint)
            return stored["data"]
        return None
    
    def set(self, key: str, data: Dict, fingerprint: Optional[list] = None):
        """Store a cache entry, after a look at the files of the program for it alone (derived.may_write_disk_caches)"""
        self._store([(key, data, fingerprint)])
    
    def _store(self, entries: Iterable[Tuple[str, Dict, Optional[list]]]) -> None:
        """Store entries, each (key, data, fingerprint), after one look at the files of the program for all of them"""
        entries = list(entries)
        for key, data, fingerprint in entries:
            self._memory_cache[key] = (data, time.time(), fingerprint)
        if not entries or not derived.may_write_disk_caches():
            return
        secret = cache_key(create=True)
        if secret is None:
            return  # Without a local key, disk entries would not be trusted, so nothing is written (cache_key has already warned about why)
        for key, data, fingerprint in entries:
            self._write_entry(secret, key, data, fingerprint)
    
    def _write_entry(self, secret: bytes, key: str, data: Dict, fingerprint: Optional[list]) -> None:
        """Write one entry to its file, signed with the local key. One that cannot be made or written costs itself alone:
        its error is logged and not raised, so neither the scan nor another entry of its batch is touched (memory that runs
        out is no such error, and is raised)"""
        try:
            name = self._file_name(key)
            signature = sign_record(secret, _SIGNATURE_PURPOSE, [key, fingerprint, data])
            text = json.dumps({"key": key, "fingerprint": fingerprint, "data": data, "sig": signature},
                              ensure_ascii=False)
        except (TypeError, ValueError, RecursionError) as e:
            # This entry alone, such as that of a source file whose name is not valid UTF-8: the others can be written
            write_log(f"the entry of {key} was not written to the file cache, so a new process reads the file again: {error_reason(e)}", "warning")
            return
        try:
            try:
                write_text_in_dir(self._writable_dir(), name, text)
            except (FileNotFoundError, NotADirectoryError):
                if self._write_dir is None:
                    raise  # The check itself failed
                # A previously checked directory has disappeared (for example, it was deleted): check again (creating it if needed) once and write
                self._forget_dirs()
                write_text_in_dir(self._writable_dir(), name, text)
        except (OSError, TypeError, ValueError) as e:
            # Failing to write the disk cache does not affect the scan: warn only once and keep using the memory cache; the warning shows only a relative path
            if not self._write_warned:
                self._write_warned = True
                write_log(f"file cache not written to {self._shown(name)}, not using the disk cache for this run: {error_reason(e)}", "warning")
    
    def _shown(self, name: str) -> str:
        """Cache file path shown in logs: relative to the write root (for the project cache, relative to the project root)"""
        try:
            return (self._abs_dir / name).relative_to(self._root).as_posix()
        except ValueError:
            return name
    
    def invalidate(self, key: Optional[str] = None):
        """Invalidate the cache"""
        if key:
            self._memory_cache.pop(key, None)
        else:
            self._memory_cache.clear()
        # When the cache directory is reached through a symlink, nothing is deleted, so nothing outside the project gets removed
        if not self._disk_dir_is_safe():
            return
        if key:
            cache_file = self._abs_dir / self._file_name(key)
            if os.path.lexists(cache_file):
                cache_file.unlink()
        else:
            for cache_file in self._abs_dir.glob("*.json"):
                cache_file.unlink()
    
    def get_stats(self) -> Dict:
        """Return cache statistics"""
        return {
            "memory_cache_size": len(self._memory_cache),
            "file_cache_size": len(list(self.cache_dir.glob("*.json"))),
        }


class CacheBatches:
    """The entries one scan makes, on their way to its OptimizedCache in batches of BATCH_ENTRIES, each written after one
    look at the files of the program (OptimizedCache._store): a scan that is killed keeps every batch written before,
    and loses the entries waiting and those of the batches the scan threads, which share this, are just writing.
    As a context manager it writes what is left when the scan ends, by an exception too."""
    
    def __init__(self, cache: OptimizedCache):
        self._cache = cache
        self._waiting: List[Tuple[str, Dict, Optional[list]]] = []
        self._lock = threading.Lock()
    
    def __enter__(self) -> "CacheBatches":
        return self
    
    def __exit__(self, *exc) -> None:
        self._write(1)
    
    def add(self, key: str, data: Dict, fingerprint: Optional[list]) -> None:
        """Take an entry; the one that fills a batch writes it"""
        with self._lock:
            self._waiting.append((key, data, fingerprint))
        self._write(BATCH_ENTRIES)
    
    def _write(self, at_least: int) -> None:
        """Hand the waiting entries to the cache when there are at_least so many"""
        with self._lock:
            if len(self._waiting) < at_least:
                return
            batch, self._waiting = self._waiting, []
        self._cache._store(batch)
