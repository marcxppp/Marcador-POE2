"""Ventana principal. Los comandos de juego permanecen en Marc-Orden.pyw."""
from dataclasses import replace
from tkinter import messagebox
from . import avisos, estilo
from .controles import Pagina
from .ornamentos import MARFIL, HUESO, ORO, BRONCE

MODOS = ('Inmersivo', 'Normal', 'Desarrollador')
PESTANAS = ('General', 'Apariencia', 'Atajos')
VERDE = '#afe285'
PENDIENTE = '#e6a56d'


class Ventana(Pagina):
    def __init__(self, tk, root, arte, sw, sh, archivo, tecla, raton, dev, estado, **acciones):
        super().__init__(tk, root, arte, sw, sh)
        self.acciones = acciones
        self.archivo = archivo
        self.tema = self.borrador = estilo.cargar(archivo)
        self.tecla, self.raton, self.dev, self.estado = tecla, raton, dev, estado
        self.pagina = 'General'
        self.info = ''
        self.juego = False
        if arte.real:
            self.estado.trace_add('write', self.actualizar)
            self.dev.trace_add('write', self.actualizar)
            self.canvas.bind('<FocusIn>', self.detectar)

    @property
    def modo(self):
        return MODOS[2] if self.dev.get() else MODOS[0] if self.tema.inmersivo else MODOS[1]

    @property
    def inmersivo(self):
        return self.tema.inmersivo and not self.dev.get()

    def detectar(self, e=None):
        ahora = self.acciones['juego']()
        if self.juego != ahora:
            self.juego = ahora
            self.actualizar()

    def visible(self, e):
        self.juego = self.acciones['juego']()
        super().visible(e)

    def cambiar_modo(self, valor):
        self.dev.set(valor == MODOS[2])
        nuevo = valor == MODOS[0]
        if self.tema.inmersivo != nuevo:
            self.tema = replace(self.tema, inmersivo=nuevo)
            self.borrador = replace(self.borrador, inmersivo=nuevo)
            if not estilo.guardar(self.archivo, self.tema):
                self.estado.set('El modo visual solo se conservará durante esta sesión.')
        self.acciones['alternar']()
        self.actualizar()

    def ir(self, pagina):
        if self.pagina in ('Apariencia', 'Avisos') and pagina not in ('Apariencia', 'Avisos'):
            if not self.confirmar():
                return
        self.pagina = pagina
        self.menu = self.foco = None
        self.info = ''
        self.dibujar()

    def atras(self):
        if self.pagina == 'Avisos':
            self.ir('Apariencia')
        elif self.pagina != 'General':
            self.ir('General')
        else:
            self.foco = None
            self.resaltar(None)

    def confirmar(self):
        if self.tema == self.borrador:
            return True
        resultado = messagebox.askyesnocancel('Cambios de apariencia',
                    '¿Aplicar los cambios de aspecto antes de salir?', parent=self.root)
        if resultado is None:
            return False
        if resultado:
            return self.aplicar()
        self.borrador = self.tema
        return True

    def cerrar(self):
        if self.confirmar():
            self.acciones['cerrar']()

    def aplicar(self):
        if not estilo.guardar(self.archivo, self.borrador):
            self.info = 'No se pudo guardar la apariencia. Comprueba los permisos de la carpeta.'
            self.actualizar()
            return False
        self.tema = self.borrador
        self.info = 'Cambios guardados.'
        self.acciones['repintar']()
        self.actualizar()
        return True

    def restaurar(self):
        self.borrador = self.borrador.restaurar()
        self.info = 'Diseño de fábrica y avisos apagados. Pulsa Aplicar para guardarlo.'
        self.actualizar()

    def plantilla(self):
        b = self.borrador
        self.borrador = replace(b, personal=not b.personal) if b.copia else b.editar()
        self.info = ''
        self.actualizar()

    def editar_marco(self, campo, valor):
        b = self.borrador
        if b.copia and not b.personal:
            b = replace(b, personal=True)
        self.borrador = b.editar(**{campo: valor})
        self.info = ''
        self.actualizar()

    def editar_aviso(self, **valores):
        self.borrador = replace(self.borrador, **valores)
        self.info = ''
        self.actualizar()

    def cabecera(self):
        self.arte.estrella(self.canvas, *self.xy(67, 45), self.p(21), 'cabecera')
        titulo = self.texto(99, 44, 'Marcador', 34, serif=True, negrita=True)
        self.texto(self.canvas.bbox(titulo)[2]/self.s+9, 48, '3.5', 24, serif=True, negrita=True)
        estado = 'Juego detectado' if self.juego else 'Juego sin detectar'
        n = self.texto(616, 46, estado, 17, MARFIL if self.juego else HUESO, 'e')
        x = self.canvas.bbox(n)[0]/self.s-16
        for r, color in ((8, '#25351b' if self.juego else '#372818'),
                         (5, VERDE if self.juego else PENDIENTE)):
            self.canvas.create_oval(*self.xy(x-r, 46-r, x+r, 46+r), fill=color,
                                    outline='#dbeaa5' if r == 5 and self.juego else '')
        self.linea(26, 78, self.W-26, 78, '#624d36')
        self.linea(23, 124, self.W-23, 124)
        activa = {'Avisos': 'Apariencia', 'Calibrar': 'General'}.get(self.pagina, self.pagina)
        for t, (a, b) in zip(PESTANAS, ((37, 152), (168, 317), (335, 432))):
            elegido = t == activa
            self.texto((a+b)/2, 100, t, 19, ORO if elegido else MARFIL, 'center',
                       serif=elegido, negrita=elegido)
            if elegido:
                self.linea(a, 123, b, 123, ORO, 3)
            self.registrar(t, (a, 82, b, 124), lambda v=t: self.ir(v))

    def muestra(self, cx, cy, ancho, marco):
        foto, segmentos = self.arte.espada(self.p(ancho))
        w, h = foto.width(), foto.height()
        x, y = self.p(cx)-w//2, self.p(cy)-h//2
        c = self.canvas
        self.arte.colocar(c, x, y, foto, 'muestra')
        for a, t, r, b in segmentos:
            c.create_line(x+a, y+t, x+r, y+b, fill='#372a24')
        self.arte.pieza(c, (x, y, x+w, y+h), w/2, marco, 'muestra')

    def general(self):
        funcionando = self.acciones['activo']()
        calibrado = self.acciones['calibrado']()
        def modo_raton(t):
            self.raton.set(t == 'Ratón')
            self.actualizar()
        def tecla(valor):
            self.tecla.set(valor)
            self.actualizar()

        self.linea(398, 146, 398, 551, '#665137')
        self.seccion(35, 164, 'Lectura del suelo', 377)
        self.opciones(36, 197, 341, 44, ('Teclado', 'Ratón'),
                      'Ratón' if self.raton.get() else 'Teclado', modo_raton, 18,
                      not funcionando, 10)
        if self.raton.get():
            self.texto(38, 262, 'Clic izquierdo  ·  Experimental', 16, ORO)
            self.texto(38, 284, 'Su uso con ratón no está confirmado por GGG.', 14, HUESO)
        else:
            self.texto(38, 262, 'Ctrl + F7 sobre el nombre del objeto.', 16, HUESO)
            self.texto(38, 284, 'Una lectura por pulsación manual de tecla.', 14, HUESO)
        self.seccion(35, 325, 'Tecla de inventario', 377)
        c = self.canvas
        for x, r, nombre, valor in ((44, 106, 'I', 'I'), (126, 212, 'F3', 'F3'),
                                    (222, 377, 'Solo Ctrl + F8', 'Manual')):
            elegido = valor == self.tecla.get()
            for radio, color, fondo in ((9, ORO if elegido else HUESO, '#100f0e'),
                                        (5, '#ffdb91', '#daa14b')):
                if radio == 9 or elegido:
                    c.create_oval(*self.xy(x+10-radio, 375-radio, x+10+radio, 375+radio),
                                  outline=color, fill=fondo, width=max(1, self.p(1.5)))
            self.texto(x+30, 375, nombre, 17, HUESO if funcionando and not elegido else MARFIL)
            if not funcionando:
                self.registrar(valor, (x-4, 357, r, 394), lambda v=valor: tecla(v))
        self.seccion(35, 429, 'Visualización', 377)
        self.opciones(35, 463, 343, 42, MODOS, self.modo, self.cambiar_modo, 14)
        detalle = {'Inmersivo': 'Solo marcas y ayuda de calibración.',
                   'Normal': 'Aviso de botín  ·  '+self.tema.aviso.lower(),
                   'Desarrollador': 'Visor en el juego  ·  Ctrl + F1 y Ctrl + F2'}
        self.texto(37, 532, detalle[self.modo], 15, HUESO)
        self.texto(521, 163, 'Vista previa', 22, MARFIL, 'center', True, True)
        self.muestra(521, 349, 155, self.tema.marco)
        self.texto(521, 538, 'Mi copia' if self.tema.personal else estilo.NOMBRE,
                   16, HUESO, 'center')
        self.boton('mapa', (36, 570, 323, 610), 'Ver mapa', self.acciones['mapa'], tam=18)
        self.boton('suelo', (337, 570, 624, 610), 'Ver suelo', self.acciones['suelo'], tam=18)
        self.linea(28, 630, 632, 630)
        c.create_rectangle(*self.xy(38, 649, 57, 668), outline=ORO)
        if calibrado:
            self.linea(41, 658, 47, 664, ORO, 3)
            self.linea(47, 664, 55, 652, ORO, 3)
        self.texto(70, 658, 'Calibración guardada' if calibrado else 'Calibración pendiente', 17)
        self.texto(622, 658, 'Recalibrar' if calibrado else 'Cómo calibrar', 16, ORO, 'e')
        self.linea(544 if calibrado else 515, 671, 622, 671, ORO)
        self.registrar('calibrar', (495, 640, 625, 675), lambda: self.ir('Calibrar'))
        estado = self.estado.get().splitlines()
        if not funcionando and not calibrado and estado == ['Activa la herramienta y vuelve a tu personaje.']:
            estado = ['En el juego, señala las esquinas de las 12 × 5 casillas con Ctrl + F5 y Ctrl + F6.']
        for i, t in enumerate(estado[:2]):
            self.texto(38, 692+18*i, t, 14, HUESO, ancho=586)
        titulo = 'Volver al juego' if funcionando else 'Activar' if calibrado else 'Activar y calibrar'
        self.boton('activar', (36, 728, 448, 785), titulo,
                   self.root.iconify if funcionando else self.acciones['inicio'], principal=True, tam=26)
        self.boton('cerrar', (463, 729, 624, 784), 'Cerrar', self.cerrar, tam=19)
        self.texto(330, 807, 'Aplicación independiente, sin afiliación ni respaldo de Grinding Gear Games.',
                   12, HUESO, 'center', ancho=545)

    def apariencia(self):
        b = self.borrador
        self.seccion(35, 155, 'Plantilla', 625)
        self.placa(35, 180, 458, 227, 'activo')
        c = self.canvas
        if not b.personal:
            c.create_arc(*self.xy(60, 192, 72, 209), start=0, extent=180, style='arc',
                         width=max(1, self.p(2)), outline=ORO)
            c.create_rectangle(*self.xy(57, 200, 75, 215), outline='#ffde9a', fill='#be893c')
            self.linea(66, 204, 66, 211, '#38220d', 3)
        else:
            self.arte.estrella(c, *self.xy(66, 204), self.p(11), 'plantilla')
        self.texto(91, 203, 'Mi copia' if b.personal else estilo.NOMBRE, 20, serif=True)
        self.texto(437, 203, 'Personal' if b.personal else 'De fábrica', 15, ORO, 'e')
        self.boton('plantilla', (470, 181, 625, 226),
                   'Usar original' if b.personal else 'Usar mi copia' if b.copia else 'Crear copia',
                   self.plantilla)
        self.seccion(35, 262, 'Marcos y estrellas', 396)
        self.linea(421, 256, 421, 519)
        marco = b.marco
        for i, (campo, titulo, opciones) in enumerate((
                ('tamano', 'Tamaño de estrella', estilo.TAMANOS),
                ('grosor', 'Grosor del marco', estilo.GROSORES),
                ('tono', 'Intensidad del oro', estilo.TONOS),
                ('adornos', 'Adornos', (True, False)),
                ('mostrar', 'Mostrar', estilo.MARCAS))):
            y = 309+i*47
            self.texto(38, y, titulo, 17)
            formato = (lambda v: 'Completos' if v else 'Sin adornos') if campo == 'adornos' else str
            self.selector(campo, (204, y-18, 398, y+18), opciones, getattr(marco, campo),
                          lambda valor, k=campo: self.editar_marco(k, valor), formato)
        self.muestra(523, 387, 126, marco)
        self.linea(27, 540, 633, 540)
        self.seccion(35, 571, 'Avisos de botín', 356)
        self.boton('ajustar', (374, 553, 623, 589), 'Posición y duración  ›',
                   lambda: self.ir('Avisos'), tam=16)
        self.opciones(35, 605, 334, 36, estilo.AVISOS, b.aviso,
                      lambda t: self.editar_aviso(aviso=t), tam=14)
        self.deslizador(40, 363, 692)
        self.linea(387, 606, 387, 716)
        if b.aviso == estilo.AVISOS[0]:
            self.texto(512, 650, 'Aviso desactivado', 16, HUESO, 'center', True)
            self.texto(512, 675, 'La lectura sigue activa.', 14, HUESO, 'center')
        else:
            if b.aviso == 'Completo':
                una = avisos.Resumen(1, 1, (('Brazales afilados', '2×2', True),))
                # Escala reducida en el resumen. La página ampliada muestra el intervalo completo.
                proporcion = .56 + (b.escala-60)*.00225
                avisos.dibujar(c, self.arte, una, b, self.w, self.h, self.s*proporcion*80/b.escala,
                               self.xy(513, 662), 'ejemplo')
            else:
                self.ejemplo(513, 662, 1.)
        self.pie('Restaurar diseño', self.restaurar)

    def deslizador(self, x, r, y):
        escala = self.borrador.escala
        self.rango = x, r
        medio = x+(r-x)*(escala-60)/80
        self.texto(x, y-27, 'Tamaño del aviso', 16)
        self.texto(r, y-27, str(escala)+' %', 20, ORO, 'e', True, True)
        self.linea(x, y, r, y, '#543d23', 6)
        self.linea(x, y-2, r, y-2, '#c5ad84')
        self.linea(x, y, medio, y, '#db9237', 5)
        self.linea(x, y-1, medio, y-1, '#ffe697', 2)
        for t, color, borde in ((10, '#633a12', ORO), (6, '#ffd17c', '#ffe6ad')):
            self.canvas.create_polygon(*self.xy(medio-t, y, medio, y-t, medio+t, y, medio, y+t),
                                       fill=color, outline=borde)
        self.texto(x, y+20, '60 %', 13, HUESO)
        self.texto(r, y+20, '140 %', 13, HUESO, 'e')
        def paso(delta):
            self.editar_aviso(escala=min(140, max(60, self.borrador.escala+5*delta)))
        self.registrar('escala', (x-10, y-15, r+10, y+14), lambda: None, paso)

    def arrastrar(self, pos):
        x, r = self.rango
        escala = 60+5*round(16*(pos-x)/(r-x))
        escala = max(60, min(140, escala))
        if self.borrador.escala != escala:
            self.editar_aviso(escala=escala)

    def ejemplo(self, cx, cy, zoom):
        avisos.dibujar(self.canvas, self.arte, avisos.EJEMPLO, self.borrador,
                       self.w, self.h, self.s*zoom, self.xy(cx, cy), 'ejemplo')

    def ajustes_aviso(self):
        b = self.borrador
        self.seccion(35, 162, 'Avisos de botín', 625)
        self.opciones(35, 194, 590, 44, estilo.AVISOS, b.aviso,
                      lambda t: self.editar_aviso(aviso=t), tam=17)
        if b.aviso == estilo.AVISOS[0]:
            explicacion = 'El contador está oculto. Las lecturas y el mapa del suelo siguen funcionando.'
        elif b.aviso == estilo.AVISOS[1]:
            explicacion = 'Izquierda, lecturas del lote. Derecha, lecturas con calidad o engarces.'
        else:
            explicacion = 'Últimas cuatro lecturas. El total incluye todo el lote, aunque no quepa en pantalla.'
        self.texto(330, 263, explicacion, 14, HUESO, 'center', ancho=590)
        self.texto(38, 302, 'Posición', 16, MARFIL, negrita=True)
        self.texto(423, 302, 'Duración', 16, MARFIL, negrita=True)
        self.selector('posicion', (36, 321, 399, 361), estilo.POSICIONES, b.posicion,
                      lambda p: self.editar_aviso(posicion=p))
        self.selector('duracion', (420, 321, 624, 361), estilo.DURACIONES, b.duracion,
                      lambda n: self.editar_aviso(duracion=n),
                      lambda ms: f'{ms/1000:g} s'.replace('.', ','))
        self.linea(36, 382, 624, 382)
        if b.aviso == estilo.AVISOS[0]:
            self.texto(330, 496, 'Sin aviso en pantalla', 22, HUESO, 'center', True)
            self.texto(330, 532, 'Elige Minimalista o Completo para probarlo.', 16, HUESO, 'center')
        else:
            self.ejemplo(330, 518, 1)
        self.deslizador(49, 611, 693)
        self.pie('Volver a Apariencia', self.atras)

    def pie(self, nombre, accion):
        info = self.info
        if not info:
            if self.inmersivo and self.borrador.aviso != estilo.AVISOS[0]:
                info = 'El modo Inmersivo oculta los avisos mientras juegas.'
            elif self.tema != self.borrador:
                info = 'Vista previa. Pulsa Aplicar para guardar los cambios.'
            elif self.pagina == 'Apariencia':
                info = 'Los ajustes del marco se guardan en la copia personal.'
            else:
                info = 'Los cambios de aspecto no afectan a la detección.'
        self.texto(330, 740, info, 14, ORO if self.info else HUESO, 'center', ancho=595)
        self.boton('volver', (36, 763, 320, 805), nombre, accion)
        self.boton('aplicar', (338, 760, 624, 807), 'Aplicar', self.aplicar, principal=True, tam=22)

    def atajos(self):
        self.seccion(35, 162, 'Atajos en el juego', 625)
        items = (('Ctrl + F1', 'Alterna entre el mapa del suelo y el inventario virtual.'),
                 ('Ctrl + F2', 'Muestra u oculta el visor de desarrollador.'),
                 ('Ctrl + F5', 'Fija la esquina superior izquierda de la mochila.'),
                 ('Ctrl + F6', 'Fija la esquina inferior derecha y guarda el ajuste.'),
                 ('Ctrl + F7', 'Lee un nombre. En modo Ratón solo hace una prueba.'),
                 ('Ctrl + F8', 'Revisa la mochila o la pieza que señalas.'),
                 ('Ctrl + Mayús + F8', 'Marca la pieza seleccionada en verde.'),
                 ('Ctrl + F9', 'Muestra u oculta las marcas de la mochila.'),
                 ('Ctrl + F10', 'Quita la marca de la pieza que señalas.'),
                 ('Ctrl + F11', 'Reajusta la cuadrícula y reinicia el mapa y las marcas.'),
                 ('Esc o Espacio', 'Comprueba el cierre de la mochila.'))
        for i, (tecla, uso) in enumerate(items):
            y = 208+41*i
            self.texto(39, y, tecla, 15, ORO, negrita=True)
            self.texto(202, y, uso, 15, MARFIL, ancho=426)
            self.linea(36, y+21, 624, y+21, '#433424')
        self.texto(38, 668, 'Con Teclado, revisa la mochila con Ctrl + F8 después de mover una pieza.',
                   15, HUESO, ancho=587)
        self.texto(38, 693, 'Comprueba la ficha del objeto antes de reciclarlo.', 15, HUESO)
        self.texto(38, 723, self.estado.get().split('\n')[0], 14, ORO, ancho=587)
        self.boton('reiniciar', (36, 751, 294, 799), 'Reiniciar mapa', self.acciones['reiniciar'])
        self.boton('instrucciones', (317, 751, 624, 799), 'Cómo calibrar', lambda: self.ir('Calibrar'))

    def calibracion(self):
        self.seccion(36, 164, 'Calibrar la mochila', 624)
        self.texto(38, 209, 'Abre el inventario de tu personaje en el monitor principal.', 17)
        self.texto(38, 239, 'Usa el modo ventana sin bordes y deja visibles las 60 casillas.', 16, HUESO)
        self.texto(90, 294, 'Ctrl + F5   ·   Superior izquierda', 17, ORO, negrita=True)
        for i in range(13):
            self.linea(90+i*40, 326, 90+i*40, 526, '#675638')
        for j in range(6):
            self.linea(90, 326+j*40, 570, 326+j*40, '#675638')
        for x, y, d in ((90, 326, 1), (570, 526, -1)):
            self.linea(x, y, x+24*d, y, ORO, 3)
            self.linea(x, y, x, y+24*d, ORO, 3)
        self.texto(570, 558, 'Inferior derecha   ·   Ctrl + F6', 17, ORO, 'e', negrita=True)
        self.texto(38, 611, 'Señala solo la cuadrícula. Deja fuera el marco y la barra de oro.', 16)
        self.texto(38, 646, 'Pulsa Ctrl + F8 con el cursor fuera para revisar la mochila.', 16)
        self.texto(38, 689, 'Si el ajuste guardado encaja, puedes seguir usándolo.', 15, HUESO)
        self.boton('volver', (36, 739, 259, 791), 'Volver', self.atras)
        iniciada = self.acciones['activo']()
        self.boton('activar', (278, 736, 624, 794),
                   'Volver al juego' if iniciada else 'Activar y calibrar',
                   self.root.iconify if iniciada else self.acciones['inicio'], principal=True, tam=22)

    def dibujar(self):
        self.lienzo()
        self.cabecera()
        {'General': self.general, 'Apariencia': self.apariencia, 'Avisos': self.ajustes_aviso,
         'Atajos': self.atajos, 'Calibrar': self.calibracion}[self.pagina]()
        self.terminar()
