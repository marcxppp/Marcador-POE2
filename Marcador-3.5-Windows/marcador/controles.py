"""Controles Tk de Marcador. Coordenadas de diseño en píxeles lógicos."""
from dataclasses import dataclass
from .ornamentos import TINTA, MARFIL, ORO, BRONCE, HUESO, limpiar
from .avisos import _ajustar


@dataclass
class Control:
    caja: tuple
    accion: object
    cambiar: object = None

    def dentro(self, x, y):
        a, b, c, d = self.caja
        return a <= x <= c and b <= y <= d


class Pagina:
    W, H = 660, 840

    def __init__(self, tk, root, arte, sw, sh):
        self.tk, self.root, self.arte = tk, root, arte
        self.s = min(1.18, (sw-32)/self.W, (sh-98)/self.H)
        self.w, self.h = self.p(self.W), self.p(self.H)
        self.canvas = tk.Canvas(root, width=self.w, height=self.h, highlightthickness=0,
                                bd=0, bg=TINTA, takefocus=True)
        self.canvas.pack()
        self.controles = {}
        self.foco = self.pulsado = self.menu = None
        self.cursor = ''
        self.redibujo = None
        if not arte.real:
            return
        self.icono = arte.insignia(16)
        root.iconphoto(True, self.icono)
        # Centrada en el monitor usado por la calibración. Conservar la barra
        # de título de Windows para arrastrar, minimizar y cerrar normalmente.
        root.geometry(f'{self.w}x{self.h}+{max(0,(sw-self.w)//2)}+{max(0,(sh-self.h)//2-24)}')
        c = self.canvas
        c.bind('<ButtonPress-1>', self.presionar)
        c.bind('<ButtonRelease-1>', self.soltar)
        c.bind('<Motion>', self.mover)
        c.bind('<Leave>', lambda e: self.resaltar(self.foco))
        c.bind('<KeyPress>', self.teclado)
        c.bind('<MouseWheel>', self.rueda)
        c.bind('<Map>', self.visible)
        c.bind('<FocusOut>', self.sin_foco)
        c.focus_set()

    def visible(self, evento):
        self.dibujar()
        self.canvas.focus_set()

    def sin_foco(self, e):
        self.pulsado = None
        if self.menu:
            self.menu = None
            self.actualizar()

    def actualizar(self, *args):
        if self.arte.real and self.redibujo is None and self.canvas.winfo_ismapped():
            self.redibujo = self.root.after_idle(self._actualizar)

    def _actualizar(self):
        self.redibujo = None
        if self.canvas.winfo_ismapped():
            self.dibujar()

    def p(self, x):
        return round(x*self.s)

    def xy(self, *coords):
        return tuple(self.p(n) for n in coords)

    def texto(self, x, y, msg, tam=17, tinta=MARFIL, ancla='w',
              serif=False, negrita=False, ancho=0, tag='texto'):
        fuente = 'Georgia' if serif else 'Segoe UI'
        c = self.canvas
        n = c.create_text(*self.xy(x, y), text=msg, fill=tinta, anchor=ancla,
                          font=(fuente, -max(9, self.p(tam)), 'bold' if negrita else 'normal'),
                          tags=tag)
        if ancho:
            _ajustar(c, n, msg, self.p(ancho))
        return n

    def linea(self, x, y, r, b, color=BRONCE, grosor=1):
        self.canvas.create_line(*self.xy(x, y, r, b), fill=color, width=max(1, self.p(grosor)))

    def seccion(self, x, y, msg, fin):
        n = self.texto(x, y, msg, 23, serif=True, negrita=True)
        inicio = self.canvas.bbox(n)[2]/self.s + 12
        if inicio < fin-5:
            self.linea(inicio, y+5, fin, y+5)

    def registrar(self, nombre, caja, accion, cambiar=None):
        if accion:
            self.controles[nombre] = Control(caja, accion, cambiar)

    def placa(self, x, y, r, b, estilo, tag='boton'):
        c = self.canvas
        a, t, u, v = self.xy(x, y, r, b)
        primario = estilo == 'ambar'
        filo = {'ambar': '#ffd887', 'activo': '#efbd68', 'boton': '#8c7c69'}[estilo]
        fondo = self.arte.textura(estilo, u-a-2, v-t-2)
        self.arte.colocar(c, a+1, t+1, fondo, tag)
        for k, tono in enumerate(('#040404', filo, '#503514' if primario else '#151211')):
            radio = max(1, self.p(7 if primario else 4)-k)
            c.create_line(a+k+radio, t+k, u-k-radio, t+k, u-k, t+k+radio, u-k, v-k-radio,
                          u-k-radio, v-k, a+k+radio, v-k, a+k, v-k-radio, a+k, t+k+radio,
                          a+k+radio, t+k, fill=tono, width=1, tags=tag)
        if primario:
            c.create_line(a+10, t+4, u-10, t+4, u-4, t+10, u-4, v-10,
                          u-10, v-4, a+10, v-4, a+4, v-10, a+4, t+10, a+10, t+4,
                          fill='#f8c56d', tags=tag)

    def boton(self, nombre, caja, titulo, accion, activo=False, principal=False,
              tam=17, serif=False, cambiar=None):
        x, y, r, b = caja
        self.placa(*caja, 'ambar' if principal else 'activo' if activo else 'boton')
        tinta = '#211100' if principal else MARFIL if accion or activo else HUESO
        if principal:
            self.texto((x+r)/2, (y+b)/2+1, titulo, tam, '#ffdc9b', 'center', True, True, r-x-15)
        self.texto((x+r)/2, (y+b)/2-.5, titulo, tam, tinta, 'center', principal or serif,
                   principal or activo, r-x-15)
        self.registrar(nombre, caja, accion, cambiar)

    def opciones(self, x, y, ancho, alto, opciones, actual, elegir, tam=16,
                 habilitado=True, hueco=6, prefijo=''):
        paso = (ancho+hueco)/len(opciones)
        for i, t in enumerate(opciones):
            caja = (x+i*paso, y, x+(i+1)*paso-hueco, y+alto)
            self.boton(prefijo+t, caja, t, (lambda v=t: elegir(v)) if habilitado else None,
                       activo=t == actual, tam=tam)

    def flecha(self, x, y):
        self.canvas.create_polygon(*self.xy(x-6, y-3, x+6, y-3, x, y+4),
                                   fill=ORO, outline='#32210d')

    def selector(self, nombre, caja, valores, actual, elegir, formatear=str, tam=16):
        x, y, r, b = caja
        self.placa(*caja, 'boton')
        self.texto(x+14, (y+b)/2, formatear(actual), tam, ancho=r-x-44)
        self.flecha(r-17, (y+b)/2)
        def abrir():
            self.menu = (nombre, valores, valores.index(actual), elegir, formatear)
            self.foco = nombre
            self.dibujar()
        self.registrar(nombre, caja, abrir,
                       lambda d: elegir(valores[(valores.index(actual)+d) % len(valores)]))

    def desplegar(self):
        nombre, valores, seleccionado, elegir, formato = self.menu
        x, y, r, b = self.controles[nombre].caja
        self.controles.clear()
        alto = 35
        top = b+2 if b+alto*len(valores) < self.H-10 else y-alto*len(valores)-2
        self.canvas.create_rectangle(*self.xy(x-1, top-1, r+1, top+len(valores)*alto+1),
                                     fill=TINTA, outline=ORO)
        def aplicar(valor):
            self.menu = None
            self.foco = nombre
            elegir(valor)
            self.actualizar()
        for i, valor in enumerate(valores):
            caja = x, top+i*alto, r, top+(i+1)*alto
            self.boton('opcion'+str(i), caja, formato(valor),
                       lambda val=valor: aplicar(val), activo=i == seleccionado, tam=15)
        if self.foco not in self.controles:
            self.foco = 'opcion'+str(seleccionado)

    def lienzo(self):
        self.controles.clear()
        limpiar(self.canvas)
        self.arte.panel(self.canvas, (0, 0, self.w, self.h), self.p(44), 'fondo', 5)

    def terminar(self):
        if self.menu:
            self.desplegar()
        if self.foco not in self.controles:
            self.foco = None
        self.resaltar(self.foco)

    def buscar(self, e):
        return next((clave for clave, ctrl in self.controles.items()
                     if ctrl.dentro(e.x/self.s, e.y/self.s)), None)

    def resaltar(self, nombre, raton=False):
        self.canvas.delete('foco')
        if nombre in self.controles:
            caja = self.xy(*self.controles[nombre].caja)
            self.canvas.create_rectangle(*caja, outline='#f6cc83', width=1,
                                         dash=() if raton else (3, 3), tags='foco')
        cursor = 'hand2' if nombre and raton else ''
        if cursor != self.cursor:
            self.canvas.configure(cursor=cursor)
            self.cursor = cursor

    def mover(self, e):
        if self.pulsado == 'escala':
            self.arrastrar(e.x/self.s)
            return
        nombre = self.buscar(e)
        self.resaltar(nombre or self.foco, bool(nombre))

    def presionar(self, e):
        self.canvas.focus_set()
        self.foco = None
        self.pulsado = self.buscar(e)
        if self.pulsado == 'escala':
            self.arrastrar(e.x/self.s)
        elif self.menu and not self.pulsado:
            self.menu = None
            self.dibujar()

    def soltar(self, e):
        pulsado, self.pulsado = self.pulsado, None
        if pulsado == 'escala':
            self.arrastrar(e.x/self.s)
        elif pulsado and pulsado == self.buscar(e):
            self.controles[pulsado].accion()

    def rueda(self, e):
        nombre = self.buscar(e)
        if nombre == 'escala':
            self.controles[nombre].cambiar(1 if e.delta > 0 else -1)

    def teclado(self, e):
        tecla = e.keysym
        claves = list(self.controles)
        if not claves:
            return
        if tecla == 'Escape':
            if self.menu:
                self.foco, self.menu = self.menu[0], None
                self.dibujar()
            else:
                self.atras()
        elif tecla in ('Tab', 'ISO_Left_Tab', 'Right', 'Down', 'Left', 'Up'):
            paso = -1 if tecla in ('Left', 'Up', 'ISO_Left_Tab') or (e.state & 1) else 1
            activo = self.controles.get(self.foco)
            if activo and activo.cambiar and tecla in ('Right', 'Left'):
                activo.cambiar(paso)
            else:
                i = claves.index(self.foco) if activo else (-1 if paso > 0 else 0)
                self.foco = claves[(i+paso) % len(claves)]
                self.resaltar(self.foco)
        elif tecla in ('Return', 'KP_Enter', 'space') and self.foco in self.controles:
            self.controles[self.foco].accion()
        else:
            return
        return 'break'
