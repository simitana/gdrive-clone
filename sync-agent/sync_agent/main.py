import argparse
import logging
import signal
import time

from sync_agent.api_client import ApiClient
from sync_agent.config import load_config
from sync_agent.engine import Engine
from sync_agent.poller import RemotePoller
from sync_agent.reconciler import reconcile
from sync_agent.state import StateStore
from sync_agent.watcher import LocalWatcher


def main() -> None:
    parser = argparse.ArgumentParser(description="Agente de sincronização local do Drive")
    parser.add_argument("--config", default="config.yaml", help="caminho do arquivo de configuração")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logger = logging.getLogger("sync_agent")

    config = load_config(args.config)
    client = ApiClient(config.base_url, config.email, config.password)
    client.login()
    logger.info("autenticado como %s", config.email)

    state = StateStore(config.state_db_path)
    engine = Engine(client, state, config.folders)

    logger.info("reconciliando estado inicial...")
    reconcile(engine)
    logger.info("reconciliação concluída")

    poller = RemotePoller(engine, config.poll_interval_seconds)
    poller.fast_forward()

    watcher = LocalWatcher(engine)
    watcher.start()
    poller.start()

    logger.info("monitorando %d pasta(s) com inotify, poll remoto a cada %ss", len(config.folders), config.poll_interval_seconds)
    for mapping in config.folders:
        logger.info("  %s <-> /%s", mapping.local, mapping.remote)

    stop = False

    def handle_signal(signum, frame):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    try:
        while not stop:
            time.sleep(0.5)
    finally:
        logger.info("encerrando...")
        watcher.stop()
        poller.stop()


if __name__ == "__main__":
    main()
