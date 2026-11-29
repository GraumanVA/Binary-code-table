import unittest
from fractions import Fraction
from math import floor

from atlas.claims import existing_bounds
from atlas.delsarte import load_certificates
from atlas.distance_lp import load_strengthened_certificates
from atlas.math import elementary_upper, hamming_upper, johnson_trace, johnson_upper
from atlas.paths import DATA_DIR
from atlas.schrijver import load_schrijver_certificates, psd_constraint
from atlas.validation import validate_dataset, validate_products


def release_fixture(**sources):
    return dict({'litsyn': [], 'brouwer': [], 'grassl': [], 'literature_claims': [],
                 'editorial_exclusions': [], 'citation_metadata': {}}, **sources)


class ReleaseValidationTests(unittest.TestCase):
    def test_strengthened_lp_verifies_best_exclusions_and_mel_weights(self):
        certificates = load_strengthened_certificates(
            (DATA_DIR / 'strengthened_lp_certificates.json').read_text(encoding='utf-8'))
        by_pair = {(n, d): (upper, proof) for n, d, upper, proof in certificates}
        best, proof = by_pair[29, 6]
        self.assertEqual(best, '581825')
        self.assertEqual(proof['excluded'], ['581827', '581826'])
        mel, proof = by_pair[30, 8]
        self.assertEqual(mel, '103109')
        self.assertIn(0, proof['mel'])

    def test_schrijver_verifies_rank_one_tests_with_exact_coefficients(self):
        certificates = load_schrijver_certificates(
            (DATA_DIR / 'schrijver_certificates.json').read_text(encoding='utf-8'))
        by_pair = {(n, d): (int(upper), proof) for n, d, upper, proof in certificates}
        upper, proof = by_pair[29, 14]
        self.assertLessEqual(upper, 67)
        self.assertGreater(proof['cuts'], 0)
        self.assertEqual(psd_constraint(29, 14, [0, 0, 0, 1, *([0] * 14)]), (1, {}))
        with self.assertRaisesRegex(ValueError, 'Invalid Schrijver test vector'):
            psd_constraint(29, 14, [0, 0, 0, 1])

    def test_release_checks_reject_wrong_derivations(self):
        from atlas.export import bibtex, check_derivation
        table = {(5, 3): (4, 4), (6, 3): (8, 8)}
        bounds = lambda n, d: table[n, d]
        check_derivation('upper', 6, 3, 8, {'method': 'shortening', 'parents': [{'cell': [5, 3]}]}, bounds, {})
        with self.assertRaisesRegex(ValueError, 'Shortening step fails'):
            check_derivation('upper', 6, 3, 7, {'method': 'shortening', 'parents': [{'cell': [5, 3]}]}, bounds, {})
        with self.assertRaisesRegex(ValueError, 'Elementary'):
            check_derivation('upper', 6, 3, 7, {'method': 'elementary'}, bounds, {})
        with self.assertRaisesRegex(ValueError, 'does not supply'):
            check_derivation('lower', 6, 3, 8, {'method': 'plotkin', 'parents': [{'cell': [5, 3], 'size': '5'}]}, bounds, {})
        self.assertIn(r'A \& B', bibtex('x', {'authors': ['A'], 'citation': 'A & B'}))

    def test_static_pages_link_small_cells_and_keep_exact_values(self):
        from atlas.static_pages import cell_path, number
        self.assertEqual(cell_path(28, 11), 'A/28/11/')
        self.assertEqual(cell_path(29, 12), 'A/28/11/')
        self.assertEqual(cell_path(100, 21), 'd/21/#n100')
        self.assertIn('1,234', number(1234))
        long = str(2**100)
        self.assertIn(f'value="{long}"', number(2**100))
        self.assertIn('× 10<sup>30</sup>', number(2**100))

    def test_delsarte_certificate_checks_signs_and_rounds_exactly(self):
        self.assertEqual(load_certificates('[[5, 4, 3, [[1, 1]]]]'),
                         ((5, 4, '2', '3', ((1, '1'),)),))
        with self.assertRaisesRegex(ValueError, 'positive at distance 4'):
            load_certificates('[[5, 4, 4, [[1, 1]]]]')

    def test_constant_weight_certificate_adds_capped_terms(self):
        from atlas.constant_weight import constant_weight_upper
        from atlas.delsarte import krawtchouk_rows, verify_cw_certificates
        (n, d, upper, constant, terms, positive), = verify_cw_certificates([[12, 4, 2, [[1, 1]]]])
        values = {x: 2 + krawtchouk_rows(12, 1)[1][x] for x in range(4, 13, 2)}
        caps = constant_weight_upper(12, 4)
        expected = (2 + 12 + sum(v * caps[x] for x, v in values.items() if v > 0)) // 2
        self.assertEqual(int(upper), expected)
        self.assertEqual([int(x) for x, *_ in positive], [x for x, v in values.items() if v > 0])
        self.assertEqual(constant_weight_upper(24, 8)[8], 759)

    def test_product_evidence_checks_exact_size_and_parity_target(self):
        factors = [dict(n=3, k=2, d=2), dict(n=3, size='3', d=2)]
        trace = ['concatenation', 1, ['tensor', 0, 0]]
        row = (26, 7, '81', trace, 'concatenation')
        self.assertEqual(validate_products(release_fixture(products=[row], product_factors=factors)), {(26, 7)})
        wrong = (26, 7, '82', trace, 'concatenation')
        with self.assertRaisesRegex(ValueError, 'Incorrect product size'):
            validate_products(release_fixture(products=[wrong], product_factors=factors))
        wrong = (25, 7, '81', trace, 'concatenation')
        with self.assertRaisesRegex(ValueError, 'Product parameters do not support'):
            validate_products(release_fixture(products=[wrong], product_factors=factors))

    def test_snapshot_refresh_accepts_new_lengths_and_distances(self):
        dataset = release_fixture(brouwer=[dict(n=100, d=30, lower='32', upper='512')])
        report = validate_dataset(dataset)
        self.assertIn('Parameter pairs with source records: 1', report)
        self.assertIn('Conflicting bounds: 0', report)

    def test_detects_padding_conflict_at_high_distance(self):
        dataset = release_fixture(
            grassl=[dict(n=100, d=31, code_n=100, k=10, code_d=31)],
            brouwer=[dict(n=102, d=32, lower='2', upper='512')],
        )
        with self.assertRaisesRegex(ValueError, r'A\(100,31\): 1024 > 512'):
            validate_dataset(dataset)

    def test_upper_propagation_combines_puncturing_padding_and_shortening(self):
        dataset = release_fixture(literature_claims=[dict(n=13, d=6, upper='4'),
                                                     dict(n=14, d=7, upper='1', active=False)])
        lookup = existing_bounds(dataset)
        self.assertEqual(lookup(12, 5)[1], 4)
        self.assertEqual(lookup(11, 5)[1], 4)
        self.assertEqual(lookup(13, 5)[1], 8)
        self.assertEqual(lookup(14, 7)[1], 4)
        self.assertEqual(lookup(15, 8)[1], 4)
        self.assertEqual(lookup(15, 7)[1], 8)
        self.assertIsNone(lookup(14, 7, include_upper=False)[1])

    def test_detects_conflict_with_an_upper_propagated_to_a_higher_distance(self):
        dataset = release_fixture(grassl=[dict(n=14, d=7, code_n=14, k=3, code_d=7)],
                                  literature_claims=[dict(n=12, d=5, upper='4')])
        with self.assertRaisesRegex(ValueError, r'A\(14,7\): 8 > 4'):
            validate_dataset(dataset)

    def test_reports_duplicate_parameters_with_the_source(self):
        row = dict(n=102, d=32, lower='2', upper='512')
        with self.assertRaisesRegex(ValueError, r'Duplicate Brouwer entry at A\(102,32\)'):
            validate_dataset(release_fixture(brouwer=[row, row]))


class HistoricalBoundsTests(unittest.TestCase):
    def test_historical_archive_cases_use_a_fixed_fixture(self):
        archive = [
            dict(id='LIT-17-3', n=17, d=3, k=6, N='83', lower='5312', refs=[]),
            dict(id='LIT-32-19', n=32, d=19, k=1, N='4', lower='8', refs=[]),
            dict(id='LIT-35-21', n=35, d=21, k=1, N='4', lower='8', refs=[]),
        ]
        dataset = release_fixture(litsyn=archive, brouwer=[dict(n=18, d=4, lower='6144', upper='6551')],
                                  editorial_exclusions=[dict(claim_id=row['id'], reason='Erroneous lower bound')
                                                        for row in archive[1:]])
        validate_dataset(dataset)
        lookup = existing_bounds(dataset)
        self.assertEqual(lookup(17, 3), (6144, 6551))
        for n, d in [(32, 19), (33, 20), (35, 21), (36, 22)]:
            self.assertEqual(lookup(n, d), (2, 4))

    def test_johnson_formula_uses_an_exact_rational_denominator(self):
        self.assertEqual(hamming_upper(13, 5), 89)
        self.assertEqual(hamming_upper(12, 5), 51)
        for n, d, expected in [(13, 5, 77), (12, 5, 47), (29, 5, 1230101), (30, 6, 1230101),
                               (7, 3, 16), (15, 3, 2048), (23, 7, 4096), (24, 8, 4096)]:
            with self.subTest(n=n, d=d):
                trace = johnson_trace(n, d)
                denominator = trace['volume'] + Fraction(trace['delta'], trace['q'])
                self.assertEqual(johnson_upper(n, d), floor(Fraction(2**trace['N']) / denominator))
                self.assertEqual(johnson_upper(n, d), expected)
        self.assertEqual(elementary_upper(1, 2), 1)
        self.assertEqual(elementary_upper(512, 1), 2**512)


if __name__ == '__main__':
    unittest.main()
