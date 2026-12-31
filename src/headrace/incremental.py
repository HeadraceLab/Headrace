"""
IncrementalScanner - incremental scanner

Scans only the files that changed, for speed: changes are detected by first comparing file state such as the modification time and size, and the content hash when needed; also manages the scan cache.

Entries on disk carry an HMAC-SHA256 signature made with the local key (see utils.cache_key for the key): only entries with a valid signature are trusted;
entries without a signature or with a wrong one (for example, a cache shipped in the repository) are used only for change detection.
"""

import os
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Set, Optional, Tuple
from dataclasses import dataclass


from . import derived
from .project_place import contains
from .repository_files import FILE_KINDS, read_repository_file
from .safe_io import path_exists
from .utils import (
    cache_key, cache_write_root, ensure_cache_dir, error_reason, record_signature_ok, sign_record,
    write_log, write_text_in_dir,
)

from .scanner import file_digest, walk_source_files

# Trust window for the modification time (seconds): when a file's mtime is less than this long before the moment of recording, there may still be
# changes with the same timestamp within the file system's timestamp granularity; such records skip the "mtime unchanged means unchanged" fast path and compare content instead.
RACY_WINDOW = 2.0


@dataclass
class ScanCache:
    """Scan cache

    trusted: the entry was parsed by this process, or was read from disk with a valid local signature. Untrusted entries are used only for change detection:
    their scan_result is not trusted, and their state fingerprint is not refreshed (the fields on disk come from the repository, and refreshing would "launder" a forged result).
    durable: entries where this is False (the scan verdict depends on machine load or limits, for example a trial parse that timed out) are used only for change detection within this process
    (an unchanged file is not parsed again); they are not written to disk and not reused through reusable_result: the next process parses the file again.
    """
    file_path: str
    mtime: float
    file_hash: str
    scan_result: Dict
    last_scan_time: float
    trusted: bool = False
    durable: bool = True


# Fields of a disk entry (plus the optional signature sig); the signature covers the entry's path key and these fields
_RECORD_FIELDS = ("file_path", "mtime", "file_hash", "scan_result", "last_scan_time")
_SIGNATURE_FIELD = "sig"
_SIGNATURE_PURPOSE = "headrace/scan-cache/1"
# _fp_place: where the project holds the file (place_of): a record is used only while the judgement of the read that
# made it is the same (the designer's letter 8 (a); the second look's k2scanb-1 and k2scanb-x1). A record written
# without it (before this key) is never reused, and its change is told by its content read as the scan reads it (which
# judges the place)
_FINGERPRINT_KEYS = ("_fp_size", "_fp_inode", "_fp_ctime", "_fp_place")
# The place of a file that cannot be judged: equal to no place, so a record of it is never used
_UNJUDGED = "\0"
# Keys in a record that are for internal use only (file fingerprint, entry key) and are not returned to callers of get_cached_result
_INTERNAL_KEYS = _FINGERPRINT_KEYS + ("_format",)


def _signed_payload(file_path: str, record: Dict[str, Any]) -> List[Any]:
    """What the signature covers: the entry's path key and every field that will be trusted (content fingerprint, state fingerprint, scan result, record time)"""
    return [file_path] + [record[name] for name in _RECORD_FIELDS]


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _entry_from_disk(file_path: Any, cache_data: Any, key: Optional[bytes]) -> Optional[ScanCache]:
    """One record on disk: returns an entry when all fields are present with the right types (trusted only with a valid signature), otherwise None (discarded)"""
    if not isinstance(file_path, str) or not isinstance(cache_data, dict):
        return None
    if set(cache_data) - {_SIGNATURE_FIELD} != set(_RECORD_FIELDS):
        return None
    if not (isinstance(cache_data["file_path"], str) and isinstance(cache_data["file_hash"], str)
            and isinstance(cache_data["scan_result"], dict)
            and _is_number(cache_data["mtime"]) and _is_number(cache_data["last_scan_time"])):
        return None
    trusted = record_signature_ok(key, _SIGNATURE_PURPOSE, _signed_payload(file_path, cache_data),
                                  cache_data.get(_SIGNATURE_FIELD))
    return ScanCache(file_path=cache_data["file_path"], mtime=cache_data["mtime"], file_hash=cache_data["file_hash"],
                     scan_result=cache_data["scan_result"], last_scan_time=cache_data["last_scan_time"],
                     trusted=trusted)


class IncrementalScanner:
    """Incremental scanner"""
    
    def __init__(self, project_path: str | os.PathLike, cache_dir: Optional[Path] = None, *, gitignore):
        # A str or any os.PathLike, kept as a Path (cache_dir, when given, is a Path)
        project_path = Path(project_path)
        self.project_path = project_path
        # The project's .gitignore index, or None (see source_walk.walk_source_files)
        self.gitignore = gitignore
        self.cache_dir = cache_dir or (project_path / ".headrace" / "cache")
        # The cache directory is created only on the first save; construction itself writes no files
        # For the default cache (under <project>/.headrace), no symlinks are allowed from the project root to the cache file (so a malicious repository cannot use the cache to write outside the project);
        # any other explicitly given cache directory is a location chosen by the caller: it is created together with its parents on first save, and writes are confined to it
        # The safe read/write functions are always given absolute paths (a relative path is relative to the current directory, as with open())
        self._abs_project = Path(os.path.abspath(project_path))
        self._abs_cache_dir = Path(os.path.abspath(self.cache_dir))
        self._cache_root = cache_write_root(self._abs_project, self._abs_cache_dir)
        self._cache_write_warned = False
        
        self._cache: Dict[str, ScanCache] = {}
        self._cache_file = self.cache_dir / "scan_cache.json"
        self._abs_cache_file = self._abs_cache_dir / "scan_cache.json"
        self._stats = {"hits": 0, "misses": 0, "updated": 0}
        
        # Load the cache
        self._load_cache()
    
    def place_of(self, file_path: str) -> str:
        """Where the project holds the file now, as the read of a source file judges it (project_place.contains, the
        one judgement): its real path relative to the project's real path, "" when the project does not hold it (the
        file is not read: a link not read), _UNJUDGED when it cannot be judged. A kept record agrees with it or is not
        used: a link whose real path has moved out (or in) since the record was made is read, and judged, again"""
        try:
            judged = contains(os.path.realpath(self.project_path), os.path.realpath(self.project_path / file_path))
        except (OSError, ValueError):
            return _UNJUDGED
        return (judged.rel or "") if judged.inside else ""

    def _calculate_file_hash(self, file_path: str) -> str:
        """Content fingerprint of the file, read as the scan reads it (a link whose real path leaves the project is
        not read); empty string when it cannot be read"""
        data = read_repository_file(self.project_path, file_path, FILE_KINDS["source"]).data
        return file_digest(data) if data is not None else ""
    
    def _load_cache(self):
        """Load the cache: entries with missing fields or wrong types are discarded; entries with a valid local signature are trusted, the rest are used only for change detection.
        Without a token of the program, or once a write has found its files changed, nothing is read (derived).
        Every entry is loaded whatever its key: the scan compares the key before it uses one (ProjectScanning._entry_key)"""
        import json
        
        if not derived.may_use_disk_caches():
            return
        if os.path.lexists(self._abs_cache_file):
            try:
                # Symlinks are not followed: when the cache file or its directory is a link, it is not read, and all files are treated as changed
                data = json.loads(read_repository_file(self._cache_root, self._abs_cache_file, FILE_KINDS["scan_cache"])
                                  .raise_for_refusal().decode("utf-8"))
                if not isinstance(data, dict):
                    return
                key = cache_key() if data else None  # Read only; does not create a key
                for file_path, cache_data in data.items():
                    entry = _entry_from_disk(file_path, cache_data, key)
                    if entry is not None:  # Old-format or corrupt entries: discarded, rescanned as changed files
                        self._cache[file_path] = entry
            except Exception:
                pass
    
    def _save_cache(self):
        """Save the cache, unless the files of the program have changed since they were loaded or gave no token (derived)"""
        import json
        
        if not derived.may_write_disk_caches():
            return
        data = {}
        key = cache_key(create=True) if any(c.trusted for c in self._cache.values()) else None
        for file_path, cache in self._cache.items():
            if not cache.durable:
                continue
            record = {
                "file_path": cache.file_path,
                "mtime": cache.mtime,
                "file_hash": cache.file_hash,
                "scan_result": cache.scan_result,
                "last_scan_time": cache.last_scan_time,
            }
            # Only trusted entries are signed; entries used only for change detection are written back as is, unsigned, so a save on this machine cannot turn them into trusted entries
            if cache.trusted and key is not None:
                try:
                    record[_SIGNATURE_FIELD] = sign_record(key, _SIGNATURE_PURPOSE, _signed_payload(file_path, record))
                except (TypeError, ValueError, RecursionError):
                    pass
            data[file_path] = record
        
        try:
            text = json.dumps(data, indent=2, ensure_ascii=False)
            directory = ensure_cache_dir(self._abs_cache_dir, root=self._cache_root)
            write_text_in_dir(directory, self._abs_cache_file.name, text)
        except (OSError, TypeError, ValueError) as e:
            # Failing to write the cache (the directory is a symlink, read-only, etc.) does not affect the scan: warn only once and keep using the memory cache.
            # The warning shows only a relative path (relative to the project root inside the project, or to an explicit external cache directory), never the temporary file's absolute path
            if not self._cache_write_warned:
                self._cache_write_warned = True
                shown = self._abs_cache_file.name
                for base in (self._abs_project, self._abs_cache_dir):
                    try:
                        shown = self._abs_cache_file.relative_to(base).as_posix()
                        break
                    except ValueError:
                        continue
                write_log(f"incremental cache not written to {shown}, not using the disk cache for this run: {error_reason(e)}", "warning")
    
    def get_changed_files(self, extensions: Iterable[str]) -> List[str]:
        """Source files that are new or whose content changed (relative POSIX paths, sorted).

        Directory traversal is the same as the scanner's (should_skip_dir); see is_changed for how changes are judged.
        """
        return [p for p in walk_source_files(self.project_path, extensions, gitignore=self.gitignore)
                if self.is_changed(p)]

    def is_changed(self, file_path: str) -> bool:
        """Whether the file has changed compared with its cache record.

        When the modification time, size, inode and status change time all match the record and the record is trustworthy (the mtime was already outside RACY_WINDOW when recorded),
        the file is judged unchanged directly; otherwise the content fingerprints are compared. When the content is unchanged, the record is refreshed so the next check takes the fast path.
        The status change time takes part in the comparison: changing only the permissions leaves the mtime unchanged, and a file that could not be read before must be read again.
        """
        cached = self._cache.get(file_path)
        if cached is None:
            self._stats["misses"] += 1
            return True
        try:
            st = os.stat(self.project_path / file_path)
        except OSError:
            self._stats["misses"] += 1
            return True
        record = cached.scan_result if isinstance(cached.scan_result, dict) else {}
        # where the project holds the file: a record that says another place is changed; one that says none (written
        # before the key) takes no fast path, and its content is compared, read as the scan reads it, which judges it
        place, known = self.place_of(file_path), record.get("_fp_place")
        if known is not None and known != place:
            self._stats["misses"] += 1
            return True
        same_stat = (known == place and st.st_mtime == cached.mtime
                     and record.get("_fp_size", st.st_size) == st.st_size
                     and record.get("_fp_inode", st.st_ino) == st.st_ino
                     and record.get("_fp_ctime", st.st_ctime) == st.st_ctime)
        if same_stat and cached.mtime < cached.last_scan_time - RACY_WINDOW:
            self._stats["hits"] += 1
            return False
        if cached.file_hash and cached.file_hash == self._calculate_file_hash(file_path):
            # Only trusted entries are refreshed: an untrusted entry's fields come from disk (possibly shipped in the repository), and refreshing them to this machine's real values would make it look reusable
            if cached.trusted:
                cached.mtime = st.st_mtime
                cached.last_scan_time = time.time()
                cached.scan_result.update(_fp_size=st.st_size, _fp_inode=st.st_ino, _fp_ctime=st.st_ctime,
                                          _fp_place=place)
            self._stats["hits"] += 1
            return False
        self._stats["misses"] += 1
        return True
    
    def reusable_result(self, file_path: str) -> Optional[Dict]:
        """Return the recorded scan result when it can be reused without reading the file (callers must not modify it), otherwise None.

        Conditions: the entry is trusted (parsed by this process, or a disk entry with a valid local signature), can be kept long term (durable), had its content read (has a content fingerprint),
        carries a complete file fingerprint, its mtime was already outside RACY_WINDOW when recorded, and the modification time, size, inode and status change time match the record exactly.
        Trust comes only from the signature: a cache planted in the repository in advance is never reused, even if every state fingerprint is right (on file systems with predictable inodes).
        """
        cached = self._cache.get(file_path)
        if cached is None or not cached.trusted or not cached.durable:
            return None
        record = cached.scan_result
        if not cached.file_hash or any(k not in record for k in _FINGERPRINT_KEYS):
            return None
        try:
            st = os.stat(self.project_path / file_path)
        except OSError:
            return None
        if (st.st_mtime == cached.mtime and record["_fp_size"] == st.st_size and record["_fp_inode"] == st.st_ino
                and record["_fp_ctime"] == st.st_ctime and cached.mtime < cached.last_scan_time - RACY_WINDOW
                and record["_fp_place"] == self.place_of(file_path)):
            self._stats["hits"] += 1
            return record
        return None

    def get_deleted_files(self, extensions: Optional[Set[str]] = None) -> List[str]:
        """Return the files that are in the cache but have been deleted from disk
        
        Args:
            extensions: Optional set of file extensions to filter by
            
        Returns:
            List of deleted relative file paths
        """
        deleted = []
        for file_path in list(self._cache.keys()):
            if extensions and not any(file_path.endswith(ext) for ext in extensions):
                continue
            full_path = self.project_path / file_path
            if not path_exists(full_path):
                deleted.append(file_path)
        return deleted

    def update_cache(self, file_path: str, scan_result: Dict, save: bool = True,
                     fingerprint: Optional[Tuple[float, int, int, float]] = None, file_hash: Optional[str] = None,
                     durable: bool = True):
        """Record the scan result of a file
        
        Args:
            file_path: Relative POSIX path
            scan_result: Scan result
            save: Whether to write to disk immediately
            fingerprint: (modification time, size, inode, status change time) taken before reading; taken now when omitted
            file_hash: Content fingerprint of what was read; computed now when omitted
            durable: When False, used only for change detection within this process, neither written to disk nor reused (see ScanCache)
        """
        if fingerprint is None:
            st = os.stat(self.project_path / file_path)
            fingerprint = (st.st_mtime, st.st_size, st.st_ino, st.st_ctime)
        if file_hash is None:
            file_hash = self._calculate_file_hash(file_path)
        mtime, size, inode, ctime = fingerprint
        record = dict(scan_result)
        record.update(_fp_size=size, _fp_inode=inode, _fp_ctime=ctime, _fp_place=self.place_of(file_path))
        
        self._cache[file_path] = ScanCache(
            file_path=file_path,
            mtime=mtime,
            file_hash=file_hash,
            scan_result=record,
            last_scan_time=time.time(),
            trusted=True,
            durable=durable,
        )
        
        self._stats["updated"] += 1
        
        if save:
            self._save_cache()
    
    def get_cached_result(self, file_path: str) -> Optional[Dict]:
        """Return the cached scan result
        
        Args:
            file_path: File path
            
        Returns:
            The cached scan result; None when the entry is untrusted (a disk entry without a valid local signature), the file no longer exists,
            the record is older than 5 minutes, or the file has changed compared with the record (judged the same way as is_changed).
            The key of the entry is not asked: one that another version of Headrace or of Python recorded is returned too
        """
        cached = self._cache.get(file_path)
        if cached is None or not cached.trusted:
            return None
        full_path = self.project_path / file_path
        
        # Check whether the file still exists
        if not path_exists(full_path):
            del self._cache[file_path]
            return None
        
        # Check whether the record has expired (5 minutes)
        if time.time() - cached.last_scan_time > 300:
            return None
        
        # Check whether the file was modified: modification time, size, inode and status change time, comparing content when in doubt
        if self.is_changed(file_path):
            return None
        
        # The fingerprint and format fields are internal only and not returned to the caller
        return {k: v for k, v in cached.scan_result.items() if k not in _INTERNAL_KEYS}
    
    def invalidate(self, file_path: Optional[str] = None, save: bool = True):
        """Invalidate the cache
        
        Args:
            file_path: File path; when None, the whole cache is cleared
        """
        if file_path:
            if file_path in self._cache:
                del self._cache[file_path]
        else:
            self._cache.clear()
        
        if save:
            self._save_cache()
    
    def get_stats(self) -> Dict:
        """Return cache statistics"""
        total_files = len(self._cache)
        total_size = sum(
            len(str(cache.scan_result))
            for cache in self._cache.values()
        )
        
        return {
            "total_files": total_files,
            "total_size_bytes": total_size,
            "cache_dir": str(self.cache_dir),
            "hits": self._stats["hits"],
            "misses": self._stats["misses"],
            "updated": self._stats["updated"],
        }
