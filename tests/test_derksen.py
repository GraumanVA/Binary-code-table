import unittest
from math import comb

from atlas.derksen import derksen_bounds


class DerksenBoundsTests(unittest.TestCase):
    def test_polynomial_case_has_exact_residue_sum(self):
        _, _, bound, witness = next(row for row in derksen_bounds(160, 13) if row[:2] == (160, 13))
        order = 162**2 * (163**2 - 1)**2
        self.assertEqual(witness, dict(field=163, group_order=str(order), residue=10, variant='polynomial'))
        self.assertEqual(bound, sum((comb(161, w) + order - 1) // order for w in range(10, 162, 14)))
        self.assertEqual(bound, 11639346923727235585915519909929073)

    def test_quotient_case_uses_one_extra_coordinate_from_the_smaller_field(self):
        rows = {(n, d): (bound, witness) for n, d, bound, witness in derksen_bounds(13, 6)}
        self.assertEqual(set(rows), {(n, d) for n in range(3, 14) for d in (3, 5) if d <= n})
        self.assertEqual(rows[7, 3], (11, dict(field=9, group_order='8', residue=0, variant='polynomial')))
        self.assertEqual(rows[13, 3], (298, dict(field=13, group_order='14', residue=3, variant='quotient')))
