"""
El catálogo de recuperos que carga cada despliegue.

Los cables Caais van por metro: la app los suma para llenar los retiros de
cable (*090137, *090138, *090139) según el calibre.
"""
from django.core.management import call_command

from ..models import Recupero
from .base import BaseAPITestCase


class CargarRecuperosTests(BaseAPITestCase):

    def test_los_caais_nuevos_entran_por_metro(self):
        call_command("cargar_recuperos", verbosity=0)
        caais = dict(Recupero.objects
                     .filter(matricula__in=["REC-047", "REC-048", "REC-049", "REC-050"])
                     .values_list("matricula", "descripcion"))
        self.assertEqual(caais, {
            "REC-047": "CABLE CAAIS 2X16",
            "REC-048": "CABLE CAAIS 3X35",
            "REC-049": "CABLE CAAIS 3X120",
            "REC-050": "CABLE CAAIS 3X120+1X16",
        })
        self.assertEqual(
            set(Recupero.objects.filter(matricula__in=caais)
                .values_list("unidad", flat=True)),
            {"M"})

    def test_los_postes_de_fibra_van_por_medida_y_por_unidad(self):
        # REC-051 era "POSTE DE FIBRA" a secas; desde el 2026-09-29 es el de
        # 7 m, y se suman el de 8 y el de 9.
        Recupero.objects.create(matricula="REC-051", descripcion="POSTE DE FIBRA")
        call_command("cargar_recuperos", verbosity=0)
        for matricula, descripcion in (("REC-051", "POSTE DE FIBRA DE 7"),
                                       ("REC-052", "POSTE DE FIBRA DE 8"),
                                       ("REC-053", "POSTE DE FIBRA DE 9")):
            poste = Recupero.objects.get(matricula=matricula)
            self.assertEqual(poste.descripcion, descripcion)
            self.assertEqual(poste.unidad, "UND")

    def test_los_nyy_van_por_metro_y_las_lozas_por_unidad(self):
        # Pedido del usuario, 2026-12-29.
        call_command("cargar_recuperos", verbosity=0)
        call_command("cargar_recuperos", verbosity=0)  # cada despliegue
        nuevos = Recupero.objects.filter(matricula__range=("REC-054", "REC-060"))
        self.assertEqual(
            list(nuevos.order_by("matricula").values_list("descripcion", "unidad")),
            [("CABLE NYY 3-1X6", "M"), ("CABLE NYY 3-1X10", "M"),
             ("CABLE NYY 3-1X16", "M"), ("CABLE NYY 3-1X35", "M"),
             ("CABLE NYY 3-1X70", "M"),
             ("LOZA MONOFASICA", "UND"), ("LOZA TRIFASICA", "UND")])

    def test_los_nky_nuevos_van_por_metro(self):
        # Pedido del usuario, 2026-12-30.
        call_command("cargar_recuperos", verbosity=0)
        self.assertEqual(
            list(Recupero.objects.filter(matricula__in=["REC-061", "REC-062"])
                 .order_by("matricula").values_list("descripcion", "unidad")),
            [("CABLE NKY 3X10", "M"), ("CABLE NKY 3X16", "M")])

    def test_los_itm_y_el_fusible_van_por_unidad(self):
        # Pedido del usuario, 2026-12-30.
        call_command("cargar_recuperos", verbosity=0)
        self.assertEqual(
            list(Recupero.objects
                 .filter(matricula__range=("REC-063", "REC-065"))
                 .order_by("matricula").values_list("descripcion", "unidad")),
            [("ITM MONOFASICA", "UND"), ("ITM TRIFASICA", "UND"),
             ("FUSIBLE", "UND")])
