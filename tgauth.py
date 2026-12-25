"""Кто открыл приложение: проверка подписи Telegram (initData). Нужна и API, и кассиру Vault —
кассир проверяет человека сам, а не верит API на слово (аудит, 24.12.2026).

Подписей две. hash сделан из токена нашего бота: у кого токен, тот подпишет что угодно, а токен есть у всех
наших процессов. signature делает сам Telegram своим закрытым ключом (Ed25519) — подделать её не можем и мы.
Деньгам нужна вторая (signed_by_telegram). core.telegram.org/bots/webapps → Validating data for Third-Party Use.
"""
import base64
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from nacl.exceptions import CryptoError
from nacl.signing import VerifyKey

TELEGRAM_KEY = "e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d"      # открытый ключ Telegram


def verify_init_data(init_data: str, bot_token: str, max_age: int = 86400) -> dict | None:
    """Проверка подписи Telegram WebApp initData (core.telegram.org/bots/webapps).
    Подделать нельзя без токена бота. Возвращает user или None."""
    if not init_data or not bot_token:
        return None
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
        got = pairs.pop("hash", None)
        if not got:
            return None
        check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        want = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(want, got):
            return None
        if time.time() - int(pairs.get("auth_date", "0")) > max_age:
            return None
        user = json.loads(pairs.get("user", "null"))
        return user if isinstance(user, dict) and isinstance(user.get("id"), int) else None
    except Exception:
        return None


def signed_by_telegram(init_data: str, bot_token: str) -> bool:
    """Подписал ли эти данные сам Telegram — для нашего бота. Токен здесь только ради номера бота."""
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
        pairs.pop("hash", None)
        sign = pairs.pop("signature")
        text = "\n".join([f"{bot_token.split(':')[0]}:WebAppData", *(f"{k}={v}" for k, v in sorted(pairs.items()))])
        VerifyKey(bytes.fromhex(TELEGRAM_KEY)).verify(text.encode(), base64.urlsafe_b64decode(sign + "=" * (-len(sign) % 4)))
        return True
    except (CryptoError, KeyError, ValueError, TypeError, AttributeError):
        return False
