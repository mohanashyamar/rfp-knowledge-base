import unittest

from core.inference.presets import TUNING_BALANCED, TUNING_PERMISSIVE, TUNING_STRICT


class RetrievalTuningPresetsTestCase(unittest.TestCase):
    def test_strict_is_stricter_than_balanced(self) -> None:
        self.assertGreater(
            float(TUNING_STRICT["RETRIEVAL_CONFIDENCE_THRESHOLD"]),
            float(TUNING_BALANCED["RETRIEVAL_CONFIDENCE_THRESHOLD"]),
        )
        self.assertGreater(
            float(TUNING_STRICT["CROSS_ENCODER_LOGIT_BIAS"]),
            float(TUNING_BALANCED["CROSS_ENCODER_LOGIT_BIAS"]),
        )

    def test_permissive_enables_rescue(self) -> None:
        self.assertEqual(TUNING_PERMISSIVE["RETRIEVAL_ENABLE_RESCUE"], "true")
        self.assertEqual(TUNING_BALANCED["RETRIEVAL_ENABLE_RESCUE"], "false")


if __name__ == "__main__":
    unittest.main()
