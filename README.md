# Telegram OTP Bot

A small Telegram bot that issues 5-minute, single-use verification codes.

## Run

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. Start the bot:

   ```bash
   TELEGRAM_BOT_TOKEN="your-token" python3 otp_bot.py
   ```

## Commands

- `/start` or `/help` - show commands
- `/otp` - generate a verification code
- `/verify 123456` - verify a code
- `/cancel` - cancel the active code

Codes are stored only in memory and are removed when verified, cancelled, expired, or after five failed attempts.
