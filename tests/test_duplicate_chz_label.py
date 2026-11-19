import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pypdf import PdfReader, PdfWriter

from modules.marking.duplicate_chz import (
    DuplicateChzError,
    create_duplicate_chz_batch_pdf,
    draw_75x120_product_details,
    label_75x120_font_size,
    require_large_label_requisites,
    wrap_text_for_font,
)


class FakePdf:
    def __init__(self):
        self.drawn_strings = []

    @staticmethod
    def stringWidth(value, font_name, font_size):
        return len(value) * font_size

    @staticmethod
    def setFont(font_name, font_size):
        pass

    def drawString(self, x, y, value):
        self.drawn_strings.append(value)

    def drawCentredString(self, x, y, value):
        self.drawn_strings.append(value)


class DuplicateChzLabelTests(unittest.TestCase):
    def test_batch_pdf_contains_one_page_per_code(self):
        def create_page(raw_code, output_path, product_info=None):
            writer = PdfWriter()
            writer.add_blank_page(width=100, height=100)
            with Path(output_path).open("wb") as output_file:
                writer.write(output_file)

        items = [
            {"raw_code": "code-1", "product_info": {"name": "First"}},
            {"raw_code": "code-2", "product_info": {"name": "Second"}},
        ]
        with TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "batch.pdf"
            with patch("modules.marking.duplicate_chz.create_duplicate_chz_pdf", side_effect=create_page):
                create_duplicate_chz_batch_pdf(items, output_path)

            self.assertEqual(len(PdfReader(str(output_path)).pages), 2)

    def test_batch_pdf_rejects_empty_code_list(self):
        with self.assertRaisesRegex(DuplicateChzError, "ни одного кода"):
            create_duplicate_chz_batch_pdf([], "unused.pdf")

    def test_large_label_requires_requisites_from_product(self):
        with self.assertRaisesRegex(DuplicateChzError, "Заказчик, Производитель"):
            require_large_label_requisites({})
        self.assertEqual(
            require_large_label_requisites({"customer": "ООО Заказчик", "manufacturer": "ООО Фабрика"})["customer"],
            "ООО Заказчик",
        )

    def test_75x120_font_is_reduced_by_two_pixels(self):
        self.assertAlmostEqual(label_75x120_font_size(8), 6.5)
        self.assertAlmostEqual(label_75x120_font_size(5.5), 4.0)

    def test_long_value_without_spaces_stays_inside_available_width(self):
        pdf = FakePdf()

        lines = wrap_text_for_font(pdf, "FW26-27-DJSB-LONG-ARTICLE", 30, "Font", 5)

        self.assertGreater(len(lines), 1)
        self.assertTrue(all(pdf.stringWidth(line, "Font", 5) <= 30 for line in lines))

    def test_75x120_label_does_not_contain_manufacturing_date(self):
        pdf = FakePdf()

        draw_75x120_product_details(
            pdf,
            {},
            "010460123456789021ABCDEFGHIJKLM",
            page_width=75,
            page_height=120,
            mm=1,
            bold_font="Bold",
            regular_font="Regular",
        )

        self.assertFalse(any("Дата изготов" in value for value in pdf.drawn_strings))


if __name__ == "__main__":
    unittest.main()
