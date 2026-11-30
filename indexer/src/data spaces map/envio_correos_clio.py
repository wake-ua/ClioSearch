"""
Script para enviar correos a espacios de datos - Proyecto CLIO
Límite: 30 correos/hora para no saturar el servidor institucional.

Uso:
    python enviar_correos_clio.py
    python enviar_correos_clio.py --dry-run        # Simulación sin enviar nada
    python enviar_correos_clio.py --desde 50       # Retomar desde la fila 50
"""

import csv
import smtplib
import time
import logging
import argparse
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

# ─────────────────────────────────────────────
#  CONFIGURACIÓN — RELLENAR ANTES DE EJECUTAR
# ─────────────────────────────────────────────

SMTP_HOST   = "smtp.ua.es"       # Servidor SMTP de la UA (ajustar si es diferente)
SMTP_PORT   = 587                # Puerto STARTTLS habitual; prueba 465 si falla
SMTP_USER   = ""                 # Tu correo institucional, p.ej. usuario@ua.es
SMTP_PASS   = ""                 # Tu contraseña

FROM_EMAIL  = SMTP_USER          # Remitente (normalmente igual al usuario SMTP)
FROM_NAME   = "Proyecto CLIO - Universidad de Alicante"

# Direcciones en copia, separadas por comas (variable de entorno CLIO_CC_EMAILS)
CC_EMAILS   = [e.strip() for e in os.getenv("CLIO_CC_EMAILS", "").split(",") if e.strip()]

# ─────────────────────────────────────────────
#  PARÁMETROS DE ENVÍO
# ─────────────────────────────────────────────

CSV_FILE        = "espacios_elegibles_con_email.csv"
LOG_FILE        = "envios_clio.log"
EMAILS_POR_HORA = 30
PAUSA_SEGUNDOS  = 3600 / EMAILS_POR_HORA   # ~120 segundos entre correos

# ─────────────────────────────────────────────
#  PLANTILLA DEL CORREO
# ─────────────────────────────────────────────

ASUNTO = "Invitación a participar en el proyecto CLIO (buscador inteligente para espacios de datos)"

CUERPO_HTML = """\
<html><body style="font-family: Arial, sans-serif; font-size: 14px; color: #222;">
<p>Estimado equipo de <strong>{nombre_espacio_datos}</strong>,</p>

<p>Me pongo en contacto con ustedes desde el proyecto <strong>CLIO</strong>
(<a href="https://clio.iuii.ua.es/">https://clio.iuii.ua.es/</a>), una iniciativa de la
Universidad de Alicante orientada a facilitar el descubrimiento de conjuntos de datos en
espacios de datos europeos. Formamos parte también del espacio de datos
<strong>HELEADE</strong> (<a href="https://heleade.iuii.ua.es/">https://heleade.iuii.ua.es/</a>),
por lo que conocemos de primera mano las particularidades técnicas y organizativas de este
tipo de iniciativas.</p>

<p>CLIO es un buscador inteligente que permite localizar conjuntos de datos a través de
distintos espacios de datos. Además del servicio de búsqueda, la plataforma incorpora dos
funcionalidades adicionales:</p>
<ul>
  <li>Un <strong>mapa interactivo</strong> para descubrir y explorar espacios de datos europeos.</li>
  <li><strong>Cuadros de mandos</strong> con métricas sobre el estado y la actividad de los
  distintos espacios de datos.</li>
</ul>

<p>Actualmente tenemos indexados algunos espacios de datos que tienen catálogo público, y nos
gustaría saber si <strong>{nombre_espacio_datos}</strong> dispone de un catálogo federado
accesible (sólo a los metadatos del catálogo, no es necesario acceso a datos) y si estarían
interesados en ser indexados en nuestro buscador.</p>

<p>El objetivo es aumentar la visibilidad de los datos que su organización pone a disposición,
contribuyendo así al ecosistema de datos abiertos e interoperables en España y Europa, por lo
que la participación es completamente gratuita y sin compromiso.</p>

<p>Si tienen cualquier duda o desean más información, quedamos a su entera disposición.</p>

<p>Un cordial saludo,</p>

<p>
<strong>Jose Norberto Mazón López</strong><br>
Coordinador del proyecto CLIO<br>
Instituto Universitario de Investigación Informática (IUII)<br>
Universidad de Alicante<br>
<a href="https://clio.iuii.ua.es/">https://clio.iuii.ua.es/</a>
</p>
</body></html>
"""

CUERPO_TEXTO = """\
Estimado equipo de {nombre_espacio_datos},

Me pongo en contacto con ustedes desde el proyecto CLIO (https://clio.iuii.ua.es/), una
iniciativa de la Universidad de Alicante orientada a facilitar el descubrimiento de conjuntos
de datos en espacios de datos europeos. Formamos parte también del espacio de datos HELEADE
(https://heleade.iuii.ua.es/), por lo que conocemos de primera mano las particularidades
técnicas y organizativas de este tipo de iniciativas.

CLIO es un buscador inteligente que permite localizar conjuntos de datos a través de distintos
espacios de datos. Además del servicio de búsqueda, la plataforma incorpora dos funcionalidades
adicionales:

  • Un mapa interactivo para descubrir y explorar espacios de datos europeos.
  • Cuadros de mandos con métricas sobre el estado y la actividad de los distintos espacios de
    datos.

Actualmente tenemos indexados algunos espacios de datos que tienen catálogo público, y nos
gustaría saber si {nombre_espacio_datos} dispone de un catálogo federado accesible (sólo a los
metadatos del catálogo, no es necesario acceso a datos) y si estarían interesados en ser
indexados en nuestro buscador.

El objetivo es aumentar la visibilidad de los datos que su organización pone a disposición,
contribuyendo así al ecosistema de datos abiertos e interoperables en España y Europa, por lo
que la participación es completamente gratuita y sin compromiso.

Si tienen cualquier duda o desean más información, quedamos a su entera disposición.

Un cordial saludo,

Jose Norberto Mazón López
Coordinador del proyecto CLIO
Instituto Universitario de Investigación Informática (IUII)
Universidad de Alicante
https://clio.iuii.ua.es/
"""

# ─────────────────────────────────────────────
#  LOGGING
# ─────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

# ─────────────────────────────────────────────
#  FUNCIONES
# ─────────────────────────────────────────────

def construir_mensaje(destinatario_email: str, nombre_espacio: str) -> MIMEMultipart:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = ASUNTO
    msg["From"]    = f"{FROM_NAME} <{FROM_EMAIL}>"
    msg["To"]      = destinatario_email
    msg["Cc"]      = ", ".join(CC_EMAILS)

    texto = CUERPO_TEXTO.format(nombre_espacio_datos=nombre_espacio)
    html  = CUERPO_HTML.format(nombre_espacio_datos=nombre_espacio)

    msg.attach(MIMEText(texto, "plain", "utf-8"))
    msg.attach(MIMEText(html,  "html",  "utf-8"))
    return msg


def enviar(smtp: smtplib.SMTP, msg: MIMEMultipart, destinatario: str) -> bool:
    todos_destinos = [destinatario] + CC_EMAILS
    try:
        smtp.sendmail(FROM_EMAIL, todos_destinos, msg.as_string())
        return True
    except smtplib.SMTPException as e:
        log.error("  Error SMTP al enviar a %s: %s", destinatario, e)
        return False


def leer_csv(ruta: str):
    filas = []
    with open(ruta, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for fila in reader:
            email  = fila.get("email", "").strip()
            nombre = fila.get("acronimo", "").strip()
            if email and nombre:
                filas.append((nombre, email))
            else:
                log.warning("Fila sin email o nombre, se omite: %s", fila)
    return filas


# ─────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Envío de correos CLIO")
    parser.add_argument("--dry-run", action="store_true",
                        help="Simula el envío sin mandar ningún correo")
    parser.add_argument("--desde", type=int, default=0,
                        help="Índice (0-based) desde el que retomar el envío")
    args = parser.parse_args()

    # Validaciones básicas
    if not args.dry_run:
        if not SMTP_USER or not SMTP_PASS:
            log.error("SMTP_USER y SMTP_PASS están vacíos. Rellena la configuración antes de ejecutar.")
            raise SystemExit(1)

    contactos = leer_csv(CSV_FILE)
    total     = len(contactos)
    log.info("Total de contactos en CSV: %d", total)
    log.info("Empezando desde el índice: %d", args.desde)
    log.info("Modo: %s", "DRY-RUN (sin envíos reales)" if args.dry_run else "REAL")
    log.info("Pausa entre correos: %.0f segundos (~%d correos/hora)",
             PAUSA_SEGUNDOS, EMAILS_POR_HORA)

    pendientes = contactos[args.desde:]
    enviados   = 0
    errores    = 0

    smtp = None
    if not args.dry_run:
        log.info("Conectando a %s:%d ...", SMTP_HOST, SMTP_PORT)
        smtp = smtplib.SMTP(SMTP_HOST, SMTP_PORT)
        smtp.ehlo()
        smtp.starttls()
        smtp.login(SMTP_USER, SMTP_PASS)
        log.info("Conexión SMTP establecida.")

    try:
        for i, (nombre, email) in enumerate(pendientes, start=args.desde):
            log.info("[%d/%d] → %s  <%s>", i + 1, total, nombre, email)

            msg = construir_mensaje(email, nombre)

            if args.dry_run:
                log.info("  [DRY-RUN] Correo construido OK, no enviado.")
                enviados += 1
            else:
                ok = enviar(smtp, msg, email)
                if ok:
                    log.info("  ✓ Enviado correctamente.")
                    enviados += 1
                else:
                    errores += 1

            # Pausa entre envíos (excepto tras el último)
            es_ultimo = (i == total - 1)
            if not es_ultimo:
                log.info("  Esperando %.0f segundos...", PAUSA_SEGUNDOS)
                time.sleep(PAUSA_SEGUNDOS)

    except KeyboardInterrupt:
        log.warning("Interrumpido por el usuario. Último índice procesado: %d", i)
        log.warning("Para retomar, ejecuta:  python %s --desde %d", __file__, i)
    finally:
        if smtp:
            smtp.quit()
        log.info("─" * 50)
        log.info("Resumen: %d enviados, %d errores sobre %d intentados.",
                 enviados, errores, enviados + errores)


if __name__ == "__main__":
    main()