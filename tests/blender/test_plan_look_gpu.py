# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que se dibuja de las fases y los avances sobre una superficie, con la GPU (spec 022, T62; M-7; HU-022-5; RF-022-30; UI-25, UI-30, UI-31).

En el H3 con el ratón, el MDT gris de un avance cargado en la vista **tapaba el color de los contornos y de las fases** (sin relieve a la vista desde arriba, todo del mismo gris). Con
``gpu.init()`` y un ``GPUOffScreen`` (como la prueba de las curvas maestras, ``gis/test_gis_views.py``; sin GPU, se omite) se dibuja con ``bl.draw.look.draw_strokes`` un trazo de una fase
sobre un fondo claro y sobre una superficie gris **más cercana a la cámara** (el MDT, por encima de la cota del GeoOrigin donde están los contornos) y se mide **en píxeles**:

- (a) **el trazo se ve aunque una superficie lo tape por delante** (sin prueba de profundidad: color del objeto en el centro del trazo);
- (b) **lleva un borde oscuro debajo** (``style.HALO_EXTRA_PX`` a cada lado): sobre el gris claro o el blanco, el color pastel se lee por su contorno y no se confunde con el fondo; sin borde, los
  píxeles de junto al trazo son los del fondo;
- (c) el borde **no** cambia el color del centro del trazo ni dibuja fuera de su ancho más el margen.

Se ejecuta el último de su proceso (``RUN_LAST``: iniciar la GPU deja Blender más lento para los módulos que vienen detrás) con ``tools/run_blender_tests.py``.
"""

import unittest
from typing import Any

import bpy
import numpy as np
from mathutils import Matrix

from tests.support import blender_ext, resources
from tests.support import views_fixtures as vf

RUN_LAST = True
SIZE, HALF, EYE = 64, 8.0, 100.0
ORANGE = (1.0, 0.5, 0.0, 1.0)


def _phase(name: str = "fase") -> Any:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-6.0, 0.0, 0.0), (6.0, 0.0, 0.0)], [(0, 1)], [])
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.geoblender.kind = "PHASE"
    obj.color = ORANGE
    return obj


class PlanStrokeOnASurfaceTest(unittest.TestCase):
    """Un trazo de fase dibujado en un *framebuffer* fuera de pantalla, de 64 × 64 px, visto desde arriba en ortográfica."""

    def setUp(self) -> None:
        blender_ext.release()
        blender_ext.load_file()
        blender_ext.enable()
        self.addCleanup(blender_ext.load_file)
        self.addCleanup(blender_ext.release)
        try:
            import gpu

            gpu.init()
        except SystemError as error:
            self.skipTest(resources.skip_reason(resources.BLENDER, f"ejecute las pruebas con GPU ({error})"))

    def image(self, *, surface_z: float | None, halo: bool = True) -> np.ndarray:
        """Los píxeles (alto × ancho × RGBA) de la fase dibujada con ``look.draw_strokes`` sobre blanco y, con ``surface_z``, con un cuadrado gris opaco a esa cota (la cámara está arriba, a
        ``EYE``: más alta es más cerca)."""
        import gpu
        from gpu_extras.batch import batch_for_shader

        look, style = vf.extension("bl.draw.look"), vf.extension("bl.draw.style")
        obj = _phase()
        self.addCleanup(bpy.data.objects.remove, obj)
        stroke = style.plan([obj], pixel_size=1.0)[0]
        if not halo:
            stroke = style.Stroke(stroke.obj, stroke.primitive, stroke.size_px, stroke.own_color, stroke.in_front, 0.0)
        view = Matrix.Translation((0.0, 0.0, -EYE))
        near, far = 1.0, 300.0
        projection = Matrix(((1 / HALF, 0, 0, 0), (0, 1 / HALF, 0, 0), (0, 0, -2 / (far - near), -(far + near) / (far - near)), (0, 0, 0, 1)))
        offscreen = gpu.types.GPUOffScreen(SIZE, SIZE)
        try:
            with offscreen.bind():
                framebuffer = gpu.state.active_framebuffer_get()
                framebuffer.clear(color=(1.0, 1.0, 1.0, 1.0), depth=1.0)
                if surface_z is not None:
                    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
                    corners = [(-7.0, -7.0, surface_z), (7.0, -7.0, surface_z), (7.0, 7.0, surface_z), (-7.0, 7.0, surface_z)]
                    batch = batch_for_shader(shader, "TRIS", {"pos": corners}, indices=((0, 1, 2), (0, 2, 3)))
                    with gpu.matrix.push_pop(), gpu.matrix.push_pop_projection():
                        gpu.matrix.load_matrix(view)
                        gpu.matrix.load_projection_matrix(projection)
                        gpu.state.depth_test_set("LESS_EQUAL")
                        gpu.state.depth_mask_set(True)
                        shader.uniform_float("color", (0.8, 0.8, 0.8, 1.0))
                        batch.draw(shader)
                        gpu.state.depth_mask_set(False)
                        gpu.state.depth_test_set("NONE")
                look.draw_strokes([(stroke, ORANGE)], view_matrix=view, projection_matrix=projection, perspective=False, view_distance=EYE, viewport_size=(SIZE, SIZE))
                pixels = framebuffer.read_color(0, 0, SIZE, SIZE, 4, 0, "FLOAT")
        finally:
            offscreen.free()
        return np.array(pixels.to_list(), dtype=np.float32).reshape(SIZE, SIZE, 4)

    def test_a_the_stroke_is_seen_even_if_a_surface_is_nearer_to_the_camera(self) -> None:
        """RF-022-30, UI-25 (M-7): un MDT gris a 50 m **por encima** de los contornos (los de las fases y los avances están a la cota del GeoOrigin) no los tapa: en el centro del trazo sale el
        color del objeto, también sobre la superficie; y lo mismo sin superficie."""
        for surface in (None, 50.0):
            image = self.image(surface_z=surface)
            centre = image[SIZE // 2, SIZE // 2]
            with self.subTest(surface=surface):
                np.testing.assert_allclose(centre[:3], ORANGE[:3], atol=0.08)

    def test_b_the_stroke_has_a_dark_edge_under_it_that_reads_on_a_light_surface(self) -> None:
        """RF-022-30, UI-25, UI-30 (M-7): junto al trazo hay un **borde oscuro** (casi negro mezclado con el fondo): el pastel naranja se lee por su contorno sobre el gris claro de un MDT visto desde
        arriba y sobre el blanco. Sin borde (el trazo de antes), los píxeles de junto al trazo eran el fondo."""
        style = vf.extension("bl.draw.style")
        row = SIZE // 2
        for surface in (None, 50.0):
            with self.subTest(surface=surface):
                without = self.image(surface_z=surface, halo=False)
                with_edge = self.image(surface_z=surface)
                background = without[row - 6, SIZE // 2, :3]
                near = with_edge[row - 3, SIZE // 2, :3]
                self.assertTrue((np.abs(without[row - 3, SIZE // 2, :3] - background) < 0.05).all(), "sin borde, junto al trazo está el fondo")
                self.assertLess(float(near.mean()), float(background.mean()) - 0.15, f"con borde, junto al trazo hay un píxel más oscuro que el fondo ({near} frente a {background})")
        self.assertGreater(style.HALO_EXTRA_PX, 0.0)

    def test_c_the_edge_does_not_change_the_centre_nor_spread_beyond_its_margin(self) -> None:
        """RF-022-30 (M-7): el borde no cambia el color del centro del trazo; fuera de su ancho más el margen (a 6 px del centro) el fondo queda intacto."""
        image = self.image(surface_z=None)
        row = SIZE // 2
        np.testing.assert_allclose(image[row, SIZE // 2, :3], ORANGE[:3], atol=0.08)
        np.testing.assert_allclose(image[row - 6, SIZE // 2, :3], (1.0, 1.0, 1.0), atol=0.02)
        np.testing.assert_allclose(image[row + 6, SIZE // 2, :3], (1.0, 1.0, 1.0), atol=0.02)


if __name__ == "__main__":
    unittest.main()
