"""Separate durable chat worker; the HTTP server only accepts work."""
import logging
import os
import signal
import time
from threading import Event
from uuid import uuid4
from .settings import load_settings
from .database_pool import PooledDatabase
from .google_cloud_provider import GoogleCloudProvider
from .google_drive_provider import GoogleDriveProvider
from .uony_engine import EngineProviders, enabled_engines
from .uony_queue_health import WorkerMonitor
from .uony_conversation_worker import ConversationWorker
from .uony_drive_scope import purge_expired
from .product_materials import ProductMaterials
from .product_materials_adk import pilot_adapter
from .product_requirements import ProductRequirements
from .product_reasoning import ProductReasoning
from .amazon_incidents_service import AmazonIncidents
from .amazon_provider import AmazonProvider

# 11-12 (hilo «Uony tan rápido como Gemini»): medido en ai-dev, una petición esperaba de
# mediana 0,7 s (hasta 1,1 s) a que el ejecutor despertara de su pausa de 1 s. Ahora mira
# la cola cada IDLE_POLL_SECONDS; la recuperación de trabajos caídos sigue a su ritmo de 1 s.
IDLE_POLL_SECONDS = 0.15
RECOVER_EVERY_SECONDS = 1.0
# 18-12-2026: cada vuelta abría una conexión nueva (~80 ms de CPU de PostgreSQL por scram); a 0,15 s eran
# ~7 por segundo y, sin nadie usando la app, gastaban todo el crédito de CPU del t4g.medium de ai-dev
# (anclado en su 20 %: todo iba lento). El ejecutor y su monitor reutilizan conexiones abiertas.
WORKER_DB_POOL = 4


def main():
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s')
    settings=load_settings()
    database=PooledDatabase(settings.database,pool_size=os.environ.get('UONIFY_WORKER_DB_POOL',WORKER_DB_POOL))
    database.migrate()
    cloud=GoogleCloudProvider(settings)
    materials=ProductMaterials(settings,database,GoogleDriveProvider(settings),cloud,
                               adk_analyzer=pilot_adapter(settings))
    requirements=ProductRequirements(settings,database,AmazonProvider(settings).config)
    requirements.reasoning=ProductReasoning(settings,database,materials,requirements)
    incidents=AmazonIncidents(settings,database,AmazonProvider(settings).config)
    worker=ConversationWorker(settings,database,cloud,EngineProviders(settings),incidents,requirements,materials)
    stop=Event();worker_id='conversation-'+uuid4().hex
    signal.signal(signal.SIGTERM,lambda *_:stop.set())
    signal.signal(signal.SIGINT,lambda *_:stop.set())
    monitor=WorkerMonitor(database,worker_id,enabled_engines(settings),
                          policy=worker.queue.recovery_policy)
    purged_at=0.0
    recovered_at=0.0
    with monitor.running():
        while not stop.is_set():
            try:
                # Scheduled cleanup of expired Drive scopes (audit F0.1, 2a).
                if time.monotonic()-purged_at>600:
                    purge_expired(database);purged_at=time.monotonic()
                job=worker.queue.claim(worker_id)
                if job:
                    monitor.state('running')
                    try:
                        worker.run(job)
                    finally:
                        monitor.state('idle')
                elif time.monotonic()-recovered_at<RECOVER_EVERY_SECONDS:
                    stop.wait(IDLE_POLL_SECONDS)
                else:
                    recovered_at=time.monotonic()
                    if not worker.queue.recover_many():
                        stop.wait(IDLE_POLL_SECONDS)
            except Exception as exc:
                logging.error('Conversation worker failure: %s',type(exc).__name__)
                stop.wait(3)



if __name__=='__main__':
    main()
