"""OCR local de etiquetas por Windows.Media.Ocr, sin dependencias externas.

La cola recibe solamente nombres en gris con el marco recortado. No lee la
pantalla. Los resultados opcionales nunca conceden propiedades al objeto.
"""
from contextlib import ExitStack
import ctypes as C
import os
import queue
import threading
import time
from uuid import UUID

P=C.c_void_p
I=C.c_int32
U=C.c_uint32

def _iid(n):
    return UUID(n).bytes_le

def _ok(hr):
    if hr<0:
        raise OSError('Windows OCR (0x%08X)'%(hr & 0xffffffff))

def _llamar(obj,n,tipos,*args):
    """Llamada al método de la interfaz WinRT concreta, incluido IUnknown."""
    if not obj:
        raise OSError('Servicio de texto no disponible')
    tabla=C.cast(obj,C.POINTER(C.POINTER(P))).contents
    f=C.WINFUNCTYPE(I,P,*tipos)(tabla[n])
    return f(obj,*args)

def _salida(ambito,obj,n,tipos=(),*args):
    p=P()
    _ok(_llamar(obj,n,(*tipos,C.POINTER(P)),*args,C.byref(p)))
    if not p:
        raise OSError('No hay idioma de reconocimiento disponible')
    ambito.callback(_llamar,p,2,())  # IUnknown.Release
    return p

class Motor:
    """Todo el ciclo de COM se ejecuta en el mismo hilo."""
    def __init__(self,ambito):
        if os.name!='nt' or not isinstance(C.WinDLL,type):
            raise OSError('Solo Windows')
        api=C.WinDLL('combase.dll',winmode=0x800)
        def funcion(nombre,res,*args):
            f=getattr(api,nombre)
            f.argtypes,f.restype=args,res
            return f
        _ok(funcion('RoInitialize',I,I)(1))
        ambito.callback(funcion('RoUninitialize',None))
        crear=funcion('WindowsCreateString',I,C.c_wchar_p,U,C.POINTER(P))
        self.borrar=funcion('WindowsDeleteString',I,P)
        self.texto=funcion('WindowsGetStringRawBuffer',P,P,C.POINTER(U))
        activar=funcion('RoGetActivationFactory',I,P,C.c_char_p,C.POINTER(P))
        def fabrica(nombre,interfaz):
            h,p=P(),P()
            _ok(crear(nombre,len(nombre),C.byref(h)))
            try:
                _ok(activar(h,_iid(interfaz),C.byref(p)))
            finally:
                self.borrar(h)
            ambito.callback(_llamar,p,2,())
            return p
        ocr=fabrica('Windows.Media.Ocr.OcrEngine','5bffa85a-3384-3540-9940-699120d428a8')
        self.lector=_salida(ambito,ocr,10)  # TryCreateFromUserProfileLanguages
        self.buffer=fabrica('Windows.Storage.Streams.Buffer','71af914d-c10f-484b-bc50-14bc623b3a27')
        self.imagen=fabrica('Windows.Graphics.Imaging.SoftwareBitmap','df0385db-672f-4a9d-806e-c2442f343e86')

    def reconocer(self,w,h,gris):
        if not (8<=w<=3000 and 8<=h<=1024 and len(gris)==w*h):
            return ''
        with ExitStack() as refs:
            b=_salida(refs,self.buffer,6,(U,),len(gris))
            _ok(_llamar(b,8,(U,),len(gris)))
            acceso=_salida(refs,b,0,(C.c_char_p,),_iid('905a0fef-bc53-11df-8c49-001e4fc686da'))
            destino=P()
            _ok(_llamar(acceso,3,(C.POINTER(P),),C.byref(destino)))
            if not destino:
                raise OSError('Sin memoria para el nombre')
            C.memmove(destino,gris,len(gris))
            bitmap=_salida(refs,self.imagen,9,(P,I,I,I),b,62,w,h)  # Gray8
            op=_salida(refs,self.lector,6,(P,),bitmap)
            info=_salida(refs,op,0,(C.c_char_p,),_iid('00000036-0000-0000-c000-000000000046'))
            limite=time.monotonic()+2
            estado=I()
            while True:
                _ok(_llamar(info,7,(C.POINTER(I),),C.byref(estado)))
                if estado.value:
                    break
                if time.monotonic()>limite:
                    _llamar(info,9,())  # IAsyncInfo.Cancel
                    return ''
                time.sleep(.005)
            if estado.value!=1:
                return ''
            resultado=_salida(refs,op,8)
            htexto=P()
            _ok(_llamar(resultado,8,(C.POINTER(P),),C.byref(htexto)))
            if not htexto:
                return ''
            try:
                n=U()
                partes=self.texto(htexto,C.byref(n))
                cadena=C.wstring_at(partes,n.value) if partes else ''
                texto=' '.join(cadena.split())
                return texto[:100] if sum(c.isalpha() for c in texto)>=3 else ''
            finally:
                self.borrar(htexto)

class Bandeja:
    """Las pulsadas se leen en orden antes que los nombres de contexto."""
    def __init__(self):
        self.orden=threading.Condition()
        self.pulsadas={}
        self.vecinas={}
        self.cerrada=False

    def poner(self,clave,imagen,pulsada):
        with self.orden:
            if self.cerrada or len(self.pulsadas)+len(self.vecinas)>=24:
                return False
            if not pulsada and len(self.vecinas)>=6:
                return False
            (self.pulsadas if pulsada else self.vecinas)[clave]=imagen
            self.orden.notify()
            return True

    def priorizar(self,clave):
        with self.orden:
            if clave in self.vecinas:
                self.pulsadas[clave]=self.vecinas.pop(clave)

    def siguiente(self):
        with self.orden:
            self.orden.wait_for(lambda:self.cerrada or self.pulsadas or self.vecinas)
            if self.cerrada:
                return None
            fila=self.pulsadas or self.vecinas
            clave=next(iter(fila))
            return clave,fila.pop(clave)

    def empty(self):
        with self.orden:
            return not self.pulsadas and not self.vecinas

    def vaciar(self,cerrar=False):
        with self.orden:
            self.pulsadas.clear()
            self.vecinas.clear()
            if cerrar:
                self.cerrada=True
                self.orden.notify_all()


class Lector:
    """Un trabajador opcional, de baja prioridad para el lector de clics."""
    def __init__(self):
        self.cola=Bandeja()
        self.fin=threading.Event()
        self.resultados=queue.Queue(32)
        self.hilo=None
        self.estado='Sin iniciar'

    def solicitar(self,clave,imagen,pulsada=True):
        if not imagen or self.fin.is_set():
            return False
        if not self.hilo:
            self.estado='Iniciando'
            self.hilo=threading.Thread(target=self._trabajar,daemon=True,name='Marcador-OCR')
            try:
                self.hilo.start()
            except RuntimeError:
                self.hilo=None
                self.fin.set()
                self.estado='No disponible'
                return False
        return self.cola.poner(clave,imagen,pulsada)

    def _trabajar(self):
        try:
            with ExitStack() as refs:
                motor=Motor(refs)
                self.estado='Activo'
                while not self.fin.is_set():
                    entrega=self.cola.siguiente()
                    if entrega is None:
                        return
                    clave,imagen=entrega
                    nombre=motor.reconocer(*imagen)
                    del entrega,imagen
                    if self.fin.is_set():
                        return
                    try:
                        self.resultados.put_nowait((clave,nombre))
                    except queue.Full:
                        pass
        except (OSError,ValueError,TypeError,AttributeError,RuntimeError,ImportError,C.ArgumentError):
            self.estado='No disponible'
            self.fin.set()
            self.vaciar()

    def vaciar(self):
        self.cola.vaciar(cerrar=self.fin.is_set())
        while True:
            try:
                self.resultados.get_nowait()
            except queue.Empty:
                break

    def cerrar(self):
        self.fin.set()
        self.vaciar()
        if self.hilo:
            self.hilo.join(.25)
