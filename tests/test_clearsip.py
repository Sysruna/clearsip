import json
from pathlib import Path
import unittest

from clearsip.bridge import ClearsipBridge
from clearsip.compliance import scrub_dtmf_transcript
from clearsip.errors import ClearsipError


class ClearsipTestSuite(unittest.TestCase):
    def test_blocks_010_mobile_spoofing_disclosure_lock_and_zero_audio(self) -> None:
        bridge = ClearsipBridge()
        for spoof in ("010-0000-0000", "+82-10-0000-0001", "821000000002"):
            with self.assertRaises(ClearsipError) as ctx:
                bridge.create_call_session(caller_id=spoof, callee_number="02-000-0000", purpose="reservation")
            self.assertEqual(ctx.exception.status, 403)
            self.assertEqual(ctx.exception.code, "mobile_caller_id_spoofing_blocked")
            self.assertFalse(ctx.exception.retryable)

        with self.assertRaises(ClearsipError) as d_exc:
            bridge.create_call_session(caller_id="070-0000-0001", callee_number="02-000-0000", purpose="inquiry", ai_disclosure=False)
        self.assertEqual(d_exc.exception.code, "mandatory_ai_disclosure_required")

        with self.assertRaises(ClearsipError) as a_exc:
            bridge.create_call_session(caller_id="070-0000-0001", callee_number="02-000-0000", purpose="inquiry", record_raw_audio=True)
        self.assertEqual(a_exc.exception.code, "raw_audio_persistence_denied")

    def test_transport_neutral_barge_in_lock_dtmf_scrub_and_hitl_receipt(self) -> None:
        bridge = ClearsipBridge()
        sess = bridge.create_call_session(
            caller_id="070-0000-0001",
            callee_number="02-000-0000",
            purpose="table_inquiry",
            transport="pipecat-ws",
        )
        self.assertEqual(sess["transport"], "pipecat-ws")
        self.assertFalse(sess["bargeInAllowed"])
        self.assertEqual(sess["sipHeaders"]["X-AI-Generated"], "true")
        self.assertFalse(sess["rawAudioPersistence"])

        acked = bridge.ack_disclosure(sess["callId"])
        self.assertTrue(acked["bargeInAllowed"])
        self.assertEqual(acked["status"], "active")

        scrubbed = scrub_dtmf_transcript("User entered PIN 123456# on keypad")
        self.assertNotIn("123456", scrubbed)
        self.assertIn("[REDACTED:DTMF]", scrubbed)

        paused = bridge.commit_mid_call_intent(sess["callId"], intent="reservation_confirm", summary="Dinner for 4 at 19:00")
        self.assertFalse(paused["committed"])
        self.assertTrue(paused["stepUpRequired"])
        self.assertEqual(paused["status"], "paused_awaiting_hitl")

        done = bridge.commit_mid_call_intent(
            sess["callId"],
            intent="reservation_confirm",
            summary="Dinner for 4 PIN 998877",
            knokup_approval_receipt="knk_approved_001",
        )
        self.assertTrue(done["committed"])
        rcpt = done["receipt"]
        self.assertEqual(rcpt["receipt_version"], "0.2.2")
        self.assertEqual(rcpt["receipt_type"], "execution")

        schema_path = Path(__file__).resolve().parent.parent / "schemas" / "contracts" / "receipt.schema.json"
        if schema_path.exists():
            try:
                import jsonschema
                jsonschema.validate(rcpt, json.loads(schema_path.read_text(encoding="utf-8")))
            except ImportError:
                pass


if __name__ == "__main__":
    unittest.main()
