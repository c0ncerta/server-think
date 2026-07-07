from rq import Connection, Worker

from app.config import settings
from app.db import init_db
from app.queue import get_redis_connection


def main() -> None:
    init_db()
    connection = get_redis_connection()
    with Connection(connection):
        worker = Worker([settings.rq_queue_name])
        worker.work()


if __name__ == "__main__":
    main()
