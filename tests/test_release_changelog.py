import unittest
from scripts.validate_release_changelog import validate_release_changelog

class ReleaseChangelogValidationTests(unittest.TestCase):
    def valid(self, version='1.2.3', date='2026-12-22'):
        return '## [Unreleased]\n\n## [' + version + '] - ' + date + '\n\n### Fixed\n- Release change.\n\n## [1.2.2] - 2026-12-20\n'

    def test_accepts_exact_dated_current_version_heading_first_after_unreleased(self):
        self.assertEqual(validate_release_changelog('1.2.3', self.valid()), '## [1.2.3] - 2026-12-22')

    def test_rejects_missing_heading(self):
        with self.assertRaisesRegex(ValueError, 'exactly one heading'):
            validate_release_changelog('1.2.3', '## [Unreleased]\n\n## [1.2.2] - 2026-12-20\n')

    def test_rejects_duplicate_heading(self):
        changelog = self.valid() + '\n## [1.2.3] - 2026-12-23\n'
        with self.assertRaisesRegex(ValueError, 'exactly one heading'):
            validate_release_changelog('1.2.3', changelog)

    def test_rejects_undated_or_malformed_heading(self):
        with self.assertRaisesRegex(ValueError, 'must match'):
            validate_release_changelog('1.2.3', '## [Unreleased]\n\n## [1.2.3]\n')

    def test_rejects_invalid_calendar_date(self):
        with self.assertRaisesRegex(ValueError, 'real ISO calendar date'):
            validate_release_changelog('1.2.3', self.valid(date='2026-13-40'))

    def test_rejects_wrong_version_and_out_of_order_heading(self):
        with self.assertRaisesRegex(ValueError, 'exactly one heading'):
            validate_release_changelog('1.2.3', '## [Unreleased]\n\n## [1.2.2] - 2026-12-20\n')
        out_of_order = '## [Unreleased]\n\n## [1.2.2] - 2026-12-20\n\n## [1.2.3] - 2026-12-22\n'
        with self.assertRaisesRegex(ValueError, 'first versioned section'):
            validate_release_changelog('1.2.3', out_of_order)

if __name__ == '__main__': unittest.main()
