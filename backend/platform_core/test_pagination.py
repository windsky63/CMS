from django.core.exceptions import ValidationError
from django.test import SimpleTestCase
from .pagination import page_number


class PaginationTests(SimpleTestCase):
    def test_supported_pages_preserve_existing_normalization(self):
        self.assertEqual(page_number('3'),3)
        self.assertEqual(page_number('-1'),1)
        self.assertEqual(page_number('0'),1)

    def test_slice_bounds_cannot_overflow_for_each_page_size(self):
        for size in (50,100):
            maximum=(2**63-1)//size
            self.assertEqual(page_number(str(maximum),size),maximum)
            with self.assertRaises(ValidationError):page_number(str(maximum+1),size)
        with self.assertRaises(ValueError):page_number('invalid')
