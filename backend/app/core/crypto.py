"""Envelope-шифрование секретов Vault.

Схема:
- master key (32 байта) берётся из settings.vault_master_key (base64 urlsafe).
- на КАЖДЫЙ секрет генерируется случайный data key (32 байта);
- payload шифруется AES-256-GCM на data key;
- сам data key заворачивается (wrap) AES-256-GCM на master key.

В БД кладётся компактный JSON-токен с обеими частями. Это даёт ротацию
master key без перешифровки всех payload (нужно лишь пере-wrap'нуть data key).

ВАЖНО: расшифровка вызывается только в service-слое Vault под сессией
человека с правом доступа. В task-домен и MCP этот модуль не импортируется.
"""

from __future__ import annotations

import base64
import json
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

_VERSION = 1


def generate_master_key() -> str:
    """Сгенерировать новый master key (base64 urlsafe, 32 байта)."""
    return base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")


def _load_master_key() -> bytes:
    raw = settings.vault_master_key
    if not raw:
        raise RuntimeError(
            "VAULT_MASTER_KEY не задан. Сгенерируйте: python -m app.core.crypto keygen"
        )
    key = base64.urlsafe_b64decode(raw)
    if len(key) != 32:
        raise RuntimeError("VAULT_MASTER_KEY должен декодироваться в 32 байта (AES-256).")
    return key


def encrypt(plaintext: bytes) -> str:
    """Зашифровать байты, вернуть компактный envelope-токен (str для БД)."""
    master = _load_master_key()
    data_key = os.urandom(32)

    # 1) шифруем payload на data key
    ct_nonce = os.urandom(12)
    ciphertext = AESGCM(data_key).encrypt(ct_nonce, plaintext, None)

    # 2) заворачиваем data key на master key
    wk_nonce = os.urandom(12)
    wrapped = AESGCM(master).encrypt(wk_nonce, data_key, None)

    token = {
        "v": _VERSION,
        "wk": base64.b64encode(wk_nonce + wrapped).decode("ascii"),
        "ct": base64.b64encode(ct_nonce + ciphertext).decode("ascii"),
    }
    return json.dumps(token, separators=(",", ":"))


def decrypt(token: str) -> bytes:
    """Расшифровать envelope-токен обратно в байты."""
    master = _load_master_key()
    data = json.loads(token)
    if data.get("v") != _VERSION:
        raise ValueError("Неподдерживаемая версия envelope-токена.")

    wk_blob = base64.b64decode(data["wk"])
    data_key = AESGCM(master).decrypt(wk_blob[:12], wk_blob[12:], None)

    ct_blob = base64.b64decode(data["ct"])
    return AESGCM(data_key).decrypt(ct_blob[:12], ct_blob[12:], None)


def encrypt_json(obj: object) -> str:
    return encrypt(json.dumps(obj, ensure_ascii=False).encode("utf-8"))


def decrypt_json(token: str) -> object:
    return json.loads(decrypt(token).decode("utf-8"))


if __name__ == "__main__":  # pragma: no cover
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "keygen":
        print(generate_master_key())
    else:
        print("Использование: python -m app.core.crypto keygen")
