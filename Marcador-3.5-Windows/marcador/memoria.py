"""Persistencia local de inventario y preferencias. Sin imágenes, teclas pulsadas ni nombres."""
from pathlib import Path
import tempfile
import json
import os

from .catalogo import POSICIONES, FORMA, rectangulo
from .equipo import HUECOS, Equipada, tamanos, con_engarce
from .tablero import Pieza, TIPOS, distancia, item_signature, aprender

VERSION=1
MAXIMO=180224
DEFECTO=dict(tecla='I',raton=False,visor=False)


def _valido(condicion):
    if not condicion:
        raise ValueError('Inventario guardado incompatible.')


def _entero(n,maximo):
    _valido(type(n) is int and 0<=n<=maximo)
    return n


def _firma(val,n):
    if val is None:
        return None
    _valido(isinstance(val,list) and len(val)==n)
    return tuple(_entero(v,120) for v in val)


def _pieza(item):
    _valido(isinstance(item,dict))
    uid=_entero(item['n'],99999999)
    tipo=item['tipo']
    _valido(uid>0 and tipo in TIPOS)
    w,h=item['tam']
    tam=(_entero(w,4),_entero(h,4))
    _valido(tam in POSICIONES)
    base=_firma(item['firma'],16*w*h-4)
    variantes=item.get('muestras',[])
    _valido(isinstance(variantes,list) and len(variantes)<=2)
    extra=tuple(_firma(f,16*w*h-4) for f in variantes)
    _valido(all(extra))
    k=item.get('equipo')
    if k is not None:
        _valido(k in HUECOS and tam in tamanos(k))
        return k,Equipada(uid,tam,tipo,base,extra,'Equipo' if item.get('variable') else 'Memoria')
    x,y=item['pos']
    zona=rectangulo(_entero(x,11),_entero(y,4),w,h)
    _valido(zona in FORMA)
    estimada=item.get('estimada')
    _valido(type(estimada) is bool and (not estimada or tipo=='?'))
    return zona,Pieza(uid,zona,tipo,'Estimada' if estimada else 'Memoria',base,extra)


def _leer(obj):
    _valido(isinstance(obj,dict) and obj.get('version')==VERSION)
    prefs=obj['preferencias']
    _valido(isinstance(prefs,dict) and prefs['tecla'] in ('I','F3','Manual')
            and type(prefs['raton']) is bool and type(prefs['visor']) is bool)
    items=obj['piezas']
    _valido(isinstance(items,list) and len(items)<=60+len(HUECOS))
    posiciones=set()
    ids=set()
    for item in items:
        k,p=_pieza(item)
        _valido(p.numero not in ids)
        ids.add(p.numero)
        celdas={k} if isinstance(k,str) else k
        _valido(posiciones.isdisjoint(celdas))
        posiciones.update(celdas)
    _valido(_entero(obj['siguiente'],100000000)>max(ids,default=0))
    return obj


def _convertir(p,k=None):
    item=dict(n=p.numero,tam=list(p.forma),tipo=p.tipo,
              firma=list(p.firma) if p.firma else None,muestras=[list(f) for f in p.muestras])
    if k is not None:
        item.update(equipo=k,variable=p.origen=='Equipo')
    else:
        item.update(pos=list(min(p.zona)),estimada=p.estimada)
    return item


class Archivo:
    def __init__(self,path):
        self.path=Path(path)
        self.datos=dict(version=VERSION,piezas=[],siguiente=1,preferencias=DEFECTO.copy())
        self.aviso=''
        self.invalido=False
        try:
            with self.path.open('rb') as f:
                contenido=f.read(MAXIMO+1)
            _valido(len(contenido)<=MAXIMO)
            self.datos=_leer(json.loads(contenido))
        except FileNotFoundError:
            pass
        except (ValueError,TypeError,KeyError,OSError,RecursionError,OverflowError):
            self.aviso='No se pudo leer el mapa guardado. Se empezará con una lectura nueva.'
            self.invalido=True

    def guardar(self,prefs,inv=None,borrar=False):
        datos=self.datos.copy()
        datos['preferencias']=dict(prefs)
        if borrar:
            datos.update(piezas=[],siguiente=1)
        elif (inv is not None and inv.revision and not inv.en_revision
              and not (inv.reserva or inv.mano or inv.destinos or inv.por_colocar or inv.pendientes
                       or inv.cursor or inv.temporales or inv.ocultas or inv.cambios_equipo)):
            piezas=[_convertir(p) for p in inv.piezas.values()]
            piezas.extend(_convertir(p,k) for k,p in sorted(inv.equipo.items()))
            datos.update(piezas=piezas,siguiente=inv.siguiente)
        if datos==self.datos and not (self.invalido and borrar):
            return True
        temp=None
        try:
            _leer(datos)
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=self.path.parent,
                                    delete=False,prefix='mapa-',suffix='.tmp') as out:
                temp=Path(out.name)
                json.dump(datos,out,separators=(',',':'),ensure_ascii=False)
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp,self.path)
            self.datos=datos
            self.invalido=False
            self.aviso=''
            return True
        except (ValueError,OSError,KeyError,TypeError,OverflowError):
            self.aviso='No se pudo guardar el inventario. Se conserva el último archivo válido.'
            return False
        finally:
            if temp is not None:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass

    def recuperar(self,inv,celdas,rasgos,vistas):
        """Validar cada identidad antes de publicarla. No valen solo el
        tamaño, la coincidencia del hueco o la existencia de una estrella."""
        if inv.revision or not self.datos['piezas'] or not rasgos:
            return 0
        anteriores=dict(_pieza(item) for item in self.datos['piezas'])
        equipo={k:p for k,p in anteriores.items() if isinstance(k,str)}
        comparables=[k for k,p in equipo.items() if k in vistas and p.firma]
        iguales=[k for k in comparables if vistas[k] and
                 distancia(equipo[k],vistas[k].firma(equipo[k].forma))<=.24]
        if len(comparables)>=6 and len(iguales)*2<len(comparables):
            return 0
        posibles={}
        # Candidatos únicos. Una copia inmóvil tiene prioridad frente a
        # otra copia del mismo aspecto que haya cambiado de casilla.
        firmas={}
        for k,p in anteriores.items():
            if not p.firma:
                continue
            opciones=[]
            for r in POSICIONES[p.forma]:
                if r<=celdas:
                    if r not in firmas:
                        firmas[r]=item_signature(rasgos,r)
                    d=distancia(p,firmas[r])
                    if d<=(.245 if k==r else .195):
                        opciones.append((d,r))
            for slot,v in vistas.items():
                if not v or p.forma not in v.firmas:
                    continue
                d=distancia(p,v.firma(p.forma))
                if d<=(.245 if slot==k else .195):
                    opciones.append((d,slot))
            if not opciones:
                continue
            opciones.sort(key=lambda t:t[0])
            mismo=next((d for d,pos in opciones if pos==k),None)
            if mismo is not None and mismo<=opciones[0][0]+.06:
                posibles[k]=k
            elif len(opciones)==1 or opciones[1][0]-opciones[0][0]>=.085:
                posibles[k]=opciones[0][1]
        def choca(a,b):
            if isinstance(a,str) or isinstance(b,str):
                return a==b
            return not a.isdisjoint(b)
        for k,r in posibles.items():
            if any(k!=otro and choca(r,dest) and (k!=r or otro==dest)
                   for otro,dest in posibles.items()):
                continue
            p=anteriores[k]
            if isinstance(r,str):
                v=vistas[r]
                inv.equipo[r]=Equipada(p.numero,p.forma,con_engarce(p.tipo,v.engarce),
                         p.firma,aprender(p,v.firma(p.forma)),p.origen if k==r else 'Memoria')
            else:
                origen='Estimada' if p.origen=='Estimada' else 'Memoria'
                obj=Pieza(p.numero,r,p.tipo,origen,p.firma,aprender(p,firmas[r]))
                inv.zonas[r]=inv.piezas[obj.numero]=obj
        recuperadas=len(inv.equipo)+len(inv.zonas)
        if recuperadas:
            inv.ocupadas=frozenset().union(*inv.zonas)
            inv.siguiente=self.datos['siguiente']
            inv.en_revision=True
            dudosas=sum(p.estimada for p in inv.zonas.values())
            inv.registrar(f'Memoria · {recuperadas-dudosas} confirmadas al iniciar')
        return recuperadas

