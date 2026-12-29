"""Memoria del suelo. No guarda imágenes, coordenadas ni nombres en disco."""
from dataclasses import dataclass
from collections import Counter,deque
from queue import Empty
import time
from . import rotulos
from .tablero import CON_MARCA,rango
from .nombres import Lector
from .vinculos import Iconos,medidas_nombre
from .catalogo import FORMA

class Lectura(tuple):
    """Mantiene la interfaz (ancho, alto, clase) del conciliador anterior."""
    def __new__(cls,codigo,uid=None,opciones=(),fuente='Borde',icono=None):
        obj=super().__new__(cls,codigo)
        obj.uid=uid
        obj.opciones=tuple(opciones)
        obj.fuente=fuente
        obj.icono=icono
        obj.pistas=()
        return obj

@dataclass
class Referencia:
    uid: int
    caja: tuple
    dibujo: object
    codigo: tuple
    instante: float
    turno: int
    nombre: str=''
    solicitada: bool=False
    intentos: int=0

@dataclass
class Intento:
    lectura: Lectura
    referencia: object
    estado: str='En cola'
    lugar: str=''
    numero: int=0
    indice: int=0
    lote: int=0
    forma: tuple=()

@dataclass(frozen=True)
class Vista:
    referencia: Referencia
    caja: tuple
    codigo: tuple
    elegida: bool

def compatible(codigo,otro):
    return ((codigo[2]==otro[2] or '?' in (codigo[2],otro[2])) and
            (not codigo[0] or not otro[0] or codigo[:2]==otro[:2]))

def medida(c):
    return f'{c[0]}×{c[1]}' if c[0] else '?'

class Mapa:
    def __init__(self):
        self.lector=Lector()
        self.siguiente=1
        self.reiniciar()

    def reiniciar(self):
        self.lector.vaciar()
        self.turno=0
        self.num_lote=0
        self.fallo=''
        self.vistas={}
        self.iconos=Iconos()
        self.ultimas=[]
        self.encuadre=None
        self.cola=[]
        self.lote=[]
        self.historial=deque(maxlen=50)
        self.sin_etiqueta=0
        self.probadas=0
        self.ultimo='Esperando una etiqueta'
        self.revision=getattr(self,'revision',0)+1
        self.nuevos=0
        self.reconocidos=0
        self.dibujo_recuperado=0
        self.dudosas=0
        self.filas_previas=0
        self.resumen=None

    def _vigentes(self,ahora):
        # Las lecturas de combate no envejecen el mapa por sí solas.
        return {n:r for n,r in self.vistas.items() if 0<=ahora-r.instante<=5.0
                and self.turno-r.turno<=4}

    def descartar_vistas(self):
        # Conservar el último esquema para el visor. No usarlo para
        # comparar otra escena tras Alt+Tab o la revisión de la mochila.
        self.vistas.clear()
        self.revision+=1

    def recibir_nombres(self):
        cambio=False
        while True:
            try:
                uid,texto=self.lector.resultados.get_nowait()
            except Empty:
                break
            ref=self.vistas.get(uid)
            if ref is None:
                ref=next((v.referencia for v in self.ultimas if v.referencia.uid==uid),None)
            if ref is None:
                ref=next((m.referencia for m in self.historial
                          if m.referencia and m.referencia.uid==uid),None)
            if ref:
                ref.solicitada=False
                if texto and not ref.nombre:
                    ref.nombre=texto
                    cambio=True
        if cambio:
            self.revision+=1
        return cambio

    def _asociar(self,carteles,instante):
        # Cada referencia previa debe ser única en ambos sentidos. Dos
        # carteles iguales y simultáneos siguen siendo dos candidatos.
        previas=self._vigentes(instante)
        enlaces={}
        for i,c in enumerate(carteles):
            candidatos=sorted((rotulos.distancia(v.dibujo,c.dibujo),n)
                               for n,v in previas.items() if compatible(c.codigo,v.codigo))
            if (candidatos and candidatos[0][0]<=.15 and
                    (len(candidatos)==1 or candidatos[1][0]-candidatos[0][0]>=.08)):
                enlaces[i]=candidatos[0][1]
        usados=Counter(enlaces.values())
        return {i:previas[n] for i,n in enlaces.items() if usados[n]==1}

    def analizar(self,raw,w,h,x,y,cell,directo,paleta,decodificar,familia,fondo,
                 cerca=False,ocr=False,instante=None,leer_objetivo=False):
        instante=time.monotonic() if instante is None else instante
        self.recibir_nombres()
        self.fallo=''
        self.vistas=self._vigentes(instante)
        carteles=rotulos.detectar(raw,w,h,cell,paleta,decodificar,familia,fondo,ocr)
        objetivo=[c for c in carteles if c.contiene(x,y)]
        if not objetivo and cerca and directo:
            objetivo=[c for c in carteles if c.contiene(x,y-round(cell*.31))]
        if not objetivo:
            fondo_extra=rotulos.por_fondo(raw,w,h,x,y,cell,decodificar,fondo,ocr)
            if fondo_extra:
                objetivo=[fondo_extra]
                carteles.append(fondo_extra)
        rescatada=None
        if not objetivo and not directo and self.vistas:
            rescatada=rotulos.localizar_nombre(raw,w,h,x,y,cell,self.vistas.values(),
                                              decodificar,fondo)
            if rescatada:
                objetivo=[rescatada]
                carteles.append(rescatada)
        if not carteles:
            self.ultimas=[]
            self.encuadre=None
            self.filas_previas=0
            if directo:
                return Lectura(directo)
            self.fallo='Sin etiqueta legible'
            return None
        self.turno+=1
        self.revision+=1
        asociadas=self._asociar(carteles,instante)
        if not objetivo and not directo and asociadas:
            pareja=rotulos.por_vecinos(raw,w,h,x,y,cell,self.ultimas,carteles,asociadas,
                                      self.turno,instante,decodificar,fondo)
            if pareja:
                cartel,ref=pareja
                asociadas[len(carteles)]=ref
                carteles.append(cartel)
                objetivo=[cartel]
        elegida=objetivo[0] if len(objetivo)==1 else None
        if not elegida and not directo:
            self.fallo='Clic fuera del nombre' if not objetivo else 'Varias etiquetas posibles'
        self.filas_previas=len(carteles)
        self.encuadre=w,h,x,y
        self.ultimas=[]
        codigo=directo if len(objetivo)<=1 else None
        fuente='Borde'
        opciones=()
        uid=None
        for i,c in sorted(enumerate(carteles),key=lambda par:par[1] is not elegida):
            anterior=asociadas.get(i)
            dato=c.codigo
            opciones_c=c.opciones
            metodo=c.metodo or ('Borde' if c.completo else 'Borde parcial')
            if c.metodo=='Señales distintas':
                anterior=None
            elif c is elegida and directo:
                if not compatible(dato,directo):
                    # Dos lectores discrepan sobre la propiedad. Conservar
                    # el orden de esta etiqueta sin conceder una estrella.
                    dato=(0,0,'?') if directo[2]!=dato[2] else (0,0,dato[2])
                    opciones_c=()
                    anterior=None
                    metodo='Señales distintas'
                elif directo[0]:
                    dato=directo
            if anterior:
                previo=anterior.codigo
                if not dato[0] and previo[0] and (not opciones_c or previo[:2] in opciones_c):
                    # El nombre aporta la medida. Se exige una señal actual
                    # independiente para conceder calidad o engarces.
                    dato=(*previo[:2],dato[2])
                    opciones_c=()
                    metodo='Nombre y color' if dato[2]!='?' else 'Solo nombre'
                elif c is rescatada:
                    metodo='Nombre y color' if dato[2]!='?' else 'Solo nombre'
                anterior.instante=instante
                anterior.turno=self.turno
                anterior.caja=c.caja
                if dato[0] and dato[2]!='?' and not previo[0]:
                    anterior.codigo=dato
                ref=anterior
                self.reconocidos+=1
            else:
                if c is rescatada and dato[2]=='?':
                    # Hay una coincidencia textual ambigua sin propiedad.
                    # Mantener una lectura sin identificar para esta pulsación.
                    dato=(0,0,'?')
                    metodo='Nombre repetido'
                ref=Referencia(self.siguiente,c.caja,c.dibujo,dato,instante,self.turno)
                self.siguiente+=1
                self.vistas[ref.uid]=ref
                self.nuevos+=1
            if c is elegida:
                codigo,opciones,fuente,uid=dato,opciones_c,metodo,ref.uid
            self.ultimas.append(Vista(ref,c.caja,dato,c is elegida))
            if c is elegida and ref.solicitada:
                self.lector.cola.priorizar(ref.uid)
            if ((ocr or (leer_objetivo and c is elegida)) and not ref.nombre
                    and not ref.solicitada and ref.intentos<2 and not self.lector.fin.is_set()):
                imagen=c.lectura
                if not ocr and not imagen:
                    _,imagen=rotulos.letras(raw,w,c.caja,cell,True)
                if imagen and self.lector.solicitar(ref.uid,imagen,pulsada=c is elegida):
                    ref.solicitada=True
                    ref.intentos+=1
        if len(self.vistas)>40:
            actuales=sorted(self.vistas.values(),key=lambda v:(v.turno,v.uid),reverse=True)[:40]
            self.vistas={v.uid:v for v in actuales}
        return Lectura(codigo,uid,opciones,fuente) if codigo else None

    def registrar(self,codigo,prueba=False):
        if prueba:
            self.probadas+=1
            self.ultimo='Prueba sin registrar' if codigo else 'Prueba sin etiqueta'
        elif codigo is None:
            self.sin_etiqueta+=1
            self.ultimo='Sin etiqueta bajo el cursor'
        else:
            if not isinstance(codigo,Lectura):
                codigo=Lectura(codigo)
            if not self.cola:
                self.num_lote+=1
            accion=Intento(codigo,self.vistas.get(codigo.uid),indice=len(self.cola)+1,lote=self.num_lote)
            self.cola.append(accion)
            self.historial.appendleft(accion)
            self.ultimo=codigo.fuente
            if codigo.fuente in ('Nombre y color','Texto y vecinos'):
                self.dibujo_recuperado+=1
            if codigo[2]=='?' or not codigo[0]:
                self.dudosas+=1
        self.revision+=1

    def cancelar(self):
        for mov in self.cola:
            mov.estado='Descartada'
        self.cola.clear()
        self.descartar_vistas()

    def preparar(self,lecturas):
        if not lecturas:
            return False
        self.recibir_nombres()
        nuevas=False
        por_id={id(a.lectura):a for a in self.cola+self.lote}
        for c in lecturas:
            evento=por_id.get(id(c))
            if evento:
                c.icono=self.iconos.buscar(evento.referencia,c)
                if not c[0] and c[2] not in ('pila','?') and not c.pistas:
                    c.pistas=tuple(s for s in medidas_nombre(evento.referencia)
                                   if not c.opciones or s in c.opciones)
                    nuevas|=bool(c.pistas)
        return nuevas

    def conciliar(self,lecturas,halladas,ubicaciones=None,zonas=None):
        if not lecturas:
            return
        por_id={id(a.lectura):a for a in self.cola+self.lote}
        eventos=[por_id[id(c)] for c in lecturas if id(c) in por_id]
        if not eventos:
            return
        if self.cola:
            self.lote=eventos
            self.cola=[]
        sin_nombre={r for r,k in halladas.items() if k in CON_MARCA and
                    r not in (ubicaciones or {}).values()}
        aprender=[]
        for i,c in enumerate(lecturas):
            mov=por_id.get(id(c))
            if not mov:
                continue
            r=(ubicaciones or {}).get(i)
            p=zonas.get(r) if zonas is not None else None
            mov.numero=0
            mov.forma=()
            if (r not in halladas or c[2]=='?' or
                  (zonas is not None and (not p or (c[2] in CON_MARCA and not p.marca)))):
                mov.estado='Por confirmar' if c[2]!='pila' else 'Pila'
                if c[2] in CON_MARCA and any(not c[0] or c[:2]==FORMA[z] for z in sin_nombre):
                    mov.estado='Nombre dudoso'
                mov.lugar=''
            else:
                mov.estado='Ubicada'
                mov.lugar=rango(r)
                mov.forma=FORMA[r]
                mov.numero=p.numero if p else 0
                aprender.append((mov,p))
        if len(aprender)==len(lecturas):
            self.iconos.recordar(aprender)
        self.resumen=(len(lecturas),sum(c[2] in CON_MARCA for c in lecturas),
                      sum(v in CON_MARCA for v in halladas.values()))
        self.descartar_vistas()

    def cerrar(self):
        self.lector.cerrar()
        self.vistas.clear()
        self.ultimas.clear()
        self.iconos.pares.clear()
        self.cola.clear()
        self.lote.clear()
        self.historial.clear()
