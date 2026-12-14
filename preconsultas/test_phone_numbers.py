from django.test import SimpleTestCase

from .phone_numbers import PhoneNumberError, format_phone, normalize_phone
from .whatsapp import _safe_jid_indicators, normalize_recipient
from .whatsapp_evolution import EvolutionClient, EvolutionConfig, SendReceipt, phone_jid
from .whatsapp_identity import identities_from_key, parse_provider_identity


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
        self.assertEqual(phone_jid({"remoteJid": "11999000101:17@s.whatsapp.net"}), "5511999000101")
        self.assertEqual(phone_jid({"remoteJid": "123456789012345@s.whatsapp.net",
                                    "remoteJidAlt": "5511999000101:3@s.whatsapp.net"}), "5511999000101")
        self.assertIsNone(phone_jid({"remoteJid": "123@g.us", "remoteJidAlt": "5511999000101@s.whatsapp.net"}))

    def test_pn_identity_keeps_twelve_digit_brazilian_jid_unresolved(self):
        identity = parse_provider_identity("551199000101@s.whatsapp.net", "remoteJid")
        self.assertEqual(identity.kind, "pn")
        self.assertIsNone(identity.phone)
        self.assertEqual(identity.value, "551199000101@s.whatsapp.net")

    def test_thirteen_digit_pn_and_alternate_fields_use_exact_canonical_phone(self):
        primary = identities_from_key({"remoteJid": "5511999000101@s.whatsapp.net"})
        self.assertEqual(primary[0].phone, "5511999000101")
        paired = identities_from_key({"remoteJid": "123456789@lid",
                                       "remoteJidAlt": "5511999000101@s.whatsapp.net"})
        self.assertEqual([(item.kind, item.field, item.phone) for item in paired], [
            ("lid", "remoteJid", None), ("pn", "remoteJidAlt", "5511999000101"),
        ])

    def test_usable_pn_in_sender_pn_is_not_discarded_when_remote_jid_is_unparseable(self):
        self.assertEqual(phone_jid({
            "remoteJid": "opaque-provider-value",
            "remoteJidAlt": None,
            "senderPn": "5511999000101@s.whatsapp.net",
        }), "5511999000101")

    def test_jid_with_missing_ninth_digit_is_not_heuristically_repaired(self):
        missing_ninth = "551199000101"
        canonical = "5511999000101"
        identity = parse_provider_identity(missing_ninth + "@s.whatsapp.net", "remoteJid")
        self.assertIsNone(identity.phone)
        self.assertNotEqual(missing_ninth, canonical)
        self.assertIsNone(phone_jid({"remoteJid": missing_ninth + "@s.whatsapp.net"}))

    def test_send_response_accepts_provider_id_but_marks_unmapped_jid_unverified(self):
        client = EvolutionClient(EvolutionConfig("preconsulta-piloto-e4", "a" * 64, "b" * 64))
        result = {"key": {"remoteJid": "551199000101@s.whatsapp.net", "fromMe": True, "id": "OUT-12"}}
        from unittest.mock import patch
        with patch.object(client, "_request", return_value=result):
            receipt = client.send_text("5511999000101", "mensagem fictícia")
        self.assertEqual(receipt, SendReceipt("OUT-12", "pn_mismatch_or_noncanonical", False))

    def test_sender_pn_is_used_only_after_invalid_phone_jids(self):
        key = {
            "remoteJid": "123456789012345@s.whatsapp.net",
            "remoteJidAlt": "123456789012346@s.whatsapp.net",
            "senderPn": "5511999000101@s.whatsapp.net",
        }
        self.assertEqual(phone_jid(key), "5511999000101")

    def test_brazilian_national_phone_jid_is_parsed_with_validated_br_region(self):
        self.assertEqual(phone_jid({"remoteJid": "11999000101@s.whatsapp.net"}), "5511999000101")

    def test_jid_diagnostics_are_categorical_and_do_not_expose_digits(self):
        indicators = _safe_jid_indicators({
            "remoteJid": "11999000101@s.whatsapp.net", "remoteJidAlt": "9@lid", "senderPn": None,
        })
        encoded = str(indicators)
        self.assertEqual(indicators["remoteJid"]["domain"], "s.whatsapp.net")
        self.assertEqual(indicators["remoteJid"]["length_bucket"], "10-11")
        self.assertFalse(indicators["remoteJid"]["device_suffix"])
        self.assertNotIn("11999000101", encoded)
        self.assertNotIn("9@lid", encoded)
