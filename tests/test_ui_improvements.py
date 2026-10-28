"""Tests para verificar las mejoras de UI - rendering y posicionamiento."""
import unittest
from unittest.mock import Mock, patch, MagicMock
import tkinter as tk
from PIL import Image
import sys
import os

# Agregar el directorio padre al path para importar ui
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui import _render, _work_area, ButtonUI, KEY, BG, GREEN


class TestRenderImprovements(unittest.TestCase):
    """Pruebas para verificar las mejoras en el rendering."""
    
    def test_render_returns_image(self):
        """Verificar que _render retorna una imagen PIL válida."""
        img = _render(w=200, h=40, pad=6, icon_d=30, close_w=30, scale=1.0, 
                     main_hover=False, close_hover=False)
        self.assertIsInstance(img, Image.Image)
        self.assertEqual(img.size, (200, 40))
    
    def test_render_dimensions(self):
        """Verificar que las dimensiones de la imagen son correctas."""
        w, h = 300, 50
        img = _render(w=w, h=h, pad=8, icon_d=40, close_w=35, scale=1.0,
                     main_hover=False, close_hover=False)
        self.assertEqual(img.width, w)
        self.assertEqual(img.height, h)
    
    def test_render_hover_states(self):
        """Verificar que se pueden generar imágenes con diferentes estados de hover."""
        # Estado normal
        img_normal = _render(200, 40, 6, 30, 30, 1.0, False, False)
        # Estado hover en main
        img_main_hover = _render(200, 40, 6, 30, 30, 1.0, True, False)
        # Estado hover en close
        img_close_hover = _render(200, 40, 6, 30, 30, 1.0, False, True)
        
        # Las imágenes deben ser diferentes (diferentes píxeles)
        self.assertNotEqual(list(img_normal.getdata()), list(img_main_hover.getdata()))
        self.assertNotEqual(list(img_normal.getdata()), list(img_close_hover.getdata()))
    
    def test_render_smooth_edges(self):
        """Verificar que el rendering produce bordes suaves (antialiasing)."""
        img = _render(200, 40, 6, 30, 30, 1.0, False, False)
        
        # Convertir a RGB para análisis
        rgb_img = img.convert('RGB')
        pixels = list(rgb_img.getdata())
        
        # Verificar que hay píxeles de transición (no solo colores puros)
        # Esto indica antialiasing
        unique_colors = set(pixels)
        
        # Debe haber más de 10 colores únicos si hay antialiasing
        # (colores de transición entre el fondo transparente y los elementos)
        self.assertGreater(len(unique_colors), 10,
                          "Debe haber colores de transición para antialiasing")


class TestWorkArea(unittest.TestCase):
    """Pruebas para la función _work_area."""
    
    @patch('ctypes.windll.user32.SystemParametersInfoW')
    def test_work_area_returns_tuple(self, mock_sys_params):
        """Verificar que _work_area retorna una tupla de 4 enteros."""
        mock_sys_params.return_value = True
        result = _work_area()
        self.assertIsInstance(result, tuple)
        self.assertEqual(len(result), 4)
        for val in result:
            self.assertIsInstance(val, int)
    
    def test_work_area_fallback(self):
        """Verificar el fallback cuando SystemParametersInfoW falla."""
        with patch('ctypes.windll.user32.SystemParametersInfoW', return_value=False):
            result = _work_area()
            self.assertIsInstance(result, tuple)
            self.assertEqual(len(result), 4)


class TestButtonUIPositioning(unittest.TestCase):
    """Pruebas para verificar el posicionamiento del botón."""
    
    @patch('ui.tk.Tk')
    def test_button_ui_initialization(self, mock_tk):
        """Verificar que ButtonUI se inicializa correctamente."""
        mock_root = MagicMock()
        mock_tk.return_value = mock_root
        
        on_click = Mock()
        on_close = Mock()
        on_interaction = Mock()
        
        ui = ButtonUI("Test Button", on_click, on_close, on_interaction)
        
        self.assertEqual(ui._text, "Test Button")
        self.assertEqual(ui._on_click, on_click)
        self.assertEqual(ui._on_close, on_close)
        self.assertEqual(ui._on_interaction, on_interaction)
    
    def test_button_text_cleanup(self):
        """Verificar que el texto del botón se limpia correctamente."""
        ui = ButtonUI("▶ Play Music", Mock(), Mock(), Mock())
        self.assertEqual(ui._text, "Play Music")
        
        ui2 = ButtonUI("  Spaced Text  ", Mock(), Mock(), Mock())
        self.assertEqual(ui2._text, "Spaced Text")


class TestImageQuality(unittest.TestCase):
    """Pruebas para verificar la calidad visual mejorada."""
    
    def test_high_resolution_rendering(self):
        """Verificar que el super-sampling produce imágenes de mayor calidad."""
        # Renderizar una imagen pequeña
        img = _render(100, 36, 6, 24, 30, 1.0, False, False)
        
        # La imagen debe tener el tamaño correcto
        self.assertEqual(img.size, (100, 36))
        
        # Verificar que la imagen tiene contenido (no es transparente/vacía)
        pixels = list(img.getdata())
        non_key_pixels = [p for p in pixels if p != tuple(int(KEY[i:i+2], 16) for i in (1, 3, 5))]
        
        # Debe haber píxeles visibles (no todo transparente)
        self.assertGreater(len(non_key_pixels), 100,
                          "La imagen debe tener contenido visible")
    
    def test_rounded_corners(self):
        """Verificar que los bordes redondeados se renderizan correctamente."""
        img = _render(200, 40, 6, 30, 30, 1.0, False, False)
        
        # Verificar las esquinas - deben ser del color KEY (transparente)
        key_color = tuple(int(KEY[i:i+2], 16) for i in (1, 3, 5))
        
        # Esquina superior izquierda
        top_left = img.getpixel((0, 0))
        self.assertEqual(top_left, key_color,
                        "La esquina superior izquierda debe ser transparente")
        
        # Esquina inferior derecha
        bottom_right = img.getpixel((199, 39))
        self.assertEqual(bottom_right, key_color,
                        "La esquina inferior derecha debe ser transparente")


def run_visual_test():
    """Prueba visual manual - crear y mostrar el botón brevemente."""
    print("\n=== PRUEBA VISUAL ===")
    print("Se mostrará el botón en la esquina inferior IZQUIERDA por 3 segundos...")
    print("Verifica:")
    print("  1. El botón aparece en la esquina inferior IZQUIERDA")
    print("  2. Los bordes se ven suaves y redondeados (sin pixelación)")
    print("  3. El botón tiene buena calidad visual")
    
    import time
    import threading
    
    result = {"shown": False}
    
    def show_button():
        ui = ButtonUI(
            "🎵 Prueba Visual",
            on_click=lambda: print("Click!"),
            on_close=lambda: print("Close!"),
            on_interaction=lambda: None
        )
        ui.start()
        ui.show("Artista de Prueba — Canción de Prueba")
        result["shown"] = True
        time.sleep(3)
        ui.hide()
        ui.stop()
    
    thread = threading.Thread(target=show_button, daemon=True)
    thread.start()
    thread.join(timeout=5)
    
    if result["shown"]:
        print("✓ Prueba visual completada")
    else:
        print("✗ Error en prueba visual")


if __name__ == '__main__':
    # Ejecutar pruebas unitarias
    print("Ejecutando pruebas unitarias...")
    suite = unittest.TestLoader().loadTestsFromModule(sys.modules[__name__])
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    # Si las pruebas unitarias pasan, ejecutar prueba visual
    if result.wasSuccessful():
        print("\n✓ Todas las pruebas unitarias pasaron!")
        run_visual_test()
    else:
        print("\n✗ Algunas pruebas fallaron")
        sys.exit(1)
