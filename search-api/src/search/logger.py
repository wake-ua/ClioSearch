import csv
import os
import threading
from datetime import datetime
import logging
from logging.handlers import RotatingFileHandler

# ==========================================================
# Configuración de directorio de logs
# ==========================================================

LOG_DIR = os.getenv("LOG_DIR", "/app/logs")
os.makedirs(LOG_DIR, exist_ok=True)


# ==========================================================
# Logger para consultas y métricas de búsqueda
# ==========================================================
class LoggerOpenSearch:
    def __init__(self, logfile="query_log.csv"):
        self.logfile = os.path.join(LOG_DIR, logfile)
        self.lock = threading.Lock()

        # Crear archivo con cabecera si no existe
        if not os.path.exists(self.logfile):
            with open(self.logfile, mode="w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "client_ip",
                    "query",
                    "response_time",
                    "date",
                ])

    def save_log(self, query, response_time, client_ip):
        try:
            with self.lock:
                with open(self.logfile, mode="a", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow([
                        client_ip,
                        query,
                        response_time,
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except Exception as e:
            print(f"[LOGGER] Error escribiendo en log de consultas: {e}")


# ==========================================================
# Logger para errores del backend (rotativo)
# ==========================================================
class LoggerBuscador:
    def __init__(self, logfile="buscador_server.log"):
        logfile_path = os.path.join(LOG_DIR, logfile)

        self.logger = logging.getLogger(f"buscador_{logfile}")
        self.logger.setLevel(logging.ERROR)

        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(message)s"
        )

        file_handler = RotatingFileHandler(
            logfile_path,
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
        )
        file_handler.setFormatter(formatter)

        # Evitar handlers duplicados
        if not self.logger.handlers:
            self.logger.addHandler(file_handler)
            self.logger.addHandler(logging.StreamHandler())

    def error(self, msg, *args, **kwargs):
        self.logger.error(msg, *args, **kwargs)

    def exception(self, msg, *args, **kwargs):
        self.logger.exception(msg, *args, **kwargs)
