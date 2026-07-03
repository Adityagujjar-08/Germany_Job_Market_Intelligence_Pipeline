import pandas as pd
import psycopg2


def load_csv_to_postgres(csv_path):
    try:
        print("📂 Loading CSV:", csv_path)

        # ✅ USE PASSWORD (reliable for Airflow)
        conn = psycopg2.connect(
            dbname="jobs_db",
            user="postgres",
            password="pranav",   # 🔥 SET THIS CORRECTLY
            host="localhost",
            port="5432"
        )

        cur = conn.cursor()

        df = pd.read_csv(csv_path)
        print("📊 Rows in CSV:", len(df))

        for _, row in df.iterrows():
            cur.execute("""
                INSERT INTO jobs (title, company, location, remote, url, source)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                row.get("title"),
                row.get("company"),
                row.get("location"),
                bool(row.get("remote")) if pd.notna(row.get("remote")) else False,
                row.get("url"),
                row.get("source")
            ))

        conn.commit()
        print("✅ Data inserted successfully")

        cur.close()
        conn.close()

    except Exception as e:
        print("❌ DB Error:", e)
