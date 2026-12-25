import unittest

from otp_bot import MAX_ATTEMPTS, OtpStore


class OtpStoreTests(unittest.TestCase):
    def test_valid_code_verifies_and_is_single_use(self) -> None:
        store = OtpStore()
        now = 1_000.0
        code, error = store.create(123, now)

        self.assertEqual(error, "")
        self.assertEqual(store.verify(123, code, now + 1), "Verified successfully.")
        self.assertIn("No active code", store.verify(123, code, now + 2))

    def test_expired_code_is_rejected(self) -> None:
        store = OtpStore()
        code, _ = store.create(123, 1_000.0)

        self.assertIn("expired", store.verify(123, code, 1_301.0))

    def test_resend_cooldown_is_enforced(self) -> None:
        store = OtpStore()
        store.create(123, 1_000.0)

        code, error = store.create(123, 1_020.0)

        self.assertEqual(code, "")
        self.assertIn("Please wait", error)

    def test_too_many_attempts_lock_code(self) -> None:
        store = OtpStore()
        code, _ = store.create(123, 1_000.0)
        invalid_code = "000000" if code != "000000" else "999999"

        for _ in range(MAX_ATTEMPTS):
            response = store.verify(123, invalid_code, 1_001.0)

        self.assertIn("Too many failed attempts", response)


if __name__ == "__main__":
    unittest.main()
