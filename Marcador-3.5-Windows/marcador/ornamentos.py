"""Dibujo de la interfaz y de las marcas. Solo utiliza Tk y la biblioteca estándar.

imperial.png es el boceto original. Sirve de atlas de materiales para las
hojas, el metal, la estrella y la pizarra. Los textos y las dimensiones son
siempre dinámicos. No se lee el lienzo ni se usa una imagen del juego.
"""
import math
import struct
import zlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from .estilo import GROSORES, TAMANOS

RECURSOS = Path(__file__).with_name('arte')
TINTA = '#0c0d0f'
MARFIL = '#f6e8d2'
HUESO = '#c9baa4'
ORO = '#efc175'
BRONCE = '#80613c'
# Mantener el fondo del aviso dentro de la gama que label_body descarta
# desde la versión anterior, incluso si se superpone a un borde del filtro.
PIZARRA = ((16,20,26), (17,20,27), (18,21,27), (19,21,27), (20,22,28))
TONO = {'Tenue': .72, 'Antiguo': 1., 'Brillante': 1.22}
# Rectángulos del atlas en píxeles. Nunca son posiciones del inventario.
MOTIVOS = {'hoja': (11, 10, 89, 88), 'estrella': (81, 45, 149, 111),
           'ramo': (936, 348, 957, 385)}
TEXTURAS = {'fondo': (102, 1306, 426, 1363), 'boton': (83, 362, 140, 415),
            'activo': (377, 360, 445, 418), 'ambar': (86, 1200, 332, 1277)}


@dataclass(frozen=True)
class Medidas:
    x: int
    y: int
    ancho: int
    alto: int
    borde: int
    hoja: int
    radio: int
    cx: int
    cy: int


def medir(caja, lado, estilo):
    """Cada casilla usa los mismos límites redondeados que su vecina, final exclusivo."""
    x, y, r, b = map(round, caja)
    w, h = r-x, b-y
    unidad = min(lado, w, h)
    corto = min(w, h) < 1.5*unidad
    borde = max(2, min(min(w, h)//6, 3 + int(unidad >= 68) +
                       int(unidad >= 122) + GROSORES.index(estilo.grosor)))
    hoja = min(round(unidad*(.21 if corto else .31)), (min(w, h)-2*borde)//2)
    radio = max(3, round(unidad*(.125, .155, .195)[TAMANOS.index(estilo.tamano)]*
                         (.85 if corto else 1.)))
    radio = min(radio, (min(w, h)-2*borde-2)//2)
    margen = max(borde+1, round(unidad * (.092 if corto else .11)))
    distancia = min(radio+margen, min(w, h)-radio-2)
    dx = max(distancia, round(1.7*radio)+borde+1) if estilo.adornos else distancia
    return Medidas(x, y, w, h, borde, max(2, hoja), radio,
                   r-dx, y+distancia)


def puntas(cx, cy, radio):
    puntos = []
    for n in range(10):
        d = radio*(1 if n%2 == 0 else .417)
        a = n*math.pi/5 - math.pi/2
        puntos.extend((cx+math.cos(a)*d, cy+math.sin(a)*d))
    return puntos


def _png(w, h, rgba):
    """Lienzo RGBA para Tk 8.6. Alfa binario para la transparencia de Windows."""
    def parte(nombre, datos):
        return (struct.pack('>I', len(datos))+nombre+datos+
                struct.pack('>I', zlib.crc32(nombre+datos)))
    filas = b''.join(b'\0'+rgba[i:i+4*w] for i in range(0, 4*w*h, 4*w))
    return (b'\x89PNG\r\n\x1a\n'+parte(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))+
            parte(b'IDAT', zlib.compress(filas, 1))+parte(b'IEND', b''))


def _metal(color, tono):
    return bytes(min(255, round(v*TONO[tono])) for v in color) + b'\xff'


def _trazo(w, h, grosor, tono, pieza=False):
    """Bisel continuo hacia dentro. La única superficie opaca es el borde."""
    base = [(31, 19, 10), (209, 157, 85), (78, 49, 24), (159, 111, 58),
            (102, 64, 30), (211, 157, 85), (69, 43, 21)]
    lienzo = bytearray(w*h*4)
    # Una sombra continua separa dos piezas incluso si queda visible un
    # fotograma de la capa. No depende del vecino ni de la posición.
    hendido = pieza and grosor >= 3
    for k in range(grosor):
        if hendido and k < 2:
            r, g, b = (20, 13, 7) if k == 0 else (24, 16, 10)
            tintas = [bytes((r+i, g+i, b+i, 255)) for i in range(-5, 5)]
        else:
            r, g, b = base[min(k-int(hendido), len(base)-1)]
            tintas = [_metal((r+i, g+i, b+i), tono) for i in range(-10, 20, 2)]
        tramo = max(w, h)
        franja = b''.join(tintas[((i*31 ^ i//3)*37+k*17) % len(tintas)] for i in range(tramo))
        for y in (k, h-1-k):
            a = 4*(y*w+k)
            lienzo[a:a+4*(w-2*k)] = franja[:4*(w-2*k)]
        for y in range(k+1, h-1-k):
            p = franja[4*y:4*y+4]
            a, z = 4*(y*w+k), 4*((y+1)*w-1-k)
            lienzo[a:a+4] = lienzo[z:z+4] = p
    return lienzo


def _rombos(rgba, w, h, d, tono, horizontales, laterales, margen=0):
    penumbra, luz, reflejo = (_metal(rgb, tono) for rgb in
                               ((29, 17, 7), (232, 179, 100), (159, 100, 38)))
    for horizontal in (True, False):
        largo, alto = (w, h) if horizontal else (h, w)
        if largo < d*8 or not (horizontales if horizontal else laterales):
            continue
        for i in range(-d, d+1):
            t = round(.68*(d-abs(i)))
            for j in range(-t, t+1):
                u, v = largo//2+i, margen+round(.68*d)+j
                color = (luz if abs(j) == t else reflejo if (i, j) == (0, 0) else penumbra)
                for k in (v, alto-1-v):
                    a = 4*(k*w+u if horizontal else u*w+k)
                    rgba[a:a+4] = color


class Arte:
    """Una caché por intérprete Tk. Dos piezas del mismo tamaño comparten dibujo."""
    def __init__(self, tk, root):
        from _tkinter import TkappType
        self.tk = tk
        self.root = root
        self.real = isinstance(root.tk, TkappType)
        self.motivo = lru_cache(120)(self._motivo)
        self.marco = lru_cache(56)(self._marco)
        self.insignia = lru_cache(48)(self._insignia)
        self.textura = lru_cache(48)(self._textura)
        self.espada = lru_cache(3)(self._espada)
        if self.real:
            self.atlas = tk.PhotoImage(master=root, file=str(RECURSOS/'imperial.png'))
            self.original = tk.PhotoImage(master=root, file=str(RECURSOS/'espada.png'))
            grano = b''.join(bytes(PIZARRA[((i*137) ^ (i//17) ^ (i*i>>5)) % len(PIZARRA)])
                              for i in range(64*64))
            self.pizarra = tk.PhotoImage(master=root, data=b'P6\n64 64\n255\n'+grano, format='ppm')
            self.patrones = {}
            for nombre, (x, y, r, b) in MOTIVOS.items():
                bloque = root.tk.call(str(self.atlas), 'data', '-format', 'ppm', '-from', x, y, r, b)
                self.patrones[nombre] = (r-x, b-y, bloque[-3*(r-x)*(b-y):])

    def _foto(self, w, h, rgba):
        return self.tk.PhotoImage(master=self.root, data=_png(w, h, rgba), format='png')

    def _textura(self, nombre, w, h):
        fondo = self.tk.PhotoImage(master=self.root, width=w, height=h)
        if nombre == 'aviso':
            self.root.tk.call(str(fondo), 'copy', str(self.pizarra), '-to', 0, 0, w, h)
            return fondo
        x, y, r, b = TEXTURAS[nombre]
        if nombre == 'ambar':
            # Continuidad de la luz en el centro del botón principal.
            medio = (w+1)//2
            factor = 1 if medio <= r-x else 2
            for i, sentido in ((0, 1), (medio, -1)):
                self.root.tk.call(str(fondo), 'copy', str(self.atlas),
                                  '-from', x, y, x+min(r-x, (medio+factor-1)//factor), b,
                                  '-to', i, 0, min(w, i+medio), h,
                                  '-zoom', factor, 1, '-subsample', sentido, 1)
        else:
            self.root.tk.call(str(fondo), 'copy', str(self.atlas), '-from', x, y, r, b,
                              '-to', 0, 0, w, h)
        return fondo

    def _espada(self, ancho):
        paso = max(1, round(self.original.width()/ancho))
        foto = self.original.subsample(paso, paso)
        w, h = foto.width(), foto.height()
        # La rejilla es parte del componente de muestra. Solo dibujar tramos de
        # fondo, sin tapar la hoja ni la empuñadura en ninguna escala de Windows.
        segmentos = []
        for horizontal, nivel in ((True, h//4), (True, h//2), (True, 3*h//4), (False, w//2)):
            inicio = None
            limite = w if horizontal else h
            for i in range(limite+1):
                x, y = (i, nivel) if horizontal else (nivel, i)
                fondo = i < limite and max(foto.get(x, y)[:2]) <= 12
                if inicio is None and fondo:
                    inicio = i
                elif inicio is not None and not fondo:
                    if i-inicio >= 3:
                        segmentos.append((inicio, y, i, y) if horizontal else (x, inicio, x, i))
                    inicio = None
        return foto, segmentos

    def _motivo(self, nombre, w, h, tono):
        """Proyectar los pequeños relieves del atlas al tamaño de la casilla."""
        aw, ah, rgb = self.patrones[nombre]
        puntos = []
        # Muestrear un área en lugar de un solo punto para conservar los filetes finos.
        for j in range(h):
            for i in range(w):
                muestras = []
                for y in range(j*ah//h, max(j*ah//h+1, (j+1)*ah//h)):
                    for x in range(i*aw//w, max(i*aw//w+1, (i+1)*aw//w)):
                        if nombre == 'hoja' and x+y > 91:
                            continue
                        p = 3*(y*aw+x)
                        if rgb[p] > 28 and rgb[p] > rgb[p+2]+9:
                            muestras.append(rgb[p:p+3])
                if not muestras:
                    continue
                pico = max(muestras)
                f = {'estrella': .36, 'hoja': .43, 'ramo': .52}[nombre]
                color = tuple(int(pico[c]*f + sum(m[c] for m in muestras)*(1-f)/len(muestras))
                              for c in range(3))
                puntos.append((i, j, _metal(color, tono)))
        return puntos

    def _marco(self, w, h, borde, hoja, tono, rombos, laterales, pieza=False):
        rgba = _trazo(w, h, borde, tono, pieza)
        if hoja:
            for i, j, pixel in self.motivo('hoja', hoja, hoja, tono):
                for x in (borde-1+i, w-borde-i):
                    for y in (borde-1+j, h-borde-j):
                        a = 4*(y*w+x)
                        rgba[a:a+4] = pixel
            if rombos or laterales:
                _rombos(rgba, w, h, max(3, min(9, round(hoja*.24))), tono, rombos, laterales,
                        2 if pieza and borde >= 3 else 0)
        return self._foto(w, h, rgba)

    def _insignia(self, r, tono='Antiguo', ramas=False):
        ancho = r*2+1
        centro = round(r*1.7) if ramas else r
        w, h = 2*centro+1, ancho+round(r*.42) if ramas else ancho
        rgba = bytearray(w*h*4)
        if ramas:
            largo = round(.72*r)
            for x, y, pixel in self.motivo('ramo', largo, round(1.21*r), tono):
                for i in (x, w-1-x):
                    pos = 4*((y+round(1.14*r))*w+i)
                    rgba[pos:pos+4] = pixel
        for x, y, pixel in self.motivo('estrella', ancho, ancho, tono):
            pos = 4*(y*w+centro-r+x)
            rgba[pos:pos+4] = pixel
        return self._foto(w, h, rgba)

    def colocar(self, canvas, x, y, foto, tags, ancla='nw'):
        # Conservar también los recursos visibles al desalojar otros de la caché.
        grupo = tags if isinstance(tags, str) else tags[0]
        canvas.__dict__.setdefault('_fotos', {}).setdefault(grupo, []).append(foto)
        return canvas.create_image(round(x), round(y), image=foto, anchor=ancla, tags=tags)

    def panel(self, canvas, caja, hoja, tags, grueso=3, diamantes=True, material='fondo'):
        x, y, r, b = map(round, caja)
        w, h = r-x, b-y
        grueso = min(5, grueso, min(w,h)//4)
        self.colocar(canvas, x, y, self.textura(material, w, h), tags)
        self.colocar(canvas, x, y, self.marco(w, h, grueso, min(hoja, min(w,h)//3),
                                            'Antiguo', diamantes, False), tags)

    def estrella(self, canvas, x, y, radio, tags, tono='Antiguo', ramas=False):
        radio = max(3, round(radio))
        foto = self.insignia(radio, tono, ramas)
        return self.colocar(canvas, x-foto.width()//2, y-radio, foto, tags)

    def pieza(self, canvas, caja, lado, estilo, tag='marca', oro='#c28d45'):
        """Un marco independiente y una sola estrella. No examina celdas adyacentes."""
        m = medir(caja, lado, estilo)
        if estilo.con_marco and self.real:
            sello = self.marco(m.ancho, m.alto, m.borde, m.hoja if estilo.adornos else 0,
                               estilo.tono, m.ancho > 1.5*lado, m.alto > 1.5*lado, pieza=True)
            self.colocar(canvas, m.x, m.y, sello, (tag, 'marco'))
        if estilo.con_estrella:
            ramas = (estilo.adornos and m.radio >= 6 and
                     m.cx+round(1.7*m.radio) < m.x+m.ancho and
                     m.cy+round(1.42*m.radio) < m.y+m.alto)
            # La base da una silueta nítida y continua también en casillas pequeñas.
            base = {'Antiguo': oro, 'Tenue': '#ae7e43', 'Brillante': '#ffdf91'}
            canvas.create_polygon(puntas(m.cx, m.cy, m.radio), fill=base[estilo.tono],
                                  outline='#211409', width=1, tags=(tag, 'estrella'))
            if self.real:
                self.estrella(canvas, m.cx, m.cy, m.radio, (tag, 'relieve'), estilo.tono, ramas)
        return m


def limpiar(canvas, tag='all'):
    canvas.delete(tag)
    fotos = canvas.__dict__.get('_fotos', {})
    if tag == 'all':
        fotos.clear()
    else:
        fotos.pop(tag, None)


def arte_de(canvas):
    return canvas.__dict__.get('arte')
