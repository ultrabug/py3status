import logging
import os
import time
from pathlib import Path
from pickle import dump, load
from tempfile import NamedTemporaryFile
from threading import Lock

logger = logging.getLogger(__name__)


class Storage:
    def __init__(self):
        self.data = {}
        self.initialized = False
        # modules run in their own threads; pickling while another one
        # changes the data raises "dictionary changed size during iteration"
        self.lock = Lock()

    def init(self, py3_wrapper):
        with self.lock:
            if not self.initialized:
                self._init(py3_wrapper)

    def _init(self, py3_wrapper):
        self.py3_wrapper = py3_wrapper
        self.config = py3_wrapper.config
        py3_config = self.config.get("py3_config", {})

        # a name goes in the cache dir, an absolute path is used as-is
        storage = py3_config.get("py3status", {}).get("storage", "py3status_cache.data")
        cache_dir = Path(os.environ.get("XDG_CACHE_HOME") or "~/.cache").expanduser()
        self.storage_path = cache_dir / Path(os.path.expandvars(storage)).expanduser()

        try:
            with self.storage_path.open("rb") as f:
                self.data = load(f)
        except FileNotFoundError:
            # no cache yet
            pass
        except Exception as err:
            logger.warning("cannot load %s, starting empty: %s", self.storage_path, err)

        logger.info("path: %s", self.storage_path)
        if self.data:
            logger.debug(
                "keys: %s",
                {module_name: list(module_data) for module_name, module_data in self.data.items()},
            )
        self.initialized = True

    def save(self):
        """
        Save our data to disk. We want to always have a valid file.
        """
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.storage_path.parent, delete=False) as f:
            tmppath = Path(f.name)
            try:
                dump(self.data, f)
                f.flush()
                os.fsync(f.fileno())
                tmppath.rename(self.storage_path)
            except BaseException:
                tmppath.unlink()
                raise

    def storage_set(self, module_name, key, value):
        if key.startswith("_"):
            raise ValueError('cannot set keys starting with an underscore "_"')

        if self.data.get(module_name, {}).get(key) == value:
            return

        with self.lock:
            module_data = self.data.setdefault(module_name, {})
            previous = dict(module_data)
            module_data[key] = value
            ts = time.time()
            module_data.setdefault("_ctime", ts)
            module_data["_mtime"] = ts
            try:
                self.save()
            except Exception:
                # don't keep a value that cannot be saved, or every later save fails
                if previous:
                    self.data[module_name] = previous
                else:
                    del self.data[module_name]
                raise

    def storage_get(self, module_name, key):
        return self.data.get(module_name, {}).get(key, None)

    def storage_del(self, module_name, key=None):
        with self.lock:
            if key is None:
                if self.data.pop(module_name, None) is not None:
                    self.save()
            elif key in self.data.get(module_name, {}):
                del self.data[module_name][key]
                self.save()

    def storage_keys(self, module_name):
        return list(self.data.get(module_name, {}))
