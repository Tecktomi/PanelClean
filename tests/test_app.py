"""Pruebas de la interfaz (panelclean/app.py) manejada por código, sin clics.

Cada prueba crea la ventana oculta, carga la página de ejemplo y llama a los
mismos métodos que usan los botones. Ejecutar desde la raíz del repositorio:
    python -m unittest discover tests
"""

import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from panelclean import app as A

MANGA = A.ROOT / 'datasets' / 'open-mantra' / 'images'
TEXTOS = [(415, 340, 590, 445), (1095, 165, 1290, 260), (1120, 635, 1265, 740)]


class NombresExportadosTest(unittest.TestCase):
    """Nombres de los archivos exportados; no necesita la ventana."""

    def test_nombres_de_los_archivos_exportados(self):
        # La hoja guarda el nombre del archivo del que se abrió y, si es de un PDF,
        # el número de página: los dos van en el nombre de lo que se exporta.
        vacia = np.zeros((2, 2, 3), np.uint8)
        de_pdf = A.Hoja('C:/mis mangas/Tomo #1 (ñ).PDF#012', vacia, vacia)
        self.assertEqual((de_pdf.archivo, de_pdf.pagina), ('Tomo #1 (ñ)', '012'))
        self.assertEqual(de_pdf.nombre_base, 'Tomo #1 (ñ)_012')
        suelta = A.Hoja('C:/x/hoja.v2.png', vacia, vacia)
        self.assertEqual((suelta.archivo, suelta.pagina), ('hoja.v2', None))
        self.assertEqual(
            [A.nombre_exportado(c, 'tomo_003') for c, *_ in A.ARCHIVOS_EXPORTAR],
            ['hoja_tomo_003.png', 'mascara_tomo_003.png', 'data_tomo_003.json'],
        )


class AppTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:  # sin pantalla (por ejemplo, un servidor)
            self.skipTest(f'Tk no disponible: {exc}')
        self.root.withdraw()
        self.app = A.PanelCleanApp(self.root)
        self.root.update()
        self.app.load_demo()
        for caja in TEXTOS:
            self.app.add_region(caja)

    def tearDown(self):
        self.root.destroy()

    def seleccionar(self, *indices):
        self.app.selected_indices = set(indices)
        self.app.focus_index = indices[-1] if indices else None

    def recorte(self, region):
        return self.app.working[
            region.y : region.y + region.h, region.x : region.x + region.w
        ].copy()

    # --- flujo principal -------------------------------------------------
    def test_flujo_completo_y_exportacion(self):
        self.seleccionar(0, 1, 2)
        self.app.make_selected_mask()
        self.app.clean_selected()
        self.assertEqual(self.app.applied_ids, {1, 2, 3})
        self.assertFalse(np.array_equal(self.app.working, self.app.original))
        with tempfile.TemporaryDirectory() as tmp:
            nombres = self.exportar(tmp, False, 'hoja', 'mascara', 'data')
        self.assertEqual(
            nombres,
            {
                'hoja_demo_pagina.png',
                'mascara_demo_pagina.png',
                'data_demo_pagina.json',
            },
        )
        self.assertTrue(self.app.hojas[0].exportada)

    def exportar(self, carpeta, todas, *claves):
        """Exporta contestando el cuadro «Exportar» y la carpeta; devuelve los
        nombres de los archivos que quedaron en ella."""
        with mock.patch.object(
            self.app, '_preguntar_exportacion', return_value=(todas, list(claves))
        ), mock.patch.object(
            A.filedialog, 'askdirectory', return_value=carpeta
        ), mock.patch.object(
            A.messagebox, 'showinfo'
        ):
            self.app.exportar()
        return {p.name for p in Path(carpeta).iterdir()}

    def test_exporta_solo_los_archivos_elegidos(self):
        self.seleccionar(0)
        self.app.clean_selected()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                self.exportar(tmp, False, 'mascara'), {'mascara_demo_pagina.png'}
            )
        self.assertFalse(
            self.app.hojas[0].exportada,
            'sin la hoja limpia, la limpieza no quedó guardada',
        )

    def test_cuadro_exportar_con_una_hoja(self):
        # Con una sola hoja no pregunta cuáles; sin archivos marcados no exporta.
        cuadro = A.CuadroExportar(self.app)
        self.assertEqual(cuadro.opciones_hojas, [])
        self.assertIn('3 archivos', cuadro.resumen.cget('text'))
        for variable in self.app.exportar_tipos.values():
            variable.set(False)
        cuadro.actualizar()
        self.assertFalse(cuadro.boton.activo)
        cuadro.aceptar()
        self.assertIsNone(cuadro.resultado)
        self.app.exportar_tipos['data'].set(True)
        cuadro.actualizar()
        self.assertTrue(cuadro.boton.activo)
        cuadro.aceptar()
        self.assertEqual(cuadro.resultado, (False, ['data']))
        self.assertFalse(cuadro.ventana.winfo_exists())

    def test_los_nombres_reusan_numeros_libres_y_los_ids_no_se_repiten(self):
        # El id interno (lo usa «Deshacer») nunca se repite; el nombre visible
        # (R01, R02…) toma el menor número libre, así no quedan saltos.
        self.assertEqual([r.id for r in self.app.regions], [1, 2, 3])
        self.seleccionar(1)
        self.app.remove_region()
        nueva = self.app.add_region(TEXTOS[1])
        self.assertEqual(nueva.id, 4)
        self.assertEqual(self.app._nombre(nueva), 'R02')
        self.app.remove_all()
        self.assertEqual(self.app._nombre(self.app.add_region(TEXTOS[0])), 'R01')

    def test_quitar_quita_solo_la_region_elegida(self):
        self.seleccionar(0, 2)  # con foco en la última elegida
        self.app.remove_region()
        self.assertEqual(
            [self.app._nombre(r) for r in self.app.regions], ['R01', 'R02']
        )

    def test_quitar_todo_se_puede_deshacer(self):
        self.seleccionar(0, 1, 2)
        self.app.clean_selected()
        limpia = self.app.working.copy()
        self.app.remove_all()
        self.assertEqual(self.app.regions, [])
        self.assertTrue(np.array_equal(self.app.working, self.app.original))
        self.app.undo()
        self.assertEqual(len(self.app.regions), 3)
        self.assertTrue(np.array_equal(self.app.working, limpia))

    def test_paneles_se_ocultan_y_se_muestran(self):
        self.root.deiconify()
        self.app.toggle_panel('left')
        self.root.update()
        self.assertFalse(self.app.left_panel.winfo_ismapped())
        self.app.toggle_panel('left')
        self.root.update()
        self.assertTrue(self.app.left_panel.winfo_ismapped())

    def test_sin_imagen_muestra_el_boton_agregar(self):
        ventana = tk.Toplevel(self.root)
        app = A.PanelCleanApp(ventana)
        ventana.update()
        app.render_views()
        lienzo = app.view_canvases['left']
        self.assertIsNone(app.original)
        self.assertIn('window', [lienzo.type(i) for i in lienzo.find_all()])
        ventana.destroy()

    # --- zona aproximada ---------------------------------------------------
    def test_una_zona_holgada_se_ajusta_al_texto(self):
        self.app.remove_all()
        x1, y1, x2, y2 = TEXTOS[0]
        zona = (x1 - 40, y1 - 40, x2 + 40, y2 + 40)
        nuevas = self.app.add_zone(zona)
        self.assertEqual(len(nuevas), 1)
        r = nuevas[0]
        self.assertLess(r.w * r.h, 0.6 * (zona[2] - zona[0]) * (zona[3] - zona[1]))
        self.assertEqual(self.app._nombre(r), 'R01')
        self.assertEqual(self.app.add_zone(zona), [], 'no repite regiones')
        self.app.ajustar.set(False)
        tal_cual = self.app.add_zone(zona)[0]
        self.assertEqual(tal_cual.rect, (zona[0], zona[1], 255, 185))

    # --- cola de hojas ----------------------------------------------------
    def abrir_cola(self, *extra):
        paginas = [A.ROOT / 'examples' / 'demo_pagina.png'] + [
            MANGA / libro / 'ja' / '005.jpg'
            for libro in ('rasetugari', 'tojime_no_siora')
        ]
        self.assertEqual(self.app.abrir_hojas(paginas + list(extra)), 3 + len(extra))

    def procesar_cola(self):
        # Como se espera que se use: el texto del ejemplo se encierra a mano; las
        # demás hojas, sin regiones, usan la búsqueda automática de globos.
        for x1, y1, x2, y2 in TEXTOS:
            self.app.add_zone((x1 - 30, y1 - 30, x2 + 30, y2 + 30))
        with mock.patch.object(A.messagebox, 'askyesnocancel', return_value=True):
            self.app.procesar_todas()
            limite = time.time() + 120
            while self.app._procesando and time.time() < limite:
                self.root.update()
        self.assertFalse(self.app._procesando, 'la cola debe terminar')

    def test_cada_hoja_conserva_sus_regiones(self):
        self.abrir_cola()
        self.assertTrue(
            self.app.tira_hojas.winfo_manager(), 'con varias hojas se ve la tira'
        )
        self.app.add_region(TEXTOS[0])
        self.app.ir_a_hoja(1)
        self.assertEqual(self.app.regions, [])
        self.app.add_region((100, 100, 200, 200))
        self.app.ir_a_hoja_relativa(-1)
        self.assertEqual(self.app.actual, 0)
        self.assertEqual([r.rect for r in self.app.regions], [(415, 340, 175, 105)])
        self.app.ir_a_hoja(1)
        self.assertEqual(len(self.app.regions), 1)

    def test_procesar_todas_limpia_cada_hoja(self):
        self.abrir_cola()
        self.procesar_cola()
        for hoja in self.app.hojas:
            self.assertTrue(hoja.procesada, hoja.nombre)
            self.assertIn(hoja.estado, ('Lista', 'Revisar'))
        ejemplo = self.app.hojas[0]
        self.assertTrue(ejemplo.applied_ids, 'el ejemplo debe quedar con texto limpio')
        self.assertFalse(np.array_equal(ejemplo.working, ejemplo.original))

    def test_exportar_todas_guarda_cada_hoja_sin_pisar_nombres(self):
        # La misma página dos veces: los nombres no deben repetirse.
        self.abrir_cola(A.ROOT / 'examples' / 'demo_pagina.png')
        self.procesar_cola()
        self.app.ir_a_hoja(3)
        self.procesar_cola()
        exportadas = [h for h in self.app.hojas if h.applied_ids]
        with tempfile.TemporaryDirectory() as tmp:
            nombres = self.exportar(tmp, True, 'hoja', 'mascara')
        # Dos archivos por hoja con limpiezas, y ningún JSON.
        self.assertEqual(len(nombres), 2 * len(exportadas))
        for nombre in ('hoja_demo_pagina.png', 'hoja_demo_pagina_2.png'):
            self.assertIn(nombre, nombres)
        self.assertFalse([n for n in nombres if n.endswith('.json')])
        self.assertTrue(all(h.exportada for h in exportadas))

    def test_cuadro_exportar_con_varias_hojas(self):
        self.abrir_cola()
        self.app.add_region(TEXTOS[0])
        self.seleccionar(0)
        self.app.clean_selected()
        cuadro = A.CuadroExportar(self.app, todas=True)
        self.assertEqual(len(cuadro.opciones_hojas), 2, 'pregunta qué hojas')
        self.assertEqual(cuadro.alcance.get(), 'todas')
        self.assertIn('1 de 3', cuadro.opciones_hojas[0].cget('text'))
        self.app.exportar_tipos['data'].set(False)
        cuadro.alcance.set('actual')
        cuadro.actualizar()
        self.assertIn('2 archivos', cuadro.resumen.cget('text'))
        cuadro.cerrar()
        self.assertIsNone(cuadro.resultado)

    def test_avisa_antes_de_cerrar_limpiezas_sin_exportar(self):
        self.seleccionar(0)
        self.app.clean_selected()
        with mock.patch.object(
            A.messagebox, 'askyesno', return_value=False
        ) as pregunta:
            self.assertEqual(
                self.app.load_image(MANGA / 'rasetugari' / 'ja' / '005.jpg'), 0
            )
        pregunta.assert_called_once()
        self.assertEqual(Path(self.app.source_path).name, 'demo_pagina.png')

    # --- detector de texto y puntos ------------------------------------------
    def clic(self, x, y):
        """Clic corto en el punto (x, y) de la página, sobre la vista ORIGINAL."""
        self.app.render_views()
        escala, ox, oy = self.app._mapping['left']
        evento = mock.Mock(
            x=ox + (x + 0.5) * escala, y=oy + (y + 0.5) * escala, state=0
        )
        self.app.left_down(evento)
        self.app.left_up(evento)

    def test_detectar_texto_deja_las_dudosas_sin_limpiar(self):
        self.app.remove_all()
        self.app.auto_detect()
        self.assertTrue(self.app.regions)
        confianzas = {r.id: r.confianza for r in self.app.regions}
        self.app.clean_all()
        for r in self.app.regions:
            if confianzas[r.id] < A.CONFIANZA_LIMPIAR:
                self.assertNotIn(r.id, self.app.applied_ids, self.app._nombre(r))
        self.assertTrue(
            any(c >= A.CONFIANZA_LIMPIAR for c in confianzas.values()),
            'el globo blanco del ejemplo se detecta con confianza',
        )

    def test_un_clic_sobre_un_globo_agrega_su_texto_confirmado(self):
        self.app.remove_all()
        x1, y1, x2, y2 = TEXTOS[1]
        self.clic((x1 + x2) // 2, (y1 + y2) // 2)
        self.assertEqual(len(self.app.puntos), 1)
        self.assertEqual(len(self.app.regions), 1)
        self.assertEqual(self.app.regions[0].confianza, 1.0)
        # Otro clic en el mismo lugar ahora cae sobre la región: la elige, no marca otro punto.
        self.clic((x1 + x2) // 2, (y1 + y2) // 2)
        self.assertEqual(len(self.app.puntos), 1)

    def test_un_clic_fuera_del_texto_se_puede_quitar(self):
        self.app.remove_all()
        self.clic(5, 5)
        self.assertEqual(self.app.puntos, [(5, 5)])
        self.assertEqual(self.app.regions, [])
        self.clic(6, 5)
        self.assertEqual(self.app.puntos, [], 'un clic sobre el punto lo quita')

    def test_un_punto_no_agrega_la_hoja_entera(self):
        self.app.remove_all()
        alto, ancho = self.app.original.shape[:2]
        _, papel, pagina = self.app._deteccion_de_hoja()
        gigante = A.Region(0, 0, ancho, alto, confianza=0.4)
        self.app._candidatos[id(self.app.original)] = (
            self.app.original,
            [gigante],
            papel,
            pagina,
        )
        x1, y1, x2, y2 = TEXTOS[1]
        self.clic((x1 + x2) // 2, (y1 + y2) // 2)
        self.assertEqual(len(self.app.regions), 1, 'la búsqueda local lo encuentra')
        r = self.app.regions[0]
        self.assertLess(r.w * r.h, 0.1 * ancho * alto)

    def test_un_clic_en_un_globo_que_ya_tiene_region_lo_dice(self):
        self.app.remove_all()
        x1, y1, x2, y2 = TEXTOS[1]
        self.clic((x1 + x2) // 2, (y1 + y2) // 2)
        self.clic((x1 + x2) // 2, y1 - 25)  # papel del mismo globo, fuera del texto
        self.assertEqual(len(self.app.regions), 1)
        self.assertIn('ya tiene su región', self.app.message.cget('text'))

    def test_el_analisis_se_guarda_solo_para_la_hoja_abierta(self):
        self.abrir_cola()
        for k in range(3):
            self.app.ir_a_hoja(k)
            self.app._deteccion_de_hoja()
        self.assertEqual(len(self.app._candidatos), 1)

    def test_una_zona_grande_sin_texto_no_se_vuelve_region(self):
        self.app.remove_all()
        self.app.original[:] = 255
        self.app._candidatos = {}
        alto, ancho = self.app.original.shape[:2]
        self.assertEqual(self.app.add_zone((5, 5, ancho - 5, alto - 5)), [])
        self.assertEqual(self.app.regions, [])
        # Una zona del tamaño de un globo sí se usa tal cual.
        self.assertEqual(len(self.app.add_zone((100, 100, 220, 200))), 1)

    def test_segundo_clic_sobre_una_region_dudosa_la_confirma(self):
        self.app.remove_all()
        r = self.app.add_region((100, 400, 300, 600))
        r.confianza = 0.35
        r.origin = 'Detectada'
        self.app.selected_indices, self.app.focus_index = set(), None
        self.clic(200, 500)
        self.assertEqual(self.app.focus_index, 0)
        self.assertEqual(r.confianza, 0.35, 'el primer clic solo la elige')
        self.clic(200, 500)
        self.assertEqual(r.confianza, 1.0)
        self.assertEqual(len(self.app.puntos), 1)

    def test_cada_hoja_guarda_sus_puntos(self):
        self.abrir_cola()
        self.clic(5, 5)
        self.app.ir_a_hoja(1)
        self.assertEqual(self.app.puntos, [])
        self.app.ir_a_hoja(0)
        self.assertEqual(self.app.puntos, [(5, 5)])

    # --- vistas ----------------------------------------------------------
    def test_la_vista_no_se_recalcula_al_mover_pero_si_al_cambiar_la_mascara(self):
        self.app.render_views()
        base = self.app._pagina_de_vista('left')
        self.app.zoom, self.app.panx = 3.0, 40.0
        self.app.render_views()
        self.assertIs(self.app._pagina_de_vista('left'), base, 'debe usar la caché')
        self.seleccionar(0)
        self.app.make_selected_mask()
        con_mascara = self.app._pagina_de_vista('left')
        self.assertIsNot(con_mascara, base)
        r = self.app.regions[0]
        marcada = con_mascara[r.y : r.y + r.h, r.x : r.x + r.w][r.mask > 0]
        self.assertTrue((marcada[:, 0] > marcada[:, 2]).all(), 'la máscara va en rosa')
        self.app.tool.set('Pintar')
        self.app.paint_mask((r.x + 10, r.y + 10))
        self.assertIsNot(self.app._pagina_de_vista('left'), con_mascara)
        resultado = self.app._pagina_de_vista('right')
        self.app.clean_selected()
        self.assertIsNot(self.app._pagina_de_vista('right'), resultado)

    def test_el_zoom_con_la_rueda_deja_fijo_el_punto_bajo_el_cursor(self):
        self.app.render_views()
        lienzo = self.app.view_canvases['left']

        def punto_bajo(evento):
            escala, ox, oy = self.app._mapping['left']
            return (evento.x - ox) / escala, (evento.y - oy) / escala

        evento = mock.Mock(widget=lienzo, x=70, y=35, delta=120)
        antes = punto_bajo(evento)
        for _ in range(4):
            self.app.mouse_zoom(evento)
        self.assertGreater(self.app.zoom, 1.5)
        for a, b in zip(antes, punto_bajo(evento)):
            self.assertAlmostEqual(a, b, places=6)

    # --- errores corregidos ----------------------------------------------
    def test_quitar_se_puede_deshacer(self):
        self.seleccionar(0, 1)
        self.app.clean_selected()
        limpia = self.app.working.copy()
        self.seleccionar(0)
        self.app.remove_region()
        self.assertEqual([r.id for r in self.app.regions], [2, 3])
        self.assertNotIn(1, self.app.applied_ids)
        self.app.undo()
        self.assertEqual([r.id for r in self.app.regions], [1, 2, 3])
        self.assertEqual(self.app.applied_ids, {1, 2})
        self.assertTrue(np.array_equal(self.app.working, limpia))

    def test_cambiar_el_radio_no_altera_limpiezas_anteriores(self):
        trama = self.app.regions[2]
        self.seleccionar(2)
        self.app.clean_selected()
        antes = self.recorte(trama)
        self.app.radius.set(8)
        self.seleccionar(0)
        self.app.clean_selected()
        self.assertTrue(np.array_equal(self.recorte(trama), antes))

    def test_crear_mascaras_pregunta_antes_de_borrar_correcciones(self):
        self.seleccionar(0)
        self.app.make_selected_mask()
        r = self.app.regions[0]
        self.app.tool.set('Pintar')
        self.app.paint_mask((r.x + 10, r.y + 10))
        self.app.end_brush()
        pintada = r.mask.copy()
        with mock.patch.object(
            A.messagebox, 'askyesno', return_value=False
        ) as pregunta:
            self.app.make_selected_mask()
        pregunta.assert_called_once()
        self.assertTrue(np.array_equal(r.mask, pintada), 'debe conservar la corrección')
        with mock.patch.object(A.messagebox, 'askyesno', return_value=True):
            self.app.make_selected_mask()
        self.assertFalse(np.array_equal(r.mask, pintada), 'si acepta, se recalcula')

    def test_la_ventana_cabe_en_la_pantalla(self):
        self.root.deiconify()
        self.root.update()
        self.assertLessEqual(self.root.winfo_width(), self.root.winfo_screenwidth())
        self.assertLessEqual(self.root.winfo_height(), self.root.winfo_screenheight())


if __name__ == '__main__':
    unittest.main()
