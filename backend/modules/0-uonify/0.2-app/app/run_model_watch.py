"""Tarea programada del vigilante de modelos: ``python -m app.run_model_watch [--once]``.

En DEV corre como un hilo del ``billing-worker`` (``start_background``), sin servicio nuevo en
la infraestructura. Hace una pasada al arrancar (tras un pequeño retraso) y después una cada 24 h. Un candado en Redis impide dos
pasadas a la vez. Sin ``model-watch.json`` en los secretos, no hace nada y lo dice una vez al día.
"""
import logging
import sys
import time

from . import model_catalog as catalog
from .database import Database
from .model_watch import ModelWatch, WatchConfig, WatchError, LOCK_KEY
from .settings import load_settings

logger = logging.getLogger('uonify.model_watch')
INTERVAL_SECONDS = 24 * 60 * 60
START_DELAY_SECONDS = 300
LOCK_SECONDS = 60 * 60


def run_once(settings, database) -> bool:
    try:
        config = WatchConfig.load(settings.secrets_directory)
    except (WatchError, ValueError, ArithmeticError) as error:
        logger.warning('model_watch_config_invalid error_class=%s', type(error).__name__)
        return False
    if config is None:
        logger.warning('model_watch_idle reason=sin_model-watch.json')
        return False
    client = catalog.STORE._redis()
    if client is None:
        logger.warning('model_watch_idle reason=sin_redis')
        return False
    if not client.set(LOCK_KEY, '1', nx=True, ex=LOCK_SECONDS):
        logger.warning('model_watch_skip reason=otra_pasada_en_curso')
        return False
    watch = None
    try:
        watch = ModelWatch(settings, database)
        report = watch.run_once(config)
        logger.warning('model_watch_done discovered=%d probed=%d changes=%d over_budget=%d',
                       report.discovered, len(report.probed), len(report.changes),
                       len(report.skipped_budget))
        return True
    except WatchError as error:
        logger.warning('model_watch_failed stage=%s reason=%s',
                       getattr(watch, 'stage', 'inicio'), error)
        return False
    except Exception as error:  # Nunca el mensaje: puede llevar datos del proveedor.
        logger.warning('model_watch_failed stage=%s error_class=%s',
                       getattr(watch, 'stage', 'inicio'), type(error).__name__)
        return False
    finally:
        client.delete(LOCK_KEY)


def _loop(settings, database):
    time.sleep(START_DELAY_SECONDS)
    while True:
        run_once(settings, database)
        time.sleep(INTERVAL_SECONDS)


def start_background(settings, database):
    import threading
    thread = threading.Thread(target=_loop, args=(settings, database), name='model-watch',
                              daemon=True)
    thread.start()
    return thread


def main(argv=None):
    logging.basicConfig(level=logging.INFO)
    argv = sys.argv[1:] if argv is None else argv
    settings = load_settings()
    database = Database(settings.database)
    if '--once' in argv:
        return 0 if run_once(settings, database) else 1
    _loop(settings, database)


if __name__ == '__main__':
    raise SystemExit(main())
