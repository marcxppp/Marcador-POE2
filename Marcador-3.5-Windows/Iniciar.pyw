"""Entrada gráfica para Windows. Abrir con el lanzador de Python sin consola."""
from pathlib import Path
import runpy
import sys


def iniciar():
    carpeta=Path(__file__).resolve().parent
    archivos=['Marc-Orden.pyw']+['marcador/'+n+'.py' for n in
              ('__init__','catalogo','tablero','equipo','mano','memoria','visor',
               'rotulos','nombres','suelo','visor_suelo','vinculos',
               'estilo','ornamentos','avisos','controles','ventana')]
    archivos.extend(('marcador/arte/imperial.png','marcador/arte/espada.png'))
    faltan=[f for f in archivos if not (carpeta/f).is_file()]
    if faltan:
        raise FileNotFoundError('Extrae el ZIP completo en una carpeta nueva.\nFalta '+faltan[0])
    sys.dont_write_bytecode=True
    runpy.run_path(str(carpeta/'Marc-Orden.pyw'),run_name='__main__')


if __name__=='__main__':
    try:
        iniciar()
    except Exception as exc:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,str(exc),'Marcador 3.5 · No se pudo iniciar',0x10)

