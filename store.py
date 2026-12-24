"""Одно подключение к Redis на процесс. Отдельно от common.py: тот тянет orchestrator, и модули,
которым нужен только Redis (events, updates, parsehealth), замыкали круг (аудит, 24.12.2026)."""
from redis.asyncio import from_url

from config.settings import settings

redis = from_url(settings.REDIS_URL, decode_responses=True)
