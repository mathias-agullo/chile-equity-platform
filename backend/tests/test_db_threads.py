from concurrent.futures import ThreadPoolExecutor

from app.storage import db


def test_connection_usable_from_another_thread(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    with ThreadPoolExecutor(1) as pool:
        assert pool.submit(lambda: conn.execute("SELECT 1").fetchone()[0]).result() == 1
        pool.submit(conn.close).result()
