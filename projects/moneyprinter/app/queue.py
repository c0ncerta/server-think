from redis import Redis
from rq import Queue

from app.config import settings


def get_redis_connection() -> Redis:
    return Redis.from_url(settings.redis_url)


def get_queue() -> Queue:
    return Queue(
        name=settings.rq_queue_name,
        connection=get_redis_connection(),
        default_timeout=settings.rq_job_timeout,
    )


def ping_redis() -> bool:
    connection = get_redis_connection()
    return bool(connection.ping())


def enqueue_generation_job(job_id: str):
    queue = get_queue()
    return queue.enqueue(
        "app.tasks.process_video_job",
        job_id,
        job_id=job_id,
    )
