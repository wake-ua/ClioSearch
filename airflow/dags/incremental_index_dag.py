from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.utils.log.logging_mixin import LoggingMixin

logger = LoggingMixin().log

DEFAULT_ARGS = {
    "owner": "airflow",
    "depends_on_past": False,
    "retries": 3,
    "retry_delay": timedelta(minutes=5),
    "execution_timeout": timedelta(minutes=30),
}

with DAG(
    dag_id="incremental_index_hourly",
    description="Ejecuta el indexado incremental cada hora",
    default_args=DEFAULT_ARGS,
    start_date=datetime(2024, 1, 1),
    schedule_interval="@hourly",
    catchup=False,
    max_active_runs=1,
    tags=["indexer", "incremental"],
) as dag:

    start_log = BashOperator(
        task_id="log_start",
        bash_command='echo "[START] Incremental index started at $(date)"',
    )

    run_incremental_index = BashOperator(
        task_id="run_incremental_index",
        bash_command="""
        set -e
        python /opt/indexer/src/incremental/incremental_index.py
        """,
    )

    end_log = BashOperator(
        task_id="log_end",
        bash_command='echo "[END] Incremental index finished at $(date)"',
    )

    start_log >> run_incremental_index >> end_log
