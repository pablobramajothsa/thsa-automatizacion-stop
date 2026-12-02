"""Automatización STOP: reemplazo en Python del StopServer (Delphi).

Baja los cupos del sistema STOP de la SSTA, los cruza con los egresos de Algoritmo (Oracle),
consulta las Cartas de Porte Electrónicas en AFIP (WSCPE) y guarda todo en la base MySQL
"logistica", que es la que leen el visor de cupos y los demás sistemas.
"""

__version__ = "2.0.0"
