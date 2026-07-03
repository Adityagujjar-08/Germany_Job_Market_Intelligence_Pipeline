from datetime import datetime, timedelta
import sys
from pathlib import Path
from airflow import DAG
# from airflow.operators.python import PythonOperator
from airflow.providers.standard.operators.python import PythonOperator 
sys.path.append(str(Path(__file__).resolve().parent.parent))

from services.arbeitnow_csv import fetch_arbeitnow_jobs
from scraper.stepstone_scraper import scrape_stepstone_jobs

# Default arguments
default_args = {
    "owner": "pranav",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
}

# DAG definition
dag = DAG(
    "job_scraper_pipeline",
    default_args=default_args,
    description="Scrape jobs from ArbeitNow and StepStone",
    schedule="@daily",   # runs every day
    start_date=datetime(2024, 1, 1),
    catchup=False,
)

# -------------------------
# Task Wrappers
# -------------------------

def run_arbeitnow():
    result = fetch_arbeitnow_jobs()
    if not result.get("success"):
        raise Exception("ArbeitNow failed")
    return result

def run_stepstone():
    jobs = scrape_stepstone_jobs(max_pages=5)
    if not jobs:
        raise Exception("StepStone failed")
    return jobs

# -------------------------
# Tasks
# -------------------------

arbeitnow_task = PythonOperator(
    task_id="fetch_arbeitnow_jobs",
    python_callable=run_arbeitnow,
    dag=dag,
)

stepstone_task = PythonOperator(
    task_id="scrape_stepstone_jobs",
    python_callable=run_stepstone,
    dag=dag,
)

# -------------------------
# Dependencies
# -------------------------

arbeitnow_task >> stepstone_task

