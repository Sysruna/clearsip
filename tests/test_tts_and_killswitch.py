import unittest
from clearsip.tts_guard import check_outbound_policy, normalize_digits_for_tts

class TtsAndKillSwitchTests(unittest.TestCase):
    def test_kill_switch_and_consent_refusal(self):
        self.assertFalse(check_outbound_policy({"OUTBOUND_CALL_KILL_SWITCH": "true"})["allow"])
        refused = check_outbound_policy({}, recording_consent=False)
        self.assertEqual(refused["action"], "hangup_immediately")
        self.assertTrue(check_outbound_policy({}, recording_consent=True)["allow"])
    def test_digit_normalizer(self):
        out = normalize_digits_for_tts("code 1234")
        self.assertNotIn("1234", out)
        self.assertTrue(out.startswith("code "))
