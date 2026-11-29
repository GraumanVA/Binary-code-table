import unittest
from itertools import combinations

from atlas.matrix_codes import HADAMARD_DATABASE, PALEY, VAN_LINT, iter_matrix_bounds


class MatrixCodeTests(unittest.TestCase):
    def test_hadamard_orders_keep_construction_and_parity_data(self):
        hadamard = {witness['order']: (n, d, size, witness)
                    for n, d, size, witness in iter_matrix_bounds()
                    if witness['method'] == 'hadamard'}
        self.assertEqual(set(hadamard), set(range(4, 513, 4)))
        for order in (68, 76, 92):
            n, d, size, witness = hadamard[order]
            self.assertEqual((n, d, size), (order - 1, order // 2 - 1, 2 * order))
            self.assertEqual((witness['length'], witness['distance']), (order, order // 2))
        self.assertEqual(hadamard[68][3]['paley_type'], 1)
        self.assertEqual(hadamard[76][3]['paley_type'], 2)
        self.assertEqual(hadamard[76][3]['references'], [PALEY, VAN_LINT])
        self.assertEqual(hadamard[92][3]['references'], [HADAMARD_DATABASE, VAN_LINT])

    def test_prime_power_conference_seeds_include_the_verified_101_word_length(self):
        conference = {witness['field_order']: (n, d, size, witness)
                      for n, d, size, witness in iter_matrix_bounds()
                      if witness['method'] == 'conference-matrix'}
        self.assertIn(25, conference)
        self.assertNotIn(15, conference)
        n, d, size, witness = conference[101]
        self.assertEqual((n, d, size), (100, 49, 204))
        length, distance = witness['length'], witness['distance']
        self.assertEqual((length, distance), (101, 50))

        residues = {x * x % length for x in range(1, length)}
        words = {0, (1 << length) - 1}
        for i in range(length):
            for square in (True, False):
                words.add(sum(1 << j for j in range(length)
                              if i == j or (((j - i) % length in residues) == square)))
        self.assertEqual(len(words), size)
        self.assertEqual(min((left ^ right).bit_count() for left, right in combinations(words, 2)), distance)
