import hashlib
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Dict, Optional


TELEGRAM_API = "https://api.telegram.org"
OTP_TTL_SECONDS = 5 * 60
RESEND_COOLDOWN_SECONDS = 60
MAX_ATTEMPTS = 5


def otp_hash(chat_id: int, otp: str) -> str:
    salt = str(chat_id).encode("utf-8")
    return hashlib.sha256(salt + otp.encode("utf-8")).hexdigest()


@dataclass
class OtpRecord:
    otp_hash: str
    expires_at: float
    attempts: int = 0
    resend_available_at: float = 0.0


class OtpStore:
    def __init__(self) -> None:
        self._records: Dict[int, OtpRecord] = {}

    def create(self, chat_id: int, now: Optional[float] = None) -> tuple[str, str]:
        now = time.time() if now is None else now
        existing = self._records.get(chat_id)
        if existing and now < existing.resend_available_at:
            wait_seconds = int(existing.resend_available_at - now)
            return "", f"Please wait {wait_seconds} seconds before requesting another code."

        otp = f"{secrets.randbelow(1_000_000):06d}"
        self._records[chat_id] = OtpRecord(
            otp_hash=otp_hash(chat_id, otp),
            expires_at=now + OTP_TTL_SECONDS,
            resend_available_at=now + RESEND_COOLDOWN_SECONDS,
        )
        return otp, ""

    def verify(self, chat_id: int, otp: str, now: Optional[float] = None) -> str:
        now = time.time() if now is None else now
        record = self._records.get(chat_id)
        if record is None:
            return "No active code. Use /otp to request one."
        if now >= record.expires_at:
            del self._records[chat_id]
            return "That code expired. Use /otp to request a new one."
        if record.attempts >= MAX_ATTEMPTS:
            del self._records[chat_id]
            return "Too many failed attempts. Use /otp to request a new code."

        record.attempts += 1
        if secrets.compare_digest(record.otp_hash, otp_hash(chat_id, otp)):
            del self._records[chat_id]
            return "Verified successfully."
        remaining = MAX_ATTEMPTS - record.attempts
        if remaining == 0:
            del self._records[chat_id]
            return "Too many failed attempts. Use /otp to request a new code."
        return f"Invalid code. {remaining} attempt{'s' if remaining != 1 else ''} remaining."

    def cancel(self, chat_id: int) -> None:
        self._records.pop(chat_id, None)


class TelegramBot:
    def __init__(self, token: str) -> None:
        if not token:
            raise ValueError("TELEGRAM_BOT_TOKEN is required")
        self.token = token
        self.api_url = f"{TELEGRAM_API}/bot{token}"
        self.store = OtpStore()

    def call_api(self, method: str, params: dict) -> dict:
        data = urllib.parse.urlencode(params).encode("utf-8")
        request = urllib.request.Request(
            f"{self.api_url}/{method}",
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as error:
            raise RuntimeError(f"Telegram API request failed: {error}") from error
        if not payload.get("ok"):
            raise RuntimeError(payload.get("description", "Telegram API request failed"))
        return payload

    def send_message(self, chat_id: int, text: str) -> None:
        self.call_api(
            "sendMessage",
            {"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
        )

    def handle_update(self, update: dict) -> None:
        message = update.get("message") or update.get("edited_message")
        if not message or "text" not in message:
            return

        chat_id = message["chat"]["id"]
        text = message["text"].strip()
        command = text.split(maxsplit=1)[0].lower()

        if command in ("/start", "/help"):
            self.send_message(
                chat_id,
                "Commands:\n"
                "/otp - request a 5-minute verification code\n"
                "/verify 123456 - verify a code\n"
                "/cancel - cancel the active code",
            )
        elif command == "/otp":
            otp, error = self.store.create(chat_id)
            if error:
                self.send_message(chat_id, error)
            else:
                self.send_message(
                    chat_id,
                    f"Your verification code is <code>{otp}</code>\n"
                    "It expires in 5 minutes.",
                )
        elif command == "/verify":
            parts = text.split()
            if len(parts) != 2 or not parts[1].isdigit():
                self.send_message(chat_id, "Usage: /verify 123456")
                return
            self.send_message(chat_id, self.store.verify(chat_id, parts[1]))
        elif command == "/cancel":
            self.store.cancel(chat_id)
            self.send_message(chat_id, "Active code cancelled.")
        else:
            self.send_message(chat_id, "Unknown command. Use /help.")

    def run(self) -> None:
        offset = 0
        print("OTP bot started.", flush=True)
        while True:
            try:
                result = self.call_api(
                    "getUpdates",
                    {"offset": offset, "timeout": 30, "allowed_updates": json.dumps(["message"])},
                )
                for update in result.get("result", []):
                    offset = max(offset, update["update_id"] + 1)
                    try:
                        self.handle_update(update)
                    except Exception as error:
                        print(f"Update handling failed: {error}", file=sys.stderr, flush=True)
            except (RuntimeError, TimeoutError) as error:
                print(error, file=sys.stderr, flush=True)
                time.sleep(2)


def main() -> None:
    TelegramBot(os.environ.get("TELEGRAM_BOT_TOKEN", "")).run()


if __name__ == "__main__":
    main()
