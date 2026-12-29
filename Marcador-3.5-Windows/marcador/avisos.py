"""Representación de la cola de botín. Ningún acceso al capturador ni al OCR."""
from dataclasses import dataclass
from .estilo import AVISOS, POSICIONES
from .ornamentos import MARFIL, ORO, BRONCE
from .tablero import CON_MARCA


@dataclass(frozen=True)
class Resumen:
    total: int
    especiales: int
    filas: tuple


EJEMPLO = Resumen(3, 1, (('Espada de ritual superior', '2×4', True),
                         ('Brazales afilados', '2×2', False),
                         ('Cetro traqueteante', '2×3', False)))


def resumir(lecturas, cola, clases):
    """Los contadores abarcan todo el lote, incluso con más de cuatro filas."""
    filas = []
    for pos in range(max(0, len(lecturas)-4), len(lecturas)):
        codigo = lecturas[pos]
        w, h, k = codigo
        referencia = None
        if pos < len(cola) and cola[pos].lectura == codigo:
            referencia = cola[pos].referencia
        nombre = ' '.join(referencia.nombre.split()) if referencia and referencia.nombre else ''
        filas.append((nombre or clases.get(k, 'Sin confirmar'),
                      f'{w}×{h}' if w and h else '?', k in CON_MARCA))
    return Resumen(len(lecturas), sum(c[2] in CON_MARCA for c in lecturas), tuple(filas))


def medidas(resumen, tema, escala=1.):
    minimo = tema.aviso == AVISOS[1]
    unidad = escala*tema.escala/80
    extra = (len(str(resumen.total))+len(str(resumen.especiales))-2)*13
    w, h = ((106+extra, 34) if minimo else (316, 65+26*len(resumen.filas)))
    return round(w*unidad), round(h*unidad), unidad


def esquina(ancho, alto, w, h, posicion, escala=1.):
    i = POSICIONES.index(posicion)
    mx, my = round(9*escala), round(58*escala)
    x = ancho-mx-w if i%2 else mx
    y = alto-my-h if i >= 2 else my
    return max(0, min(ancho-w, x)), max(0, min(alto-h, y))


def _ajustar(canvas, elemento, texto, ancho):
    def cabe():
        b = canvas.bbox(elemento)
        return not b or b[2]-b[0] <= ancho
    if cabe():
        return
    i, j = 0, len(texto)
    while j-i > 1:
        m = (i+j)//2
        canvas.itemconfigure(elemento, text=texto[:m]+'…')
        if cabe():
            i = m
        else:
            j = m
    canvas.itemconfigure(elemento, text=texto[:i].rstrip()+'…')


def dibujar(canvas, arte, resumen, tema, ancho, alto, escala=1., centro=None, tag='aviso'):
    """El ejemplo y el juego comparten fuente, bordes y cálculo de los límites."""
    if not resumen.total or tema.aviso == AVISOS[0]:
        return
    minimo = tema.aviso == AVISOS[1]
    w, h, s = medidas(resumen, tema, escala)
    if centro is None:
        x, y = esquina(ancho, alto, w, h, tema.posicion, escala)
    else:
        x, y = round(centro[0]-w/2), round(centro[1]-h/2)
    caja = x, y, x+w, y+h
    if not arte.real:
        return caja
    arte.panel(canvas, caja, max(4, round((8 if minimo else 20)*s)), tag,
               max(2, round(2.6*s)), not minimo, 'aviso')

    def linea(py):
        canvas.create_line(x+round(15*s), y+round(py*s), x+w-round(15*s), y+round(py*s),
                           fill='#624b32', tags=tag)

    def texto(px, py, frase, tam, tinta=MARFIL, ancla='center', peso='normal'):
        return canvas.create_text(x+round(px*s), y+round(py*s), text=frase, fill=tinta,
                                  font=('Georgia', -max(8, round(tam*s)), peso),
                                  anchor=ancla, tags=tag)

    if minimo:
        l, r = len(str(resumen.total))-1, len(str(resumen.especiales))-1
        texto(22+6.5*l, 16, str(resumen.total), 19)
        texto(42+13*l, 16, '·', 20, '#c89762')
        arte.estrella(canvas, x+round((62+13*l)*s), y+round(17*s), 10*s, tag)
        texto(83+13*l+6.5*r, 16, str(resumen.especiales), 19, ORO)
    else:
        texto(158, 17, 'Botín detectado', 18, ORO, peso='bold')
        linea(32)
        for i, (nombre, medida, especial) in enumerate(resumen.filas):
            cy = 45+i*26
            if especial:
                arte.estrella(canvas, x+round(21*s), y+round(cy*s), 8*s, tag)
            f = texto(37, cy, nombre, 15, ancla='w')
            _ajustar(canvas, f, nombre, 215*s)
            texto(298, cy, medida, 14, ancla='e')
            linea(cy+13)
        n, ne = resumen.total, resumen.especiales
        pie = f"{n} {'objeto' if n == 1 else 'objetos'}  ·  {ne} {'especial' if ne == 1 else 'especiales'}"
        texto(158, 47+26*len(resumen.filas), pie, 13, ORO)
    return caja


def mensaje(canvas, arte, msg, cx, cy, ancho):
    """Ayuda de calibración y revisión, separada del contador opcional."""
    tag = 'aviso'
    label = canvas.create_text(cx, cy, text=msg, fill=MARFIL, font=('Segoe UI', -15, 'bold'),
                               justify='center', width=min(410, ancho-48), tags=tag)
    a, b, c, d = canvas.bbox(label)
    if arte.real:
        arte.panel(canvas, (a-17, b-9, c+17, d+9), 10, tag, 2, False, 'aviso')
        canvas.tag_raise(label)
    else:
        panel = canvas.create_rectangle(a-13, b-7, c+13, d+7, fill='#131416',
                                        outline=BRONCE, tags=tag)
        canvas.tag_lower(panel, label)
