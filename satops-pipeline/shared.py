import json, os, re, fcntl, logging
from logging.handlers import RotatingFileHandler
from contextlib import contextmanager

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_LOGGERS = {}

def strip_ansi(text):
    return ANSI_ESCAPE_RE.sub("", text)

def write_pipeline_log(base_dir, line, max_bytes=2 * 1024 * 1024, backup_count=5):
    clean = strip_ansi(line).rstrip("\r\n")
    log_dir = os.path.join(base_dir, "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.abspath(os.path.join(log_dir, "pipeline.log"))
    logger = _LOGGERS.get(log_path)
    if logger is None:
        logger = logging.getLogger(f"satops.{log_path}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        handler = RotatingFileHandler(log_path, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        _LOGGERS[log_path] = logger
    logger.info(clean)
    for h in logger.handlers:
        h.flush()

def atomic_write_json(path, data):
    tmp_path = path + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)

@contextmanager
def locked_file(lock_path):
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    with open(lock_path, "a") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)

def update_sidecar(sidecar_path, lock_path, updates):
    with locked_file(lock_path):
        data = {}
        if os.path.exists(sidecar_path):
            with open(sidecar_path, "r") as f:
                data = json.load(f)
        for k, v in updates.items():
            if k == "checks" and isinstance(v, dict):
                data.setdefault("checks", {}).update(v)
            else:
                data[k] = v
        atomic_write_json(sidecar_path, data)
        return data

def append_catalogue(catalogue_path, lock_path, entry):
    with locked_file(lock_path):
        tmp_path = catalogue_path + ".tmp"
        if os.path.exists(catalogue_path):
            import shutil
            shutil.copy2(catalogue_path, tmp_path)
        with open(tmp_path, "a") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, catalogue_path)
