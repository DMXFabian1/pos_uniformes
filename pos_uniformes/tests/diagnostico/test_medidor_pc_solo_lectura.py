"""Medidor MAXIMODA (2026-12-16): la caja se abre SOLO de lectura.

Va aparte de `test_medidor_pc.py` porque nombra el motor de la base y el
`conftest` lo marcaría como prueba de base (aunque aquí no se conecta a nada).
Con `default_transaction_read_only=on`, si algo intentara escribir en la caja,
el propio Postgres lo rechaza (`ReadOnlySqlTransaction`).
"""

from __future__ import annotations

import unittest
from unittest import mock

from pos_uniformes.services.diagnostico import medidor_pc_runner as runner


class SoloLecturaTests(unittest.TestCase):
    def test_la_base_se_abre_de_solo_lectura(self):
        creados = []

        def _crear(url, **kw):
            creados.append(kw["connect_args"])
            return mock.Mock()

        with mock.patch("sqlalchemy.create_engine", side_effect=_crear):
            runner._engines()
        self.assertEqual(len(creados), 2)
        for args in creados:
            self.assertIn("default_transaction_read_only=on", args["options"])


if __name__ == "__main__":
    unittest.main()
