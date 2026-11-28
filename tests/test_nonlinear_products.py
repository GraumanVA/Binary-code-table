from itertools import combinations, product
from unittest import TestCase

from atlas.nonlinear_products import encode_product, nonlinear_product_witnesses, rank_one_product


class NonlinearProductTests(TestCase):
    def test_cardinalities_and_distance_on_explicit_codes(self):
        three = ((0, 0, 0), (0, 1, 1), (1, 0, 1))
        four = (*three, (1, 1, 0))
        labels = dict(zip(product((0, 1), repeat=2), four))
        concatenated = {sum((labels[column] for column in zip(*rows)), ())
                        for rows in product(three, repeat=2)}
        rank_one = {tuple(a * b for a in left for b in right) for left, right in product(three, repeat=2)}
        self.assertEqual(len(concatenated), encode_product(3, 4))
        self.assertEqual(len(rank_one), rank_one_product(3, 3))
        for code in (concatenated, rank_one):
            self.assertEqual(min(sum(a != b for a, b in zip(left, right))
                                 for left, right in combinations(code, 2)), 4)

    def test_search_reuses_a_nonlinear_intermediate_witness(self):
        data = dict(litsyn=[dict(id='LIT-3-2', n=3, d=2, lower='3', refs=[])],
                    editorial_exclusions=[])
        factors = [dict(n=4, k=2, d=2, source='T')]
        rows = list(nonlinear_product_witnesses(data, factors))
        self.assertIn((5, 9, 4, frozenset('L'), ('rank-one', 1, 1), 'rank-one'), rows)
        size, _, _, _, witness, kind = next(row for row in rows if row[1:4] == (36, 8, frozenset('LT')))
        self.assertGreaterEqual(size, 25)
        self.assertEqual(kind, witness[0])
        self.assertTrue(any(isinstance(child, tuple) for child in witness[1:]))
