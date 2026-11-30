from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from pos_uniformes.utils.qr_generator import QrGenerator


class QrGeneratorTests(unittest.TestCase):
    def test_normalize_icon_key_removes_accents_and_symbols(self) -> None:
        self.assertEqual(QrGenerator._normalize_icon_key("Moño Azul"), "mono_azul")
        self.assertEqual(QrGenerator._normalize_icon_key("Pants 2 pz"), "pants_2_pz")

    def test_icon_path_for_variant_prefers_tipo_prenda(self) -> None:
        variant = SimpleNamespace(
            sku="SKU-001",
            producto=SimpleNamespace(
                tipo_prenda=SimpleNamespace(nombre="Camisa"),
                categoria=SimpleNamespace(nombre="Uniforme"),
                tipo_pieza=None,
                atributo=None,
                nombre_base="Camisa Escolar",
                nombre="Camisa Escolar Azul",
            ),
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            icon_dir = Path(temp_dir)
            (icon_dir / "camisa.png").write_bytes(b"icon")
            (icon_dir / "default.png").write_bytes(b"default")
            with patch("pos_uniformes.utils.qr_generator.QR_ICON_DIR", icon_dir):
                icon_path = QrGenerator.icon_path_for_variant(variant)

        self.assertEqual(icon_path, icon_dir / "camisa.png")

    def test_icon_path_for_variant_falls_back_to_default(self) -> None:
        variant = SimpleNamespace(
            sku="SKU-009",
            producto=SimpleNamespace(
                tipo_prenda=None,
                categoria=None,
                tipo_pieza=None,
                atributo=None,
                nombre_base="Prenda Rara",
                nombre="Prenda Rara Deluxe",
            ),
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            icon_dir = Path(temp_dir)
            (icon_dir / "default.png").write_bytes(b"default")
            with patch("pos_uniformes.utils.qr_generator.QR_ICON_DIR", icon_dir):
                icon_path = QrGenerator.icon_path_for_variant(variant)

        self.assertEqual(icon_path, icon_dir / "default.png")

    def test_generate_for_variant_embeds_center_icon(self) -> None:
        variant = SimpleNamespace(
            sku="SKU-555",
            producto=SimpleNamespace(
                tipo_prenda=SimpleNamespace(nombre="Camisa"),
                categoria=None,
                tipo_pieza=None,
                atributo=None,
                nombre_base="Camisa Escolar",
                nombre="Camisa Escolar Blanca",
            ),
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            output_path = temp_path / "SKU-555.png"
            icon_dir = temp_path / "icons"
            icon_dir.mkdir()
            Image.new("RGBA", (120, 120), (210, 40, 40, 255)).save(icon_dir / "camisa.png")
            Image.new("RGBA", (120, 120), (120, 120, 120, 255)).save(icon_dir / "default.png")

            with (
                patch("pos_uniformes.utils.qr_generator.QR_ICON_DIR", icon_dir),
                patch.object(QrGenerator, "path_for_variant", return_value=output_path),
            ):
                generated = QrGenerator.generate_for_variant(variant)

            self.assertEqual(generated, output_path)
            self.assertTrue(output_path.exists())
            image = Image.open(output_path).convert("RGBA")
            center_pixel = image.getpixel((image.width // 2, image.height // 2))
            self.assertNotEqual(center_pixel[:3], (255, 255, 255))
            self.assertNotEqual(center_pixel[:3], (0, 0, 0))

    def test_generate_for_variant_falls_back_when_center_icon_fails(self) -> None:
        variant = SimpleNamespace(
            sku="SKU-777",
            producto=SimpleNamespace(
                tipo_prenda=SimpleNamespace(nombre="Camisa"),
                categoria=None,
                tipo_pieza=None,
                atributo=None,
                nombre_base="Camisa Escolar",
                nombre="Camisa Escolar Blanca",
            ),
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            output_path = temp_path / "SKU-777.png"
            icon_path = temp_path / "camisa.png"
            Image.new("RGBA", (120, 120), (210, 40, 40, 255)).save(icon_path)

            with (
                patch.object(QrGenerator, "path_for_variant", return_value=output_path),
                patch.object(QrGenerator, "icon_path_for_variant", return_value=icon_path),
                patch.object(QrGenerator, "_embed_center_icon", side_effect=OSError("asset missing")),
            ):
                generated = QrGenerator.generate_for_variant(variant)

            self.assertEqual(generated, output_path)
            self.assertTrue(output_path.exists())
            image = Image.open(output_path).convert("RGBA")
            self.assertGreater(image.width, 0)
            self.assertGreater(image.height, 0)

    def test_generate_for_employee_uses_emp_payload(self) -> None:
        employee = SimpleNamespace(codigo="VEND-1")
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "VEND-1.png"
            fake_image = Image.new("RGBA", (20, 20), (255, 255, 255, 255))
            with (
                patch.object(QrGenerator, "path_for_employee", return_value=output_path),
                patch.object(QrGenerator, "_build_qr_image", return_value=fake_image) as build_mock,
            ):
                generated = QrGenerator.generate_for_employee(employee)

            self.assertEqual(generated, output_path)
            build_mock.assert_called_once_with("EMP:VEND-1")
            self.assertTrue(output_path.exists())

    def test_generate_for_employee_embeds_monogram_badge(self) -> None:
        employee = SimpleNamespace(codigo="VEND-1")
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "VEND-1.png"
            with patch.object(QrGenerator, "path_for_employee", return_value=output_path):
                generated = QrGenerator.generate_for_employee(employee)

            self.assertEqual(generated, output_path)
            self.assertTrue(output_path.exists())
            with Image.open(output_path).convert("RGBA") as image:
                center_pixel = image.getpixel((image.width // 2, image.height // 2))
                self.assertNotEqual(center_pixel[:3], (255, 255, 255))
                self.assertNotEqual(center_pixel[:3], (0, 0, 0))

    def test_sin_icono_default_dibuja_el_monograma(self) -> None:
        """Si falta assets/qr_icons/default.png, el QR de la empleada lleva la «M».

        Hasta 2026-11-30 `ImageFont` no estaba importado: el monograma tronaba
        con NameError, el except de afuera lo tapaba y salía el QR sin nada al
        centro. En la tienda no se notaba porque default.png sí existe.
        """
        employee = SimpleNamespace(codigo="VEND-1")
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            output_path = temp_path / "VEND-1.png"
            sin_iconos = temp_path / "sin_iconos"
            sin_iconos.mkdir()
            with (
                patch("pos_uniformes.utils.qr_generator.QR_ICON_DIR", sin_iconos),
                patch.object(QrGenerator, "path_for_employee", return_value=output_path),
                patch.object(QrGenerator, "_build_employee_monogram_icon",
                             wraps=QrGenerator._build_employee_monogram_icon) as monograma,
            ):
                QrGenerator.generate_for_employee(employee)

            self.assertEqual(monograma.call_count, 1)
            with Image.open(output_path).convert("RGBA") as image:
                # El QR pelón solo tiene blanco y negro; con el monograma al
                # centro aparecen el crema y los grises de la «M».
                x, y = image.width // 2, image.height // 2
                colores = {image.getpixel((x + dx, y + dy))[:3]
                           for dx in range(-25, 26, 5) for dy in range(-25, 26, 5)}
                self.assertTrue(colores - {(0, 0, 0), (255, 255, 255)}, colores)

    def test_la_fuente_del_monograma_siempre_regresa_algo(self) -> None:
        self.assertIsNotNone(QrGenerator._load_employee_monogram_font(94))

    def test_generate_for_employee_prefers_default_icon_asset(self) -> None:
        employee = SimpleNamespace(codigo="VEND-1")
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            output_path = temp_path / "VEND-1.png"
            icon_dir = temp_path / "icons"
            icon_dir.mkdir()
            Image.new("RGBA", (128, 128), (0, 0, 0, 255)).save(icon_dir / "default.png")

            with (
                patch("pos_uniformes.utils.qr_generator.QR_ICON_DIR", icon_dir),
                patch.object(QrGenerator, "path_for_employee", return_value=output_path),
                patch.object(QrGenerator, "_embed_center_icon", wraps=QrGenerator._embed_center_icon) as embed_mock,
            ):
                generated = QrGenerator.generate_for_employee(employee)

            self.assertEqual(generated, output_path)
            self.assertTrue(output_path.exists())
            self.assertEqual(embed_mock.call_count, 1)
            self.assertEqual(embed_mock.call_args[0][1], icon_dir / "default.png")


if __name__ == "__main__":
    unittest.main()
