import unittest
from unittest.mock import patch

from atlas.products import find_products


class ProductSearchTests(unittest.TestCase):
    def test_three_factor_tensor_uses_intermediates_that_do_not_win_a_cell(self):
        factors = [dict(n=n, k=n - 1, d=2, source='T') for n in (3, 5, 7)]
        # Shortened extended Hamming codes beat all three two-factor
        # intermediates. The numerical Brouwer claims do not certify linear
        # factors, so they do not replace those intermediate witnesses.
        dataset = dict(
            litsyn=[], editorial_exclusions=[],
            brouwer=[dict(n=n, d=4, lower=str(2**k), upper=str(2**n))
                     for n, k in ((15, 10), (21, 15), (35, 28))],
        )
        with (patch('atlas.products.linear_factors', return_value=factors),
              patch('atlas.products.nonlinear_product_witnesses', return_value=())):
            products, catalogue = find_products(dataset)

        by_cell = {(n, d): (k, indices, kind) for n, d, k, indices, kind in products}
        for n in (15, 21, 35):
            self.assertNotIn((n - 1, 3), by_cell)
        k, indices, kind = by_cell[104, 7]
        self.assertEqual((k, kind), (48, 'tensor'))
        self.assertEqual([catalogue[i] for i in indices], factors)
