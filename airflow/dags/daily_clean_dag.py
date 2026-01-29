from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.bash import BashOperator

DEFAULT_ARGS = {
    "owner": "airflow",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=10),
    "execution_timeout": timedelta(hours=1),  # Aumentado a 1 hora
}

with DAG(
    dag_id="daily_clean_index",
    description="Limpieza diaria del índice",
    default_args=DEFAULT_ARGS,
    start_date=datetime(2026, 1, 1),  # Actualizado a 2026
    schedule_interval="0 3 * * *",  # 03:00 AM
    catchup=False,
    max_active_runs=1,
    tags=["indexer", "daily", "cleanup"],
) as dag:

    start_log = BashOperator(
        task_id="log_start",
        bash_command='echo "[START] Daily clean started at $(date)"',
    )

    run_daily_clean = BashOperator(
        task_id="run_daily_clean",
        bash_command="""
        set -e
        echo "Ejecutando script en contenedor indexer..."
        docker exec indexer python /app/src/daily/daily_clean.py
        EXIT_CODE=$?
        if [ $EXIT_CODE -ne 0 ]; then
            echo "Error: Script failed with exit code $EXIT_CODE"
            exit $EXIT_CODE
        fi
        echo "Script completado exitosamente"
        """,
    )

    end_log = BashOperator(
        task_id="log_end",
        bash_command='echo "[END] Daily clean finished at $(date)"',
    )

    start_log >> run_daily_clean >> end_log