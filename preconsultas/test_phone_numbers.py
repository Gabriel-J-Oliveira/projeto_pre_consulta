from django.test import SimpleTestCase

from .phone_numbers import PhoneNumberError, format_phone, normalize_phone
from .whatsapp import normalize_recipient
from .whatsapp_evolution import phone_jid


class PhoneNormalizationTests(SimpleTestCase):
    def test_brazilian_mobile_formats_share_the_canonical_identity(self):
        values = (
            "(11) 99900-0101", "11999000101", "+55 11 99900-0101", "5511999000101",
        )
        for value in values:
            with self.subTest(value=value):
                self.assertEqual(normalize_phone(value), "5511999000101")
                self.assertEqual(normalize_recipient(value), "5511999000101")

    def test_normalization_is_idempotent_and_display_is_human_readable(self):
        canonical = normalize_phone("(11) 99900-0101")
        self.assertEqual(normalize_phone(canonical), canonical)
        self.assertEqual(format_phone(canonical), "+55 (11) 99900-0101")

    def test_explicit_international_number_keeps_its_country_code(self):
        self.assertEqual(normalize_phone("+1 (202) 555-0123"), "12025550123")
        self.assertEqual(normalize_phone("+351 912 345 678"), "351912345678")

    def test_invalid_and_ambiguous_numbers_are_rejected(self):
        for value in ("", "11999001", "1011999000101", "(11) 9990-0101", "telefone"):
            with self.subTest(value=value), self.assertRaises(PhoneNumberError):
                normalize_phone(value)

    def test_webhook_phone_jid_is_canonicalized(self):
        self.assertEqual(phone_jid({"remoteJid": "5511999000101@s.whatsapp.net"}), "5511999000101")
        self.assertEqual(phone_jid({"remoteJid": "8@lid", "remoteJidAlt": "5511999000101@s.whatsapp.net"}),
                         "5511999000101")
        self.assertIsNone(phone_jid({"remoteJid": "123@g.us", "remoteJidAlt": "5511999000101@s.whatsapp.net"}))
